"""The card for writing a file says whether a file is there already, and a yes covers only that."""
import os
import tempfile
import unittest

from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import FakeProvider
from agentcoreo.store import Store
from agentcoreo.tools import tool_map


class WriteCardTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "plan.txt")

    def put(self, text):
        with open(self.path, "w") as f:
            f.write(text)

    def ask(self, before_answer=lambda: None, path="plan.txt", **extra):
        store, gate, cards = Store(":memory:"), ApprovalGate(), []
        conv = store.create_conversation()["id"]

        def emit(kind, data):
            if kind == "approval":
                cards.append(data["arguments"])
                before_answer()
                gate.answer(data["id"], True)
        Agent(store, gate, tool_map(), self.dir.name).run_turn(FakeProvider([
            {"tool_calls": [{"id": "1", "name": "write_file", "arguments": dict(extra, path=path, content="new")}]}, {"text": "ok"}]),
            conv, "go", emit)
        return cards, store.messages(conv)[-2]["content"]

    def test_card_says_what_is_there(self):
        self.assertEqual(self.ask()[0][0]["replaces"], "nothing, this is a new file")
        self.put("old plan")
        self.assertEqual(self.ask(replaces="nothing")[0][0]["replaces"], "the file that is there now (8 bytes)")

    def test_yes_covers_only_what_the_card_said(self):
        result = self.ask(before_answer=lambda: self.put("just written by me"))[1]
        self.assertIn("changed after the question", result)
        with open(self.path) as f:
            self.assertEqual(f.read(), "just written by me")

    def test_a_change_of_the_same_size_counts(self):
        self.put("old plan")
        result = self.ask(before_answer=lambda: self.put("my notes"))[1]
        self.assertIn("changed after the question", result)

    def test_outside_the_workspace_is_refused_without_asking(self):
        cards, result = self.ask(path="../outside.txt")
        self.assertEqual(cards, [])
        self.assertIn("outside the workspace", result)
