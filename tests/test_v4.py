import os
import tempfile
import threading
import unittest

from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import FakeProvider
from agentcoreo.store import Store
from agentcoreo.tools import tool_map

from .rest import RestCase


class AgentsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.store, self.gate = Store(":memory:"), ApprovalGate()
        self.agent = Agent(self.store, self.gate, tool_map(), self.dir.name)
        self.events, self.answers, self.cancelled = [], [], threading.Event()

    def emit(self, kind, data):
        self.events.append((kind, data))
        if kind == "approval":
            answer = self.answers.pop(0)
            if answer == "stop":
                self.cancelled.set()
            else:
                threading.Timer(0.02, self.gate.answer, (data["id"], answer)).start()

    def has(self, name):
        return os.path.exists(os.path.join(self.dir.name, name))

    def write(self, name):
        return {"tool_calls": [{"id": "w", "name": "write_file", "arguments": {"path": name, "content": "x"}}]}

    def goal(self, script):
        g = self.store.add_goal("make it", "test -f done.txt")
        p = FakeProvider(script)
        self.agent.run_goal(p, g, "go", self.emit, self.cancelled)
        return g, p

    def test_goal_works_until_the_check_passes(self):
        self.answers = [True, True, True]  # failed check, write, passing check
        g, p = self.goal([{"text": "Finished."}, self.write("done.txt"), {"text": "Now it is."}])
        self.assertEqual(self.store.list_goals()[0]["status"], "passed")
        self.assertIn("did not pass", p.calls[1]["messages"][-1]["content"])
        self.assertEqual([k for k, _ in self.events][-2:], ["goal", "done"])
        self.assertIsNone(self.store.open_goal(g["conversation_id"]))

    def test_model_saying_done_does_not_finish_a_goal(self):
        self.answers = [False]
        self.goal([{"text": "Done!"}])
        self.assertEqual(self.store.list_goals()[0]["status"], "open")

    def test_stop_ends_a_goal_run(self):
        self.answers = ["stop"]
        _, p = self.goal([{"text": "Done!"}])
        self.assertEqual(len(p.calls), 1)
        self.assertEqual([k for k, _ in self.events][-2:], ["stopped", "done"])

    def run_delegate(self, steps):
        conv = self.store.create_conversation()["id"]
        p = FakeProvider([{"tool_calls": [{"id": "d", "name": "delegate", "arguments": {"task": "part"}}]}] + steps)
        self.agent.run_turn(p, conv, "big job", self.emit, self.cancelled)
        return conv, p

    def test_helper_answer_returns_and_helper_cannot_delegate(self):
        conv, p = self.run_delegate([
            {"tool_calls": [{"id": "x", "name": "delegate", "arguments": {"task": "again"}}]},
            {"text": "Helper result."}, {"text": "All done."}])
        self.assertNotIn("delegate", p.calls[1]["tools"])
        self.assertEqual([m["content"] for m in p.calls[1]["messages"]], ["part"])
        tool = [m for m in self.store.messages(conv) if m["role"] == "tool"][0]
        self.assertEqual(tool["content"], "Helper result.")
        self.assertEqual("".join(d["text"] for k, d in self.events if k == "text"), "All done.")

    def test_helper_changes_ask_too(self):
        self.answers = [False]
        self.run_delegate([self.write("h.txt"), {"text": "Refused."}, {"text": "Ok."}])
        self.assertFalse(self.has("h.txt"))
        self.answers = [True]
        self.run_delegate([self.write("h.txt"), {"text": "Wrote."}, {"text": "Ok."}])
        self.assertTrue(self.has("h.txt"))

    def test_stop_reaches_the_helper(self):
        self.answers = ["stop"]
        _, p = self.run_delegate([self.write("h.txt"), {"text": "never"}])
        self.assertFalse(self.has("h.txt"))
        self.assertEqual(len(p.calls), 2)


class V4ServerTest(RestCase):
    def test_goal_over_http_and_brief(self):
        _, g = self.req("POST", "/api/goals", {"title": "t", "check_command": "true"})
        self.assertEqual(self.req("GET", "/api/brief")[1]["goals"][0]["id"], g["id"])
        self.script[:] = [{"text": "ok"}]

        def on_event(kind, data):
            if kind == "approval":
                self.assertEqual(data["arguments"], {"command": "true"})
                self.req("POST", "/api/approvals/" + data["id"], {"approved": True})

        events = self.stream(g["conversation_id"], "go", on_event)
        self.assertIn(("goal", {"status": "passed"}), events)
        self.assertEqual(self.req("GET", "/api/brief")[1]["goals"], [])
        self.assertEqual(self.req("POST", "/api/goals/%s/close" % g["id"], {})[0], 404)
