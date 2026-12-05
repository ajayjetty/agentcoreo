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
ANY_READ, PRIVATE_READ = "any file you can read", "only the workspace and system files, not the rest of your home folder"


def sandbox_available():
    return sys.platform == "darwin" and shutil.which("sandbox-exec") is not None


def confined(store):
    """On unless the user switched it off in Settings."""
    return store is not None and store.get_settings().get("commands_confined", "1") != "0"


def offline(store):
    """Off unless the user switched it on in Settings."""
    return store is not None and store.get_settings().get("commands_offline", "0") == "1"


def private(store):
    """Off unless the user switched it on in Settings."""
    return store is not None and store.get_settings().get("commands_private", "0") == "1"


def home_folder():
    return os.path.realpath(os.path.expanduser("~"))


def read_line(store):
    return PRIVATE_READ if private(store) and sandbox_available() else ANY_READ


def card(store):
    """What every command card says, from the app's own settings, never from the model."""
    return {"may change": may_change(store), "may use the network": network_line(store), "may read": read_line(store)}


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


def profile(workspace, scratch, keep_in=True, no_network=False, no_home=False):
    """Everything is allowed except changing files outside the workspace, the command's own temporary folder, and new
    files directly in the system temporary folder (never inside its subfolders, which belong to other programs).
    With no_home, the rest of the home folder and other programs' temporary files cannot be read either."""
    rules = "(version 1)(allow default)"
    own = " ".join("(subpath %s)" % _quoted(os.path.realpath(p)) for p in (workspace, scratch))
    temp = system_temp()
    own += ' (regex #"^%s/[^/]+$")' % _regex(temp) if temp else ""  # files directly in it, as mktemp makes them
    if no_network:
        rules += "(deny network-outbound (remote ip))"
    if no_home:
        rules += "(deny file-read-data (subpath %s))" % _quoted(home_folder())
        if temp:
            rules += '(deny file-read-data (regex #"^%s/"))' % _regex(temp)
        rules += "(allow file-read-data %s)" % own  # a later rule wins
    if not keep_in:
        return rules
    return (rules + "(deny file-write*)"
            "(allow file-write* %s (literal \"/dev/null\") (literal \"/dev/tty\") (regex #\"^/dev/fd/\"))" % own)


def run_command(command, workspace, store=None):
    """Returns the exit code and the full report."""
    env, scratch = without_keys(), None
    argv = command
    keep_in, no_network, no_home = confined(store), offline(store), private(store)
    try:
        if (keep_in or no_network or no_home) and sandbox_available():
            scratch = tempfile.mkdtemp(prefix="agentcoreo-cmd-")
            env.update(TMPDIR=scratch, TMP=scratch, TEMP=scratch)
            argv = ["sandbox-exec", "-p", profile(workspace, scratch, keep_in, no_network, no_home), "/bin/sh", "-c", command]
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
    facts=lambda args, ctx: card(ctx.store),
)
