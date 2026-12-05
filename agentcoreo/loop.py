"""The agent loop: model, tool calls, approval, results, back to the model, until it answers."""
from __future__ import annotations

import datetime
import queue
import threading
import time
from typing import Any, Callable, Dict, Iterator, List, Optional

from .approval import ApprovalGate
from .providers import Provider, ProviderError
from .providers.base import NoAnswer
from .store import Store
from .tools import CHANGES, Tool, ToolContext, ToolError
from .tools.shell import may_change, network_line, run_command

Emit = Callable[[str, Dict[str, Any]], None]

SYSTEM_PROMPT = """You are AgentCoreo, a personal assistant running on the user's own computer.
Today is {today}. The workspace folder is {workspace}; file tools and shell commands work inside it.
Tools marked as changing things (writing files, running commands) are shown to the user, who says yes or no
before they run. If the user says no, accept it and ask what they want instead.
When the user tells you a lasting fact about themselves or their work, save it with the remember tool.
Use recall before saying you do not know something the user may have told you before.
State only what the user said, what a tool returned, or what is saved. If something is not on file, say so."""


TRIED_AGAIN = "The model service did not answer, so AgentCoreo tried again. The first call may still be billed."
NO_RESULT = "No result is on file for this step. It may or may not have run."


def history_for_model(messages: List[Dict[str, Any]], reasoning: Optional[Dict[str, List[Dict[str, Any]]]] = None) -> List[Dict[str, Any]]:
    """Every step the model asked for gets a result, also when the app closed before one was saved: services refuse a
    chat where one is missing."""
    out: List[Dict[str, Any]] = []
    waiting: List[str] = []

    def close_steps() -> None:
        out.extend({"role": "tool", "content": NO_RESULT, "tool_call_id": i} for i in waiting)
        waiting.clear()

    for m in messages:
        if m["role"] != "tool":
            close_steps()
            waiting.extend(c["id"] for c in m["tool_calls"])
        elif m["tool_call_id"] in waiting:
            waiting.remove(m["tool_call_id"])
        item: Dict[str, Any] = {"role": m["role"], "content": m["content"]}
        if reasoning and m["id"] in reasoning:
            item["reasoning"] = reasoning[m["id"]]
        if m["role"] == "assistant" and m["tool_calls"]:
            item["tool_calls"] = m["tool_calls"]
        if m["role"] == "tool":
            item["tool_call_id"] = m["tool_call_id"]
        out.append(item)
    close_steps()
    return out


def until_stopped(start: Callable[[], Iterator[Dict[str, Any]]], cancelled: threading.Event) -> Iterator[Dict[str, Any]]:
    """The model's events as they come. Stop takes effect at once, also while the service says nothing."""
    box: "queue.Queue[Any]" = queue.Queue()

    def read() -> None:
        try:
            events = start()
            for ev in events:
                if cancelled.is_set():
                    break
                box.put((ev, None))
            if hasattr(events, "close"):
                events.close()
            box.put((None, None))
        except Exception as e:  # raised again below, where the turn can deal with it
            box.put((None, e))

    threading.Thread(target=read, daemon=True).start()
    while not cancelled.is_set():
        try:
            ev, problem = box.get(timeout=0.1)
        except queue.Empty:
            continue
        if problem is not None:
            raise problem
        if ev is None:
            return
        yield ev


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
        self._turn(provider, conversation_id, user_text, emit, cancelled, self.tools, typed=True)
        self._end(emit, cancelled)

    @staticmethod
    def _end(emit: Emit, cancelled: threading.Event) -> None:
        if cancelled.is_set():
            emit("stopped", {})
        emit("done", {})

    def run_goal(self, provider: Provider, goal: Dict[str, Any], user_text: str, emit: Emit,
                 cancelled: Optional[threading.Event] = None) -> None:
        """Work, run the goal's check, and work again on its output until it passes or the user says no or stop.

        The check is a shell command, so every run of it waits at the same gate.
        """
        cancelled = cancelled or threading.Event()
        cid, text, typed = goal["conversation_id"], user_text, True
        while True:
            if not self._turn(provider, cid, text, emit, cancelled, self.tools, typed):
                if not cancelled.is_set():
                    emit("goal", {"status": "waiting"})
                break
            arguments = {"command": goal["check_command"]}
            if not self.gate.ask(cid, "run_shell", dict(arguments, **{"may change": may_change(self.store), "may use the network": network_line(self.store)}), lambda a: emit("approval", a), cancelled):
                self.store.log_tool_run(cid, "run_shell", arguments, CHANGES, "denied", False, "The goal check did not run.")
                emit("goal", {"status": "waiting"})
                break
            try:
                code, report = run_command(goal["check_command"], self.workspace, self.store)
            except ToolError as e:
                code, report = -1, str(e)
            self.store.log_tool_run(cid, "run_shell", arguments, CHANGES, "approved", code == 0, report)
            if code == 0:
                self.store.finish_goal(goal["id"], "passed")
                emit("goal", {"status": "passed"})
                break
            typed = False  # command output is not the user's word
            text = "The goal's check did not pass.\n" + report
        self._end(emit, cancelled)

    def _helper(self, provider: Provider, task: str, emit: Emit, cancelled: threading.Event) -> str:
        """Run a task in its own chat. Only its approval requests reach the user's window."""
        conv = self.store.create_conversation("Helper: " + " ".join(task.split())[:60])["id"]
        errors: List[str] = []

        def relay(kind: str, data: Dict[str, Any]) -> None:
            if kind == "approval":
                emit(kind, dict(data, helper=True))
            elif kind == "notice":
                emit(kind, data)
            elif kind == "error":
                errors.append(data["message"])

        tools = {n: t for n, t in self.tools.items() if n != "delegate"}
        finished = self._turn(provider, conv, task, relay, cancelled, tools)
        if errors:
            raise ToolError("The helper stopped: " + errors[0])
        if not finished:
            raise ToolError("The helper was stopped.")
        return self.store.messages(conv)[-1]["content"]

    def _turn(self, provider: Provider, conversation_id: str, user_text: str, emit: Emit,
              cancelled: threading.Event, tools: Dict[str, Tool], typed: bool = False) -> bool:
        """One request through to the answer. True when the model finished; False on an error or stop."""
        saved = self.store.add_message(conversation_id, "user", user_text, typed=typed)
        emit("message", saved)
        specs = [t.spec() for t in tools.values()]
        ctx = ToolContext(self.workspace, self.store, conversation_id, self.keys)
        if "delegate" in tools:
            ctx.delegate = lambda task: self._helper(provider, task, emit, cancelled)
        try:
            return self._steps(provider, conversation_id, emit, cancelled, tools, specs, ctx)
        finally:
            for resource in ctx.resources.values():
                resource.close()

    def _steps(self, provider: Provider, conversation_id: str, emit: Emit, cancelled: threading.Event,
               tools: Dict[str, Tool], specs: List[Dict[str, Any]], ctx: ToolContext) -> bool:
        # One prompt for the whole turn, and the model's own reasoning handed back between its tool steps.
        prompt = self.system_prompt()
        reasoning: Dict[str, List[Dict[str, Any]]] = {}
        tried_again = False
        while not cancelled.is_set():
            saved_messages = self.store.messages(conversation_id)
            history = history_for_model(saved_messages, reasoning)
            blocks: List[Dict[str, Any]] = []
            text_parts: List[str] = []
            calls: List[Dict[str, Any]] = []
            started = time.monotonic()
            try:
                for ev in until_stopped(lambda: provider.stream(prompt, history, specs), cancelled):
                    if cancelled.is_set():
                        break
                    if ev["type"] == "text":
                        text_parts.append(ev["text"])
                        emit("text", {"text": ev["text"]})
                    elif ev["type"] == "reasoning":
                        blocks.append(ev["block"])
                    elif ev["type"] == "usage":
                        self.store.log_usage(conversation_id, provider.name, getattr(provider, "model", ""), ev, time.monotonic() - started)
                        emit("usage", self.chat_usage(conversation_id))
                    elif ev["type"] == "tool_call":
                        if not isinstance(ev["arguments"], dict):
                            raise ProviderError("The model sent a broken tool request. Send your message again.")
                        calls.append({"id": ev["id"], "name": ev["name"], "arguments": ev["arguments"]})
            except ProviderError as e:
                text, last = "".join(text_parts), saved_messages[-1]["id"]
                if isinstance(e, NoAnswer) and not tried_again and not cancelled.is_set():
                    tried_again = True
                    emit("notice", self.store.add_problem(conversation_id, last, "error", TRIED_AGAIN))
                    continue
                partial = None
                if text and e.kind == "declined":
                    partial = text  # shown to the user, not sent back: the model withdrew it
                elif text:
                    reply = self.store.add_message(conversation_id, "assistant", text)
                    emit("message", reply)
                    last = reply["id"]
                emit("error", self.store.add_problem(
                    conversation_id, last, e.kind, str(e), e.category, e.explanation, partial))
                return False
            tried_again = False  # answered; the next step of this turn has its own one retry
            reply = self.store.add_message(conversation_id, "assistant", "".join(text_parts), calls or None)
            if blocks:
                reasoning[reply["id"]] = blocks
            emit("message", reply)
            if not calls:
                return not cancelled.is_set()
            for call in calls:
                # Every call gets a result so the saved history stays valid for the model.
                ctx.source = None
                result = "Stopped by the user. It did not run." if cancelled.is_set() else self._run_tool(ctx, call, emit, cancelled, tools)
                emit("message", self.store.add_message(conversation_id, "tool", result, tool_call_id=call["id"], source=ctx.source))
        return False

    def chat_usage(self, conversation_id: str) -> Dict[str, Any]:
        """Measured and shown; a warning never stops a turn."""
        chat = self.store.usage_summary(conversation_id)["chats"].get(conversation_id, {"input_tokens": 0, "output_tokens": 0, "usd": 0.0})
        warn = self.store.warning()
        return dict(chat, warning=warn, over_warning=bool(warn and chat["usd"] is not None and chat["usd"] >= warn))

    def _run_tool(self, ctx: ToolContext, call: Dict[str, Any], emit: Emit, cancelled: threading.Event,
                  tools: Dict[str, Tool]) -> str:
        tool = tools.get(call["name"])
        if tool is None:
            return "There is no tool named %s." % call["name"]
        decision = "not_needed"
        problem = tool.problem(call["arguments"])
        if problem:
            result = "Error: " + problem
            self.store.log_tool_run(ctx.conversation_id, tool.name, call["arguments"], tool.kind, decision, False, result)
            return result
        if tool.asks(call["arguments"], ctx):
            shown = call["arguments"]
            ctx.shown = None
            if tool.facts is not None:
                try:
                    ctx.shown = tool.facts(call["arguments"], ctx)
                except (ToolError, KeyError, ValueError, TypeError) as e:
                    result = "Error: %s" % e
                    self.store.log_tool_run(ctx.conversation_id, tool.name, call["arguments"], tool.kind, "not_needed", False, result)
                    return result
                shown = dict(call["arguments"], **ctx.shown)  # the app's own facts win over the model's
            approved = self.gate.ask(
                ctx.conversation_id, tool.name, shown, lambda a: emit("approval", a), cancelled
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
            ctx.source = tool.source(call["arguments"], ctx) if tool.source else None
        except ToolError as e:
            result, ok = "Error: %s" % e, False
        except Exception as e:  # a tool bug must not end the conversation; the model sees the error
            result, ok = "Error: %s: %s" % (type(e).__name__, e), False
        self.store.log_tool_run(ctx.conversation_id, tool.name, call["arguments"], tool.kind, decision, ok, result)
        return result
