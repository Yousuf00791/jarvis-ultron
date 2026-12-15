from __future__ import annotations

import sqlite3
from datetime import datetime, timezone


class MemoryStore:
    """SQLite memory: named facts + conversation log. ':memory:' for tests."""

    def __init__(self, path: str = ":memory:"):
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS facts (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                mode TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS triples (
                subject TEXT NOT NULL,
                predicate TEXT NOT NULL,
                object TEXT NOT NULL,
                PRIMARY KEY (subject, predicate, object)
            );
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                due_at TEXT NOT NULL,
                done INTEGER NOT NULL DEFAULT 0
            );
            """
        )
        try:
            self._conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS facts_fts USING fts5(key, value)")
            self._fts = True
        except sqlite3.OperationalError:
            self._fts = False
        self._conn.commit()

    @staticmethod
    def _norm(key: str) -> str:
        return key.strip().lower()

    def remember(self, key: str, value: str) -> None:
        self._conn.execute(
            "INSERT INTO facts(key, value, created_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, created_at=excluded.created_at",
            (self._norm(key), value.strip(), datetime.now(timezone.utc).isoformat()),
        )
        if self._fts:
            self._conn.execute("DELETE FROM facts_fts WHERE key = ?", (self._norm(key),))
            self._conn.execute("INSERT INTO facts_fts(key, value) VALUES (?, ?)", (self._norm(key), value.strip()))
        self._conn.commit()

    def recall(self, key: str) -> str | None:
        cur = self._conn.execute("SELECT value FROM facts WHERE key = ?", (self._norm(key),))
        row = cur.fetchone()
        return row["value"] if row else None

    def all_facts(self) -> list[tuple[str, str]]:
        cur = self._conn.execute("SELECT key, value FROM facts ORDER BY key")
        return [(r["key"], r["value"]) for r in cur.fetchall()]

    def forget(self, key: str) -> bool:
        cur = self._conn.execute("DELETE FROM facts WHERE key = ?", (self._norm(key),))
        if self._fts:
            self._conn.execute("DELETE FROM facts_fts WHERE key = ?", (self._norm(key),))
        self._conn.commit()
        return cur.rowcount > 0

    def search_facts(self, query: str, limit: int = 5) -> list[tuple[str, str]]:
        """FTS5 ranked search over facts; LIKE fallback if FTS unavailable."""
        terms = [t for t in "".join(c if c.isalnum() or c.isspace() else " " for c in query.lower()).split() if len(t) > 1]
        if self._fts and terms:
            match = " OR ".join(f'"{t}"' for t in terms)
            try:
                cur = self._conn.execute(
                    "SELECT key, value FROM facts_fts WHERE facts_fts MATCH ? ORDER BY rank LIMIT ?",
                    (match, limit),
                )
                rows = [(r["key"], r["value"]) for r in cur.fetchall()]
                if rows:
                    return rows
            except sqlite3.OperationalError:
                pass
        like = f"%{query.strip()}%"
        cur = self._conn.execute(
            "SELECT key, value FROM facts WHERE key LIKE ? OR value LIKE ? LIMIT ?", (like, like, limit)
        )
        return [(r["key"], r["value"]) for r in cur.fetchall()]

    # Knowledge triples: (subject, predicate, object)
    def add_triple(self, subject: str, predicate: str, object_: str) -> None:
        self._conn.execute(
            "INSERT OR IGNORE INTO triples(subject, predicate, object) VALUES (?, ?, ?)",
            (subject.strip().lower(), predicate.strip().lower(), object_.strip()),
        )
        self._conn.commit()

    def triples_for(self, subject: str) -> list[tuple[str, str]]:
        cur = self._conn.execute(
            "SELECT predicate, object FROM triples WHERE subject = ? ORDER BY predicate", (subject.strip().lower(),)
        )
        return [(r["predicate"], r["object"]) for r in cur.fetchall()]

    # Reminders / timers
    def add_reminder(self, text: str, due_at: datetime) -> int:
        cur = self._conn.execute(
            "INSERT INTO reminders(text, due_at) VALUES (?, ?)", (text.strip(), due_at.isoformat())
        )
        self._conn.commit()
        return int(cur.lastrowid)

    def due_reminders(self, now: datetime | None = None) -> list[dict]:
        now = now or datetime.now(timezone.utc)
        cur = self._conn.execute(
            "SELECT id, text, due_at FROM reminders WHERE done = 0 AND due_at <= ? ORDER BY due_at",
            (now.isoformat(),),
        )
        return [dict(r) for r in cur.fetchall()]

    def pending_reminders(self) -> list[dict]:
        cur = self._conn.execute("SELECT id, text, due_at FROM reminders WHERE done = 0 ORDER BY due_at")
        return [dict(r) for r in cur.fetchall()]

    def complete_reminder(self, reminder_id: int) -> None:
        self._conn.execute("UPDATE reminders SET done = 1 WHERE id = ?", (reminder_id,))
        self._conn.commit()

    def log(self, role: str, content: str, mode: str) -> None:
        self._conn.execute(
            "INSERT INTO messages(role, content, mode, created_at) VALUES (?, ?, ?, ?)",
            (role, content, mode, datetime.now(timezone.utc).isoformat()),
        )
        self._conn.commit()

    def history(self, limit: int = 20) -> list[dict]:
        cur = self._conn.execute(
            "SELECT role, content, mode, created_at FROM messages ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in reversed(cur.fetchall())]

    def facts_context(self) -> str:
        facts = self.all_facts()
        if not facts:
            return ""
        return "Known facts about the user: " + "; ".join(f"{k} is {v}" for k, v in facts) + "."
