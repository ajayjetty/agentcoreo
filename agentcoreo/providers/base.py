"""The one provider interface every model adapter implements.

Messages use one internal shape:
  {"role": "user", "content": str}
  {"role": "assistant", "content": str, "tool_calls": [{"id", "name", "arguments": dict}]}
  {"role": "tool", "tool_call_id": str, "content": str}

A provider streams events:
  {"type": "text", "text": str}
  {"type": "tool_call", "id": str, "name": str, "arguments": dict}
"""
from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Iterator, List


class ProviderError(Exception):
    """The model service answered with an error, declined, stopped early, or could not be reached."""

    def __init__(self, message: str, kind: str = "error", category=None, explanation=None) -> None:
        super().__init__(message)
        self.kind = kind  # error, declined or cut_off
        self.category, self.explanation = category, explanation


class NoAnswer(ProviderError):
    """The request was sent and nothing at all came back."""


class Provider:
    name = "base"

    def stream(self, system: str, messages: List[Dict[str, Any]], tools: List[Dict[str, Any]]) -> Iterator[Dict[str, Any]]:
        raise NotImplementedError


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # a redirect would take the key and the conversation to another address


_opener = urllib.request.build_opener(_NoRedirect)
_local_opener = urllib.request.build_opener(_NoRedirect, urllib.request.ProxyHandler({}))  # this computer: never via a proxy
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")


def safe_base_url(url: str) -> bool:
    """https anywhere, or plain http to this computer only."""
    try:
        parts = urllib.parse.urlsplit(url)
        return bool(parts.hostname) and (
            parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in LOCAL_HOSTS))
    except ValueError:
        return False


def refusal(status: int) -> str:
    if status in (401, 403):
        return "The model service refused the key. Check it in Settings."
    if status == 404:
        return "The model service does not know this address or model name. Check both in Settings."
    if status == 429:
        return "The model service says there were too many requests, or the account has no credit left."
    if status >= 500:
        return "The model service is busy or down. Send your message again later."
    return "The model service refused the request."


def decoded(text: str) -> Dict[str, Any]:
    """One piece of an answer."""
    try:
        piece = json.loads(text)
    except ValueError:
        piece = None
    if not isinstance(piece, dict):
        raise ProviderError("What the model service sent is not an answer. Check the base URL in Settings.")
    return piece


def post_lines(url: str, body: Dict[str, Any], headers: Dict[str, str], timeout: float = 300) -> Iterator[str]:
    """POST JSON and yield the response body line by line as it arrives."""
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    for k, v in headers.items():
        req.add_header(k, v)
    try:
        local = urllib.parse.urlsplit(url).hostname in LOCAL_HOSTS
        resp = (_local_opener if local else _opener).open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace").strip()
        raise ProviderError(refusal(e.code) + (" It said: " + detail if detail else "")) from None
    except urllib.error.URLError as e:
        raise ProviderError("Could not reach %s: %s" % (url, e.reason)) from None
    except (OSError, http.client.HTTPException):
        raise NoAnswer("The model service did not answer. Send your message again.") from None
    with resp:
        while True:
            try:
                raw = resp.readline()
            except (OSError, http.client.HTTPException):
                raise ProviderError("The connection was lost before the answer was complete.", "cut_off") from None
            if not raw:
                break
            yield raw.decode("utf-8", "replace").rstrip("\r\n")


def sse_data(lines: Iterator[str]) -> Iterator[str]:
    """Yield the data payload of each server-sent event."""
    buf: List[str] = []
    for line in lines:
        if line.startswith("data:"):
            buf.append(line[5:].lstrip(" "))
        elif line == "" and buf:
            yield "\n".join(buf)
            buf = []
    if buf:
        yield "\n".join(buf)
