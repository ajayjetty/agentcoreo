"""Use a page: open it, read it, click, type. Every step that does something asks, and the card shows what is
really on the page, read by the app and not by the model. The browser closes when the answer ends."""
from __future__ import annotations

import json
import urllib.parse

from .base import CHANGES, READS, Tool, ToolError, schema
from .chrome import Chrome
from .render import find_chrome
from .web import public_address


def check_link(url):
    try:
        parts = urllib.parse.urlsplit(url or "")
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError:
        raise ToolError("That is not a valid link.") from None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ToolError("Only http and https links can be opened.")
    public_address(parts.hostname, port)


def report(page):
    items = "\n".join("[%d] %s" % (i, label) for i, label in enumerate(page["items"]))
    note = "\nThis page had not finished loading when it was read." if page["loading"] else ""
    return "%s\n%s%s\n\n%s\n\nItems:\n%s" % (page["title"], page["url"], note, page["text"], items or "(none)")


def browser(ctx):
    b = ctx.resources.get("browser")
    if b is None:
        raise ToolError("No page is open. Use browser_open first.")
    return b


def item(args, ctx):
    b, n = browser(ctx), args.get("item")
    if not isinstance(n, int) or isinstance(n, bool) or not 0 <= n < len(b.page["items"]):
        raise ToolError("There is no item with that number.")
    return b, n


def option_label(b, n, wanted):
    labels = b.run("self.items[%d].tagName === 'SELECT' ? [...self.items[%d].options].map(o => o.text.trim()) : null" % (n, n))
    if labels is None:
        raise ToolError("That item is not a list to choose from.")
    if wanted not in labels:
        raise ToolError("The list has no option %s. Its options: %s" % (json.dumps(wanted), "; ".join(labels)))
    return labels.index(wanted)


def facts(args, ctx):
    """What the card shows: the page and the item as they are now."""
    b, n = item(args, ctx)
    state = json.loads(b.run("JSON.stringify({url: location.href, label: self.label(self.items[%d])})" % n))
    shown = {"page": state["url"], "on": state["label"]}
    if "option" in args:
        shown["option"] = str(args["option"]) if option_label(b, n, args["option"]) is not None else ""
    return shown


def same(args, ctx, b, n):
    """The item must still be what the user said yes to."""
    if facts(args, ctx) != ctx.shown or not b.run("self.items[%d].isConnected" % n):
        raise ToolError("The page changed after the question, so nothing was done. Read it again.")


def _open(args, ctx):
    check_link(args.get("url"))
    if "browser" not in ctx.resources:
        path = find_chrome()
        if path is None:
            raise ToolError("Google Chrome is not installed.")
        ctx.resources["browser"] = Chrome(path)
    return report(ctx.resources["browser"].open(args["url"]))


def _read(args, ctx):
    return report(browser(ctx).look())


def _click(args, ctx):
    b, n = item(args, ctx)
    same(args, ctx, b, n)
    b.drain()
    b.run("self.items[%d].click()" % n)
    b.settle(3)
    return report(b.look())


def _type(args, ctx):
    b, n = item(args, ctx)
    text = args.get("text")
    if not isinstance(text, str):
        raise ToolError("The text is missing.")
    same(args, ctx, b, n)
    kind = b.run("(() => {const e = self.items[%d]; return e.tagName === 'TEXTAREA' ? 'text' : e.tagName === 'INPUT' ? e.type : '';})()" % n)
    if kind == "password":
        raise ToolError("Passwords are not typed. The user signs in on their own.")
    if kind not in ("text", "search", "email", "tel", "url", "number", "date", "time", "month", "week", "datetime-local"):
        raise ToolError("That item does not take text.")
    b.run("""(() => {const e = self.items[%d], p = e.tagName === 'TEXTAREA' ? HTMLTextAreaElement : HTMLInputElement;
      Object.getOwnPropertyDescriptor(p.prototype, 'value').set.call(e, %s);
      e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true}));})()"""
          % (n, json.dumps(text)))
    b.settle(0.1)
    return report(b.look())


def _choose(args, ctx):
    b, n = item(args, ctx)
    same(args, ctx, b, n)
    index = option_label(b, n, args.get("option"))
    b.run("(() => {const e = self.items[%d]; e.selectedIndex = %d; e.dispatchEvent(new Event('input', {bubbles: true}));"
          " e.dispatchEvent(new Event('change', {bubbles: true}));})()" % (n, index))
    b.settle(0.1)
    return report(b.look())


NUMBER = {"type": "integer", "description": "The item's number from the last page report."}
BROWSER_OPEN = Tool("browser_open", "Open a page in a private headless browser to click or type on it. Not signed in anywhere. "
                    "The user is asked first.", schema({"url": {"type": "string"}}, ["url"]), CHANGES, _open,
                    source=lambda args, ctx: args["url"])
BROWSER_READ = Tool("browser_read", "Read the open page again, with its numbered items.", schema({}, []), READS, _read,
                    source=lambda args, ctx: ctx.resources["browser"].page["url"])
BROWSER_CLICK = Tool("browser_click", "Click a numbered item on the open page. The user is asked first.",
                     schema({"item": NUMBER}, ["item"]), CHANGES, _click, facts=facts)
BROWSER_TYPE = Tool("browser_type", "Put text in a numbered item on the open page. Never a password. The user is asked first.",
                    schema({"item": NUMBER, "text": {"type": "string"}}, ["item", "text"]), CHANGES, _type, facts=facts)
BROWSER_CHOOSE = Tool("browser_choose", "Choose an option, by its exact text, in a numbered list on the open page. The user is asked first.",
                      schema({"item": NUMBER, "option": {"type": "string"}}, ["item", "option"]), CHANGES, _choose, facts=facts)
