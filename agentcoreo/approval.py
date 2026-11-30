"""The single approval gate. Every tool that changes something waits here for the user's yes or no."""
from __future__ import annotations

import threading
import uuid
from typing import Any, Callable, Dict, List, Optional


class ApprovalGate:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pending: Dict[str, Dict[str, Any]] = {}

    def ask(
        self,
        conversation_id: str,
        tool: str,
        arguments: Dict[str, Any],
        announce: Callable[[Dict[str, Any]], None],
        cancelled: Optional[threading.Event] = None,
    ) -> bool:
        """Block until the user answers. Returns True only on an explicit yes.

        A stopped turn counts as a no, so nothing runs after the user presses Stop.
        """
        item = {"id": uuid.uuid4().hex, "conversation_id": conversation_id, "tool": tool,
                "arguments": arguments, "event": threading.Event(), "approved": False}
        with self._lock:
            self._pending[item["id"]] = item
        try:
            announce({"id": item["id"], "tool": tool, "arguments": arguments})
            while not item["event"].wait(0.25):
                if cancelled is not None and cancelled.is_set():
                    return False
            return bool(item["approved"]) and not (cancelled is not None and cancelled.is_set())
        finally:
            with self._lock:
                self._pending.pop(item["id"], None)

    def answer(self, approval_id: str, approved: bool) -> bool:
        with self._lock:
            item = self._pending.get(approval_id)
            if item is None or item["event"].is_set():  # the first answer stands
                return False
            item["approved"] = bool(approved)
            item["event"].set()
        return True

    def pending(self, conversation_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock:
            items = list(self._pending.values())
        return [
            {"id": i["id"], "conversation_id": i["conversation_id"], "tool": i["tool"], "arguments": i["arguments"]}
            for i in items
            if conversation_id is None or i["conversation_id"] == conversation_id
        ]
