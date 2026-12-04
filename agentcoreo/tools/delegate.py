"""Hand one piece of work to a helper agent with a clean chat and the same approval gate."""
from __future__ import annotations

from .base import READS, Tool, ToolError, schema


def _delegate(args, ctx):
    task = (args.get("task") or "").strip()
    if not task:
        raise ToolError("A task is required.")
    if ctx.delegate is None:
        raise ToolError("A helper cannot start another helper.")
    return ctx.delegate(task)


DELEGATE = Tool(
    name="delegate",
    description="Give a self-contained task to a helper agent that has the same tools but none of this chat. Returns its "
                "answer. Anything the helper changes still asks the user.",
    parameters=schema({"task": {"type": "string", "description": "Everything the helper needs to know."}}, ["task"]),
    kind=READS,  # the helper's own changing tools each wait at the gate
    run=_delegate,
    source=lambda args, ctx: "a helper's answer",
)
