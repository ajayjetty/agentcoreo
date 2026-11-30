"""A short-lived proxy for headless Chrome. Every connection is checked by public_address, so a page cannot reach
this computer or the private network, whatever name or redirect it uses."""
from __future__ import annotations

import socket
import socketserver
import threading
import urllib.parse

from .base import ToolError
from .web import public_address


def _pump(source, target):
    try:
        while True:
            data = source.recv(65536)
            if not data:
                break
            target.sendall(data)
    except OSError:
        pass
    finally:
        try:
            target.shutdown(socket.SHUT_WR)
        except OSError:
            pass


class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(60)
        try:
            method, target, version = self.rfile.readline(65537).decode("latin-1").split()
            headers = []
            while True:
                line = self.rfile.readline(65537)
                if line in (b"\r\n", b"\n", b""):
                    break
                headers.append(line)
            if method == "CONNECT":
                parts = urllib.parse.urlsplit("//" + target)
                port = parts.port or 443
            else:
                parts = urllib.parse.urlsplit(target)
                port = parts.port or 80
                if parts.scheme != "http":
                    raise ValueError
            upstream = socket.create_connection((public_address(parts.hostname or "", port), port), 30)
        except (ToolError, OSError, ValueError):
            try:
                self.connection.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            except OSError:
                pass
            return
        with upstream:
            upstream.settimeout(60)
            if method == "CONNECT":
                self.connection.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
            else:
                # One request per connection, so a second one cannot skip the check.
                path = urllib.parse.urlunsplit(("", "", parts.path or "/", parts.query, ""))
                kept = [h for h in headers if h.split(b":")[0].strip().lower() not in (b"connection", b"proxy-connection")]
                upstream.sendall(("%s %s HTTP/1.1\r\n" % (method, path)).encode("latin-1") + b"".join(kept) + b"Connection: close\r\n\r\n")
            # rfile may already hold bytes the client sent after its headers
            def up():
                try:
                    while True:
                        data = self.rfile.read1(65536)
                        if not data:
                            break
                        upstream.sendall(data)
                except OSError:
                    pass
            threading.Thread(target=up, daemon=True).start()
            _pump(upstream, self.connection)


class CheckingProxy(socketserver.ThreadingTCPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Handler)

    def __enter__(self):
        threading.Thread(target=self.serve_forever, daemon=True).start()
        return "http://127.0.0.1:%d" % self.server_address[1]

    def __exit__(self, *exc):
        self.shutdown()
        self.server_close()
