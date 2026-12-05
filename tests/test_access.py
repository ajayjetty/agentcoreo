"""Every screen, in the Chrome already on this computer: each control has a name, text has enough contrast, nothing runs
off the side on a phone. It stands in for an accessibility tool that would have to be downloaded."""
import json
import os
import threading
import time
import unittest
from unittest import mock

from agentcoreo.providers import FakeProvider
from agentcoreo.providers.base import NoAnswer
from agentcoreo.tools.chrome import Chrome
from agentcoreo.tools.render import find_chrome

from .rest import RestCase

CONTROLS = {"button", "link", "textbox", "searchbox", "combobox", "checkbox", "spinbutton", "dialog", "DisclosureTriangle"}
PANELS = ["", "rename", "closed", "files", "brief", "goals", "documents", "tasks", "skills", "channels", "costs", "memory", "settings"]
# Text against the colour behind it. 4.5 to 1 is the WCAG AA line; 3 to 1 for large text.
CONTRAST = """(() => {
  const rgb = (c) => c.match(/[\\d.]+/g).map(Number);
  const lum = (c) => { const [r, g, b] = c.map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
                       return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const bad = new Set();
  for (const e of document.querySelectorAll('body *')) {
    if (!e.getClientRects().length || e.disabled || ![...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) continue;
    const s = getComputedStyle(e);
    let opacity = 1, back = null;
    for (let a = e; a; a = a.parentElement) {
      const t = getComputedStyle(a), b = rgb(t.backgroundColor);
      opacity *= Number(t.opacity);
      if (!back && (b.length < 4 || b[3] === 1)) back = b.slice(0, 3);
    }
    back = back || [255, 255, 255];
    const front = rgb(s.color).slice(0, 3).map((v, i) => v * opacity + back[i] * (1 - opacity));
    const [hi, lo] = [lum(front), lum(back)].sort((x, y) => y - x), ratio = (hi + 0.05) / (lo + 0.05), size = parseFloat(s.fontSize);
    if (ratio < (size >= 24 || (size >= 18.66 && s.fontWeight >= 700) ? 3 : 4.5)) bad.add(ratio.toFixed(2) + ' ' + e.tagName + ' ' + e.textContent.trim().slice(0, 30));
  }
  return JSON.stringify([...bad]);
})()"""


@unittest.skipUnless(os.environ.get("AGENTCOREO_CHROME_TEST"), "starts Chrome; set AGENTCOREO_CHROME_TEST=1")
class AccessTest(RestCase):
    def setUp(self):
        super().setUp()
        p = mock.patch("agentcoreo.tools.proxy.public_address", lambda h, p: "127.0.0.1")
        p.start()
        self.addCleanup(p.stop)
        s = self.app.store
        self.cid = s.create_conversation("Garden plan")["id"]
        s.add_message(self.cid, "user", "What is in the folder?", typed=True)
        s.add_message(self.cid, "assistant", "Looking.", [{"id": "1", "name": "read_file", "arguments": {"path": "."}}])
        s.add_message(self.cid, "tool", "a.txt", tool_call_id="1", source="notes.txt")
        last = s.add_message(self.cid, "assistant", "One file.")
        s.add_problem(self.cid, last["id"], "declined", "The model declined to answer this.")
        s.remember("user", "city", "Austin")
        s.add_document("Notes", "text")
        s.close_document(s.add_document("Old notes", "text")["id"])
        s.close_conversation(s.create_conversation("Old chat")["id"])
        s.add_task("Weekly", "Summarize")
        s.save_skill("Report", "Short")
        s.add_goal("Make report", "true")
        s.set_price("m", 1, 1)
        s.keep_file(self.app.workspace, "plan.txt", b"old", self.cid)
        s.log_usage(self.cid, "p", "m", {"input_tokens": 5})
        stop = threading.Event()
        self.addCleanup(stop.set)
        threading.Thread(target=self.app.gate.ask, args=(self.cid, "write_file", {"path": "a.txt", "content": "x"}, lambda a: None, stop), daemon=True).start()
        self.chrome = Chrome(find_chrome())
        self.addCleanup(self.chrome.close)
        self.chrome.cmd("Page.navigate", url="http://127.0.0.1:%d/#key=%s" % (self.port, self.app.access_key))
        self.until("document.querySelectorAll('#conversations a').length > 0")
        self.js("[...document.querySelectorAll('#conversations a')].find((a) => a.textContent.includes('Garden')).click()")
        self.until("document.querySelector('.approval') && document.querySelector('.notice')")

    def js(self, script):
        r = self.chrome.cmd("Runtime.evaluate", expression=script, returnByValue=True)
        self.assertNotIn("exceptionDetails", r)
        return r["result"].get("value")

    def until(self, script):
        for _ in range(100):
            if self.js("Boolean(%s)" % script):
                return
            time.sleep(0.1)
        self.fail("never true: " + script)

    def each_screen(self):
        for name in PANELS:
            if name:
                self.js("document.getElementById('open-%s').click()" % name)
                self.until("document.getElementById('%s').open" % name)
                time.sleep(0.2)
            yield name or "chat"
            if name:
                self.js("document.getElementById('%s').close()" % name)

    def test_every_control_has_a_name(self):
        bad = []
        for screen in self.each_screen():
            nodes = self.chrome.cmd("Accessibility.getFullAXTree")["nodes"]
            found = [n for n in nodes if not n.get("ignored") and n.get("role", {}).get("value") in CONTROLS]
            self.assertTrue(found)
            bad += [(screen, n["role"]["value"]) for n in found if not (n.get("name", {}).get("value") or "").strip()]
        self.assertEqual(bad, [])

    def test_text_is_readable(self):
        bad = []
        for scheme in ("light", "dark"):
            self.chrome.cmd("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": scheme}])
            for screen in self.each_screen():
                bad += [(scheme, screen, b) for b in json.loads(self.js(CONTRAST))]
        self.assertEqual(bad, [])

    def test_answer_shows_what_was_looked_at(self):
        answers = json.loads(self.js("JSON.stringify([...document.querySelectorAll('.msg.assistant')].map((e) => e.innerText))"))
        self.assertNotIn("Looked at", answers[0])
        self.assertIn("Looked at: notes.txt", answers[1])

    def test_the_retry_note_is_seen(self):
        class Once(FakeProvider):
            def stream(self, system, messages, tools):
                if not self.calls:
                    self.calls.append(None)
                    raise NoAnswer("nothing")
                yield {"type": "text", "text": "Here now."}
        provider = Once()
        self.app.provider_factory = lambda settings: provider
        self.js("document.getElementById('new-chat').click()")
        self.js("document.getElementById('input').value = 'hi'; document.getElementById('composer').requestSubmit()")
        self.until("document.getElementById('messages').innerText.includes('Here now.')")
        self.assertIn("tried again. The first call may still be billed", self.js("document.querySelector('#messages .notice').innerText"))

    def test_read_aloud_never_uses_an_online_voice(self):
        self.js("speechSynthesis.getVoices = () => [{lang: navigator.language, localService: false, default: true, name: 'online'}];"
                "window.spoke = 0; speechSynthesis.speak = () => { window.spoke++; };"
                "[...document.querySelectorAll('button')].find((b) => b.textContent === 'Read aloud').click()")
        self.assertIn("no voice", self.js("document.getElementById('error').textContent"))
        self.assertEqual(self.js("window.spoke"), 0)

    def test_nothing_runs_off_a_phone_screen(self):
        self.chrome.cmd("Emulation.setDeviceMetricsOverride", width=375, height=812, deviceScaleFactor=2, mobile=True)
        wide = {screen: self.js("Math.max(document.documentElement.scrollWidth, ...[...document.querySelectorAll('dialog[open]')]"
                                ".map((d) => d.scrollWidth - d.clientWidth + 375))") for screen in self.each_screen()}
        self.assertEqual({k: v for k, v in wide.items() if v > 375}, {})
