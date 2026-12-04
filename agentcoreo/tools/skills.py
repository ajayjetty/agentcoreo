"""Skills: named, reusable instructions."""
from __future__ import annotations

from .base import CHANGES, READS, Tool, ToolError, schema


def _use(args, ctx):
    for skill in ctx.store.list_skills():
        if skill["name"] == args.get("name"):
            return skill["instructions"]
    raise ToolError("No skill with that name.")


def _save(args, ctx):
    name, instructions = (args.get("name") or "").strip(), (args.get("instructions") or "").strip()
    if not name or not instructions:
        raise ToolError("Both name and instructions are required.")
    ctx.store.save_skill(name, instructions)
    return "Saved the skill %s." % name


USE_SKILL = Tool(
    name="use_skill",
    description="Read the instructions of a saved skill before doing work it covers. Skill names are in the system prompt.",
    parameters=schema({"name": {"type": "string"}}, ["name"]),
    kind=READS,
    run=_use,
    source=lambda args, ctx: "skill " + args["name"],
)

SAVE_SKILL = Tool(
    name="save_skill",
    description="Save reusable instructions as a skill. Saving the same name replaces it. The user is asked first.",
    parameters=schema({"name": {"type": "string"}, "instructions": {"type": "string"}}, ["name", "instructions"]),
    kind=CHANGES,
    run=_save,
)
