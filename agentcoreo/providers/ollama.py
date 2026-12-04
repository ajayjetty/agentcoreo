"""Ollama adapter (local models, newline-delimited JSON stream)."""
from __future__ import annotations

import json
from typing import Any, Dict, Iterator, List

from .base import Provider, ProviderError, decoded, post_lines


def to_ollama(system: str, messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = [{"role": "system", "content": system}]
    for m in messages:
        if m["role"] == "assistant":
            item: Dict[str, Any] = {"role": "assistant", "content": m.get("content") or ""}
            if m.get("tool_calls"):
                item["tool_calls"] = [{"function": {"name": c["name"], "arguments": c["arguments"]}} for c in m["tool_calls"]]
            out.append(item)
        elif m["role"] == "tool":
            out.append({"role": "tool", "content": m["content"]})
        else:
            out.append({"role": "user", "content": m["content"]})
    return out


def parse_ollama_stream(lines: Iterator[str]) -> Iterator[Dict[str, Any]]:
    n, done = 0, False
    for line in lines:
        if not line.strip():
            continue
        ev = decoded(line)
        if ev.get("error"):
            raise ProviderError(ev["error"])
        msg = ev.get("message") or {}
        if msg.get("content"):
            yield {"type": "text", "text": msg["content"]}
        for tc in msg.get("tool_calls") or []:
            n += 1
            fn = tc.get("function") or {}
            args = fn.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args or "{}")
                except ValueError:
                    raise ProviderError("The model sent a broken tool request. Send your message again.") from None
            yield {"type": "tool_call", "id": "ollama_%d" % n, "name": fn.get("name", ""), "arguments": args}
        if ev.get("done"):
            done = True
            yield {"type": "usage", "input_tokens": ev.get("prompt_eval_count", 0), "output_tokens": ev.get("eval_count", 0)}
            if ev.get("done_reason") == "length":
                raise ProviderError("The answer was cut off: it reached the model's length limit.", "cut_off")
    if not done:
        raise ProviderError("The connection was lost before the answer was complete.", "cut_off")


class OllamaProvider(Provider):
    name = "ollama"

    def __init__(self, model: str, base_url: str = "http://127.0.0.1:11434"):
        self.model, self.base_url = model, base_url.rstrip("/")

    def stream(self, system, messages, tools):
        body = {
            "model": self.model,
            "stream": True,
            "messages": to_ollama(system, messages),
            "tools": [{"type": "function", "function": t} for t in tools],
        }
        return parse_ollama_stream(post_lines(self.base_url + "/api/chat", body, {}))
