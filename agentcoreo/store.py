"""SQLite storage: conversations, messages, typed facts, tool runs, settings."""
from __future__ import annotations

import base64
import json
import sqlite3
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    forked_from TEXT,
    closed_at REAL
);
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id),
    seq INTEGER NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'tool')),
    content TEXT NOT NULL,
    tool_calls TEXT,
    tool_call_id TEXT,
    created_at REAL NOT NULL,
    typed INTEGER NOT NULL DEFAULT 0,
    source TEXT
);
CREATE INDEX IF NOT EXISTS messages_by_conversation ON messages(conversation_id, seq);
CREATE TABLE IF NOT EXISTS facts (
    id TEXT PRIMARY KEY,
    entity TEXT NOT NULL,
    attribute TEXT NOT NULL,
    value_text TEXT,
    value_number REAL,
    unit TEXT,
    source_conversation_id TEXT,
    created_at REAL NOT NULL,
    replaced_by TEXT,
    closed_at REAL,
    basis TEXT
);
CREATE INDEX IF NOT EXISTS facts_current ON facts(entity, attribute) WHERE replaced_by IS NULL;
CREATE TABLE IF NOT EXISTS goals (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id),
    title TEXT NOT NULL,
    check_command TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('open', 'passed', 'closed')),
    created_at REAL NOT NULL,
    finished_at REAL
);
CREATE TABLE IF NOT EXISTS skills (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    instructions TEXT NOT NULL,
    created_at REAL NOT NULL,
    closed_at REAL
);
CREATE TABLE IF NOT EXISTS saved_tasks (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    prompt TEXT NOT NULL,
    created_at REAL NOT NULL,
    closed_at REAL
);
CREATE TABLE IF NOT EXISTS tool_runs (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    tool TEXT NOT NULL,
    arguments TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('reads', 'changes')),
    decision TEXT NOT NULL CHECK (decision IN ('not_needed', 'approved', 'denied')),
    ok INTEGER NOT NULL,
    result TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS turn_problems (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id),
    after_message_id TEXT NOT NULL REFERENCES messages(id),
    kind TEXT NOT NULL CHECK (kind IN ('error', 'declined', 'cut_off')),
    message TEXT NOT NULL,
    category TEXT,
    explanation TEXT,
    partial TEXT,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS search_links (
    conversation_id TEXT NOT NULL,
    url TEXT NOT NULL,
    PRIMARY KEY (conversation_id, url)
);
CREATE TABLE IF NOT EXISTS model_usage (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    input_tokens INTEGER NOT NULL,
    cache_write_tokens INTEGER NOT NULL,
    cache_read_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    created_at REAL NOT NULL,
    seconds REAL
);
CREATE TABLE IF NOT EXISTS model_prices (
    id TEXT PRIMARY KEY,
    model TEXT NOT NULL,
    input_per_million REAL NOT NULL CHECK (input_per_million >= 0),
    output_per_million REAL NOT NULL CHECK (output_per_million >= 0),
    cache_write_per_million REAL CHECK (cache_write_per_million >= 0),
    cache_read_per_million REAL CHECK (cache_read_per_million >= 0),
    created_at REAL NOT NULL,
    replaced_by TEXT
);
CREATE TABLE IF NOT EXISTS usage_warning (
    id TEXT PRIMARY KEY,
    usd_per_chat REAL CHECK (usd_per_chat > 0),
    created_at REAL NOT NULL,
    replaced_by TEXT
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS file_versions (
    id TEXT PRIMARY KEY,
    workspace TEXT NOT NULL,
    path TEXT NOT NULL,
    content BLOB NOT NULL,
    conversation_id TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS change_log (
    id TEXT PRIMARY KEY,
    record TEXT NOT NULL,
    field TEXT NOT NULL,
    old_value TEXT,
    new_value TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at REAL NOT NULL,
    closed_at REAL
);
CREATE VIRTUAL TABLE IF NOT EXISTS passages_fts USING fts5(document_id UNINDEXED, position UNINDEXED, content);
CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(message_id UNINDEXED, conversation_id UNINDEXED, content);
CREATE TRIGGER IF NOT EXISTS messages_index AFTER INSERT ON messages BEGIN
    INSERT INTO messages_fts VALUES (new.id, new.conversation_id, new.content);
END;
INSERT INTO messages_fts SELECT id, conversation_id, content FROM messages
    WHERE id NOT IN (SELECT message_id FROM messages_fts);
"""


def fts_query(text: str) -> str:
    """Quote every word so user text is matched literally, never as FTS syntax."""
    return " ".join('"%s"' % w.replace('"', '""') for w in text.split())


def search_words(text: str) -> set:
    return {w.casefold() for w in text.split() if any(c.isalnum() for c in w)}


def _id() -> str:
    return uuid.uuid4().hex


class Store:
    """Thread-safe wrapper around one SQLite file."""

    log: Optional[Callable[[Dict[str, Any]], None]] = None  # told what happened, never what was said

    def _tell(self, event: str, conversation_id: str, **facts: Any) -> None:
        if self.log:
            self.log(dict({"time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "event": event, "chat": conversation_id}, **facts))

    def __init__(self, path: str) -> None:
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.execute("PRAGMA foreign_keys = ON")
            self._db.executescript(SCHEMA)
            columns = {r["name"] for r in self._db.execute("PRAGMA table_info(messages)")}
            if "typed" not in columns:  # older messages cannot be told apart from app text, so none are trusted
                self._db.execute("ALTER TABLE messages ADD COLUMN typed INTEGER NOT NULL DEFAULT 0")
            if "source" not in columns:  # made before 12-04: not recorded
                self._db.execute("ALTER TABLE messages ADD COLUMN source TEXT")
            for table in ("conversations", "documents"):  # made before 12-05: none closed
                if "closed_at" not in {r["name"] for r in self._db.execute("PRAGMA table_info(%s)" % table)}:
                    self._db.execute("ALTER TABLE %s ADD COLUMN closed_at REAL" % table)
            columns = {r["name"] for r in self._db.execute("PRAGMA table_info(facts)")}
            if "closed_at" not in columns:  # databases made before V2
                self._db.execute("ALTER TABLE facts ADD COLUMN closed_at REAL")
            if "basis" not in columns:  # made before 12-04: not stated
                self._db.execute("ALTER TABLE facts ADD COLUMN basis TEXT")
            columns = {r["name"] for r in self._db.execute("PRAGMA table_info(model_usage)")}
            if "seconds" not in columns:  # made before 12-04: not measured
                self._db.execute("ALTER TABLE model_usage ADD COLUMN seconds REAL")
            self._db.commit()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    # conversations -------------------------------------------------------
    def create_conversation(self, title: str = "New chat", forked_from: Optional[str] = None) -> Dict[str, Any]:
        now = time.time()
        row = {"id": _id(), "title": title, "created_at": now, "updated_at": now, "forked_from": forked_from}
        with self._lock:
            self._db.execute(
                "INSERT INTO conversations (id, title, created_at, updated_at, forked_from)"
                " VALUES (:id, :title, :created_at, :updated_at, :forked_from)", row
            )
            self._db.commit()
        return row

    def list_conversations(self, closed: bool = False) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM conversations WHERE (closed_at IS NULL) = ? ORDER BY updated_at DESC",
                                    (not closed,)).fetchall()
        return [dict(r) for r in rows]

    def _set_closed(self, table: str, record_id: str, closed: bool) -> bool:
        """Marks a row closed or open again. The row and everything in it are kept."""
        with self._lock:
            row = self._db.execute("SELECT closed_at FROM %s WHERE id = ?" % table, (record_id,)).fetchone()
            if row is None:
                return False
            self._log_change(record_id, "closed", "no" if row["closed_at"] is None else "yes", "yes" if closed else "no")
            if closed != (row["closed_at"] is not None):
                self._db.execute("UPDATE %s SET closed_at = ? WHERE id = ?" % table, (time.time() if closed else None, record_id))
            self._db.commit()
        return True

    def close_conversation(self, conversation_id: str) -> bool:
        return self._set_closed("conversations", conversation_id, True)

    def reopen_conversation(self, conversation_id: str) -> bool:
        return self._set_closed("conversations", conversation_id, False)

    def close_document(self, document_id: str) -> bool:
        return self._set_closed("documents", document_id, True)

    def reopen_document(self, document_id: str) -> bool:
        return self._set_closed("documents", document_id, False)

    def get_conversation(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._db.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        return dict(row) if row else None

    def _log_change(self, record: str, field: str, old: Optional[str], new: str) -> None:
        """The value a change replaces, kept. Called with the lock held, in the same commit as the change."""
        if old != new:
            self._db.execute("INSERT INTO change_log (id, record, field, old_value, new_value, created_at)"
                             " VALUES (?, ?, ?, ?, ?, ?)", (_id(), record, field, old, new, time.time()))

    def rename_conversation(self, conversation_id: str, title: str) -> None:
        with self._lock:
            row = self._db.execute("SELECT title FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
            if row:
                self._log_change(conversation_id, "title", row["title"], title)
            self._db.execute("UPDATE conversations SET title = ? WHERE id = ?", (title, conversation_id))
            self._db.commit()

    # messages ------------------------------------------------------------
    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        tool_calls: Optional[List[Dict[str, Any]]] = None,
        tool_call_id: Optional[str] = None,
        typed: bool = False,
        source: Optional[str] = None,
    ) -> Dict[str, Any]:
        now = time.time()
        with self._lock:
            seq = self._db.execute(
                "SELECT COALESCE(MAX(seq), 0) + 1 FROM messages WHERE conversation_id = ?", (conversation_id,)
            ).fetchone()[0]
            row = {
                "id": _id(),
                "conversation_id": conversation_id,
                "seq": seq,
                "role": role,
                "content": content,
                "tool_calls": json.dumps(tool_calls) if tool_calls else None,
                "tool_call_id": tool_call_id,
                "created_at": now,
                "typed": int(typed),
                "source": source,
            }
            self._db.execute(
                "INSERT INTO messages (id, conversation_id, seq, role, content, tool_calls, tool_call_id, created_at, typed, source)"
                " VALUES (:id, :conversation_id, :seq, :role, :content, :tool_calls,"
                " :tool_call_id, :created_at, :typed, :source)",
                row,
            )
            self._db.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conversation_id))
            self._db.commit()
        return self._decode(row)

    def messages(self, conversation_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM messages WHERE conversation_id = ? ORDER BY seq", (conversation_id,)
            ).fetchall()
        return [self._decode(dict(r)) for r in rows]

    @staticmethod
    def _decode(row: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(row)
        out["tool_calls"] = json.loads(row["tool_calls"]) if row.get("tool_calls") else []
        return out

    def add_search_links(self, conversation_id: str, urls: List[str]) -> None:
        with self._lock:
            self._db.executemany("INSERT OR IGNORE INTO search_links (conversation_id, url) VALUES (?, ?)", [(conversation_id, u) for u in urls])
            self._db.commit()

    def known_links(self, conversation_id: str) -> set:
        """Exact links the user typed, or that were the link of a search result, in this conversation."""
        with self._lock:
            typed = self._db.execute(
                "SELECT content FROM messages WHERE conversation_id = ? AND role = 'user' AND typed = 1", (conversation_id,)
            ).fetchall()
            found = self._db.execute("SELECT url FROM search_links WHERE conversation_id = ?", (conversation_id,)).fetchall()
        words = {w for r in typed for w in r["content"].split()}
        return words | {w.rstrip(".,;:!?)]}>\"'") for w in words} | {r["url"] for r in found}

    def has_outside_text(self, conversation_id: str, own_tools: List[str]) -> bool:
        """Whether this chat holds text that is not the user's own: any other tool was used, or no typed message at all."""
        marks = ",".join("?" * len(own_tools))
        with self._lock:
            typed = self._db.execute(
                "SELECT 1 FROM messages WHERE conversation_id = ? AND typed = 1 LIMIT 1", (conversation_id,)).fetchone()
            outside = self._db.execute(
                "SELECT 1 FROM messages m, json_each(m.tool_calls) c WHERE m.conversation_id = ?"
                " AND json_extract(c.value, '$.name') NOT IN (%s) LIMIT 1" % marks,
                [conversation_id] + own_tools).fetchone()
            untyped = self._db.execute(
                "SELECT 1 FROM messages WHERE conversation_id = ? AND role = 'user' AND typed = 0 LIMIT 1", (conversation_id,)).fetchone()
        return typed is None or outside is not None or untyped is not None

    def fork(self, conversation_id: str, up_to_message_id: str, include_message: bool = True) -> Dict[str, Any]:
        """Copy a conversation into a new one, ending at the given message.

        With include_message False the copy stops just before it, which is how an edit
        and resend works: the edited text is sent as a new message in the copy.
        The original conversation is never changed.
        """
        source = self.get_conversation(conversation_id)
        if source is None:
            raise KeyError(conversation_id)
        history = self.messages(conversation_id)
        cut = next((i for i, m in enumerate(history) if m["id"] == up_to_message_id), None)
        if cut is None:
            raise KeyError(up_to_message_id)
        end = cut + 1 if include_message else cut
        while include_message and end < len(history) and history[end]["role"] == "tool":
            end += 1  # the results of the steps in that message belong to it
        new = self.create_conversation(title=source["title"] + " (fork)", forked_from=conversation_id)
        copies = {}
        for m in history[:end]:
            copies[m["id"]] = self.add_message(new["id"], m["role"], m["content"], m["tool_calls"] or None, m["tool_call_id"], bool(m["typed"]), m["source"])["id"]
        for p in self.problems(conversation_id):
            if p["after_message_id"] in copies:
                self.add_problem(new["id"], copies[p["after_message_id"]], p["kind"], p["message"], p["category"],
                                 p["explanation"], p["partial"])
        return new

    def add_problem(self, conversation_id: str, after_message_id: str, kind: str, message: str,
                    category: Optional[str] = None, explanation: Optional[str] = None,
                    partial: Optional[str] = None) -> Dict[str, Any]:
        """Why an answer is missing or incomplete, kept beside the chat and never sent to the model."""
        row = {"id": _id(), "conversation_id": conversation_id, "after_message_id": after_message_id, "kind": kind,
               "message": message, "category": category, "explanation": explanation, "partial": partial,
               "created_at": time.time()}
        with self._lock:
            self._db.execute("INSERT INTO turn_problems (id, conversation_id, after_message_id, kind, message, category, explanation, partial, created_at)"
                             " VALUES (:id, :conversation_id, :after_message_id, :kind, :message,"
                             " :category, :explanation, :partial, :created_at)", row)
            self._db.commit()
        self._tell("problem", conversation_id, kind=kind)
        return row

    def problems(self, conversation_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM turn_problems WHERE conversation_id = ? ORDER BY created_at", (conversation_id,)).fetchall()
        return [dict(r) for r in rows]

    def search_messages(self, text: str) -> List[Dict[str, Any]]:
        """Messages the user or assistant wrote that contain every word, best match first."""
        query = fts_query(text)
        if not query:
            return []
        with self._lock:
            rows = self._db.execute(
                "SELECT m.id AS message_id, m.conversation_id, c.title, m.role, m.content, m.created_at"
                " FROM messages_fts f JOIN messages m ON m.id = f.message_id"
                " JOIN conversations c ON c.id = m.conversation_id AND c.closed_at IS NULL"
                " WHERE messages_fts MATCH ? AND m.role IN ('user', 'assistant') ORDER BY bm25(messages_fts), m.created_at DESC",
                (query,),
            ).fetchall()
        return [dict(r) for r in rows]

    # documents ------------------------------------------------------------
    def add_document(self, name: str, content: str) -> Dict[str, Any]:
        """Keep the whole text, and index it by paragraph."""
        row = {"id": _id(), "name": name, "content": content, "created_at": time.time()}
        paragraphs = [p for p in content.replace("\r\n", "\n").split("\n\n") if p.strip()]
        with self._lock:
            self._db.execute("INSERT INTO documents (id, name, content, created_at) VALUES (:id, :name, :content, :created_at)", row)
            self._db.executemany(
                "INSERT INTO passages_fts VALUES (?, ?, ?)", [(row["id"], i, p) for i, p in enumerate(paragraphs)]
            )
            self._db.commit()
        return {k: row[k] for k in ("id", "name", "created_at")}

    def list_documents(self, closed: bool = False) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._db.execute("SELECT id, name, created_at FROM documents WHERE (closed_at IS NULL) = ? ORDER BY created_at DESC",
                                    (not closed,)).fetchall()
        return [dict(r) for r in rows]

    def get_document(self, document_id: str) -> Optional[Dict[str, Any]]:
        """An open document; a closed one is left out until it is reopened."""
        with self._lock:
            row = self._db.execute("SELECT * FROM documents WHERE id = ? AND closed_at IS NULL", (document_id,)).fetchone()
        return dict(row) if row else None

    def search_documents(self, text: str) -> List[Dict[str, Any]]:
        """The passages with the most of the words, each with how many it has. The start of a word is enough."""
        found: Dict[int, int] = {}
        hits = []
        with self._lock:
            for word in search_words(text):
                for r in self._db.execute("SELECT f.rowid FROM passages_fts f JOIN documents d ON d.id = f.document_id"
                                          " WHERE passages_fts MATCH ? AND d.closed_at IS NULL", (fts_query(word) + "*",)):
                    found[r["rowid"]] = found.get(r["rowid"], 0) + 1
            most = max(found.values(), default=0)
            for row in sorted(k for k, n in found.items() if n == most):
                r = self._db.execute("SELECT d.id AS document_id, d.name, f.position, f.content FROM passages_fts f"
                                     " JOIN documents d ON d.id = f.document_id WHERE f.rowid = ?", (row,)).fetchone()
                hits.append(dict(r, words_found=most))
        return hits

    # files replaced -------------------------------------------------------
    def keep_file(self, workspace: str, path: str, content: bytes, conversation_id: str) -> None:
        with self._lock:
            self._db.execute("INSERT INTO file_versions (id, workspace, path, content, conversation_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                             (_id(), workspace, path, content, conversation_id, time.time()))
            self._db.commit()

    def list_files(self, workspace: str) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._db.execute("SELECT id, path, length(content) AS bytes, created_at FROM file_versions WHERE workspace = ?"
                                    " ORDER BY created_at DESC, rowid DESC", (workspace,)).fetchall()
        return [dict(r) for r in rows]

    def file_version(self, version_id: str, workspace: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._db.execute("SELECT * FROM file_versions WHERE id = ? AND workspace = ?", (version_id, workspace)).fetchone()
        return dict(row) if row else None

    # facts ---------------------------------------------------------------
    def remember(
        self,
        entity: str,
        attribute: str,
        value_text: Optional[str] = None,
        value_number: Optional[float] = None,
        unit: Optional[str] = None,
        source_conversation_id: Optional[str] = None,
        basis: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Store a fact. An older fact with the same entity and attribute is marked replaced, never deleted."""
        row = {
            "id": _id(),
            "entity": entity,
            "attribute": attribute,
            "value_text": value_text,
            "value_number": value_number,
            "unit": unit,
            "source_conversation_id": source_conversation_id,
            "created_at": time.time(),
            "replaced_by": None,
            "closed_at": None,
            "basis": basis,
        }
        with self._lock:
            self._db.execute(
                "UPDATE facts SET replaced_by = ? WHERE entity = ? AND attribute = ? AND replaced_by IS NULL",
                (row["id"], entity, attribute),
            )
            self._db.execute(
                "INSERT INTO facts (id, entity, attribute, value_text, value_number, unit, source_conversation_id, created_at, replaced_by, closed_at, basis)"
                " VALUES (:id, :entity, :attribute, :value_text, :value_number, :unit,"
                " :source_conversation_id, :created_at, :replaced_by, :closed_at, :basis)",
                row,
            )
            self._db.commit()
        return row

    def recall(self, entity: Optional[str] = None, attribute: Optional[str] = None) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM facts WHERE replaced_by IS NULL AND closed_at IS NULL"
        args: List[Any] = []
        if entity:
            sql += " AND entity = ? COLLATE NOCASE"
            args.append(entity)
        if attribute:
            sql += " AND attribute = ? COLLATE NOCASE"
            args.append(attribute)
        sql += " ORDER BY entity, attribute"
        with self._lock:
            rows = self._db.execute(sql, args).fetchall()
        return [dict(r) for r in rows]

    def forget(self, fact_id: str) -> bool:
        """Close a current fact. The row is kept."""
        with self._lock:
            n = self._db.execute(
                "UPDATE facts SET closed_at = ? WHERE id = ? AND closed_at IS NULL AND replaced_by IS NULL",
                (time.time(), fact_id),
            ).rowcount
            self._db.commit()
        return n == 1

    def fact_history(self) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM facts ORDER BY entity, attribute, created_at DESC").fetchall()
        return [dict(r) for r in rows]

    # saved tasks ----------------------------------------------------------
    def add_task(self, title: str, prompt: str) -> Dict[str, Any]:
        row = {"id": _id(), "title": title, "prompt": prompt, "created_at": time.time(), "closed_at": None}
        with self._lock:
            self._db.execute("INSERT INTO saved_tasks (id, title, prompt, created_at, closed_at)"
                             " VALUES (:id, :title, :prompt, :created_at, :closed_at)", row)
            self._db.commit()
        return row

    def list_tasks(self) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM saved_tasks WHERE closed_at IS NULL ORDER BY created_at").fetchall()
        return [dict(r) for r in rows]

    def close_task(self, task_id: str) -> bool:
        with self._lock:
            n = self._db.execute(
                "UPDATE saved_tasks SET closed_at = ? WHERE id = ? AND closed_at IS NULL", (time.time(), task_id)
            ).rowcount
            self._db.commit()
        return n == 1

    # skills ---------------------------------------------------------------
    def save_skill(self, name: str, instructions: str) -> Dict[str, Any]:
        """Save a skill. An older one with the same name is closed, never deleted."""
        row = {"id": _id(), "name": name, "instructions": instructions, "created_at": time.time(), "closed_at": None}
        with self._lock:
            self._db.execute(
                "UPDATE skills SET closed_at = ? WHERE name = ? AND closed_at IS NULL", (row["created_at"], name)
            )
            self._db.execute("INSERT INTO skills (id, name, instructions, created_at, closed_at)"
                             " VALUES (:id, :name, :instructions, :created_at, :closed_at)", row)
            self._db.commit()
        return row

    def list_skills(self) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM skills WHERE closed_at IS NULL ORDER BY name").fetchall()
        return [dict(r) for r in rows]

    def close_skill(self, skill_id: str) -> bool:
        with self._lock:
            n = self._db.execute(
                "UPDATE skills SET closed_at = ? WHERE id = ? AND closed_at IS NULL", (time.time(), skill_id)
            ).rowcount
            self._db.commit()
        return n == 1

    # goals ----------------------------------------------------------------
    def add_goal(self, title: str, check_command: str) -> Dict[str, Any]:
        row = {"id": _id(), "conversation_id": self.create_conversation(title)["id"], "title": title,
               "check_command": check_command, "status": "open", "created_at": time.time(), "finished_at": None}
        with self._lock:
            self._db.execute(
                "INSERT INTO goals (id, conversation_id, title, check_command, status, created_at, finished_at)"
                " VALUES (:id, :conversation_id, :title, :check_command, :status, :created_at, :finished_at)", row
            )
            self._db.commit()
        return row

    def list_goals(self) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM goals ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]

    def open_goal(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._db.execute(
                "SELECT * FROM goals WHERE conversation_id = ? AND status = 'open'", (conversation_id,)
            ).fetchone()
        return dict(row) if row else None

    def finish_goal(self, goal_id: str, status: str) -> bool:
        with self._lock:
            n = self._db.execute(
                "UPDATE goals SET status = ?, finished_at = ? WHERE id = ? AND status = 'open'", (status, time.time(), goal_id)
            ).rowcount
            self._db.commit()
        return n == 1

    # tool runs -----------------------------------------------------------
    def log_tool_run(
        self, conversation_id: str, tool: str, arguments: Dict[str, Any], kind: str, decision: str, ok: bool, result: str
    ) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO tool_runs (id, conversation_id, tool, arguments, kind, decision, ok, result, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (_id(), conversation_id, tool, json.dumps(arguments), kind, decision, int(ok), result, time.time()),
            )
            self._db.commit()
        self._tell("step", conversation_id, tool=tool, decision=decision, ok=ok)

    def tool_runs(self, conversation_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM tool_runs WHERE conversation_id = ? ORDER BY created_at", (conversation_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    def log_usage(self, conversation_id: str, provider: str, model: str, usage: Dict[str, Any],
                  seconds: Optional[float] = None) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO model_usage (id, conversation_id, provider, model, input_tokens, cache_write_tokens, cache_read_tokens, output_tokens, created_at, seconds)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (_id(), conversation_id, provider, model, usage.get("input_tokens", 0),
                 usage.get("cache_creation_input_tokens", 0), usage.get("cache_read_input_tokens", 0),
                 usage.get("output_tokens", 0), time.time(), seconds),
            )
            self._db.commit()
        self._tell("model_call", conversation_id, service=provider, model=model, seconds=seconds,
                   input_tokens=usage.get("input_tokens", 0), output_tokens=usage.get("output_tokens", 0))

    def usage(self) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM model_usage ORDER BY created_at").fetchall()
        return [dict(r) for r in rows]

    def set_price(self, model: str, input_pm: float, output_pm: float,
                  cache_write_pm: Optional[float] = None, cache_read_pm: Optional[float] = None) -> None:
        """Prices are the user's own figures. A change keeps the old row, marked replaced."""
        row = (_id(), model, input_pm, output_pm, cache_write_pm, cache_read_pm, time.time(), None)
        with self._lock:
            self._db.execute("UPDATE model_prices SET replaced_by = ? WHERE model = ? AND replaced_by IS NULL", (row[0], model))
            self._db.execute("INSERT INTO model_prices (id, model, input_per_million, output_per_million, cache_write_per_million, cache_read_per_million, created_at, replaced_by)"
                             " VALUES (?, ?, ?, ?, ?, ?, ?, ?)", row)
            self._db.commit()

    def prices(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM model_prices WHERE replaced_by IS NULL").fetchall()
        return {r["model"]: dict(r) for r in rows}

    def set_warning(self, usd: Optional[float]) -> None:
        rid = _id()
        with self._lock:
            self._db.execute("UPDATE usage_warning SET replaced_by = ? WHERE replaced_by IS NULL", (rid,))
            self._db.execute("INSERT INTO usage_warning (id, usd_per_chat, created_at, replaced_by) VALUES (?, ?, ?, NULL)", (rid, usd, time.time()))
            self._db.commit()

    def warning(self) -> Optional[float]:
        with self._lock:
            row = self._db.execute("SELECT usd_per_chat FROM usage_warning WHERE replaced_by IS NULL").fetchone()
        return row["usd_per_chat"] if row else None

    @staticmethod
    def _usd(p: Optional[Dict[str, Any]], i: int, cw: int, cr: int, o: int) -> Optional[float]:
        if not p:
            return None
        write = p["cache_write_per_million"] if p["cache_write_per_million"] is not None else p["input_per_million"]
        read = p["cache_read_per_million"] if p["cache_read_per_million"] is not None else p["input_per_million"]
        return (i * p["input_per_million"] + cw * write + cr * read + o * p["output_per_million"]) / 1e6

    def last_calls(self) -> List[Dict[str, Any]]:
        """Every measured model call, newest first, with its cost where the user entered a price."""
        prices = self.prices()
        return [dict(u, usd=self._usd(prices.get(u["model"]), u["input_tokens"], u["cache_write_tokens"], u["cache_read_tokens"],
                                      u["output_tokens"])) for u in reversed(self.usage())]

    def usage_summary(self, conversation_id: Optional[str] = None) -> Dict[str, Any]:
        """Tokens always. Dollars only when every model used has a price the user entered."""
        sql = ("SELECT conversation_id, model, SUM(input_tokens) i, SUM(cache_write_tokens) cw, SUM(cache_read_tokens) cr,"
               " SUM(output_tokens) o FROM model_usage%s GROUP BY conversation_id, model")
        args = (conversation_id,) if conversation_id else ()
        with self._lock:
            rows = self._db.execute(sql % (" WHERE conversation_id = ?" if conversation_id else ""), args).fetchall()
        prices = self.prices()
        chats: Dict[str, Dict[str, Any]] = {}
        total = {"input_tokens": 0, "output_tokens": 0, "usd": 0.0}
        for r in rows:
            c = chats.setdefault(r["conversation_id"], {"input_tokens": 0, "output_tokens": 0, "usd": 0.0})
            usd = self._usd(prices.get(r["model"]), r["i"], r["cw"], r["cr"], r["o"])
            for bucket in (c, total):
                bucket["input_tokens"] += r["i"] + r["cw"] + r["cr"]
                bucket["output_tokens"] += r["o"]
                bucket["usd"] = None if usd is None or bucket["usd"] is None else bucket["usd"] + usd
        return {"chats": chats, "total": total}

    def backup(self) -> Dict[str, Any]:
        """Every table, as stored, with file contents as base64. Keys are never in the database, so none are here."""
        plain = lambda r: {k: base64.b64encode(r[k]).decode("ascii") if isinstance(r[k], bytes) else r[k] for k in r.keys()}
        with self._lock:
            names = [r["name"] for r in self._db.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' AND sql NOT LIKE 'CREATE VIRTUAL%'"
                " AND name NOT LIKE '%_fts%'")]
            return {n: [plain(r) for r in self._db.execute('SELECT * FROM "%s"' % n)] for n in names}

    # settings ------------------------------------------------------------
    def get_settings(self) -> Dict[str, str]:
        with self._lock:
            rows = self._db.execute("SELECT key, value FROM settings").fetchall()
        return {r["key"]: r["value"] for r in rows}

    def set_settings(self, values: Dict[str, str]) -> None:
        with self._lock:
            for k, v in values.items():
                row = self._db.execute("SELECT value FROM settings WHERE key = ?", (k,)).fetchone()
                self._log_change("settings", k, row["value"] if row else None, str(v))
                self._db.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (k, str(v)),
                )
            self._db.commit()
