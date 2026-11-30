"""Start AgentCoreo: python3 -m agentcoreo --workspace ~/some/folder"""
from __future__ import annotations

import argparse
import os
import sys
import webbrowser

from .server import App, make_server
from .store import Store


def open_store(data: str) -> Store:
    """Conversations and memory, readable by this user only."""
    os.makedirs(data, mode=0o700, exist_ok=True)
    os.chmod(data, 0o700)
    path = os.path.join(data, "agentcoreo.sqlite3")
    os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
    os.chmod(path, 0o600)
    return Store(path)


def holds(outer: str, inner: str) -> bool:
    outer, inner = os.path.realpath(outer), os.path.realpath(inner)
    return os.path.commonpath([outer, inner]) == outer


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="agentcoreo", description="A local AI assistant that asks before it changes anything.")
    p.add_argument("--workspace", required=True, help="The folder AgentCoreo may read, write and run commands in.")
    p.add_argument("--data", default=os.path.expanduser("~/.agentcoreo"), help="Where conversations and memory are kept.")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true", help="Do not open the browser window.")
    args = p.parse_args(argv)
    workspace = os.path.expanduser(args.workspace)
    if not os.path.isdir(workspace):
        print("The workspace folder does not exist: %s" % workspace, file=sys.stderr)
        return 2
    data, code = os.path.expanduser(args.data), os.path.dirname(os.path.abspath(__file__))
    if holds(workspace, data) or holds(data, workspace) or holds(workspace, code):
        print("The workspace must not contain AgentCoreo itself or its data (%s). Pick another folder, for example "
              "a new empty one." % data, file=sys.stderr)
        return 2
    store = open_store(data)
    app = App(store, workspace)
    server = make_server(app, args.port)
    url = "http://127.0.0.1:%d/#key=%s" % (server.server_address[1], app.access_key)
    print("AgentCoreo is running at %s (workspace: %s). Press Ctrl+C to stop." % (url, os.path.realpath(workspace)), flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        store.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
