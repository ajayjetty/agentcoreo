"""V8: find text in the workspace, change part of a file, and put back what a change replaced."""
import os
import tempfile
import unittest

from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import FakeProvider
from agentcoreo.store import Store
from agentcoreo.tools import CHANGES, READS, ToolContext, ToolError, tool_map

from .rest import RestCase


def put(folder, name, data):
    path = os.path.join(folder, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def get(folder, name):
    with open(os.path.join(folder, name), "rb") as f:
        return f.read()


class FindTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.work = os.path.join(self.dir.name, "work")
        os.mkdir(self.work)
        self.ctx, self.t = ToolContext(self.work, Store(":memory:"), "c"), tool_map()

    def test_finds_lines_and_stays_inside(self):
        put(self.work, "a.txt", b"one\nThe Rent is 2500\n")
        put(self.work, "deep/b.txt", b"no rent here\nrent again")
        put(self.work, "photo.jpg", b"\xff\xd8rent\x00")
        put(self.dir.name, "outside.txt", b"rent outside")
        os.symlink(os.path.join(self.dir.name, "outside.txt"), os.path.join(self.work, "link.txt"))
        self.assertEqual(self.t["find_text"].kind, READS)
        self.assertEqual(self.t["find_text"].run({"text": "rent"}, self.ctx),
                         "a.txt, line 2: The Rent is 2500\ndeep/b.txt, line 1: no rent here\ndeep/b.txt, line 2: rent again")
        self.assertIn("No text file in the workspace", self.t["find_text"].run({"text": "zebra"}, self.ctx))


class EditTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        put(self.dir.name, "plan.txt", b"buy milk\r\nbuy eggs\r\n")
        self.store, self.cards = Store(":memory:"), []

    def edit(self, old, new, answer=True, before_answer=lambda: None, path="plan.txt"):
        gate, conv = ApprovalGate(), self.store.create_conversation()["id"]

        def emit(kind, data):
            if kind == "approval":
                self.cards.append(data["arguments"])
                before_answer()
                gate.answer(data["id"], answer)
        Agent(self.store, gate, tool_map(), self.dir.name).run_turn(FakeProvider([
            {"tool_calls": [{"id": "1", "name": "edit_file", "arguments": {"path": path, "old": old, "new": new}}]}, {"text": "ok"}]),
            conv, "go", emit)
        return self.store.messages(conv)[-2]["content"]

    def test_changes_only_that_text_after_a_yes(self):
        self.assertEqual(tool_map()["edit_file"].kind, CHANGES)
        self.edit("eggs", "bread", answer=False)
        self.assertEqual(get(self.dir.name, "plan.txt"), b"buy milk\r\nbuy eggs\r\n")
        self.edit("eggs", "bread")
        self.assertEqual(get(self.dir.name, "plan.txt"), b"buy milk\r\nbuy bread\r\n")
        self.assertEqual((self.cards[1]["old"], self.cards[1]["new"]), ("eggs", "bread"))

    def test_unclear_edits_are_refused_before_asking(self):
        for old, words in (("buy", "2 times"), ("cheese", "not in"), ("", "required")):
            self.assertIn(words, self.edit(old, "x"))
        self.assertIn("No such file", self.edit("a", "b", path="missing.txt"))
        self.assertEqual(self.cards, [])

    def test_a_file_changed_after_the_question_is_left_alone(self):
        result = self.edit("eggs", "bread", before_answer=lambda: put(self.dir.name, "plan.txt", b"eggs, my own list"))
        self.assertIn("changed after the question", result)
        self.assertEqual(get(self.dir.name, "plan.txt"), b"eggs, my own list")


class PutBackTest(RestCase):
    def replace(self, name, text):
        self.app.agent.tools["write_file"].run({"path": name, "content": text}, ToolContext(self.app.workspace, self.app.store, "c"))

    def test_put_back_and_put_back_again(self):
        put(self.dir.name, "a.txt", b"mine \xff\x00")
        self.replace("a.txt", "theirs")
        self.replace("new.txt", "fresh")  # replaced nothing, so there is nothing to put back
        files = self.req("GET", "/api/files")[1]
        self.assertEqual([(f["path"], f["bytes"]) for f in files], [("a.txt", 7)])
        self.assertEqual(self.req("POST", "/api/files/%s/put-back" % files[0]["id"], {})[0], 200)
        self.assertEqual(get(self.dir.name, "a.txt"), b"mine \xff\x00")
        files = self.req("GET", "/api/files")[1]
        self.assertEqual([f["bytes"] for f in files], [6, 7])  # what putting back replaced is kept too
        self.req("POST", "/api/files/%s/put-back" % files[0]["id"], {})
        self.assertEqual(get(self.dir.name, "a.txt"), b"theirs")

    def test_backup_holds_them_and_wrong_ids_are_refused(self):
        put(self.dir.name, "a.txt", b"\xff\x00")
        self.replace("a.txt", "x")
        self.assertEqual(self.req("GET", "/api/backup")[1]["file_versions"][0]["content"], "/wA=")
        self.assertEqual(self.req("POST", "/api/files/abc/put-back", {})[0], 404)

    def test_put_back_stays_inside_the_workspace(self):
        put(self.dir.name, "sub/a.txt", b"mine")
        self.replace("sub/a.txt", "theirs")
        os.rename(os.path.join(self.dir.name, "sub"), os.path.join(self.dir.name, "kept"))
        with tempfile.TemporaryDirectory() as other:
            os.symlink(other, os.path.join(self.dir.name, "sub"))
            status, data = self.req("POST", "/api/files/%s/put-back" % self.req("GET", "/api/files")[1][0]["id"], {})
            self.assertEqual(status, 400)
            self.assertIn("outside the workspace", data["error"])
            self.assertEqual(os.listdir(other), [])

    def test_other_workspaces_are_not_listed(self):
        self.app.store.keep_file("/somewhere/else", "a.txt", b"x", "c")
        self.assertEqual(self.req("GET", "/api/files")[1], [])
