import http.server
import tempfile
import threading
import unittest

from agentcoreo.store import Store
from agentcoreo.tools import ToolContext, shell, tool_map

from .rest import RestCase
from .test_v6 import MAC


def ctx(offline):
    store = Store(":memory:")
    store.set_settings({"commands_offline": "1" if offline else "0"})
    return ToolContext(tempfile.mkdtemp(), store, "c")


@unittest.skipUnless(MAC, "macOS sandbox")
class OfflineTest(unittest.TestCase):
    def setUp(self):
        self.hits = []
        test = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                test.hits.append(self.path)
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a):
                pass
        s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        self.url = "http://127.0.0.1:%d/secret" % s.server_address[1]

    def run_cmd(self, offline):
        command = "curl -s -m 5 %s; python3 -c \"import urllib.request as u; u.urlopen('%s', timeout=5)\"" % (self.url, self.url)
        return tool_map()["run_shell"].run({"command": command}, ctx(offline))

    def test_offline_commands_reach_nothing(self):
        self.run_cmd(True)
        self.assertEqual(self.hits, [])

    def test_network_allowed_by_default(self):
        self.assertFalse(shell.offline(Store(":memory:")))
        self.run_cmd(False)
        self.assertEqual(len(self.hits), 2)

    def test_offline_commands_still_run(self):
        out = tool_map()["run_shell"].run({"command": "echo ok > f && cat f && python3 -c 'print(6*7)'"}, ctx(True))
        self.assertIn("Exit code 0", out)
        self.assertIn("42", out)


class CardTest(unittest.TestCase):
    def test_card_line(self):
        orig = shell.sandbox_available
        try:
            shell.sandbox_available = lambda: True
            self.assertEqual(shell.network_line(ctx(True).store), "no")
            self.assertEqual(shell.network_line(ctx(False).store), "yes")
            shell.sandbox_available = lambda: False
            self.assertEqual(shell.network_line(ctx(True).store), "yes")
        finally:
            shell.sandbox_available = orig
        facts = tool_map()["run_shell"].facts({"command": "ls"}, ctx(True))
        self.assertIn("may use the network", facts)


class SettingTest(RestCase):
    def test_switch(self):
        _, s = self.req("GET", "/api/settings")
        self.assertFalse(s["settings"]["commands_offline"])
        self.assertEqual(self.req("PUT", "/api/settings", {"commands_offline": 1})[0], 400)
        _, s = self.req("PUT", "/api/settings", {"commands_offline": True})
        self.assertTrue(s["settings"]["commands_offline"])
