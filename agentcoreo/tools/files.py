"""Read, find, write and change files inside the workspace folder. What a change replaces is kept first."""
from __future__ import annotations

import os

from ..convert import NOT_TEXT, ConvertError, to_text
from .base import CHANGES, READS, Tool, ToolContext, ToolError, inside_workspace, schema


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
    if path.lower().endswith(NOT_TEXT):
        try:
            return to_text(args["path"], data)
        except ConvertError as e:
            raise ToolError(str(e)) from None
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


def _save(store, workspace, rel, path, now, data, conversation_id):
    """The one way a file is written: what is there now is kept first."""
    if now is not None and now != data:
        store.keep_file(os.path.realpath(workspace), rel, now, conversation_id)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def _still(rel, now, ctx):
    if ctx.shown is not None and now != ctx.replaces:
        raise ToolError("%s changed after the question, so nothing was written. Read it again." % rel)


def _write(args, ctx):
    rel, content = args.get("path"), args.get("content", "")
    path, now = _there_now(args, ctx)
    _still(rel, now, ctx)
    _save(ctx.store, ctx.workspace, rel, path, now, content.encode("utf-8"), ctx.conversation_id)
    return "%s %s (%d characters)." % ("Created" if now is None else "Replaced", rel, len(content))


def _edited(args, ctx):
    """The path, the bytes there now and the bytes after the change."""
    rel, old = args["path"], args["old"].encode("utf-8")
    if not old:
        raise ToolError("The text to replace is required.")
    path, now = _there_now(args, ctx)
    if now is None:
        raise ToolError("No such file: %s" % rel)
    found = now.count(old)
    if found != 1:
        raise ToolError("That text is not in %s." % rel if not found else
                        "That text is in %s %d times. Give more of the text around it." % (rel, found))
    return path, now, now.replace(old, args["new"].encode("utf-8"))


def _edit_card(args, ctx):
    ctx.replaces = _edited(args, ctx)[1]
    return {}


def _edit(args, ctx):
    _still(args["path"], _there_now(args, ctx)[1], ctx)
    path, now, data = _edited(args, ctx)
    _save(ctx.store, ctx.workspace, args["path"], path, now, data, ctx.conversation_id)
    return "Changed %s." % args["path"]


def put_back(store, workspace, version):
    """The user's own click. What is there now is kept too, so this can be put back as well."""
    path, now = _there_now(version, ToolContext(workspace, store, version["conversation_id"]))
    _save(store, workspace, version["path"], path, now, version["content"], version["conversation_id"])


def _find(args, ctx):
    wanted = args["text"].casefold()
    if not wanted.strip():
        raise ToolError("Text to find is required.")
    root, lines, unread = os.path.realpath(ctx.workspace), [], []
    for folder, folders, names in os.walk(root):
        folders.sort()
        for name in sorted(names):
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, root)
            real = os.path.realpath(path)
            if not real.startswith(root + os.sep) or not os.path.isfile(real):
                continue  # a link that leads outside, or not a file
            try:
                with open(real, "rb") as f:
                    text = f.read().decode("utf-8")
            except UnicodeDecodeError:
                continue  # not a text file
            except OSError:
                unread.append(rel)
                continue
            lines += ["%s, line %d: %s" % (rel, i, line) for i, line in enumerate(text.splitlines(), 1) if wanted in line.casefold()]
    out = "\n".join(lines) or "No text file in the workspace contains that."
    return out + ("\nCould not be read: " + ", ".join(unread) if unread else "")


READ_FILE = Tool(
    name="read_file",
    description="Read a text, PDF or Word file, or list a folder, inside the workspace folder. Paths are relative to the workspace.",
    parameters=schema({"path": {"type": "string", "description": "Relative path. Use . for the workspace itself."}}, ["path"]),
    kind=READS,
    run=_read,
    source=lambda args, ctx: args["path"] if args["path"] != "." else "the workspace folder",
)

FIND_TEXT = Tool(
    name="find_text",
    description="Find text in all text files in the workspace folder. Gives each file, line number and line. Capitals do not matter.",
    parameters=schema({"text": {"type": "string"}}, ["text"]),
    kind=READS,
    run=_find,
    source=lambda args, ctx: "workspace files, for: " + args["text"],
)

EDIT_FILE = Tool(
    name="edit_file",
    description="Replace one piece of text in a file in the workspace folder. Better than write_file for a small change. "
                "The user sees the exact change and is asked first.",
    parameters=schema(
        {"path": {"type": "string", "description": "Relative path."},
         "old": {"type": "string", "description": "The exact text to replace. It must be in the file once."},
         "new": {"type": "string", "description": "The text to put in its place."}},
        ["path", "old", "new"],
    ),
    kind=CHANGES,
    run=_edit,
    facts=_edit_card,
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
