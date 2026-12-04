"""Drives one headless Chrome over a private pipe: no debugging port, a throwaway profile, all traffic through the proxy."""
from __future__ import annotations

import json
import os
import queue
import shutil
import signal
import subprocess
import tempfile
import threading
import time

from ..keys import without_keys
from .base import ToolError
from .proxy import CheckingProxy

TIMEOUT_SECONDS = 60  # a stuck page is stopped; nothing read is shortened

# Runs in a world of its own, so the page's scripts cannot change what a number points to.
LIST_JS = """(() => {
  const all = [...document.querySelectorAll('a[href],button,input:not([type=hidden]),select,textarea,[role=button],[role=link]')];
  self.items = all.filter((e) => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden');
  self.label = (e) => {
    const kind = e.tagName === 'INPUT' ? 'input ' + e.type : e.tagName.toLowerCase();
    const text = (e.innerText || e.getAttribute('aria-label') || e.placeholder || e.name || (e.type === 'submit' ? e.value : '') || '').trim();
    const chosen = e.tagName === 'SELECT' && e.selectedIndex >= 0 ? ' (now ' + e.options[e.selectedIndex].text.trim() + ')' : '';
    const to = e.tagName === 'A' ? ' -> ' + e.href : (e.form && e.form.action ? ' (form to ' + e.form.action + ')' : '');
    return kind + ': ' + (e.tagName === 'SELECT' ? (e.name || e.getAttribute('aria-label') || '') : text) + chosen + to;
  };
  return JSON.stringify({url: location.href, title: document.title, text: document.body ? document.body.innerText : '',
                         loading: document.readyState !== 'complete', items: self.items.map(self.label)});
})()"""


class Chrome:
    def __init__(self, path):
        self.profile = tempfile.mkdtemp(prefix="agentcoreo-")
        self.proxy = CheckingProxy()
        address = self.proxy.__enter__()
        child_in, self.out = os.pipe()
        self.inp, child_out = os.pipe()
        command = [path, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions",
                   "--disable-background-networking", "--disable-component-update", "--disable-quic",
                   "--proxy-server=" + address, "--proxy-bypass-list=<-loopback>",
                   "--force-webrtc-ip-handling-policy=disable_non_proxied_udp", "--user-data-dir=" + self.profile,
                   "--remote-debugging-pipe", "about:blank"]
        # Chrome reads commands on descriptor 3 and answers on 4.
        self.proc = subprocess.Popen(
            ["/bin/sh", "-c", 'exec "$@" 3<&%d 4>&%d' % (child_in, child_out), "sh"] + command, pass_fds=(child_in, child_out),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, env=without_keys())
        os.close(child_in)
        os.close(child_out)
        self.next, self.replies, self.events, self.lock = 0, {}, queue.Queue(), threading.Lock()
        threading.Thread(target=self._read, daemon=True).start()
        try:
            self.session = None
            self.cmd("Browser.setDownloadBehavior", behavior="deny")
            target = self.cmd("Target.createTarget", url="about:blank")["targetId"]
            self.session = self.cmd("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
            self.cmd("Page.enable")
        except BaseException:
            self.close()
            raise

    def _read(self):
        buffer = b""
        try:
            with os.fdopen(self.inp, "rb", buffering=0) as f:
                while True:
                    data = f.read(65536)
                    if not data:
                        break
                    buffer += data
                    *whole, buffer = buffer.split(b"\0")
                    for raw in whole:
                        m = json.loads(raw.decode("utf-8"))
                        if "id" in m:
                            with self.lock:
                                waiting = self.replies.pop(m["id"], None)
                            if waiting is not None:
                                waiting.put(m)
                        else:
                            self._event(m)
        except (OSError, ValueError):
            pass

    def _event(self, m):
        if m.get("method") == "Page.javascriptDialogOpening":
            # Dismissed, or the page would hang. Sent from its own thread: this one must keep reading.
            threading.Thread(target=self._dismiss, daemon=True).start()
        elif m.get("method") == "Page.loadEventFired":
            self.events.put(m)

    def _dismiss(self):
        try:
            self.cmd("Page.handleJavaScriptDialog", accept=False)
        except ToolError:
            pass

    def cmd(self, method, **params):
        waiting = queue.Queue()
        with self.lock:
            self.next += 1
            n = self.next
            self.replies[n] = waiting
            body = {"id": n, "method": method, "params": params}
            if self.session and not method.startswith("Target."):
                body["sessionId"] = self.session
            data = json.dumps(body).encode("utf-8") + b"\0"
            try:
                while data:
                    data = data[os.write(self.out, data):]
            except OSError:
                raise ToolError("Chrome closed.") from None
        try:
            m = waiting.get(timeout=TIMEOUT_SECONDS)
        except queue.Empty:
            raise ToolError("Chrome did not answer in %d seconds." % TIMEOUT_SECONDS) from None
        if "error" in m:
            raise ToolError("Chrome: %s" % m["error"].get("message", "error"))
        return m.get("result", {})

    def run(self, script):
        """Run a script in the private world that holds the numbered items."""
        r = self.cmd("Runtime.evaluate", expression=script, contextId=self.world, returnByValue=True)
        if "exceptionDetails" in r:
            raise ToolError("The page changed. Read it again.")
        return r["result"].get("value")

    def look(self):
        frame = self.cmd("Page.getFrameTree")["frameTree"]["frame"]["id"]
        self.world = self.cmd("Page.createIsolatedWorld", frameId=frame, worldName="agentcoreo")["executionContextId"]
        self.page = json.loads(self.run(LIST_JS))
        return self.page

    def settle(self, wait):
        """Wait for a page load if one starts, then a moment for its scripts."""
        try:
            self.events.get(timeout=wait)
        except queue.Empty:
            pass
        time.sleep(0.5)

    def drain(self):
        while not self.events.empty():
            self.events.get_nowait()

    def open(self, url):
        self.drain()
        r = self.cmd("Page.navigate", url=url)
        if r.get("errorText"):
            raise ToolError("Chrome could not open the page.")
        self.settle(TIMEOUT_SECONDS)
        return self.look()

    def close(self):
        for fd in (self.out,):
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            os.killpg(self.proc.pid, signal.SIGKILL)  # only the Chrome started here
            self.proc.wait()
        self.proxy.__exit__()
        shutil.rmtree(self.profile, ignore_errors=True)
