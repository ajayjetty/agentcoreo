"""Send one message to the user's own Slack or Telegram, after a yes on the exact text. Nothing is read back or polled."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from .base import CHANGES, Tool, ToolError, schema

TELEGRAM = "https://api.telegram.org"


SLACK_HOSTS = ("hooks.slack.com", "hooks.slack-gov.com")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def secret_problem(channel, secret):
    """Why this secret cannot be used, or None."""
    if channel == "slack":
        try:
            parts = urllib.parse.urlsplit(secret)
            good = parts.scheme == "https" and parts.netloc in SLACK_HOSTS
        except ValueError:
            good = False
        return None if good else "A Slack webhook starts with https://hooks.slack.com/."
    good = secret.isascii() and all(c.isalnum() or c in ":-_" for c in secret)
    return None if good else "That is not a Telegram bot token."


def _post(url, body):
    """The address holds a secret, so it never appears in an error."""
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
    try:
        with _opener.open(req, timeout=30) as resp:
            resp.read()
    except urllib.error.HTTPError as e:
        raise ToolError("The message was refused (HTTP %s)." % e.code) from None
    except (OSError, ValueError):
        raise ToolError("The message service could not be reached.") from None


def _send(args, ctx):
    channel, text = args.get("channel"), (args.get("text") or "").strip()
    if not text:
        raise ToolError("The message is empty.")
    if channel not in ("slack", "telegram"):
        raise ToolError("The channel must be slack or telegram.")
    secret = ctx.keys.get_key(channel) if ctx.keys else None
    if not secret:
        raise ToolError("%s is not connected. The user can connect it under Channels." % channel.capitalize())
    problem = secret_problem(channel, secret)
    if problem:
        raise ToolError(problem)
    if channel == "slack":
        _post(secret, {"text": text})
    else:
        chat = ctx.store.get_settings().get("telegram_chat_id")
        if not chat:
            raise ToolError("No Telegram chat id is set.")
        _post("%s/bot%s/sendMessage" % (TELEGRAM, secret), {"chat_id": chat, "text": text})
    return "Sent."


SEND_MESSAGE = Tool(
    name="send_message",
    description="Send a message to the user's connected Slack or Telegram. The user sees the exact text and is asked first.",
    parameters=schema({"channel": {"type": "string", "enum": ["slack", "telegram"]}, "text": {"type": "string"}}, ["channel", "text"]),
    kind=CHANGES,
    run=_send,
)
