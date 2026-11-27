"""A fake provider for tests and for trying the app without any model or key.

Scripted mode plays back a fixed list of steps, one per model call.
Echo mode (no script) answers with the last user message, so the app runs end to end offline.
"""
from __future__ import annotations

from typing import Any, Dict, Iterator, List, Optional

from .base import Provider


class FakeProvider(Provider):
    name = "fake"

    def __init__(self, script: Optional[List[Dict[str, Any]]] = None):
        # Each step: {"text": str, "tool_calls": [{"id", "name", "arguments"}]}
        self.script = list(script) if script is not None else None
        self.calls: List[Dict[str, Any]] = []

    def stream(self, system, messages, tools) -> Iterator[Dict[str, Any]]:
        self.calls.append({"system": system, "messages": [dict(m) for m in messages], "tools": [t["name"] for t in tools]})
        if self.script is None:
            last = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
            step: Dict[str, Any] = {"text": "Echo: " + last}
        elif self.script:
            step = self.script.pop(0)
        else:
            step = {"text": "(fake provider script is finished)"}
        text = step.get("text", "")
        for i in range(0, len(text), 8):
            yield {"type": "text", "text": text[i:i + 8]}
        for c in step.get("tool_calls", []):
            yield {"type": "tool_call", "id": c["id"], "name": c["name"], "arguments": c.get("arguments", {})}
