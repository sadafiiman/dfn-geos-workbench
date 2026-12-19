"""SQLite storage for cases, files, and jobs."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT UNIQUE NOT NULL,
    description TEXT DEFAULT '',
    created_at  REAL NOT NULL,
    updated_at  REAL NOT NULL,
    params      TEXT DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS jobs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id    INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    stage      TEXT NOT NULL,
    backend    TEXT DEFAULT 'native',
    status     TEXT DEFAULT 'queued',   -- queued|running|done|failed|canceled
    created_at REAL NOT NULL,
    started_at REAL,
    ended_at   REAL,
    returncode INTEGER,
    log_path   TEXT,
    details    TEXT DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS artifacts (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id   INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    kind      TEXT NOT NULL,           -- input | output | report
    rel_path  TEXT NOT NULL,
    size      INTEGER DEFAULT 0,
    added_at  REAL NOT NULL,
    UNIQUE(case_id, kind, rel_path)
);
-- AI assistant (OpenRouter chat): one row per conversation, its messages and
-- the files exchanged in it.  The chat is advisory only -- it can never write
-- into the project tree (see panel/chat.py).
CREATE TABLE IF NOT EXISTS chats (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT DEFAULT 'New chat',
    agent      TEXT DEFAULT 'engineer',   -- engineer | general | <custom id>
    model      TEXT DEFAULT '',           -- '' = use the panel default
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id     INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    role        TEXT NOT NULL,            -- user | assistant
    content     TEXT DEFAULT '',
    model       TEXT DEFAULT '',          -- model that produced an answer
    attachments TEXT DEFAULT '[]',        -- JSON [{name, rel_path, size, kind}]
    artifacts   TEXT DEFAULT '[]',        -- JSON [{name, rel_path, size}]
    usage       TEXT DEFAULT '{}',        -- JSON {prompt_tokens, completion_tokens, cost}
    created_at  REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_messages_chat
    ON chat_messages(chat_id, id);
CREATE TABLE IF NOT EXISTS chat_files (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id  INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    role     TEXT NOT NULL,               -- user (upload) | agent (provided)
    name     TEXT NOT NULL,
    rel_path TEXT NOT NULL,               -- within <home>/chats/<id>/
    size     INTEGER DEFAULT 0,
    added_at REAL NOT NULL,
    UNIQUE(chat_id, rel_path)             -- a re-upload / re-provide replaces
);
-- user-defined assistants (the two built-ins live in panel/chat.py)
CREATE TABLE IF NOT EXISTS chat_agents (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL,
    instructions TEXT DEFAULT '',
    readonly     INTEGER DEFAULT 1,       -- 1 = may never touch the project tree
    created_at   REAL NOT NULL
);
"""


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(_SCHEMA)
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------------- helpers --
    def _exec(self, sql, args=()):
        with self._lock:
            cur = self._conn.execute(sql, args)
            self._conn.commit()
            return cur

    def _query(self, sql, args=()):
        with self._lock:
            return self._conn.execute(sql, args).fetchall()

    # ---------------------------------------------------------------- cases --
    def create_case(self, name: str, description: str = "",
                    params: dict | None = None) -> int:
        now = time.time()
        cur = self._exec(
            "INSERT INTO cases (name, description, created_at, updated_at, params)"
            " VALUES (?,?,?,?,?)",
            (name, description, now, now, json.dumps(params or {})))
        return cur.lastrowid

    def update_case(self, case_id: int, **fields) -> None:
        allowed = {"name", "description", "params"}
        sets, args = [], []
        for k, v in fields.items():
            if k not in allowed:
                continue
            sets.append(f"{k}=?")
            args.append(json.dumps(v) if k == "params" else v)
        sets.append("updated_at=?")
        args.append(time.time())
        args.append(case_id)
        self._exec(f"UPDATE cases SET {', '.join(sets)} WHERE id=?", args)

    def delete_case(self, case_id: int) -> None:
        self._exec("DELETE FROM cases WHERE id=?", (case_id,))

    def get_case(self, case_id: int):
        rows = self._query("SELECT * FROM cases WHERE id=?", (case_id,))
        row = rows[0] if rows else None
        if row:
            row = dict(row)
            row["params"] = json.loads(row["params"] or "{}")
        return row

    def list_cases(self):
        rows = [dict(r) for r in self._query(
            "SELECT * FROM cases ORDER BY created_at DESC")]
        for r in rows:
            r["params"] = json.loads(r["params"] or "{}")
        return rows

    # ----------------------------------------------------------------- jobs --
    def create_job(self, case_id: int, stage: str, backend: str = "native",
                   details: dict | None = None) -> int:
        cur = self._exec(
            "INSERT INTO jobs (case_id, stage, backend, status, created_at, details)"
            " VALUES (?,?,?,?,?,?)",
            (case_id, stage, backend, "queued", time.time(),
             json.dumps(details or {})))
        return cur.lastrowid

    def update_job(self, job_id: int, **fields) -> None:
        allowed = {"status", "started_at", "ended_at", "returncode",
                   "log_path", "details", "backend"}
        sets, args = [], []
        for k, v in fields.items():
            if k not in allowed:
                continue
            sets.append(f"{k}=?")
            args.append(json.dumps(v) if k == "details" else v)
        args.append(job_id)
        self._exec(f"UPDATE jobs SET {', '.join(sets)} WHERE id=?", args)

    def get_job(self, job_id: int):
        rows = self._query("SELECT * FROM jobs WHERE id=?", (job_id,))
        row = dict(rows[0]) if rows else None
        if row:
            row["details"] = json.loads(row["details"] or "{}")
        return row

    def list_jobs(self, case_id: int | None = None, limit: int = 100):
        if case_id is None:
            rows = self._query(
                "SELECT * FROM jobs ORDER BY id DESC LIMIT ?", (limit,))
        else:
            rows = self._query(
                "SELECT * FROM jobs WHERE case_id=? ORDER BY id DESC LIMIT ?",
                (case_id, limit))
        out = []
        for r in rows:
            r = dict(r)
            r["details"] = json.loads(r["details"] or "{}")
            out.append(r)
        return out

    def running_jobs(self):
        return self._query("SELECT id FROM jobs WHERE status='running'")

    # ------------------------------------------------------------ artifacts --
    def add_artifact(self, case_id: int, kind: str, rel_path: str,
                     size: int = 0) -> None:
        self._exec(
            "INSERT OR REPLACE INTO artifacts (case_id, kind, rel_path, size, added_at)"
            " VALUES (?,?,?,?,?)",
            (case_id, kind, rel_path, size, time.time()))

    def remove_artifact(self, case_id: int, kind: str, rel_path: str) -> None:
        self._exec("DELETE FROM artifacts WHERE case_id=? AND kind=? AND rel_path=?",
                   (case_id, kind, rel_path))

    def list_artifacts(self, case_id: int, kind: str | None = None):
        if kind:
            rows = self._query(
                "SELECT * FROM artifacts WHERE case_id=? AND kind=?"
                " ORDER BY rel_path", (case_id, kind))
        else:
            rows = self._query(
                "SELECT * FROM artifacts WHERE case_id=? ORDER BY rel_path",
                (case_id,))
        return [dict(r) for r in rows]

    # ---------------------------------------------------------------- chats --
    def create_chat(self, title: str = "New chat", agent: str = "engineer",
                    model: str = "") -> int:
        now = time.time()
        cur = self._exec(
            "INSERT INTO chats (title, agent, model, created_at, updated_at)"
            " VALUES (?,?,?,?,?)", (title, agent, model, now, now))
        return cur.lastrowid

    def get_chat(self, chat_id: int):
        rows = self._query("SELECT * FROM chats WHERE id=?", (chat_id,))
        return dict(rows[0]) if rows else None

    def list_chats(self, limit: int = 200):
        """Conversations, most recently touched first, with a message count."""
        rows = self._query(
            "SELECT c.*, (SELECT COUNT(*) FROM chat_messages m"
            " WHERE m.chat_id = c.id) AS message_count"
            " FROM chats c ORDER BY c.updated_at DESC LIMIT ?", (limit,))
        return [dict(r) for r in rows]

    def update_chat(self, chat_id: int, **fields) -> None:
        allowed = {"title", "agent", "model"}
        sets, args = [], []
        for k, v in fields.items():
            if k not in allowed:
                continue
            sets.append(f"{k}=?")
            args.append(v)
        sets.append("updated_at=?")
        args.append(time.time())
        args.append(chat_id)
        self._exec(f"UPDATE chats SET {', '.join(sets)} WHERE id=?", args)

    def touch_chat(self, chat_id: int) -> None:
        self._exec("UPDATE chats SET updated_at=? WHERE id=?",
                   (time.time(), chat_id))

    def delete_chat(self, chat_id: int) -> None:
        """Drop the conversation and everything that hangs off it.

        Done explicitly (not via ``ON DELETE CASCADE``) so it also works on a
        connection where ``PRAGMA foreign_keys`` was never enabled.
        """
        self._exec("DELETE FROM chat_messages WHERE chat_id=?", (chat_id,))
        self._exec("DELETE FROM chat_files WHERE chat_id=?", (chat_id,))
        self._exec("DELETE FROM chats WHERE id=?", (chat_id,))

    def add_message(self, chat_id: int, role: str, content: str = "",
                    model: str = "", attachments: list | None = None,
                    artifacts: list | None = None,
                    usage: dict | None = None) -> int:
        cur = self._exec(
            "INSERT INTO chat_messages (chat_id, role, content, model,"
            " attachments, artifacts, usage, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (chat_id, role, content, model, json.dumps(attachments or []),
             json.dumps(artifacts or []), json.dumps(usage or {}), time.time()))
        return cur.lastrowid

    @staticmethod
    def _decode_message(row) -> dict:
        row = dict(row)
        for key in ("attachments", "artifacts"):
            row[key] = json.loads(row.get(key) or "[]")
        row["usage"] = json.loads(row.get("usage") or "{}")
        return row

    def get_message(self, message_id: int):
        rows = self._query("SELECT * FROM chat_messages WHERE id=?",
                           (message_id,))
        return self._decode_message(rows[0]) if rows else None

    def list_messages(self, chat_id: int, limit: int | None = None):
        sql = "SELECT * FROM chat_messages WHERE chat_id=? ORDER BY id"
        args: tuple = (chat_id,)
        if limit:                      # keep the *latest* `limit` messages
            rows = self._query(
                "SELECT * FROM (SELECT * FROM chat_messages WHERE chat_id=?"
                " ORDER BY id DESC LIMIT ?) ORDER BY id", (chat_id, limit))
        else:
            rows = self._query(sql, args)
        return [self._decode_message(r) for r in rows]

    def update_message(self, message_id: int, **fields) -> None:
        """Patch a message in place (used while an answer is streaming)."""
        allowed = {"content", "artifacts", "usage", "model"}
        sets, args = [], []
        for k, v in fields.items():
            if k not in allowed:
                continue
            sets.append(f"{k}=?")
            args.append(json.dumps(v) if k in ("artifacts", "usage") else v)
        if not sets:
            return
        args.append(message_id)
        self._exec(f"UPDATE chat_messages SET {', '.join(sets)} WHERE id=?", args)

    def delete_message(self, message_id: int) -> None:
        self._exec("DELETE FROM chat_messages WHERE id=?", (message_id,))

    # ------------------------------------------------------------ chat files --
    def add_chat_file(self, chat_id: int, role: str, name: str, rel_path: str,
                      size: int = 0) -> None:
        self._exec(
            "INSERT OR REPLACE INTO chat_files"
            " (chat_id, role, name, rel_path, size, added_at)"
            " VALUES (?,?,?,?,?,?)",
            (chat_id, role, name, rel_path, size, time.time()))

    def get_chat_file(self, chat_id: int, rel_path: str):
        rows = self._query(
            "SELECT * FROM chat_files WHERE chat_id=? AND rel_path=?",
            (chat_id, rel_path))
        return dict(rows[0]) if rows else None

    def list_chat_files(self, chat_id: int, role: str | None = None):
        if role:
            rows = self._query(
                "SELECT * FROM chat_files WHERE chat_id=? AND role=?"
                " ORDER BY name", (chat_id, role))
        else:
            rows = self._query(
                "SELECT * FROM chat_files WHERE chat_id=? ORDER BY name",
                (chat_id,))
        return [dict(r) for r in rows]

    def remove_chat_file(self, chat_id: int, rel_path: str) -> None:
        self._exec("DELETE FROM chat_files WHERE chat_id=? AND rel_path=?",
                   (chat_id, rel_path))

    # ----------------------------------------------------------- chat agents --
    def add_agent(self, name: str, instructions: str = "",
                  readonly: bool = True) -> int:
        cur = self._exec(
            "INSERT INTO chat_agents (name, instructions, readonly, created_at)"
            " VALUES (?,?,?,?)", (name, instructions, 1 if readonly else 0,
                                  time.time()))
        return cur.lastrowid

    def get_agent(self, agent_id: int):
        rows = self._query("SELECT * FROM chat_agents WHERE id=?", (agent_id,))
        return dict(rows[0]) if rows else None

    def list_agents(self):
        return [dict(r) for r in self._query(
            "SELECT * FROM chat_agents ORDER BY name")]

    def update_agent(self, agent_id: int, **fields) -> None:
        allowed = {"name", "instructions", "readonly"}
        sets, args = [], []
        for k, v in fields.items():
            if k not in allowed:
                continue
            sets.append(f"{k}=?")
            if k == "readonly":
                args.append(1 if v else 0)
            else:
                args.append(v)
        if not sets:
            return
        args.append(agent_id)
        self._exec(f"UPDATE chat_agents SET {', '.join(sets)} WHERE id=?", args)

    def delete_agent(self, agent_id: int) -> None:
        self._exec("DELETE FROM chat_agents WHERE id=?", (agent_id,))
