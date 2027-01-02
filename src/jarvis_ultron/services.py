"""Service Registry — manages registered services with health polling.

Services are lightweight wrappers around shell commands or Python callables
that the HUD can poll for health and control (start/stop/restart). This turns
the HUD from a passive display into an active command center that can observe
and act on running systems.
"""
from __future__ import annotations

import os
import subprocess
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional


@dataclass
class ServiceSpec:
    """A single managed service."""
    name: str
    command: str                      # shell command to run the service
    interval: int = 30                # health-check interval in seconds
    risk: str = "confirm"             # safe | confirm | dangerous
    description: str = ""
    enabled: bool = True
    auto_restart: bool = False        # auto-restart if health check fails
    health_url: str = ""              # optional HTTP health endpoint (e.g. OmniRoute /v1/models)

    # Runtime state (updated by poller)
    status: str = "unknown"           # online | offline | starting | stopping | error
    last_check: Optional[float] = None
    last_output: str = ""
    pid: Optional[int] = None
    restart_count: int = 0
    error_message: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "command": self.command,
            "interval": self.interval,
            "risk": self.risk,
            "description": self.description,
            "enabled": self.enabled,
            "auto_restart": self.auto_restart,
            "health_url": self.health_url,
            "status": self.status,
            "last_check": self.last_check,
            "last_output": self.last_output,
            "pid": self.pid,
            "restart_count": self.restart_count,
            "error_message": self.error_message,
        }


class ServiceRegistry:
    """Thread-safe registry of managed services with periodic health polling."""

    def __init__(self, poll_interval: float = 10.0):
        self._services: dict[str, ServiceSpec] = {}
        self._lock = threading.RLock()
        self._poll_interval = poll_interval
        self._poller_thread: Optional[threading.Thread] = None
        self._poller_stop = threading.Event()
        self._processes: dict[str, subprocess.Popen] = {}
        # Per-service generations guard against a slow in-flight HTTP health
        # probe overwriting a start/stop/restart or a newer poll result.
        self._generations: dict[str, int] = {}
        # Monotonic timestamp of the last check, for age comparisons that
        # cannot go negative when the wall clock steps backwards.
        self._last_mono: dict[str, float] = {}

    def _bump(self, name: str) -> int:
        gen = self._generations.get(name, 0) + 1
        self._generations[name] = gen
        return gen

    # ------------------------------------------------------------------ #
    # Registration
    # ------------------------------------------------------------------ #
    def register(self, spec: ServiceSpec) -> None:
        with self._lock:
            self._services[spec.name] = spec
            self._last_mono.pop(spec.name, None)
            self._bump(spec.name)

    def unregister(self, name: str) -> bool:
        with self._lock:
            if name not in self._services:
                return False
        # Stop outside the lock: taskkill/wait can block for seconds.
        self.stop(name)
        with self._lock:
            self._services.pop(name, None)
            self._generations.pop(name, None)
            self._last_mono.pop(name, None)
            return True

    def list_services(self) -> list[dict]:
        with self._lock:
            return [s.to_dict() for s in self._services.values()]

    def get(self, name: str) -> ServiceSpec | None:
        with self._lock:
            return self._services.get(name)

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #
    def start(self, name: str) -> dict:
        """Start a service process."""
        with self._lock:
            spec = self._services.get(name)
            if spec is None:
                return {"error": f"service not found: {name}"}
            if spec.status == "online":
                return {"started": False, "name": name, "reason": "already running"}
            self._bump(name)
            if not (spec.command or "").strip():
                return {"error": f"service {name!r} has no start command configured", "name": name}

            try:
                spec.status = "starting"
                spec.last_check = time.time()
                # Output is not consumed anywhere; DEVNULL avoids the child
                # blocking when a verbose service (e.g. a dev server) fills
                # an unread pipe buffer.
                proc = subprocess.Popen(
                    spec.command,
                    shell=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                spec.pid = proc.pid
                self._processes[name] = proc
                spec.status = "online"
                spec.restart_count += 1
                spec.error_message = None
                return {"started": True, "name": name, "pid": proc.pid}
            except Exception as e:
                spec.status = "error"
                spec.error_message = str(e)
                return {"error": str(e), "name": name}

    def stop(self, name: str) -> dict:
        """Stop a service process."""
        with self._lock:
            spec = self._services.get(name)
            if spec is None:
                return {"error": f"service not found: {name}"}
            gen = self._bump(name)
            proc = self._processes.pop(name, None)
            if proc is None:
                spec.status = "offline"
                return {"stopped": False, "name": name, "reason": "not running"}
            spec.status = "stopping"

        # Kill and wait outside the lock: taskkill (timeout 10s) and
        # proc.wait (timeout 5s) must not stall list_services/poll callers.
        try:
            if os.name == "nt":
                # Kill the whole tree (cmd.exe wrapper + spawned server).
                subprocess.run(
                    ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                )
            else:
                proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        except Exception as e:
            with self._lock:
                # A newer start/stop may already own the state.
                if self._services.get(name) is spec and self._generations.get(name) == gen:
                    spec.status = "error"
                    spec.error_message = str(e)
            return {"error": str(e), "name": name}

        with self._lock:
            if self._services.get(name) is spec and self._generations.get(name) == gen:
                spec.status = "offline"
                spec.pid = None
                spec.error_message = None
        return {"stopped": True, "name": name}

    def restart(self, name: str) -> dict:
        """Restart a service (stop then start)."""
        self.stop(name)
        time.sleep(0.5)
        return self.start(name)

    # ------------------------------------------------------------------ #
    # Health polling
    # ------------------------------------------------------------------ #
    def poll_service(self, name: str) -> dict:
        """Run a single health check on a service."""
        with self._lock:
            spec = self._services.get(name)
            if spec is None:
                return {"error": f"service not found: {name}"}
            if not spec.enabled:
                return {"skipped": True, "name": name, "reason": "disabled"}

            gen = self._bump(name)
            self._last_mono[name] = time.monotonic()
            spec.last_check = time.time()
            health_url = spec.health_url

            # Process-backed services only inspect in-memory state, so that
            # path stays under the lock. External HTTP checks run below,
            # outside the lock, so a slow endpoint cannot stall listing,
            # service detail or service actions.
            if not health_url:
                # A service is "online" if its process is still alive
                proc = self._processes.get(name)
                if proc is None:
                    spec.status = "offline"
                    spec.error_message = "process not running"
                    if spec.auto_restart:
                        return self.start(name)
                    return {"status": "offline", "name": name, "error": spec.error_message}

                if proc.poll() is not None:
                    # Process has exited
                    spec.status = "offline"
                    spec.pid = None
                    del self._processes[name]
                    spec.error_message = f"process exited with code {proc.returncode}"
                    if spec.auto_restart:
                        return self.start(name)
                    return {"status": "offline", "name": name, "error": spec.error_message}

                spec.status = "online"
                return {"status": "online", "name": name}

        # HTTP health check (external services such as OmniRoute): reachable
        # with any non-5xx answer (401/403 still means the server is up).
        try:
            try:
                req = urllib.request.Request(health_url, method="GET")
                with urllib.request.urlopen(req, timeout=2) as resp:  # noqa: S310 - user-configured health URL
                    code = getattr(resp, "status", 200) or 200
            except urllib.error.HTTPError as e:
                code = e.code
        except (urllib.error.URLError, OSError, ValueError) as e:
            with self._lock:
                if self._services.get(name) is not spec:
                    return {"error": f"service not found: {name}"}
                if self._generations.get(name) != gen:
                    return {"status": spec.status, "name": name, "stale": True}
                spec.status = "offline"
                spec.error_message = f"health check failed: {e}"
                if spec.auto_restart and self._processes.get(name) is None:
                    return self.start(name)
                return {"status": "offline", "name": name, "error": spec.error_message}

        with self._lock:
            if self._services.get(name) is not spec:
                return {"error": f"service not found: {name}"}
            if self._generations.get(name) != gen:
                # A lifecycle action or newer poll happened while this probe
                # was in flight; that newer state wins.
                return {"status": spec.status, "name": name, "stale": True}
            if code < 500:
                spec.status = "online"
                spec.error_message = None
                return {"status": "online", "name": name, "http_status": code}
            spec.status = "error"
            spec.error_message = f"health check returned HTTP {code}"
            return {"status": "error", "name": name, "http_status": code}

    def poll_all(self, max_age: float = 0.0) -> dict[str, dict]:
        """Poll services.

        With ``max_age`` > 0, services checked more recently than that many
        seconds are skipped so on-demand callers reuse fresh poller results
        instead of repeating external health requests on every HUD poll.
        """
        results: dict[str, dict] = {}
        now = time.time()
        now_mono = time.monotonic()
        with self._lock:
            names: list[str] = []
            for name, spec in self._services.items():
                if max_age > 0:
                    mono = self._last_mono.get(name)
                    if mono is not None:
                        fresh = (now_mono - mono) < max_age
                    else:
                        fresh = spec.last_check is not None and 0.0 <= now - spec.last_check < max_age
                    if fresh:
                        continue
                names.append(name)
        for name in names:
            results[name] = self.poll_service(name)
        return results

    def start_poller(self) -> None:
        """Start the background poller thread."""
        if self._poller_thread is not None and self._poller_thread.is_alive():
            return
        self._poller_stop.clear()
        self._poller_thread = threading.Thread(target=self._poller_loop, daemon=True)
        self._poller_thread.start()

    def stop_poller(self) -> None:
        """Stop the background poller thread."""
        self._poller_stop.set()
        if self._poller_thread is not None:
            self._poller_thread.join(timeout=5)
            self._poller_thread = None

    def _poller_loop(self) -> None:
        while not self._poller_stop.is_set():
            try:
                self.poll_all()
            except Exception:
                # Poller errors are non-critical; log and continue
                pass
            self._poller_stop.wait(self._poll_interval)
