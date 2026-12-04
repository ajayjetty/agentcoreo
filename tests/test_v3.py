import http.server
import json
import os
import tempfile
import threading
import unittest
from unittest import mock

from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import FakeProvider
from agentcoreo.store import Store
from agentcoreo.tools import CHANGES, ToolContext, ToolError, message, render, tool_map

from .rest import FakeKeys, RestCase


def receiver(test, status=200):
    got = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            got.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            data = b"<html><body><p id=a>before</p><script>document.getElementById('a').textContent='after '+(6*7)</script></body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    test.addCleanup(s.server_close)
    test.addCleanup(s.shutdown)
    return "http://127.0.0.1:%d" % s.server_address[1], got


class V3ToolsTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(message, "secret_problem", lambda c, s: None)  # the stand-in receiver is local
        p.start()
        self.addCleanup(p.stop)
        self.keys = FakeKeys()
        self.store = Store(":memory:")
        self.ctx = ToolContext(tempfile.gettempdir(), self.store, "c", self.keys)
        self.t = tool_map()

    def test_all_outward_tools_ask(self):
        for n in ("send_message", "render_page", "save_skill", "forget"):
            self.assertEqual(self.t[n].kind, CHANGES)

    def test_skills(self):
        self.t["save_skill"].run({"name": "Report", "instructions": "v1"}, self.ctx)
        self.t["save_skill"].run({"name": "Report", "instructions": "v2"}, self.ctx)
        self.assertEqual(self.t["use_skill"].run({"name": "Report"}, self.ctx), "v2")
        self.assertEqual(self.store._db.execute("SELECT COUNT(*) FROM skills").fetchone()[0], 2)
        self.assertIn("Report", Agent(self.store, ApprovalGate(), self.t, "/tmp").system_prompt())

    def test_messages_reach_only_the_connected_place(self):
        url, got = receiver(self)
        with self.assertRaises(ToolError):
            self.t["send_message"].run({"channel": "slack", "text": "x"}, self.ctx)
        self.keys.save_key("slack", url + "/hook")
        self.t["send_message"].run({"channel": "slack", "text": "hello"}, self.ctx)
        self.keys.save_key("telegram", "TOK")
        self.store.set_settings({"telegram_chat_id": "7"})
        with mock.patch.object(message, "TELEGRAM", url):
            self.t["send_message"].run({"channel": "telegram", "text": "hi"}, self.ctx)
        self.assertEqual(got, [("/hook", {"text": "hello"}), ("/botTOK/sendMessage", {"chat_id": "7", "text": "hi"})])

    def test_secret_never_in_error(self):
        url, _ = receiver(self, 403)
        self.keys.save_key("slack", url + "/SECRETHOOK")
        with self.assertRaises(ToolError) as e:
            self.t["send_message"].run({"channel": "slack", "text": "x"}, self.ctx)
        self.assertNotIn("SECRETHOOK", str(e.exception))

    def test_no_means_nothing_is_sent(self):
        url, got = receiver(self)
        self.keys.save_key("slack", url)
        gate = ApprovalGate()
        conv = self.store.create_conversation()["id"]

        def emit(kind, data):
            if kind == "approval":
                threading.Timer(0.02, gate.answer, (data["id"], False)).start()

        Agent(self.store, gate, self.t, "/tmp", self.keys).run_turn(FakeProvider([
            {"tool_calls": [{"id": "1", "name": "send_message", "arguments": {"channel": "slack", "text": "x"}}]},
            {"text": "ok"}]), conv, "go", emit)
        self.assertEqual(got, [])

    def test_one_yes_sends_one_message_once(self):
        """The same message asked for twice needs its own yes each time."""
        url, got = receiver(self)
        self.keys.save_key("slack", url + "/hook")
        gate, answers = ApprovalGate(), [True, False]
        conv = self.store.create_conversation()["id"]

        def emit(kind, data):
            if kind == "approval":
                threading.Timer(0.02, gate.answer, (data["id"], answers.pop(0))).start()

        call = {"name": "send_message", "arguments": {"channel": "slack", "text": "x"}}
        Agent(self.store, gate, self.t, "/tmp", self.keys).run_turn(FakeProvider([
            {"tool_calls": [dict(call, id="1"), dict(call, id="2")]}, {"text": "ok"}]), conv, "go", emit)
        self.assertEqual((got, answers), ([("/hook", {"text": "x"})], []))

    def test_render_refuses_private_and_odd_links(self):
        for url in ("http://127.0.0.1/", "file:///etc/hosts", "http://", "http://a:bad/"):
            with self.assertRaises(ToolError):
                self.t["render_page"].run({"url": url}, self.ctx)

    @unittest.skipUnless(os.environ.get("AGENTCOREO_CHROME_TEST"), "starts Chrome; set AGENTCOREO_CHROME_TEST=1")
    def test_render_runs_scripts_through_the_proxy(self):
        url, _ = receiver(self)
        with mock.patch("agentcoreo.tools.proxy.public_address", lambda h, p: "127.0.0.1"):
            self.assertIn("after 42", render.dump_dom(render.find_chrome(), url))


class V3ServerTest(RestCase):
    def test_skills_and_channels(self):
        _, s = self.req("POST", "/api/skills", {"name": "a", "instructions": "b"})
        self.assertEqual(self.req("POST", "/api/skills/%s/close" % s["id"], {})[0], 200)
        self.assertEqual(self.req("GET", "/api/skills")[1], [])
        self.assertEqual(self.req("PUT", "/api/channels", {"channel": "slack", "secret": "http://x"})[0], 400)
        self.assertEqual(self.req("PUT", "/api/channels", {"channel": "telegram", "secret": "T"})[0], 400)
        status, c = self.req("PUT", "/api/channels", {"channel": "telegram", "secret": "1:Tok", "chat_id": "9"})
        self.assertEqual((status, c["connected"]["telegram"]), (200, True))
        self.assertNotIn("1:Tok", self.app.store.get_settings().values())
