"""A chat keeps working after an interruption, and every change leaves its old value on file."""
import os
import tempfile
import unittest

from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import FakeProvider
from agentcoreo.providers.anthropic import to_anthropic
from agentcoreo.store import Store
from agentcoreo.tools import tool_map

from .rest import RestCase

CALLS = [{"id": "a", "name": "recall", "arguments": {}}, {"id": "b", "name": "recall", "arguments": {}}]


def unanswered(messages):
    """Tool requests with no result right after them. Model services refuse a chat that has any."""
    missing, waiting = [], []
    for m in messages:
        if m["role"] == "tool":
            waiting.remove(m["tool_call_id"])
        else:
            missing += waiting
            waiting = [c["id"] for c in m.get("tool_calls") or []]
    return missing + waiting


class InterruptedTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "data.sqlite3")
        self.store = Store(self.path)
        self.conv = self.store.create_conversation("t")["id"]

    def ask(self, conv):
        provider = FakeProvider([{"text": "Here."}])
        Agent(self.store, ApprovalGate(), tool_map(), self.dir.name).run_turn(provider, conv, "and now?", lambda k, d: None)
        return provider.calls[0]["messages"]

    def test_chat_goes_on_after_the_app_closed_during_a_step(self):
        self.store.add_message(self.conv, "user", "go")
        self.store.add_message(self.conv, "assistant", "Looking.", CALLS)
        self.store.add_message(self.conv, "tool", "first result", tool_call_id="a")
        self.store.close()  # the app is closed before the second result is saved
        self.store = Store(self.path)
        sent = self.ask(self.conv)
        self.assertEqual(unanswered(sent), [])
        self.assertEqual([m["content"] for m in sent if m["role"] == "tool"][0], "first result")
        self.assertIn("may or may not have run", [m["content"] for m in sent if m["role"] == "tool"][1])

    def test_fork_from_an_answer_with_steps_keeps_their_results(self):
        self.store.add_message(self.conv, "user", "go")
        answer = self.store.add_message(self.conv, "assistant", "Looking.", CALLS)
        self.store.add_message(self.conv, "tool", "first result", tool_call_id="a")
        self.store.add_message(self.conv, "tool", "second result", tool_call_id="b")
        self.store.add_message(self.conv, "assistant", "Found it.")
        sent = self.ask(self.store.fork(self.conv, answer["id"])["id"])
        self.assertEqual([m["content"] for m in sent], ["go", "Looking.", "first result", "second result", "and now?"])

    def test_an_empty_answer_is_not_sent_back(self):
        """Anthropic refuses a text block that is empty or only spaces."""
        out = to_anthropic([{"role": "user", "content": "hi"}, {"role": "assistant", "content": ""},
                            {"role": "user", "content": "again"},
                            {"role": "assistant", "content": "\n\n", "tool_calls": CALLS[:1]}])
        texts = [b["text"] for m in out for b in m["content"] if b["type"] == "text"]
        self.assertEqual(texts, ["hi", "again"])
        self.assertTrue(all(m["content"] for m in out))


class ChangeLogTest(RestCase):
    def changes(self):
        return [(c["record"], c["field"], c["old_value"], c["new_value"]) for c in self.app.store.backup()["change_log"]]

    def test_a_settings_change_keeps_the_old_value(self):
        self.req("PUT", "/api/settings", {"model": "one"})
        self.req("PUT", "/api/settings", {"model": "two"})
        self.req("PUT", "/api/settings", {"model": "two", "commands_confined": False})
        self.assertEqual(self.changes(), [("settings", "model", None, "one"), ("settings", "model", "one", "two"),
                                          ("settings", "commands_confined", None, "0")])

    def test_a_renamed_chat_keeps_the_old_title(self):
        cid = self.req("POST", "/api/conversations", {"title": "Before"})[1]["id"]
        self.req("PATCH", "/api/conversations/" + cid, {"title": "After"})
        self.assertEqual(self.changes(), [(cid, "title", "Before", "After")])


class BadInputTest(RestCase):
    def test_wrong_types_get_a_clear_answer(self):
        cid = self.req("POST", "/api/conversations", {})[1]["id"]
        for method, path, body in (("POST", "/api/conversations", {"title": 5}),
                                   ("PATCH", "/api/conversations/" + cid, {"title": ["x"]}),
                                   ("POST", "/api/conversations/%s/messages" % cid, {"text": {"a": 1}})):
            status, data = self.req(method, path, body)
            self.assertEqual(status, 400, path)
            self.assertIn("text", data["error"])

    def test_a_fault_inside_the_app_is_told_not_dropped(self):
        def broken():
            raise ValueError("inner detail")
        self.app.store.list_conversations = broken
        status, data = self.req("GET", "/api/conversations")
        self.assertEqual(status, 500)
        self.assertNotIn("inner detail", data["error"])
