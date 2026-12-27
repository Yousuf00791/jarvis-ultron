"""Dashboard data aggregation for V18 Phase 2A.

Aggregates system health, services, jobs, reminders, and recent activity
into a single payload the HUD uses to populate live dashboard widgets.
This turns the HUD from a decorative shell into a live command center
where every widget reflects real system state.
"""
from __future__ import annotations

import threading
import time
from typing import Optional

from .actions import telemetry


class DashboardStore:
    """In-memory dashboard state with rolling recent-activity log."""

    def __init__(self, max_recent: int = 50):
        self.max_recent = max_recent
        self._recent: list[dict] = []
        self._lock = threading.RLock()
        self._last_payload: Optional[dict] = None
        self._last_payload_ts: float = 0.0
        self._cache_ttl: float = 1.0  # seconds

    # ------------------------------------------------------------------ #
    # Activity feed
    # ------------------------------------------------------------------ #
    def add_event(self, kind: str, message: str, meta: dict | None = None) -> None:
        """Append a recent-activity event (deduped identical consecutive)."""
        entry = {
            "ts": time.time(),
            "kind": kind,          # cmd | alert | sys | tool | service | job
            "message": message,
            "meta": meta or {},
        }
        with self._lock:
            if self._recent and self._recent[-1]["kind"] == kind and self._recent[-1]["message"] == message:
                self._recent[-1]["ts"] = entry["ts"]
            else:
                self._recent.append(entry)
            if len(self._recent) > self.max_recent:
                self._recent = self._recent[-self.max_recent:]
            self._last_payload = None  # invalidate cache

    def recent_events(self, limit: int = 10) -> list[dict]:
        with self._lock:
            return list(self._recent[-limit:])

    # ------------------------------------------------------------------ #
    # Full dashboard payload
    # ------------------------------------------------------------------ #
    def build_payload(self, assistant, force: bool = False) -> dict:
        """Build the complete dashboard widget payload.

        Results are cached for 1 second to avoid hammering the backend
        on every render frame.
        """
        now = time.time()
        if not force and self._last_payload and (now - self._last_payload_ts) < self._cache_ttl:
            return self._last_payload  # type: ignore[return-value]

        # --- System health ------------------------------------------------- #
        try:
            tel = telemetry()
        except Exception:
            tel = {}

        disk_used = tel.get("disk_used_gb", 0)
        disk_total = tel.get("disk_total_gb", 1)
        disk_percent = (disk_used / disk_total * 100) if disk_total > 0 else 0

        try:
            state = assistant._state_dashboard() if hasattr(assistant, "_state_dashboard") else None
        except Exception:
            state = None

        # --- Services ------------------------------------------------------ #
        try:
            services = assistant.list_services()
        except Exception:
            services = []

        service_online = sum(1 for s in services if s.get("status") == "online")
        service_offline = sum(1 for s in services if s.get("status") == "offline")
        service_error = sum(1 for s in services if s.get("status") == "error")

        # --- Jobs ---------------------------------------------------------- #
        try:
            with assistant._lock:
                jobs = assistant.memory.get_jobs()
        except Exception:
            jobs = []

        job_count = len(jobs)
        job_active = sum(1 for j in jobs if j.get("status") in ("running", "pending"))

        # --- Reminders ----------------------------------------------------- #
        try:
            with assistant._lock:
                pending = assistant.memory.pending_reminders()
        except Exception:
            pending = []

        reminder_due = sum(1 for r in pending if r.get("due", False))
        reminder_count = len(pending)

        # --- Tools --------------------------------------------------------- #
        try:
            with assistant._lock:
                reg = getattr(assistant, "registry", None)
                specs = list(reg.tools.values()) if reg is not None else []
            tool_count = len(specs)
            tool_dangerous = sum(1 for s in specs if s.risk == "dangerous")
            tool_confirm = sum(1 for s in specs if s.risk == "confirm")
        except Exception:
            tool_count = 0
            tool_dangerous = 0
            tool_confirm = 0

        # --- Mode / persona ------------------------------------------------ #
        try:
            mode = assistant.mode.value if hasattr(assistant, "mode") else "jarvis"
            persona = getattr(assistant, "persona", None)
            persona_color = getattr(persona, "color", "#5ff2ff") if persona else "#5ff2ff"
            persona_tagline = getattr(persona, "tagline", "") if persona else ""
        except Exception:
            mode = "jarvis"
            persona_color = "#5ff2ff"
            persona_tagline = ""

        # --- Link health --------------------------------------------------- #
        link_up = bool(state and state.get("activity") != "disconnected")
        link_rtt = 0  # filled by frontend telemetry

        payload = {
            "ts": now,
            "mode": mode,
            "persona_color": persona_color,
            "persona_tagline": persona_tagline,
            "health": {
                "cpu_cores": tel.get("cpu_cores", 0),
                "cpu_percent": tel.get("cpu_percent", 0),
                "memory_percent": tel.get("memory_percent", 0),
                "disk_used_gb": disk_used,
                "disk_total_gb": disk_total,
                "disk_percent": disk_percent,
                "link_up": link_up,
                "link_rtt": link_rtt,
                "uptime": getattr(assistant, "_session_start", 0),
            },
            "services": {
                "total": len(services),
                "online": service_online,
                "offline": service_offline,
                "error": service_error,
                "items": services,
            },
            "jobs": {
                "total": job_count,
                "active": job_active,
                "items": jobs[:5],  # latest 5 for widget
            },
            "reminders": {
                "total": reminder_count,
                "due": reminder_due,
                "items": pending[:5],
            },
            "tools": {
                "total": tool_count,
                "dangerous": tool_dangerous,
                "confirm": tool_confirm,
            },
            "recent": self.recent_events(10),
        }

        self._last_payload = payload
        self._last_payload_ts = now
        return payload


# Singleton shared by the HTTP handler
_dashboard = DashboardStore()


def get_dashboard() -> DashboardStore:
    return _dashboard
