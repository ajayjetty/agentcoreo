"""Search the web and fetch a page as plain text."""
from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from typing import Dict, List

from .base import READS, Tool, ToolError, schema

USER_AGENT = "Mozilla/5.0 (compatible; AgentCoreo/0.1)"
SKIP_TAGS = {"script", "style", "noscript", "svg", "head", "template"}
BLOCK_TAGS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "pre"}


def public_address(host: str, port: int) -> str:
    """Look the host up once and return an address to connect to, refusing anything not on the public internet."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise ToolError("Could not find the address of %s." % host) from None
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        ip = getattr(ip, "ipv4_mapped", None) or ip
        wrapped = ip.version == 6 and (ip.sixtofour or ip.teredo or ip in ipaddress.ip_network("64:ff9b::/96"))
        if wrapped or not ip.is_global or ip.is_multicast:
            raise ToolError("%s is on this computer or a private network, so it was not opened." % host)
    return infos[0][4][0]


class _HTTP(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.create_connection((public_address(self.host, self.port), self.port), self.timeout)


class _HTTPS(http.client.HTTPSConnection):
    def connect(self):
        raw = socket.create_connection((public_address(self.host, self.port), self.port), self.timeout)
        self.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=self.host)


class _HTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_HTTP, req)


class _HTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_HTTPS, req)


# No proxy and no ftp or file handlers: every request and redirect goes through the check above.
_opener = urllib.request.OpenerDirector()
for _h in (_HTTPHandler, _HTTPSHandler, urllib.request.HTTPRedirectHandler,
           urllib.request.HTTPDefaultErrorHandler, urllib.request.HTTPErrorProcessor):
    _opener.add_handler(_h())


def _get(url: str, timeout: float = 30) -> str:
    if not url.startswith(("http://", "https://")):
        raise ToolError("Only http and https links can be fetched.")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with _opener.open(req, timeout=timeout) as resp:
            charset = resp.headers.get_content_charset() or "utf-8"
            try:
                return resp.read().decode(charset, "replace")
            except LookupError:
                raise ToolError("The page uses an unknown text encoding: %s" % charset) from None
    except urllib.error.HTTPError as e:
        raise ToolError("The page answered HTTP %s." % e.code) from None
    except urllib.error.URLError as e:
        raise ToolError("Could not reach the page: %s" % e.reason) from None


class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: List[str] = []
        self.skip = 0
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self.skip += 1
        if tag == "title":
            self._in_title = True
        if tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self.skip:
            self.skip -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.skip:
            self.parts.append(data)

    def text(self) -> str:
        lines = [" ".join(l.split()) for l in "".join(self.parts).split("\n")]
        return "\n".join(l for l in lines if l)


def html_to_text(html: str) -> str:
    p = TextExtractor()
    p.feed(html)
    head = ("Title: " + p.title.strip() + "\n\n") if p.title.strip() else ""
    return head + p.text()


class DuckResults(HTMLParser):
    """Reads DuckDuckGo's HTML results page by its element classes."""

    def __init__(self):
        super().__init__()
        self.results: List[Dict[str, str]] = []
        self._field = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        if tag == "a" and "result__a" in cls.split():
            href = a.get("href", "")
            q = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
            self.results.append({"title": "", "url": q.get("uddg", [href])[0], "snippet": ""})
            self._field = "title"
        elif "result__snippet" in cls.split() and self.results:
            self._field = "snippet"

    def handle_endtag(self, tag):
        if tag in ("a", "td", "div"):
            self._field = ""

    def handle_data(self, data):
        if self._field and self.results:
            self.results[-1][self._field] += data


def parse_search(html: str) -> List[Dict[str, str]]:
    p = DuckResults()
    p.feed(html)
    return [{k: " ".join(v.split()) for k, v in r.items()} for r in p.results]


def _search(args, ctx):
    query = (args.get("query") or "").strip()
    if not query:
        raise ToolError("A query is required.")
    html = _get("https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query}))
    results = parse_search(html)
    ctx.store.add_search_links(ctx.conversation_id, [r["url"] for r in results])
    if not results:
        return "No results for: %s" % query
    return "\n\n".join("%d. %s\n%s\n%s" % (i + 1, r["title"], r["url"], r["snippet"]) for i, r in enumerate(results))


def _fetch(args, ctx):
    return html_to_text(_get(args.get("url", "")))


WEB_SEARCH = Tool(
    name="web_search",
    description="Search the web. Returns titles, links and snippets.",
    parameters=schema({"query": {"type": "string"}}, ["query"]),
    kind=READS,
    run=_search,
    source=lambda args, ctx: "web search, for: " + args["query"],
)

FETCH_PAGE = Tool(
    name="fetch_page",
    description="Fetch a web page and return its readable text. The user is asked first unless they typed this exact link or a search returned it.",
    parameters=schema({"url": {"type": "string", "description": "A full http or https link."}}, ["url"]),
    kind=READS,
    run=_fetch,
    source=lambda args, ctx: args["url"],
    # A link the model wrote could carry private text to another computer, so it asks.
    asks_for=lambda args, ctx: args.get("url") not in ctx.store.known_links(ctx.conversation_id),
)
