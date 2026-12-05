"""[E1] Every answer shows what was looked at for it: kept with the step, only when the step worked."""
import os
import sqlite3
import tempfile
import unittest

from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import FakeProvider
from agentcoreo.store import Store
from agentcoreo.tools import tool_map


class SourcesTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        with open(os.path.join(self.dir.name, "notes.txt"), "w") as f:
            f.write("The rent is 2500.")

    def test_each_step_keeps_what_it_looked_at(self):
        store = Store(":memory:")
        doc = store.add_document("Lease.docx", "text")["id"]
        conv = store.create_conversation()["id"]
        calls = [("read_file", {"path": "notes.txt"}), ("read_file", {"path": "missing.txt"}), ("recall", {}),
                 ("read_document", {"document_id": doc}), ("search_documents", {"query": "rent"}), ("run_shell", {"command": "true"})]
        gate = ApprovalGate()
        Agent(store, gate, tool_map(), self.dir.name).run_turn(
            FakeProvider([{"tool_calls": [{"id": str(i), "name": n, "arguments": a} for i, (n, a) in enumerate(calls)]}, {"text": "2500"}]),
            conv, "rent?", lambda k, d: gate.answer(d["id"], False) if k == "approval" else None)
        want = ["notes.txt", None, "saved facts", "Lease.docx", "documents, for: rent", None]
        steps = [m["source"] for m in store.messages(conv) if m["role"] == "tool"]
        self.assertEqual(steps, want)
        copy = store.fork(conv, store.messages(conv)[-1]["id"])["id"]
        self.assertEqual([m["source"] for m in store.messages(copy) if m["role"] == "tool"], want)

    def test_every_reading_tool_says_what_it_looked_at(self):
        silent = {"write_file", "edit_file", "remember", "forget", "save_skill", "send_message", "browser_click", "browser_type", "browser_choose"}
        self.assertEqual({n for n, t in tool_map().items() if t.source is None}, silent)

    def test_older_chats_open(self):
        path = os.path.join(self.dir.name, "old.sqlite3")
        store = Store(path)
        conv = store.create_conversation()["id"]
        store.add_message(conv, "user", "hi")
        store.close()
        db = sqlite3.connect(path)
        db.execute("ALTER TABLE messages DROP COLUMN source")
        db.commit()
        db.close()
        self.assertIsNone(Store(path).messages(conv)[0]["source"])
