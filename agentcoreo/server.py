"""Local HTTP server: the web UI, a small JSON API, and a streamed reply per message (server-sent events)."""
from __future__ import annotations

import base64
import json
import mimetypes
import os
import queue
import re
import secrets
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from . import keys
from .convert import ConvertError, to_text
from .approval import ApprovalGate
from .loop import Agent
from .providers import PROVIDERS, Provider, ProviderError, build_provider
from .providers.base import safe_base_url
from .store import Store
from .tools import ToolError, tool_map
from .tools.files import put_back
from .tools.message import secret_problem
from .tools.shell import sandbox_available

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
SETTING_FIELDS = ("provider", "model", "base_url")
PING_SECONDS = 1.0
ALLOWED_HOSTS = {"127.0.0.1", "localhost"}


class App:
    """Everything the request handler needs, in one place."""

    def __init__(self, store: Store, workspace: str,
                 provider_factory: Optional[Callable[[Dict[str, str]], Provider]] = None,
                 key_store: Any = keys) -> None:
        self.store = store
        self.workspace = os.path.realpath(workspace)
        self.access_key = secrets.token_urlsafe(32)  # new at every start; only the start link carries it
        self.gate = ApprovalGate()
        self.agent = Agent(store, self.gate, tool_map(), self.workspace, key_store)
        self.keys = key_store
        self.provider_factory = provider_factory or (lambda s: build_provider(s, self.keys.get_key))
        self.running: Dict[str, threading.Event] = {}
        self.lock = threading.Lock()


# Route table: (method, pattern) -> handler name. Ids are hex.
ROUTES = [
    ("GET", r"/api/conversations", "list_conversations"),
    ("POST", r"/api/conversations", "create_conversation"),
    ("GET", r"/api/conversations/closed", "closed_conversations"),
    ("GET", r"/api/conversations/([0-9a-f]+)", "get_conversation"),
    ("POST", r"/api/conversations/([0-9a-f]+)/close", "close_conversation"),
    ("POST", r"/api/conversations/([0-9a-f]+)/reopen", "reopen_conversation"),
    ("PATCH", r"/api/conversations/([0-9a-f]+)", "rename_conversation"),
    ("POST", r"/api/conversations/([0-9a-f]+)/messages", "send_message"),
    ("POST", r"/api/conversations/([0-9a-f]+)/stop", "stop"),
    ("POST", r"/api/conversations/([0-9a-f]+)/fork", "fork"),
    ("GET", r"/api/approvals", "list_approvals"),
    ("POST", r"/api/approvals/([0-9a-f]+)", "answer_approval"),
    ("GET", r"/api/settings", "get_settings"),
    ("PUT", r"/api/settings", "put_settings"),
    ("GET", r"/api/facts", "list_facts"),
    ("GET", r"/api/documents", "list_documents"),
    ("POST", r"/api/documents", "add_document"),
    ("GET", r"/api/documents/closed", "closed_documents"),
    ("POST", r"/api/documents/([0-9a-f]+)/close", "close_document"),
    ("POST", r"/api/documents/([0-9a-f]+)/reopen", "reopen_document"),
    ("GET", r"/api/facts/history", "fact_history"),
    ("POST", r"/api/facts", "add_fact"),
    ("POST", r"/api/facts/([0-9a-f]+)/forget", "forget_fact"),
    ("GET", r"/api/files", "list_files"),
    ("POST", r"/api/files/([0-9a-f]+)/put-back", "put_back"),
    ("GET", r"/api/tasks", "list_tasks"),
    ("POST", r"/api/tasks", "add_task"),
    ("POST", r"/api/tasks/([0-9a-f]+)/close", "close_task"),
    ("GET", r"/api/skills", "list_skills"),
    ("POST", r"/api/skills", "save_skill"),
    ("POST", r"/api/skills/([0-9a-f]+)/close", "close_skill"),
    ("GET", r"/api/channels", "list_channels"),
    ("PUT", r"/api/channels", "put_channel"),
    ("GET", r"/api/goals", "list_goals"),
    ("POST", r"/api/goals", "add_goal"),
    ("POST", r"/api/goals/([0-9a-f]+)/close", "close_goal"),
    ("GET", r"/api/brief", "brief"),
    ("GET", r"/api/usage", "usage"),
    ("PUT", r"/api/prices", "put_price"),
    ("PUT", r"/api/usage-warning", "put_warning"),
    ("GET", r"/api/conversations/([0-9a-f]+)/export", "export"),
    ("GET", r"/api/backup", "backup"),
    ("GET", r"/api/search", "search"),
    ("GET", r"/health", "health"),
]


class HttpError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "AgentCoreo"
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):  # quiet by default; errors still reach the UI
            pass

        # plumbing ---------------------------------------------------------
        def _guard(self) -> None:
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
            if host not in ALLOWED_HOSTS:
                raise HttpError(403, "This server only answers on 127.0.0.1 or localhost.")
            origin = self.headers.get("Origin")
            if origin and origin != "http://" + self.headers.get("Host", ""):
                raise HttpError(403, "Requests from other sites are refused.")
            if urlparse(self.path).path.startswith("/api/"):
                given = (self.headers.get("X-AgentCoreo-Key") or "").encode("utf-8", "replace")
                if not secrets.compare_digest(given, app.access_key.encode("utf-8")):
                    raise HttpError(401, "Open AgentCoreo with the link it printed when it started.")
            if self.command in ("POST", "PUT", "PATCH"):
                if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                    raise HttpError(415, "Send JSON.")

        def _body(self) -> Dict[str, Any]:
            length = self.headers.get("Content-Length") or "0"
            if not (length.isascii() and length.isdigit()):
                raise HttpError(400, "Bad Content-Length.")
            n = int(length)
            if not n:
                return {}
            try:
                data = json.loads(self.rfile.read(n).decode("utf-8"))
                json.dumps(data, ensure_ascii=False).encode("utf-8")  # half a character cannot be stored
            except ValueError:
                raise HttpError(400, "The body is not valid JSON.") from None
            if not isinstance(data, dict):
                raise HttpError(400, "The body must be a JSON object.")
            return data

        def _json(self, status: int, payload: Any) -> None:
            data = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Connection", "close")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def _dispatch(self) -> None:
            path = urlparse(self.path).path
            # One request per connection: an unread body can never be taken for a second request.
            self.close_connection = True
            try:
                self._guard()
                for method, pattern, name in ROUTES:
                    m = re.fullmatch(pattern, path)
                    if m and method == self.command:
                        getattr(self, "h_" + name)(*m.groups())
                        return
                if self.command == "GET" and not path.startswith("/api/"):
                    self._static(path)
                    return
                raise HttpError(404, "Not found.")
            except HttpError as e:
                self._json(e.status, {"error": str(e)})
            except (BrokenPipeError, ConnectionResetError):
                raise  # the window closed: there is nobody to answer
            except Exception:
                traceback.print_exc()
                self._json(500, {"error": "That did not work. The details are in the terminal window AgentCoreo runs in."})

        do_GET = do_POST = do_PUT = do_PATCH = _dispatch

        def _static(self, path: str) -> None:
            name = "index.html" if path in ("/", "") else path.lstrip("/")
            full = os.path.realpath(os.path.join(STATIC_DIR, name))
            if not full.startswith(os.path.realpath(STATIC_DIR) + os.sep) or not os.path.isfile(full):
                raise HttpError(404, "Not found.")
            with open(full, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(full)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Connection", "close")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; "
                             "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(data)

        def _conversation(self, cid: str) -> Dict[str, Any]:
            conv = app.store.get_conversation(cid)
            if conv is None:
                raise HttpError(404, "No such conversation.")
            return conv

        def h_health(self):
            app.store.get_settings()  # the database answers
            self._json(200, {"ok": True})

        # conversations ----------------------------------------------------
        def h_list_conversations(self):
            self._json(200, app.store.list_conversations())

        def h_create_conversation(self):
            title = self._text("title") or "New chat"
            self._json(201, app.store.create_conversation(title))

        def h_closed_conversations(self):
            self._json(200, app.store.list_conversations(closed=True))

        def h_close_conversation(self, cid):
            self._conversation(cid)
            if cid in app.running:
                raise HttpError(409, "This chat is answering. Stop it first.")
            app.store.close_conversation(cid)
            self._json(200, {"ok": True})

        def h_reopen_conversation(self, cid):
            self._conversation(cid)
            app.store.reopen_conversation(cid)
            self._json(200, {"ok": True})

        def h_closed_documents(self):
            self._json(200, app.store.list_documents(closed=True))

        def h_close_document(self, did):
            if not app.store.close_document(did):
                raise HttpError(404, "No such document.")
            self._json(200, {"ok": True})

        def h_reopen_document(self, did):
            if not app.store.reopen_document(did):
                raise HttpError(404, "No such document.")
            self._json(200, {"ok": True})

        def h_get_conversation(self, cid):
            conv = self._conversation(cid)
            conv["messages"] = app.store.messages(cid)
            conv["problems"] = app.store.problems(cid)
            conv["running"] = cid in app.running
            conv["approvals"] = app.gate.pending(cid)
            self._json(200, conv)

        def h_rename_conversation(self, cid):
            self._conversation(cid)
            title = self._text("title")
            if not title:
                raise HttpError(400, "A title is required.")
            app.store.rename_conversation(cid, title)
            self._json(200, {"ok": True})

        def h_fork(self, cid):
            self._conversation(cid)
            body = self._body()
            if not isinstance(body.get("include_message", True), bool):
                raise HttpError(400, "Say include_message: true or false.")
            try:
                new = app.store.fork(cid, body.get("message_id", ""), body.get("include_message", True))
            except KeyError:
                raise HttpError(404, "No such message in this conversation.") from None
            self._json(201, new)

        def h_stop(self, cid):
            ev = app.running.get(cid)
            if ev:
                ev.set()
            self._json(200, {"stopped": bool(ev)})

        def h_send_message(self, cid):
            conv = self._conversation(cid)
            text = self._text("text")
            if not text:
                raise HttpError(400, "The message is empty.")
            try:
                provider = app.provider_factory(app.store.get_settings())
            except ProviderError as e:
                raise HttpError(400, str(e)) from None
            cancelled = threading.Event()
            with app.lock:
                if cid in app.running:
                    raise HttpError(409, "This conversation is already answering.")
                app.running[cid] = cancelled
            if conv["title"] == "New chat" and not app.store.messages(cid):
                app.store.rename_conversation(cid, " ".join(text.split())[:60])
            events: "queue.Queue[Optional[Tuple[str, Dict[str, Any]]]]" = queue.Queue()

            def work():
                try:
                    emit = lambda k, d: events.put((k, d))
                    goal = app.store.open_goal(cid)
                    if goal:
                        app.agent.run_goal(provider, goal, text, emit, cancelled)
                    else:
                        app.agent.run_turn(provider, cid, text, emit, cancelled)
                except Exception as e:  # surfaced to the UI, never swallowed
                    events.put(("error", {"message": "%s: %s" % (type(e).__name__, e)}))
                    events.put(("done", {}))
                finally:
                    with app.lock:
                        app.running.pop(cid, None)
                    events.put(None)

            threading.Thread(target=work, daemon=True).start()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            while True:
                try:
                    item = events.get(timeout=PING_SECONDS)
                    if item is None:
                        break
                    chunk = "event: %s\ndata: %s\n\n" % (item[0], json.dumps(item[1]))
                except queue.Empty:
                    chunk = ": ping\n\n"  # finds out the window closed even while a yes or no is waiting
                try:
                    self.wfile.write(chunk.encode("utf-8"))
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    cancelled.set()  # the window closed: stop the turn, nothing else runs
                    break

        # approvals --------------------------------------------------------
        def h_list_approvals(self):
            self._json(200, app.gate.pending())

        def h_answer_approval(self, aid):
            body = self._body()
            if not isinstance(body.get("approved"), bool):
                raise HttpError(400, "Say approved: true or false.")
            if not app.gate.answer(aid, body["approved"]):
                raise HttpError(404, "That request is no longer waiting.")
            self._json(200, {"ok": True})

        # settings and memory ----------------------------------------------
        def h_get_settings(self):
            s = app.store.get_settings()
            self._json(200, {
                "settings": dict({k: s.get(k, "fake" if k == "provider" else "") for k in SETTING_FIELDS},
                                 commands_confined=s.get("commands_confined", "1") != "0",
                                 commands_offline=s.get("commands_offline", "0") == "1",
                                 commands_private=s.get("commands_private", "0") == "1"),
                "sandbox": sandbox_available(),
                "providers": list(PROVIDERS),
                "keys_saved": {p: app.keys.has_key(p) for p in ("anthropic", "openai_compat")},
                "workspace": app.workspace,
            })

        def h_put_settings(self):
            body = self._body()
            for k in SETTING_FIELDS + ("api_key",):
                if body.get(k) is not None and not isinstance(body[k], str):
                    raise HttpError(400, "The %s must be text." % k.replace("_", " "))
            for switch in ("commands_confined", "commands_offline", "commands_private"):
                if switch in body and not isinstance(body[switch], bool):
                    raise HttpError(400, "Say true or false.")
            if body.get("provider") is not None and body["provider"] not in PROVIDERS:
                raise HttpError(400, "Unknown provider.")
            if body.get("base_url") and not (isinstance(body["base_url"], str) and safe_base_url(body["base_url"])):
                raise HttpError(400, "The base URL must be https, or http on this computer.")
            for switch in ("commands_confined", "commands_offline", "commands_private"):
                if switch in body:
                    app.store.set_settings({switch: "1" if body[switch] else "0"})
            app.store.set_settings({k: body[k] for k in SETTING_FIELDS if body.get(k) is not None})
            if body.get("api_key"):
                provider = body.get("provider") or app.store.get_settings().get("provider", "")
                if provider not in ("anthropic", "openai_compat"):
                    raise HttpError(400, "This provider does not use a key.")
                try:
                    app.keys.save_key(provider, body["api_key"])
                except RuntimeError as e:
                    raise HttpError(400, str(e)) from None
            self.h_get_settings()

        def h_list_documents(self):
            self._json(200, app.store.list_documents())

        def h_add_document(self):
            body = self._body()
            name, content = body.get("name"), body.get("content")
            if isinstance(name, str) and isinstance(body.get("base64"), str):
                try:
                    content = to_text(name, base64.b64decode(body["base64"], validate=True))
                except (ConvertError, ValueError) as e:
                    raise HttpError(400, str(e)) from None
            if not isinstance(name, str) or not name.strip() or not isinstance(content, str) or not content.strip():
                raise HttpError(400, "A document needs a name and some text.")
            self._json(201, app.store.add_document(name.strip(), content))

        def h_add_fact(self):
            """A fact the person types or corrects. The one it replaces is kept, marked replaced."""
            body = self._body()
            texts = {k: body.get(k) for k in ("entity", "attribute", "value_text", "unit", "basis")}
            if any(v is not None and not isinstance(v, str) for v in texts.values()):
                raise HttpError(400, "Names, text, unit and basis must be text.")
            texts = {k: (v.strip() or None) if v is not None else None for k, v in texts.items()}
            number = body.get("value_number")
            if number is not None and not (isinstance(number, (int, float)) and not isinstance(number, bool) and abs(number) <= sys.float_info.max):
                raise HttpError(400, "The number must be a number.")
            if not texts["entity"] or not texts["attribute"]:
                raise HttpError(400, "Say who or what the fact is about, and what it is.")
            if texts["value_text"] is None and number is None:
                raise HttpError(400, "Give a value: text, a number, or both.")
            self._json(201, app.store.remember(texts["entity"], texts["attribute"], texts["value_text"], number, texts["unit"], None, texts["basis"]))

        def h_fact_history(self):
            self._json(200, app.store.fact_history())

        def h_forget_fact(self, fid):
            if not app.store.forget(fid):
                raise HttpError(404, "No current fact with that id.")
            self._json(200, {"ok": True})

        def _text(self, name: str) -> str:
            value = self._body().get(name) or ""
            if not isinstance(value, str):
                raise HttpError(400, "The %s must be text." % name)
            return value.strip()

        def _texts(self, *names: str) -> Tuple[str, ...]:
            body = self._body()
            values = tuple(body.get(n).strip() if isinstance(body.get(n), str) else "" for n in names)
            if not all(values):
                raise HttpError(400, "Fill in: %s." % ", ".join(names))
            return values

        def h_list_files(self):
            self._json(200, app.store.list_files(app.workspace))

        def h_put_back(self, vid):
            version = app.store.file_version(vid, app.workspace)
            if version is None:
                raise HttpError(404, "No such file version.")
            try:
                put_back(app.store, app.workspace, version)
            except ToolError as e:
                raise HttpError(400, str(e)) from None
            self._json(200, {"ok": True})

        def h_list_tasks(self):
            self._json(200, app.store.list_tasks())

        def h_add_task(self):
            self._json(201, app.store.add_task(*self._texts("title", "prompt")))

        def h_close_task(self, tid):
            if not app.store.close_task(tid):
                raise HttpError(404, "No such task.")
            self._json(200, {"ok": True})

        def h_list_skills(self):
            self._json(200, app.store.list_skills())

        def h_save_skill(self):
            self._json(201, app.store.save_skill(*self._texts("name", "instructions")))

        def h_close_skill(self, sid):
            if not app.store.close_skill(sid):
                raise HttpError(404, "No such skill.")
            self._json(200, {"ok": True})

        def h_list_channels(self):
            self._json(200, {
                "connected": {c: app.keys.has_key(c) for c in ("slack", "telegram")},
                "telegram_chat_id": app.store.get_settings().get("telegram_chat_id", ""),
            })

        def h_put_channel(self):
            body = self._body()
            channel, secret = body.get("channel"), body.get("secret")
            if channel not in ("slack", "telegram") or not isinstance(secret, str) or not secret.strip():
                raise HttpError(400, "Choose a channel and paste its secret.")
            problem = secret_problem(channel, secret.strip())
            if problem:
                raise HttpError(400, problem)
            if channel == "telegram" and not (isinstance(body.get("chat_id"), (str, int)) and str(body["chat_id"]).strip()):
                raise HttpError(400, "Telegram also needs a chat id.")
            try:
                app.keys.save_key(channel, secret.strip())
            except RuntimeError as e:
                raise HttpError(400, str(e)) from None
            if channel == "telegram":
                app.store.set_settings({"telegram_chat_id": str(body["chat_id"]).strip()})
            self.h_list_channels()

        def h_list_goals(self):
            self._json(200, app.store.list_goals())

        def h_add_goal(self):
            self._json(201, app.store.add_goal(*self._texts("title", "check_command")))

        def h_close_goal(self, gid):
            if not app.store.finish_goal(gid, "closed"):
                raise HttpError(404, "No open goal with that id.")
            self._json(200, {"ok": True})

        def h_brief(self):
            self._json(200, {
                "waiting": app.gate.pending(),
                "goals": [g for g in app.store.list_goals() if g["status"] == "open"],
                "chats": app.store.list_conversations(),
                "facts": app.store.recall(),
            })

        def h_usage(self):
            out = app.store.usage_summary()
            out.update(prices=app.store.prices(), warning=app.store.warning())
            self._json(200, out)

        def h_put_price(self):
            body = self._body()
            number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= sys.float_info.max
            model = body.get("model")
            if not (isinstance(model, str) and model.strip() and number(body.get("input")) and number(body.get("output"))):
                raise HttpError(400, "Give the model name and its input and output prices per million tokens.")
            extra = [body.get(k) for k in ("cache_write", "cache_read")]
            if any(v is not None and not number(v) for v in extra):
                raise HttpError(400, "Cache prices must be numbers.")
            app.store.set_price(model.strip(), float(body["input"]), float(body["output"]), *extra)
            self.h_usage()

        def h_put_warning(self):
            usd = self._body().get("usd")
            if usd is not None and not (isinstance(usd, (int, float)) and not isinstance(usd, bool) and 0 < usd <= sys.float_info.max):
                raise HttpError(400, "The warning amount must be more than 0, or empty for none.")
            app.store.set_warning(usd)
            self.h_usage()

        def h_export(self, cid):
            conv = self._conversation(cid)
            lines = ["# " + conv["title"], ""]
            names = {"user": "You", "assistant": "AgentCoreo", "tool": "Step result"}
            problems = app.store.problems(cid)
            looked: list = []
            for m in app.store.messages(cid):
                when = time.strftime("%Y-%m-%d %H:%M", time.localtime(m["created_at"]))
                if m["role"] == "user":
                    looked = []
                if m["source"] and m["source"] not in looked:
                    looked.append(m["source"])
                if m["content"] or m["role"] == "tool":
                    lines += ["## %s, %s" % (names[m["role"]], when), "", m["content"] or "(nothing)", ""]
                if m["role"] == "assistant" and m["content"] and not m["tool_calls"] and looked:
                    lines += ["Looked at: " + ", ".join(looked), ""]
                for c in m["tool_calls"]:
                    lines += ["Step: %s %s" % (c["name"], json.dumps(c["arguments"], ensure_ascii=False)), ""]
                for p in (p for p in problems if p["after_message_id"] == m["id"]):
                    lines += ["Notice: " + p["message"]] + (["Unfinished answer: " + p["partial"]] if p["partial"] else []) + (
                        [p["explanation"]] if p["explanation"] else []) + [""]
            data = "\n".join(lines).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/markdown; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Connection", "close")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def h_backup(self):
            self._json(200, app.store.backup())

        def h_search(self):
            q = parse_qs(urlparse(self.path).query).get("q", [""])[0]
            self._json(200, app.store.search_messages(q))

        def h_list_facts(self):
            self._json(200, app.store.recall())

    return Handler


def make_server(app: App, port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    server.daemon_threads = True
    return server
