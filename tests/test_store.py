import unittest

from rowbot_next.store import Store


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.s = Store(":memory:")

    def test_messages_keep_order_and_tool_calls(self):
        c = self.s.create_conversation("t")
        self.s.add_message(c["id"], "user", "hi")
        self.s.add_message(c["id"], "assistant", "", [{"id": "a", "name": "recall", "arguments": {}}])
        self.s.add_message(c["id"], "tool", "none", tool_call_id="a")
        msgs = self.s.messages(c["id"])
        self.assertEqual([m["role"] for m in msgs], ["user", "assistant", "tool"])
        self.assertEqual(msgs[1]["tool_calls"][0]["name"], "recall")
        self.assertEqual(msgs[2]["tool_call_id"], "a")

    def test_fork_copies_and_leaves_original(self):
        c = self.s.create_conversation("t")
        m1 = self.s.add_message(c["id"], "user", "one")
        m2 = self.s.add_message(c["id"], "assistant", "two")
        self.s.add_message(c["id"], "user", "three")
        f = self.s.fork(c["id"], m2["id"])
        self.assertEqual([m["content"] for m in self.s.messages(f["id"])], ["one", "two"])
        g = self.s.fork(c["id"], m1["id"], include_message=False)
        self.assertEqual(self.s.messages(g["id"]), [])
        self.assertEqual(len(self.s.messages(c["id"])), 3)
        self.assertEqual(f["forked_from"], c["id"])

    def test_fact_replacement_keeps_old_row(self):
        self.s.remember("user", "city", value_text="Austin")
        self.s.remember("user", "city", value_text="Denver")
        self.s.remember("user", "budget", value_number=2500, unit="USD")
        current = self.s.recall("USER")
        self.assertEqual({f["attribute"]: f["value_text"] or f["value_number"] for f in current},
                         {"city": "Denver", "budget": 2500})
        total = self.s._db.execute("SELECT COUNT(*) FROM facts").fetchone()[0]
        self.assertEqual(total, 3)

    def test_settings_upsert(self):
        self.s.set_settings({"provider": "ollama", "model": "a"})
        self.s.set_settings({"model": "b"})
        self.assertEqual(self.s.get_settings(), {"provider": "ollama", "model": "b"})
