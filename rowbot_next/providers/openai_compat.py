"""OpenAI-compatible chat completions adapter (OpenAI, OpenRouter, LM Studio, vLLM, llama.cpp)."""
from __future__ import annotations

import json
from typing import Any, Dict, Iterator, List

from .base import Provider, ProviderError, post_lines, sse_data


def to_openai(system: str, messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = [{"role": "system", "content": system}]
    for m in messages:
        if m["role"] == "assistant" and m.get("tool_calls"):
            out.append({
                "role": "assistant",
                "content": m.get("content") or None,
                "tool_calls": [
                    {"id": c["id"], "type": "function",
                     "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}}
                    for c in m["tool_calls"]
                ],
            })
        elif m["role"] == "tool":
            out.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"]})
        else:
            out.append({"role": m["role"], "content": m["content"]})
    return out


def parse_openai_stream(payloads: Iterator[str]) -> Iterator[Dict[str, Any]]:
    calls: Dict[int, Dict[str, Any]] = {}
    for payload in payloads:
        if payload.strip() == "[DONE]":
            break
        ev = json.loads(payload)
        if "error" in ev:
            raise ProviderError(str(ev["error"]))
        for choice in ev.get("choices", []):
            delta = choice.get("delta") or {}
            if delta.get("content"):
                yield {"type": "text", "text": delta["content"]}
            for tc in delta.get("tool_calls") or []:
                slot = calls.setdefault(tc.get("index", 0), {"id": "", "name": "", "args": ""})
                slot["id"] = tc.get("id") or slot["id"]
                fn = tc.get("function") or {}
                slot["name"] = fn.get("name") or slot["name"]
                slot["args"] += fn.get("arguments") or ""
    for i in sorted(calls):
        c = calls[i]
        yield {"type": "tool_call", "id": c["id"] or "call_%d" % i, "name": c["name"],
               "arguments": json.loads(c["args"] or "{}")}


class OpenAICompatProvider(Provider):
    name = "openai_compat"

    def __init__(self, api_key: str, model: str, base_url: str):
        self.api_key, self.model, self.base_url = api_key, model, base_url.rstrip("/")

    def stream(self, system, messages, tools):
        body = {
            "model": self.model,
            "stream": True,
            "messages": to_openai(system, messages),
            "tools": [{"type": "function", "function": t} for t in tools],
        }
        headers = {"Authorization": "Bearer " + self.api_key} if self.api_key else {}
        lines = post_lines(self.base_url + "/chat/completions", body, headers)
        return parse_openai_stream(sse_data(lines))
