"""The agent loop: model, tool calls, approval, results, back to the model, until it answers."""
from __future__ import annotations

import datetime
import threading
from typing import Any, Callable, Dict, List, Optional

from .approval import ApprovalGate
from .providers import Provider, ProviderError
from .store import Store
from .tools import CHANGES, Tool, ToolContext, ToolError

Emit = Callable[[str, Dict[str, Any]], None]

SYSTEM_PROMPT = """You are AgentCoreo, a personal assistant running on the user's own computer.
Today is {today}. The workspace folder is {workspace}; file tools and shell commands work inside it.
Tools marked as changing things (writing files, running commands) are shown to the user, who says yes or no
before they run. If the user says no, accept it and ask what they want instead.
When the user tells you a lasting fact about themselves or their work, save it with the remember tool.
Use recall before saying you do not know something the user may have told you before.
State only what the user said, what a tool returned, or what is saved. If something is not on file, say so."""


def history_for_model(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for m in messages:
        item: Dict[str, Any] = {"role": m["role"], "content": m["content"]}
        if m["role"] == "assistant" and m["tool_calls"]:
            item["tool_calls"] = m["tool_calls"]
        if m["role"] == "tool":
            item["tool_call_id"] = m["tool_call_id"]
        out.append(item)
    return out


class Agent:
    def __init__(self, store: Store, gate: ApprovalGate, tools: Dict[str, Tool], workspace: str, keys: Any = None) -> None:
        self.keys = keys
        self.store, self.gate, self.tools, self.workspace = store, gate, tools, workspace

    def system_prompt(self) -> str:
        prompt = SYSTEM_PROMPT.format(today=datetime.date.today().isoformat(), workspace=self.workspace)
        skills = self.store.list_skills()
        if skills:
            prompt += "\nSaved skills (read one with use_skill): " + ", ".join(s["name"] for s in skills)
        return prompt

    def run_turn(
        self,
        provider: Provider,
        conversation_id: str,
        user_text: str,
        emit: Emit,
        cancelled: Optional[threading.Event] = None,
    ) -> None:
        cancelled = cancelled or threading.Event()
        saved = self.store.add_message(conversation_id, "user", user_text)
        emit("message", saved)
        specs = [t.spec() for t in self.tools.values()]
        ctx = ToolContext(self.workspace, self.store, conversation_id, self.keys)
        while not cancelled.is_set():
            history = history_for_model(self.store.messages(conversation_id))
            text_parts: List[str] = []
            calls: List[Dict[str, Any]] = []
            try:
                for ev in provider.stream(self.system_prompt(), history, specs):
                    if cancelled.is_set():
                        break
                    if ev["type"] == "text":
                        text_parts.append(ev["text"])
                        emit("text", {"text": ev["text"]})
                    elif ev["type"] == "tool_call":
                        calls.append({"id": ev["id"], "name": ev["name"], "arguments": ev["arguments"]})
            except ProviderError as e:
                emit("error", {"message": str(e)})
                return
            reply = self.store.add_message(conversation_id, "assistant", "".join(text_parts), calls or None)
            emit("message", reply)
            if not calls:
                break
            for call in calls:
                # Every call gets a result so the saved history stays valid for the model.
                result = "Stopped by the user. It did not run." if cancelled.is_set() else self._run_tool(ctx, call, emit, cancelled)
                emit("message", self.store.add_message(conversation_id, "tool", result, tool_call_id=call["id"]))
        if cancelled.is_set():
            emit("stopped", {})
        emit("done", {})

    def _run_tool(self, ctx: ToolContext, call: Dict[str, Any], emit: Emit, cancelled: threading.Event) -> str:
        tool = self.tools.get(call["name"])
        if tool is None:
            return "There is no tool named %s." % call["name"]
        decision = "not_needed"
        if tool.kind == CHANGES:
            approved = self.gate.ask(
                ctx.conversation_id, tool.name, call["arguments"], lambda a: emit("approval", a), cancelled
            )
            decision = "approved" if approved else "denied"
            emit("approval_answered", {"tool_call_id": call["id"], "decision": decision})
            if not approved:
                result = "The user said no to this. It did not run."
                self.store.log_tool_run(ctx.conversation_id, tool.name, call["arguments"], tool.kind, decision, False, result)
                return result
        emit("tool_start", {"tool_call_id": call["id"], "tool": tool.name})
        try:
            result, ok = tool.run(call["arguments"], ctx), True
        except ToolError as e:
            result, ok = "Error: %s" % e, False
        except Exception as e:  # a tool bug must not end the conversation; the model sees the error
            result, ok = "Error: %s: %s" % (type(e).__name__, e), False
        self.store.log_tool_run(ctx.conversation_id, tool.name, call["arguments"], tool.kind, decision, ok, result)
        return result
