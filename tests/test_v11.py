"""V11: a chat or a document can be closed and reopened. Nothing is deleted; a closed one is left out until it is reopened."""
import json

from agentcoreo.tools import ToolContext, ToolError, tool_map

from .rest import RestCase


class CloseTest(RestCase):
    def ids(self, path):
        return [x["id"] for x in self.req("GET", path)[1]]

    def test_a_chat(self):
        cid = self.req("POST", "/api/conversations", {"title": "Old plan"})[1]["id"]
        self.app.store.add_message(cid, "user", "pelican budget", typed=True)
        self.assertEqual(self.req("POST", "/api/conversations/%s/close" % cid, {})[0], 200)
        self.assertNotIn(cid, self.ids("/api/conversations"))
        self.assertEqual(self.ids("/api/conversations/closed"), [cid])
        self.assertEqual(self.req("GET", "/api/search?q=pelican")[1], [])
        self.assertEqual(self.req("GET", "/api/conversations/" + cid)[0], 200)  # still there to read
        self.req("POST", "/api/conversations/%s/reopen" % cid, {})
        self.assertIn(cid, self.ids("/api/conversations"))
        self.assertEqual(len(self.req("GET", "/api/search?q=pelican")[1]), 1)
        self.assertEqual([(c["field"], c["new_value"]) for c in self.app.store.backup()["change_log"]][-2:], [("closed", "yes"), ("closed", "no")])

    def test_a_running_chat_is_not_closed(self):
        cid = self.req("POST", "/api/conversations", {})[1]["id"]
        self.app.running[cid] = object()
        self.assertEqual(self.req("POST", "/api/conversations/%s/close" % cid, {})[0], 409)

    def test_a_document(self):
        doc = self.req("POST", "/api/documents", {"name": "Lease", "content": "The rent is 2350."})[1]["id"]
        ctx, t = ToolContext(self.dir.name, self.app.store, "c"), tool_map()
        self.req("POST", "/api/documents/%s/close" % doc, {})
        self.assertEqual(self.ids("/api/documents"), [])
        self.assertEqual(self.ids("/api/documents/closed"), [doc])
        self.assertEqual(t["search_documents"].run({"query": "rent"}, ctx), "No documents on file.")
        with self.assertRaises(ToolError):
            t["read_document"].run({"document_id": doc}, ctx)
        self.req("POST", "/api/documents/%s/reopen" % doc, {})
        self.assertEqual(json.loads(t["search_documents"].run({"query": "rent"}, ctx))[0]["name"], "Lease")
        self.assertEqual(len(self.app.store.backup()["documents"]), 1)

    def test_closed_ones_still_search_apart(self):
        self.app.store.add_document("Open", "rent here")
        closed = self.app.store.add_document("Closed", "rent there")["id"]
        self.req("POST", "/api/documents/%s/close" % closed, {})
        self.assertEqual([h["name"] for h in self.app.store.search_documents("rent")], ["Open"])

    def test_unknown_ids(self):
        for path in ("/api/conversations/abc/close", "/api/conversations/abc/reopen", "/api/documents/abc/close", "/api/documents/abc/reopen"):
            self.assertEqual(self.req("POST", path, {})[0], 404, path)
