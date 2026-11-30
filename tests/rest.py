import http.client
import json
import tempfile
import threading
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


class RestCase(unittest.TestCase):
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
        h["X-AgentCoreo-Key"] = self.app.access_key
        h.update(headers or {})
        c.request(method, path, json.dumps(body) if body is not None else None, h)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, (json.loads(data) if data and r.getheader("Content-Type") == "application/json" else data)

    def stream(self, cid, text, on_event=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/conversations/%s/messages" % cid, json.dumps({"text": text}),
                  {"Content-Type": "application/json", "X-AgentCoreo-Key": self.app.access_key})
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

