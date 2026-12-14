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
            """
        )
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
        self._conn.commit()
        return cur.rowcount > 0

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
