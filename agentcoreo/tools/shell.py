"""Run a shell command in the workspace folder, after the user says yes."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile

from ..keys import without_keys
from .base import CHANGES, Tool, ToolError, schema

TIMEOUT_SECONDS = 300  # a stuck command is stopped; output is never shortened


CONFINED_TEXT, FULL_TEXT = "only files in the workspace", "anything you can change"


def sandbox_available():
    return sys.platform == "darwin" and shutil.which("sandbox-exec") is not None


def confined(store):
    """On unless the user switched it off in Settings."""
    return store is not None and store.get_settings().get("commands_confined", "1") != "0"


def offline(store):
    """Off unless the user switched it on in Settings."""
    return store is not None and store.get_settings().get("commands_offline", "0") == "1"


def network_line(store):
    return "no" if offline(store) and sandbox_available() else "yes"


def may_change(store):
    """The line the approval card shows, from the app's own setting, never from the model."""
    return CONFINED_TEXT if confined(store) and sandbox_available() else FULL_TEXT


def _quoted(path):
    return '"%s"' % path.replace("\\", "\\\\").replace('"', '\\"')


def system_temp():
    """macOS tools such as mktemp use this folder whatever TMPDIR says."""
    try:
        out = subprocess.run(["getconf", "DARWIN_USER_TEMP_DIR"], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None
    return os.path.realpath(out) if out else None


def _regex(text):
    return "".join(c if c.isalnum() or c in "/_-" else "\\" + c for c in text)


def profile(workspace, scratch, keep_in=True, no_network=False):
    """Everything is allowed except changing files outside the workspace, the command's own temporary folder, and new
    files directly in the system temporary folder (never inside its subfolders, which belong to other programs)."""
    rules = "(version 1)(allow default)"
    if no_network:
        rules += "(deny network-outbound (remote ip))"
    if not keep_in:
        return rules
    places = " ".join("(subpath %s)" % _quoted(os.path.realpath(p)) for p in (workspace, scratch))
    temp = system_temp()
    if temp:
        places += ' (regex #"^%s/[^/]+$")' % _regex(temp)
    return (rules + "(deny file-write*)"
            "(allow file-write* %s (literal \"/dev/null\") (literal \"/dev/tty\") (regex #\"^/dev/fd/\"))" % places)


def run_command(command, workspace, store=None):
    """Returns the exit code and the full report."""
    env, scratch = without_keys(), None
    argv = command
    keep_in, no_network = confined(store), offline(store)
    try:
        if (keep_in or no_network) and sandbox_available():
            scratch = tempfile.mkdtemp(prefix="agentcoreo-cmd-")
            env.update(TMPDIR=scratch, TMP=scratch, TEMP=scratch)
            argv = ["sandbox-exec", "-p", profile(workspace, scratch, keep_in, no_network), "/bin/sh", "-c", command]
        done = subprocess.run(argv, shell=scratch is None, cwd=workspace, env=env, capture_output=True, text=True,
                              timeout=TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        raise ToolError("The command was stopped after %d seconds." % TIMEOUT_SECONDS) from None
    finally:
        if scratch:
            shutil.rmtree(scratch, ignore_errors=True)
    out = "Exit code %d" % done.returncode
    if done.stdout:
        out += "\n--- output ---\n" + done.stdout
    if done.stderr:
        out += "\n--- errors ---\n" + done.stderr
    return done.returncode, out


def _run(args, ctx):
    command = (args.get("command") or "").strip()
    if not command:
        raise ToolError("A command is required.")
    return run_command(command, ctx.workspace, ctx.store)[1]


RUN_SHELL = Tool(
    name="run_shell",
    description="Run a shell command in the workspace folder. The user sees the exact command and is asked first.",
    parameters=schema({"command": {"type": "string"}}, ["command"]),
    kind=CHANGES,
    run=_run,
    source=lambda args, ctx: "command " + args["command"],
    facts=lambda args, ctx: {"may change": may_change(ctx.store), "may use the network": network_line(ctx.store)},
)
