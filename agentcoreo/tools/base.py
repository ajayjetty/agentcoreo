"""What every tool declares: a name, a typed input schema, and whether it reads or changes things."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional

READS = "reads"
CHANGES = "changes"


class ToolError(Exception):
    """The tool could not do what was asked. The message goes back to the model."""


@dataclass
class ToolContext:
    workspace: str
    store: Any
    conversation_id: str
    keys: Any = None
    resources: Dict[str, Any] = field(default_factory=dict)  # closed when the turn ends
    shown: Any = None  # the facts on the card the user said yes to
    delegate: Any = None  # runs a task in a helper chat and returns its answer


@dataclass
class Tool:
    name: str
    description: str
    parameters: Dict[str, Any]
    kind: str  # READS or CHANGES; CHANGES always waits for a yes
    run: Callable[[Dict[str, Any], ToolContext], str]
    asks_for: Optional[Callable[[Dict[str, Any], ToolContext], bool]] = None  # a reading tool that sometimes asks

    facts: Optional[Callable[[Dict[str, Any], ToolContext], Dict[str, Any]]] = None  # what the app itself adds to the card

    def asks(self, args: Dict[str, Any], ctx: ToolContext) -> bool:
        return self.kind == CHANGES or (self.asks_for is not None and self.asks_for(args, ctx))

    def spec(self) -> Dict[str, Any]:
        return {"name": self.name, "description": self.description, "parameters": self.parameters}


def schema(properties: Dict[str, Any], required: list) -> Dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


def inside_workspace(workspace: str, relative: str) -> str:
    """Resolve a path and refuse anything that lands outside the workspace, symlinks included."""
    root = os.path.realpath(workspace)
    target = os.path.realpath(os.path.join(root, relative))
    if target != root and not target.startswith(root + os.sep):
        raise ToolError("That path is outside the workspace folder: %s" % relative)
    return target
