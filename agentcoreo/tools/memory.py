"""Typed facts the model saves and reads back. The model decides what a fact is; SQL stores it."""
from __future__ import annotations

import json

from .base import CHANGES, READS, Tool, ToolError, schema


def _remember(args, ctx):
    entity = (args.get("entity") or "").strip()
    attribute = (args.get("attribute") or "").strip()
    if not entity or not attribute:
        raise ToolError("Both entity and attribute are required.")
    text, number = args.get("value_text"), args.get("value_number")
    if text is None and number is None:
        raise ToolError("Give value_text, value_number, or both.")
    ctx.store.remember(entity, attribute, text, number, args.get("unit"), ctx.conversation_id, args.get("basis"))
    return "Saved: %s / %s." % (entity, attribute)


def _recall(args, ctx):
    facts = ctx.store.recall(args.get("entity"), args.get("attribute"))
    if not facts:
        names = ["%s / %s" % (f["entity"], f["attribute"]) for f in ctx.store.recall()]
        return "Nothing is on file under that name. On file: " + "; ".join(names) if names else "Nothing is on file."
    keep = ("id", "entity", "attribute", "value_text", "value_number", "unit", "basis")
    return json.dumps([{k: f[k] for k in keep if f[k] is not None} for f in facts], indent=1)


def _forget(args, ctx):
    if not ctx.store.forget(args.get("fact_id") or ""):
        raise ToolError("No current fact with that id.")
    return "Forgotten."


FORGET = Tool(
    name="forget",
    description="Close a saved fact so it is no longer used, by the id from recall. The user is asked first.",
    parameters=schema({"fact_id": {"type": "string"}}, ["fact_id"]),
    kind=CHANGES,
    run=_forget,
)

REMEMBER = Tool(
    name="remember",
    description=(
        "Save a fact the user told you, as entity, attribute and a typed value. Saving the same entity and "
        "attribute again replaces the old value. Example: entity 'user', attribute 'home city', value_text 'Austin'."
    ),
    parameters=schema(
        {"entity": {"type": "string"}, "attribute": {"type": "string"},
         "value_text": {"type": "string"}, "value_number": {"type": "number"},
         "unit": {"type": "string", "description": "Unit for value_number, for example 'USD' or 'km'."},
         "basis": {"type": "string", "description": "What the figure is per, for example 'per month'. Only if stated."}},
        ["entity", "attribute"],
    ),
    kind=READS,  # writes only to the assistant's own memory, which the user can view
    run=_remember,
    # Text the model read could tell it what to remember, so from then on saving asks.
    asks_for=lambda args, ctx: ctx.store.has_outside_text(ctx.conversation_id, ["remember", "recall", "forget"]),
)

RECALL = Tool(
    name="recall",
    description="Look up saved facts. Leave both fields empty to list everything on file.",
    parameters=schema({"entity": {"type": "string"}, "attribute": {"type": "string"}}, []),
    kind=READS,
    run=_recall,
    source=lambda args, ctx: "saved facts",
)
