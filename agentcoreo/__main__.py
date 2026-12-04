"""Start AgentCoreo: python3 -m agentcoreo --workspace ~/some/folder"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
import webbrowser

from .server import App, make_server
from .store import Store


def open_store(data: str) -> Store:
    """Conversations and memory, readable by this user only. A folder that holds other things keeps its own access."""
    path = os.path.join(data, "agentcoreo.sqlite3")
    os.makedirs(data, mode=0o700, exist_ok=True)
    if not os.listdir(data) or os.path.exists(path):
        os.chmod(data, 0o700)
    os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
    os.chmod(path, 0o600)
    return Store(path)


def holds(outer: str, inner: str) -> bool:
    """Compares the folders themselves, so another spelling or route to the same folder counts."""
    path = os.path.realpath(inner)
    while True:
        if os.path.exists(path) and os.path.samefile(path, outer):
            return True
        parent = os.path.dirname(path)
        if parent == path:
            return False
        path = parent


def open_window(url: str, data: str) -> str:
    """Open the start link through a private file: a command line can be read by other programs."""
    path = os.path.join(data, "open.html")
    if os.path.lexists(path):
        os.unlink(path)
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
        f.write("<!doctype html><meta name=referrer content=no-referrer><script>location.replace(%s)</script>" % json.dumps(url))
    webbrowser.open("file://" + urllib.parse.quote(path))
    return path


def print_log(line: dict) -> None:
    print(json.dumps(line), flush=True)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="agentcoreo", description="A local AI assistant that asks before it changes anything.")
    p.add_argument("--workspace", required=True, help="The folder AgentCoreo may read, write and run commands in.")
    p.add_argument("--data", default=os.path.expanduser("~/.agentcoreo"), help="Where conversations and memory are kept.")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true", help="Do not open the browser window.")
    p.add_argument("--log", action="store_true", help="Print one line of JSON per model call, step and problem. Never what was said.")
    args = p.parse_args(argv)
    workspace = os.path.expanduser(args.workspace)
    if not os.path.isdir(workspace):
        print("The workspace folder does not exist: %s" % workspace, file=sys.stderr)
        return 2
    data, code = os.path.expanduser(args.data), os.path.dirname(os.path.abspath(__file__))
    if holds(workspace, data) or (os.path.isdir(data) and holds(data, workspace)) or holds(workspace, code) or holds(code, workspace):
        print("The workspace must not contain AgentCoreo itself or its data (%s). Pick another folder, for example "
              "a new empty one." % data, file=sys.stderr)
        return 2
    store = open_store(data)
    store.log = print_log if args.log else None
    app = App(store, workspace)
    server = make_server(app, args.port)
    url = "http://127.0.0.1:%d/#key=%s" % (server.server_address[1], app.access_key)
    print("AgentCoreo is running at %s (workspace: %s). Press Ctrl+C to stop." % (url, os.path.realpath(workspace)), flush=True)
    opener = None
    if not args.no_browser:
        opener = open_window(url, os.path.abspath(data))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if opener and os.path.exists(opener):
            os.unlink(opener)
        server.server_close()
        store.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
