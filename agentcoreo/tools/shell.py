"""Run a shell command in the workspace folder, after the user says yes."""
from __future__ import annotations

import subprocess

from ..keys import without_keys
from .base import CHANGES, Tool, ToolError, schema

TIMEOUT_SECONDS = 300  # a stuck command is stopped; output is never shortened


def run_command(command, workspace):
    """Returns the exit code and the full report."""
    try:
        done = subprocess.run(
            command, shell=True, cwd=workspace, env=without_keys(), capture_output=True, text=True, timeout=TIMEOUT_SECONDS
        )
    except subprocess.TimeoutExpired:
        raise ToolError("The command was stopped after %d seconds." % TIMEOUT_SECONDS) from None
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
    return run_command(command, ctx.workspace)[1]


RUN_SHELL = Tool(
    name="run_shell",
    description="Run a shell command in the workspace folder. The user sees the exact command and is asked first.",
    parameters=schema({"command": {"type": "string"}}, ["command"]),
    kind=CHANGES,
    run=_run,
)
