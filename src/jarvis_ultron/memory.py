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
            CREATE TABLE IF NOT EXISTS vectors (
                key TEXT PRIMARY KEY,
                embedding TEXT NOT NULL,
                model TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                interval_minutes INTEGER NOT NULL,
                query TEXT NOT NULL,
                last_run_at TEXT
            );
            """
        )
        self._embedder = None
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
        if self._embedder is not None:
            try:
                vec = self._embedder.embed(f"{self._norm(key)} {value.strip()}")
                self.set_embedding(self._norm(key), vec, getattr(self._embedder, "name", "embedder"))
            except Exception:
                pass

    def set_embedder(self, embedder) -> None:
        self._embedder = embedder

    def reembed_all(self, embedder) -> int:
        """Recompute every fact embedding with `embedder` (model migration)."""
        count = 0
        for key, value in self.all_facts():
            try:
                vec = embedder.embed(f"{key} {value}")
            except Exception:
                continue
            self.set_embedding(key, vec, getattr(embedder, "name", "embedder"))
            count += 1
        return count

    def set_embedding(self, key: str, vec: list[float], model: str) -> None:
        import json as _json

        self._conn.execute(
            "INSERT INTO vectors(key, embedding, model) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET embedding=excluded.embedding, model=excluded.model",
            (self._norm(key), _json.dumps([float(x) for x in vec]), model),
        )
        self._conn.commit()

    def search_semantic(self, query: str, embedder, limit: int = 5) -> list[tuple[str, str, float]]:
        """Cosine-rank facts with stored embeddings; [] when none indexed."""
        import json as _json

        from .embeddings import cosine

        try:
            qvec = embedder.embed(query)
        except Exception:
            return []
        cur = self._conn.execute("SELECT v.key, v.embedding FROM vectors v JOIN facts f ON f.key = v.key")
        scored = []
        for row in cur.fetchall():
            try:
                vec = _json.loads(row["embedding"])
            except ValueError:
                continue
            if len(vec) != len(qvec):
                continue
            scored.append((row["key"], cosine(qvec, vec)))
        scored.sort(key=lambda x: -x[1])
        out = []
        for key, score in scored[:limit]:
            val = self.recall(key)
            if val is not None:
                out.append((key, val, round(score, 3)))
        return out

    # Scheduled jobs (monitor): run a query every N minutes
    def add_job(self, name: str, interval_minutes: int, query: str) -> int:
        cur = self._conn.execute(
            "INSERT INTO jobs(name, interval_minutes, query) VALUES (?, ?, ?)",
            (name.strip(), int(interval_minutes), query.strip()),
        )
        self._conn.commit()
        return int(cur.lastrowid)

    def add_job_if_new(self, name: str, interval_minutes: int, query: str) -> bool:
        cur = self._conn.execute("SELECT 1 FROM jobs WHERE name = ? AND query = ?", (name.strip(), query.strip()))
        if cur.fetchone():
            return False
        self.add_job(name, interval_minutes, query)
        return True

    def due_jobs(self, now: datetime | None = None) -> list[dict]:
        now = now or datetime.now(timezone.utc)
        cur = self._conn.execute("SELECT id, name, interval_minutes, query, last_run_at FROM jobs ORDER BY id")
        due = []
        for r in cur.fetchall():
            last = r["last_run_at"]
            if not last:
                due.append(dict(r))
                continue
            try:
                last_dt = datetime.fromisoformat(last)
            except ValueError:
                due.append(dict(r))
                continue
            if (now - last_dt).total_seconds() >= int(r["interval_minutes"]) * 60:
                due.append(dict(r))
        return due

    def mark_job_run(self, job_id: int, when: datetime | None = None) -> None:
        when = when or datetime.now(timezone.utc)
        self._conn.execute("UPDATE jobs SET last_run_at = ? WHERE id = ?", (when.isoformat(), job_id))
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

    def relevant_context(self, query: str, embedder=None, limit: int = 3) -> str:
        """Identity facts always + top relevant (semantic, then FTS) for query."""
        picked: list[tuple[str, str]] = []
        seen: set[str] = set()
        for key in ("name", "address_name", "city"):
            val = self.recall(key)
            if val and key not in seen:
                picked.append((key, val))
                seen.add(key)
        if embedder is not None:
            try:
                for key, val, _score in self.search_semantic(query, embedder, limit=limit):
                    if key not in seen:
                        picked.append((key, val))
                        seen.add(key)
            except Exception:
                pass
        for key, val in self.search_facts(query, limit=limit):
            if key not in seen:
                picked.append((key, val))
                seen.add(key)
        if not picked:
            return ""
        return "Known facts: " + "; ".join(f"{k}: {v}" for k, v in picked) + "."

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

    def cancel_reminder(self, reminder_id: int) -> bool:
        cur = self._conn.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
        self._conn.commit()
        return cur.rowcount > 0

    def update_reminder(self, reminder_id: int, due_at: datetime) -> bool:
        cur = self._conn.execute(
            "UPDATE reminders SET due_at = ? WHERE id = ? AND done = 0",
            (due_at.isoformat(), reminder_id),
        )
        self._conn.commit()
        return cur.rowcount > 0

    # ---- Custom keybindings (stored as facts with "keybind:" prefix) ----
    KEYBIND_PREFIX = "keybind:"

    def get_keybinds(self) -> dict:
        out = {}
        for key, value in self.all_facts():
            if key.startswith(self.KEYBIND_PREFIX):
                out[key[len(self.KEYBIND_PREFIX):]] = value
        return out

    def set_keybind(self, key: str, value: str) -> None:
        key = key.strip().lower()
        if not key:
            raise ValueError("key required")
        self.remember(self.KEYBIND_PREFIX + key, value.strip())

    def delete_keybind(self, key: str) -> bool:
        return self.forget(self.KEYBIND_PREFIX + key.strip().lower())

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

    def clear_history(self) -> int:
        """Wipe the directive log. Facts and reminders are deliberately untouched."""
        cur = self._conn.execute("DELETE FROM messages")
        self._conn.commit()
        return cur.rowcount or 0

    def facts_context(self) -> str:
        facts = self.all_facts()
        if not facts:
            return ""
        return "Known facts about the user: " + "; ".join(f"{k} is {v}" for k, v in facts) + "."

    # ---- Saved directives / macros (stored as facts with "macro:" prefix) ----
    MACRO_PREFIX = "macro:"

    def add_macro(self, name: str, text: str) -> None:
        name = name.strip()
        if not name:
            raise ValueError("macro name required")
        self.remember(self.MACRO_PREFIX + name, text.strip())

    def get_macros(self) -> list[dict]:
        out = []
        for key, value in self.all_facts():
            if key.startswith(self.MACRO_PREFIX):
                out.append({"name": key[len(self.MACRO_PREFIX):], "text": value})
        return out

    def delete_macro(self, name: str) -> bool:
        return self.forget(self.MACRO_PREFIX + name.strip())

    # ---- Session snapshots (stored as facts with "session:" prefix) ----
    SESSION_PREFIX = "session:"

    def save_session(self, name: str, snapshot: dict) -> None:
        import json as _json
        name = name.strip()
        if not name:
            raise ValueError("session name required")
        self.remember(self.SESSION_PREFIX + name, _json.dumps(snapshot))

    def load_session(self, name: str) -> dict | None:
        import json as _json
        val = self.recall(self.SESSION_PREFIX + name.strip())
        if val is None:
            return None
        try:
            return _json.loads(val)
        except ValueError:
            return None

    def list_sessions(self) -> list[str]:
        out = []
        for key, _value in self.all_facts():
            if key.startswith(self.SESSION_PREFIX):
                out.append(key[len(self.SESSION_PREFIX):])
        return out

    def delete_session(self, name: str) -> bool:
        return self.forget(self.SESSION_PREFIX + name.strip())

    # ---- Option D: Job scheduler management ----

    def get_jobs(self) -> list[dict]:
        """List all scheduled jobs."""
        cur = self._conn.execute("SELECT id, name, interval_minutes, query, last_run_at FROM jobs ORDER BY id")
        return [dict(r) for r in cur.fetchall()]

    def delete_job(self, job_id: int) -> bool:
        cur = self._conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
        self._conn.commit()
        return cur.rowcount > 0

    # ---- Option D: Audit log ----
    AUDIT_PREFIX = "audit:"

    def add_audit_entry(self, actor: str, action: str, target: str, detail: str = "") -> None:
        """Append an audit trail entry (stored as a fact with audit: prefix)."""
        import json as _json
        entry = {"actor": actor, "action": action, "target": target, "detail": detail,
                 "ts": datetime.now(timezone.utc).isoformat()}
        self.remember(self.AUDIT_PREFIX + str(datetime.now(timezone.utc).timestamp()), _json.dumps(entry))

    def get_audit_log(self, limit: int = 100) -> list[dict]:
        """Return the most recent audit entries."""
        import json as _json
        entries = []
        for key, value in self.all_facts():
            if key.startswith(self.AUDIT_PREFIX):
                try:
                    entry = _json.loads(value)
                    entries.append(entry)
                except ValueError:
                    continue
        entries.sort(key=lambda e: e.get("ts", ""), reverse=True)
        return entries[:limit]
