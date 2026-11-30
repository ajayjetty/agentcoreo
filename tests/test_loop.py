import os
import tempfile
import threading
import unittest

from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import FakeProvider
from agentcoreo.store import Store
from agentcoreo.tools import tool_map


class LoopTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.store = Store(":memory:")
        self.gate = ApprovalGate()
        self.agent = Agent(self.store, self.gate, tool_map(), self.dir.name)
        self.conv = self.store.create_conversation("t")["id"]
        self.events = []

    def tearDown(self):
        self.dir.cleanup()

    def emit(self, kind, data):
        self.events.append((kind, data))
        if kind == "approval" and self.answer is not None:
            threading.Timer(0.05, lambda: self.gate.answer(data["id"], self.answer)).start()

    def run_turn(self, script, text="go", answer=None):
        self.answer = answer
        provider = FakeProvider(script)
        self.agent.run_turn(provider, self.conv, text, self.emit)
        return provider

    def test_plain_answer_streams_and_saves(self):
        self.run_turn([{"text": "Hello there, friend."}])
        streamed = "".join(d["text"] for k, d in self.events if k == "text")
        self.assertEqual(streamed, "Hello there, friend.")
        self.assertEqual([m["role"] for m in self.store.messages(self.conv)], ["user", "assistant"])
        self.assertEqual(self.events[-1][0], "done")

    def test_read_tool_runs_without_asking(self):
        open(os.path.join(self.dir.name, "notes.txt"), "w").write("milk")
        p = self.run_turn([
            {"tool_calls": [{"id": "1", "name": "read_file", "arguments": {"path": "notes.txt"}}]},
            {"text": "It says milk."},
        ])
        self.assertNotIn("approval", [k for k, _ in self.events])
        tool_msg = p.calls[1]["messages"][-1]
        self.assertEqual((tool_msg["role"], tool_msg["content"]), ("tool", "milk"))
        self.assertEqual(self.store.tool_runs(self.conv)[0]["decision"], "not_needed")

    def test_write_waits_for_yes(self):
        self.run_turn([
            {"tool_calls": [{"id": "1", "name": "write_file", "arguments": {"path": "a.txt", "content": "x"}}]},
            {"text": "Done."},
        ], answer=True)
        self.assertTrue(os.path.exists(os.path.join(self.dir.name, "a.txt")))
        self.assertEqual(self.store.tool_runs(self.conv)[0]["decision"], "approved")

    def test_no_means_it_does_not_run(self):
        p = self.run_turn([
            {"tool_calls": [{"id": "1", "name": "run_shell", "arguments": {"command": "touch made.txt"}}]},
            {"text": "Fine."},
        ], answer=False)
        self.assertFalse(os.path.exists(os.path.join(self.dir.name, "made.txt")))
        self.assertIn("said no", p.calls[1]["messages"][-1]["content"])
        run = self.store.tool_runs(self.conv)[0]
        self.assertEqual((run["decision"], run["ok"]), ("denied", 0))

    def test_stop_while_waiting_counts_as_no(self):
        cancelled = threading.Event()

        def emit(kind, data):
            self.events.append((kind, data))
            if kind == "approval":
                threading.Timer(0.05, cancelled.set).start()

        provider = FakeProvider([{"tool_calls": [{"id": "1", "name": "run_shell", "arguments": {"command": "touch s.txt"}}]}])
        self.agent.run_turn(provider, self.conv, "go", emit, cancelled)
        self.assertFalse(os.path.exists(os.path.join(self.dir.name, "s.txt")))
        self.assertIn("stopped", [k for k, _ in self.events])
        self.assertEqual(len(provider.calls), 1)

    def test_unknown_tool_and_tool_error_go_back_to_model(self):
        p = self.run_turn([
            {"tool_calls": [{"id": "1", "name": "nope", "arguments": {}},
                            {"id": "2", "name": "read_file", "arguments": {"path": "../../etc/passwd"}}]},
            {"text": "Sorry."},
        ])
        msgs = p.calls[1]["messages"]
        self.assertIn("no tool named nope", msgs[-2]["content"])
        self.assertIn("outside the workspace", msgs[-1]["content"])

    def test_memory_round_trip_across_conversations(self):
        self.run_turn([
            {"tool_calls": [{"id": "1", "name": "remember",
                             "arguments": {"entity": "user", "attribute": "dog name", "value_text": "Biscuit"}}]},
            {"text": "Saved."},
        ])
        self.conv = self.store.create_conversation("t2")["id"]
        p = self.run_turn([
            {"tool_calls": [{"id": "1", "name": "recall", "arguments": {"entity": "user"}}]},
            {"text": "Biscuit."},
        ])
        self.assertIn("Biscuit", p.calls[1]["messages"][-1]["content"])
        self.assertEqual(len(p.calls[0]["messages"]), 1)  # the new chat starts clean

    def test_stop_skips_the_remaining_calls_but_keeps_history_valid(self):
        cancelled = threading.Event()

        def emit(kind, data):
            if kind == "approval":
                cancelled.set()

        open(os.path.join(self.dir.name, "n.txt"), "w").write("private")
        self.agent.run_turn(FakeProvider([{"tool_calls": [
            {"id": "1", "name": "run_shell", "arguments": {"command": "true"}},
            {"id": "2", "name": "read_file", "arguments": {"path": "n.txt"}}]}]), self.conv, "go", emit, cancelled)
        results = {m["tool_call_id"]: m["content"] for m in self.store.messages(self.conv) if m["role"] == "tool"}
        self.assertEqual(set(results), {"1", "2"})
        self.assertIn("did not run", results["2"])
