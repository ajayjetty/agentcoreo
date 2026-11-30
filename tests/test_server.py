import http.client
import json
import os
import tempfile
import threading
import time
import unittest

from agentcoreo.providers import FakeProvider
from agentcoreo.server import App, make_server
from agentcoreo.store import Store


class FakeKeys:
    def __init__(self):
        self.saved = {}

    def get_key(self, p):
        return self.saved.get(p)

    def has_key(self, p):
        return p in self.saved

    def save_key(self, p, k):
        self.saved[p] = k


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.script = []
        self.keys = FakeKeys()
        self.app = App(Store(":memory:"), self.dir.name, provider_factory=lambda s: FakeProvider(self.script),
                       key_store=self.keys)
        self.server = make_server(self.app, 0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.dir.cleanup()

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Content-Type": "application/json"} if body is not None else {}
        h.update(headers or {})
        c.request(method, path, json.dumps(body) if body is not None else None, h)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, (json.loads(data) if data and r.getheader("Content-Type") == "application/json" else data)

    def stream(self, cid, text, on_event=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/conversations/%s/messages" % cid, json.dumps({"text": text}),
                  {"Content-Type": "application/json"})
        r = c.getresponse()
        self.assertEqual(r.status, 200)
        events, kind = [], None
        while True:
            raw = r.fp.readline()
            if not raw:
                break
            line = raw.decode().rstrip("\n")
            if line.startswith("event: "):
                kind = line[7:]
            elif line.startswith("data: "):
                data = json.loads(line[6:])
                events.append((kind, data))
                if on_event:
                    on_event(kind, data)
        c.close()
        return events

    def test_ui_is_served(self):
        status, body = self.req("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"AgentCoreo", body)
        self.assertEqual(self.req("GET", "/../server.py")[0], 404)

    def test_chat_flow_with_approval(self):
        _, conv = self.req("POST", "/api/conversations", {})
        self.script[:] = [
            {"text": "Writing.", "tool_calls": [{"id": "1", "name": "write_file", "arguments": {"path": "n.txt", "content": "hi"}}]},
            {"text": "Done."},
        ]

        def on_event(kind, data):
            if kind == "approval":
                pending = self.req("GET", "/api/approvals")[1]
                self.assertEqual(pending[0]["tool"], "write_file")
                self.assertEqual(self.req("POST", "/api/approvals/" + data["id"], {"approved": True})[0], 200)

        events = self.stream(conv["id"], "save a note", on_event)
        kinds = [k for k, _ in events]
        self.assertIn("approval", kinds)
        self.assertEqual(kinds[-1], "done")
        _, full = self.req("GET", "/api/conversations/" + conv["id"])
        self.assertEqual(full["title"], "save a note")
        self.assertEqual([m["role"] for m in full["messages"]], ["user", "assistant", "tool", "assistant"])
        with open(self.dir.name + "/n.txt") as f:
            self.assertEqual(f.read(), "hi")

    def test_fork_endpoint(self):
        _, conv = self.req("POST", "/api/conversations", {})
        self.script[:] = [{"text": "One."}]
        self.stream(conv["id"], "first")
        msgs = self.req("GET", "/api/conversations/" + conv["id"])[1]["messages"]
        status, new = self.req("POST", "/api/conversations/%s/fork" % conv["id"], {"message_id": msgs[0]["id"], "include_message": False})
        self.assertEqual(status, 201)
        self.assertEqual(self.req("GET", "/api/conversations/" + new["id"])[1]["messages"], [])

    def test_guards(self):
        self.assertEqual(self.req("GET", "/api/conversations", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.req("POST", "/api/conversations", {}, headers={"Origin": "https://evil.example"})[0], 403)
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/conversations", "title=x", {"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(c.getresponse().status, 415)
        c.close()
        self.assertEqual(self.req("POST", "/api/approvals/abc", {"approved": "yes"})[0], 400)
        self.assertEqual(self.req("POST", "/api/conversations/abc/messages", {"text": "x"})[0], 404)

    def test_settings_keep_key_out_of_database(self):
        status, s = self.req("PUT", "/api/settings", {"provider": "anthropic", "model": "m", "api_key": "secret"})
        self.assertEqual(status, 200)
        self.assertTrue(s["keys_saved"]["anthropic"])
        self.assertEqual(self.keys.saved["anthropic"], "secret")
        self.assertNotIn("secret", json.dumps(self.app.store.get_settings()))
        self.assertEqual(self.req("PUT", "/api/settings", {"provider": "nope"})[0], 400)

    def test_search_endpoint(self):
        _, conv = self.req("POST", "/api/conversations", {})
        self.script[:] = [{"text": "Sure."}]
        self.stream(conv["id"], "find my pelican notes")
        status, hits = self.req("GET", "/api/search?q=pelican%20notes")
        self.assertEqual((status, hits[0]["conversation_id"]), (200, conv["id"]))

    def test_closing_the_window_while_waiting_counts_as_no(self):
        _, conv = self.req("POST", "/api/conversations", {})
        self.script[:] = [{"tool_calls": [{"id": "1", "name": "write_file", "arguments": {"path": "x.txt", "content": "x"}}]}]
        body = json.dumps({"text": "go"})
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/conversations/%s/messages" % conv["id"], body, {"Content-Type": "application/json"})
        r = c.getresponse()
        while b"event: approval\n" != r.fp.readline():
            pass
        r.close()
        c.close()
        deadline = time.time() + 8
        while self.app.running and time.time() < deadline:
            time.sleep(0.05)
        self.assertEqual(self.app.running, {})
        self.assertEqual(self.app.gate.pending(), [])
        self.assertEqual(self.app.store.tool_runs(conv["id"])[0]["decision"], "denied")
        self.assertFalse(os.path.exists(os.path.join(self.dir.name, "x.txt")))

    def test_documents_endpoint(self):
        self.assertEqual(self.req("POST", "/api/documents", {"name": "a.txt", "content": " "})[0], 400)
        self.assertEqual(self.req("POST", "/api/documents", {"name": "a.txt", "content": "hello"})[0], 201)
        self.assertEqual(self.req("GET", "/api/documents")[1][0]["name"], "a.txt")
