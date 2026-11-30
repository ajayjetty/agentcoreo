import os
import tempfile
import unittest

from agentcoreo.store import Store
from agentcoreo.tools import CHANGES, READS, ToolContext, ToolError, tool_map
from agentcoreo.tools.web import html_to_text, parse_search


class ToolsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.ws = self.dir.name
        self.ctx = ToolContext(self.ws, Store(":memory:"), "c1")
        self.t = tool_map()

    def tearDown(self):
        self.dir.cleanup()

    def test_kinds(self):
        self.assertEqual(self.t["write_file"].kind, CHANGES)
        self.assertEqual(self.t["run_shell"].kind, CHANGES)
        for name in ("read_file", "web_search", "fetch_page", "remember", "recall"):
            self.assertEqual(self.t[name].kind, READS)

    def test_write_then_read_and_list(self):
        self.t["write_file"].run({"path": "a/b.txt", "content": "hello"}, self.ctx)
        self.assertEqual(self.t["read_file"].run({"path": "a/b.txt"}, self.ctx), "hello")
        self.assertIn("b.txt", self.t["read_file"].run({"path": "a"}, self.ctx))

    def test_paths_outside_workspace_refused(self):
        for bad in ("../x", "/etc/passwd", "a/../../x"):
            with self.assertRaises(ToolError):
                self.t["read_file"].run({"path": bad}, self.ctx)
            with self.assertRaises(ToolError):
                self.t["write_file"].run({"path": bad, "content": "x"}, self.ctx)

    def test_symlink_escape_refused(self):
        outside = tempfile.TemporaryDirectory()
        os.symlink(outside.name, os.path.join(self.ws, "link"))
        with self.assertRaises(ToolError):
            self.t["write_file"].run({"path": "link/x", "content": "x"}, self.ctx)
        outside.cleanup()

    def test_shell_runs_in_workspace(self):
        out = self.t["run_shell"].run({"command": "pwd; echo oops 1>&2; exit 3"}, self.ctx)
        self.assertIn("Exit code 3", out)
        self.assertIn(os.path.realpath(self.ws), os.path.realpath(out.split("--- output ---\n")[1].split("\n")[0]))
        self.assertIn("oops", out)

    def test_memory_tools(self):
        self.t["remember"].run({"entity": "user", "attribute": "rent", "value_number": 1800, "unit": "USD"}, self.ctx)
        out = self.t["recall"].run({}, self.ctx)
        self.assertIn("1800", out)
        self.assertIn("USD", out)
        with self.assertRaises(ToolError):
            self.t["remember"].run({"entity": "user", "attribute": "x"}, self.ctx)

    def test_html_to_text(self):
        html = "<html><head><title>T</title><style>x{}</style></head><body><p>Hello <b>there</b></p><script>bad()</script><li>two</li></body></html>"
        self.assertEqual(html_to_text(html), "Title: T\n\nHello there\ntwo")

    def test_parse_search(self):
        html = ('<div><a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2F&amp;rut=1">Example'
                ' <b>Site</b></a><a class="result__snippet" href="#">A snippet.</a></div>')
        self.assertEqual(parse_search(html), [{"title": "Example Site", "url": "https://example.com/", "snippet": "A snippet."}])

    def test_fetch_rejects_other_schemes(self):
        with self.assertRaises(ToolError):
            self.t["fetch_page"].run({"url": "file:///etc/passwd"}, self.ctx)

    def test_documents_search_and_read_whole(self):
        text = "Intro.\n\nThe pelican contract ends in May.\n\n" + "tail " * 5000
        doc = self.ctx.store.add_document("contract.txt", text)
        out = self.t["search_documents"].run({"query": "pelican May"}, self.ctx)
        self.assertIn("ends in May", out)
        self.assertNotIn("Intro", out)
        self.assertIn(doc["id"], self.t["search_documents"].run({"query": ""}, self.ctx))
        self.assertTrue(self.t["read_document"].run({"document_id": doc["id"]}, self.ctx).endswith(text))
        with self.assertRaises(ToolError):
            self.t["read_document"].run({"document_id": "x"}, self.ctx)
