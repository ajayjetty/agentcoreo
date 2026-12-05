"""Data a newer version has opened, with columns this one does not know, still takes everything this version saves."""
import os
import sqlite3
import tempfile
import unittest

from agentcoreo.store import Store


class NewerDataTest(unittest.TestCase):
    def test_every_table_still_takes_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "data.sqlite3")
            Store(path).close()
            db = sqlite3.connect(path)
            tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE '%_fts%'")]
            for t in tables:
                db.execute('ALTER TABLE "%s" ADD COLUMN from_a_newer_version TEXT' % t)
            db.commit()
            db.close()
            s = Store(path)
            c = s.create_conversation("a")["id"]
            m = s.add_message(c, "user", "hi")
            steps = [lambda: s.rename_conversation(c, "b"), lambda: s.add_search_links(c, ["u"]), lambda: s.add_problem(c, m["id"], "error", "x"),
                     lambda: s.add_document("n", "text"), lambda: s.remember("user", "city", "Austin"), lambda: s.add_task("t", "p"),
                     lambda: s.save_skill("n", "i"), lambda: s.add_goal("t", "true"), lambda: s.set_warning(1), lambda: s.set_price("m", 1, 1),
                     lambda: s.log_tool_run(c, "recall", {}, "reads", "not_needed", True, ""), lambda: s.log_usage(c, "p", "m", {}),
                     lambda: s.keep_file("w", "a.txt", b"x", c),
                     lambda: s.set_settings({"model": "m"})]
            for step in steps:
                step()
            self.assertEqual([t for t in tables if not s.backup()[t]], [])
            s.close()
