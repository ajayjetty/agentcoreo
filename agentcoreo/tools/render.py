"""Open a page in headless Chrome, with a throwaway profile, and return the text after its scripts ran."""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import tempfile
import urllib.parse

from ..keys import without_keys
from .base import CHANGES, Tool, ToolError, schema
from .proxy import CheckingProxy
from .web import html_to_text, public_address

CHROME = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "google-chrome", "chromium"]
TIMEOUT_SECONDS = 90  # a stuck page is stopped; its text is never shortened


def find_chrome():
    for c in CHROME:
        path = shutil.which(c)
        if path:
            return path
    return None


def _render(args, ctx):
    url = args.get("url") or ""
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError:
        raise ToolError("That is not a valid link.") from None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ToolError("Only http and https links can be opened.")
    public_address(parts.hostname, port)
    chrome = find_chrome()
    if chrome is None:
        raise ToolError("Google Chrome is not installed.")
    return html_to_text(dump_dom(chrome, url))


def dump_dom(chrome, url):
    with _Temp() as profile, CheckingProxy() as proxy:
        proc = subprocess.Popen(
            [chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--disable-background-networking",
             "--proxy-server=" + proxy, "--proxy-bypass-list=<-loopback>", "--disable-quic",
             "--force-webrtc-ip-handling-policy=disable_non_proxied_udp", "--disable-component-update", "--user-data-dir=" + profile, "--virtual-time-budget=8000",
             "--dump-dom", url],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True, env=without_keys(),
        )
        try:
            out, _ = proc.communicate(timeout=TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)  # only the Chrome started here
            proc.communicate()
            raise ToolError("The page was stopped after %d seconds." % TIMEOUT_SECONDS) from None
    if proc.returncode != 0 or not out.strip():
        raise ToolError("Chrome could not open the page.")
    return out.decode("utf-8", "replace")


class _Temp:
    def __enter__(self):
        self.path = tempfile.mkdtemp(prefix="agentcoreo-")
        return self.path

    def __exit__(self, *exc):
        shutil.rmtree(self.path, ignore_errors=True)


RENDER_PAGE = Tool(
    name="render_page",
    description="Open a page in a private headless Chrome and return its text after its scripts run. Use when fetch_page "
                "returns too little. The user is asked first.",
    parameters=schema({"url": {"type": "string"}}, ["url"]),
    kind=CHANGES,
    run=_render,
    source=lambda args, ctx: args["url"],
)
