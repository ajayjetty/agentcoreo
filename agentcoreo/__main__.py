"""Start AgentCoreo: python3 -m agentcoreo --workspace ~/some/folder"""
from __future__ import annotations

import argparse
import os
import sys
import webbrowser

from .server import App, make_server
from .store import Store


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
    os.makedirs(args.data, exist_ok=True)
    store = Store(os.path.join(args.data, "agentcoreo.sqlite3"))
    server = make_server(App(store, workspace), args.port)
    url = "http://127.0.0.1:%d/" % server.server_address[1]
    print("AgentCoreo is running at %s (workspace: %s). Press Ctrl+C to stop." % (url, os.path.realpath(workspace)))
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
