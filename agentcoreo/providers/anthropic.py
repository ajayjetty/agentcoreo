"""Anthropic Messages API adapter (streaming)."""
from __future__ import annotations

import json
from typing import Any, Dict, Iterator, List

from .base import Provider, ProviderError, decoded, post_lines, sse_data


STOPPED = {
    "max_tokens": ("cut_off", "The answer was cut off: it reached the model's length limit."),
    "model_context_window_exceeded": ("cut_off", "The answer was cut off: this chat is longer than the model can read."),
    "refusal": ("declined", "The model declined to answer this."),
}


def to_anthropic(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for m in messages:
        if m["role"] == "user":
            out.append({"role": "user", "content": [{"type": "text", "text": m["content"]}]})
        elif m["role"] == "assistant":
            blocks: List[Dict[str, Any]] = list(m.get("reasoning") or [])
            if m.get("content") and not m["content"].isspace():  # the service refuses an empty text block
                blocks.append({"type": "text", "text": m["content"]})
            for c in m.get("tool_calls") or []:
                blocks.append({"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["arguments"]})
            if blocks:
                out.append({"role": "assistant", "content": blocks})
        elif m["role"] == "tool":
            block = {"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m["content"]}
            # Consecutive tool results belong in one user turn.
            if out and out[-1]["role"] == "user" and out[-1]["content"] and out[-1]["content"][0]["type"] == "tool_result":
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
    return out


def parse_anthropic_stream(payloads: Iterator[str]) -> Iterator[Dict[str, Any]]:
    tool: Dict[str, Any] = {}
    reasoning: Dict[str, Any] = {}
    usage: Dict[str, int] = {}
    ended = False
    for payload in payloads:
        ev = decoded(payload)
        kind = ev.get("type")
        if kind == "content_block_start" and ev["content_block"]["type"] == "tool_use":
            tool = {"id": ev["content_block"]["id"], "name": ev["content_block"]["name"], "json": ""}
        elif kind == "content_block_start" and ev["content_block"]["type"] in ("thinking", "redacted_thinking"):
            reasoning = dict(ev["content_block"])
        elif kind in ("message_start", "message_delta"):
            counts = ((ev.get("message") or {}) if kind == "message_start" else ev).get("usage") or {}
            usage.update({k: v for k, v in counts.items() if k.endswith("_tokens") and isinstance(v, int)})
            reason = (ev.get("delta") or {}).get("stop_reason")
            if reason:
                yield dict({"type": "usage"}, **usage)
                ended = True
            if reason in STOPPED:
                details = ev["delta"].get("stop_details") or {}
                what, message = STOPPED[reason]
                raise ProviderError(message, what, details.get("category"), details.get("explanation"))
        elif kind == "content_block_delta":
            d = ev["delta"]
            if d["type"] == "text_delta":
                yield {"type": "text", "text": d["text"]}
            elif d["type"] == "thinking_delta" and reasoning:
                reasoning["thinking"] += d["thinking"]
            elif d["type"] == "signature_delta" and reasoning:
                reasoning["signature"] = d["signature"]
            elif d["type"] == "input_json_delta" and tool:
                tool["json"] += d["partial_json"]
        elif kind == "content_block_stop" and reasoning:
            yield {"type": "reasoning", "block": reasoning}
            reasoning = {}
        elif kind == "content_block_stop" and tool:
            try:
                arguments = json.loads(tool["json"] or "{}")
            except ValueError:
                raise ProviderError("The model sent a broken tool request. Send your message again.") from None
            yield {"type": "tool_call", "id": tool["id"], "name": tool["name"], "arguments": arguments}
            tool = {}
        elif kind == "error":
            raise ProviderError(ev.get("error", {}).get("message", "model error"))
    if not ended:
        raise ProviderError("The connection was lost before the answer was complete.", "cut_off")


class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str, base_url: str = "https://api.anthropic.com", max_tokens: int = 64000):
        self.api_key, self.model, self.base_url, self.max_tokens = api_key, model, base_url.rstrip("/"), max_tokens

    def stream(self, system, messages, tools):
        body = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            # Marked so the service keeps what every step sends again: the instructions and tools, then the chat so far.
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "cache_control": {"type": "ephemeral"},
            "stream": True,
            "messages": to_anthropic(messages),
            "tools": [{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]} for t in tools],
        }
        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"}
        lines = post_lines(self.base_url + "/v1/messages", body, headers)
        return parse_anthropic_stream(sse_data(lines))
