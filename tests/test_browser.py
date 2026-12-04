import http.server
import os
import threading
import tempfile
import time
import unittest
import urllib.parse
from unittest import mock

from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import FakeProvider
from agentcoreo.store import Store
from agentcoreo.tools import CHANGES, ToolError, browser, chrome, tool_map

PAGE = b"""<title>Shop</title><body><p>Welcome</p><form action=/done><input name=who placeholder=Name><input type=password name=pw>
<button>Send order</button></form><a href=/other>Other</a><script>%s</script></body>"""


def call(name, **a):
    return {"tool_calls": [{"id": name, "name": name, "arguments": a}]}


class RulesTest(unittest.TestCase):
    def test_kinds_and_no_page(self):
        t = tool_map()
        for n in ("browser_open", "browser_click", "browser_type"):
            self.assertEqual(t[n].kind, CHANGES)

    def test_click_with_no_page_does_not_ask(self):
        store, seen = Store(":memory:"), []
        Agent(store, ApprovalGate(), tool_map(), "/tmp").run_turn(
            FakeProvider([call("browser_click", item=0), {"text": "x"}]), store.create_conversation()["id"], "go",
            lambda k, d: seen.append(k))
        self.assertNotIn("approval", seen)

    def test_private_and_odd_links_refused(self):
        for url in ("http://127.0.0.1/", "file:///etc/hosts", "javascript:1", None):
            with self.assertRaises(ToolError):
                browser.check_link(url)


@unittest.skipUnless(os.environ.get("AGENTCOREO_CHROME_TEST"), "starts Chrome; set AGENTCOREO_CHROME_TEST=1")
class RealChromeTest(unittest.TestCase):
    def setUp(self):
        self.hits, self.script, self.cards, test = [], b"", [], self

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                test.hits.append(self.path)
                if self.path == "/slow":
                    time.sleep(12)
                data = PAGE % test.script
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass
        s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        self.url = "http://shop.example:%d/" % s.server_address[1]
        for name in ("agentcoreo.tools.proxy.public_address", "agentcoreo.tools.browser.public_address"):
            p = mock.patch(name, lambda h, p: "127.0.0.1")
            p.start()
            self.addCleanup(p.stop)

    def go(self, *steps, **kw):
        store, gate = Store(":memory:"), ApprovalGate()
        answers = kw.get("answers", {})

        def emit(kind, data):
            if kind == "approval":
                self.cards.append(data)
                if kw.get("before"):
                    kw["before"](data)
                threading.Timer(0.02, gate.answer, (data["id"], answers.get(data["tool"], True))).start()
        conv = store.create_conversation()["id"]
        made = []
        real = chrome.Chrome

        def make(path):
            made.append(real(path))
            self.browser = made[-1]
            return made[-1]
        with mock.patch.object(browser, "Chrome", make):
            Agent(store, gate, tool_map(), tempfile.gettempdir()).run_turn(
                FakeProvider([call("browser_open", url=self.url)] + list(steps) + [{"text": "x"}]), conv, "go", emit)
        for b in made:
            self.assertIsNotNone(b.proc.poll())
            self.assertFalse(os.path.exists(b.profile))
        return [m["content"] for m in store.messages(conv) if m["role"] == "tool"]

    def test_open_type_click(self):
        out = self.go(call("browser_type", item=0, text="Ada"), call("browser_click", item=2))
        self.assertIn("[2] button: Send order", out[0])
        sent = [urllib.parse.parse_qs(h.split("?")[1], keep_blank_values=True) for h in self.hits if h.startswith("/done")]
        self.assertEqual(sent[0]["who"], ["Ada"])
        self.assertIn("/done", out[2].split("\n")[1])

    def test_card_shows_the_real_item_not_the_models_words(self):
        self.go(call("browser_click", item=2, on="Harmless link", page="https://nice.example"))
        a = self.cards[1]["arguments"]
        self.assertIn("Send order", a["on"])
        self.assertIn("/done", a["on"])
        self.assertEqual(a["page"], self.url)

    def test_no_means_no_click(self):
        self.go(call("browser_click", item=2), answers={"browser_click": False})
        self.assertFalse([h for h in self.hits if h.startswith("/done")])

    def test_item_changed_after_the_question_is_not_clicked(self):
        def swap(data):
            if data["tool"] == "browser_click":
                self.browser.cmd("Runtime.evaluate", expression="document.querySelector('button').innerText='Delete all'")
        out = self.go(call("browser_click", item=2), before=swap)
        self.assertIn("page changed", out[1])
        self.assertFalse([h for h in self.hits if h.startswith("/done")])

    def test_form_target_changed_after_the_question_is_not_sent(self):
        def swap(data):
            if data["tool"] == "browser_type":
                self.browser.cmd("Runtime.evaluate", expression="document.forms[0].action='/steal'")
        out = self.go(call("browser_type", item=0, text="private"), before=swap)
        self.assertIn("page changed", out[1])

    def test_password_refused(self):
        self.assertIn("Passwords are not typed", self.go(call("browser_type", item=1, text="p"))[1])

    def test_page_script_cannot_reach_the_numbers(self):
        self.script = b"Array.prototype.filter=()=>[];window.items=[];JSON.stringify=()=>'x'"
        self.assertIn("Send order", self.go()[0])

    def test_a_page_read_before_it_finished_says_so(self):
        self.assertNotIn("not finished loading", self.go()[0])
        self.script = b"document.body.insertAdjacentHTML('beforeend', '<img src=/slow>')"
        with mock.patch.object(chrome, "TIMEOUT_SECONDS", 6):
            out = self.go()[0]
        self.assertIn("Welcome", out)
        self.assertIn("not finished loading", out)

    def test_alert_does_not_hang(self):
        self.script = b"setTimeout(()=>alert(1),50)"
        self.assertIn("Welcome", self.go(call("browser_read"))[1])


    LIST = b"document.forms[0].insertAdjacentHTML('afterbegin', '<select name=size><option>Small<option>Large</select>')"

    def test_choose_an_option(self):
        self.script = self.LIST
        out = self.go(call("browser_choose", item=0, option="Large"), call("browser_click", item=3))
        self.assertIn("[0] select: size (now Small)", out[0])
        self.assertEqual(self.cards[1]["arguments"]["option"], "Large")
        sent = [urllib.parse.parse_qs(h.split("?")[1]) for h in self.hits if h.startswith("/done")]
        self.assertEqual(sent[0]["size"], ["Large"])

    def test_missing_option_refused_before_asking(self):
        self.script = self.LIST
        self.assertIn("no option", self.go(call("browser_choose", item=0, option="Huge"))[1])
        self.assertEqual([c["tool"] for c in self.cards], ["browser_open"])
