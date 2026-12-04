"""Read and write files inside the workspace folder."""
from __future__ import annotations

import os

from .base import CHANGES, READS, Tool, ToolError, inside_workspace, schema


def _read(args, ctx):
    path = inside_workspace(ctx.workspace, args.get("path", "."))
    if os.path.isdir(path):
        entries = sorted(os.listdir(path))
        lines = [e + ("/" if os.path.isdir(os.path.join(path, e)) else "") for e in entries]
        return "Folder %s:\n%s" % (args.get("path", "."), "\n".join(lines) or "(empty)")
    if not os.path.exists(path):
        raise ToolError("No such file: %s" % args.get("path"))
    with open(path, "rb") as f:
        data = f.read()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise ToolError("%s is not a text file (%d bytes)." % (args.get("path"), len(data))) from None


def _there_now(args, ctx):
    """Where a write goes, and the bytes it would replace."""
    rel = args.get("path") or ""
    if not rel:
        raise ToolError("A path is required.")
    path = inside_workspace(ctx.workspace, rel)
    if os.path.isdir(path):
        raise ToolError("%s is a folder." % rel)
    if not os.path.exists(path):
        return path, None
    try:
        with open(path, "rb") as f:
            return path, f.read()
    except OSError:
        raise ToolError("%s is there and cannot be read." % rel) from None


def _card(args, ctx):
    ctx.replaces = _there_now(args, ctx)[1]
    return {"replaces": "nothing, this is a new file" if ctx.replaces is None
            else "the file that is there now (%d bytes)" % len(ctx.replaces)}


def _write(args, ctx):
    rel = args.get("path")
    path, now = _there_now(args, ctx)
    if ctx.shown is not None and now != ctx.replaces:
        raise ToolError("%s changed after the question, so nothing was written. Read it again." % rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    existed = now is not None
    with open(path, "w", encoding="utf-8") as f:
        f.write(args.get("content", ""))
    return "%s %s (%d characters)." % ("Replaced" if existed else "Created", rel, len(args.get("content", "")))


READ_FILE = Tool(
    name="read_file",
    description="Read a text file, or list a folder, inside the workspace folder. Paths are relative to the workspace.",
    parameters=schema({"path": {"type": "string", "description": "Relative path. Use . for the workspace itself."}}, ["path"]),
    kind=READS,
    run=_read,
    source=lambda args, ctx: args["path"] if args["path"] != "." else "the workspace folder",
)

WRITE_FILE = Tool(
    name="write_file",
    description="Create or replace a text file inside the workspace folder. The user is asked first.",
    parameters=schema(
        {"path": {"type": "string", "description": "Relative path."},
         "content": {"type": "string", "description": "The full new file content."}},
        ["path", "content"],
    ),
    kind=CHANGES,
    run=_write,
    facts=_card,
)
