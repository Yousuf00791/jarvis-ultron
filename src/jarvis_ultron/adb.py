"""Android control via ADB (stdlib subprocess; runner injectable for tests).

All device-mutating calls are gated at the actions layer (confirm risk).
"""
from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass


@dataclass
class AdbResult:
    returncode: int
    stdout: bytes
    stderr: bytes = b""


def find_adb() -> str | None:
    env = os.environ.get("ADB_PATH")
    if env and os.path.exists(env):
        return env
    found = shutil.which("adb")
    if found:
        return found
    candidate = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk", "platform-tools", "adb.exe")
    return candidate if candidate and os.path.exists(candidate) else None


class AdbClient:
    def __init__(self, adb_path: str | None = None, runner=None):
        self.adb_path = adb_path  # resolved lazily so construction never fails
        self._runner = runner

    def _run(self, args: list[str], timeout: int = 30) -> AdbResult:
        exe = self.adb_path or find_adb()
        if not exe:
            raise RuntimeError("adb not found. Install Android platform-tools or set ADB_PATH.")
        if self._runner is not None:
            return self._runner([exe, *args], timeout)
        proc = subprocess.run([exe, *args], capture_output=True, timeout=timeout)  # noqa: S603 - fixed argv, no shell
        return AdbResult(proc.returncode, proc.stdout, proc.stderr)

    def devices(self) -> list[str]:
        res = self._run(["devices"])
        out = res.stdout.decode("utf-8", errors="ignore")
        devices = []
        for line in out.splitlines()[1:]:
            parts = line.split()
            if len(parts) >= 2 and parts[1] == "device":
                devices.append(parts[0])
        return devices

    def shell(self, args: list[str]) -> str:
        res = self._run(["shell", *args])
        if res.returncode != 0:
            raise RuntimeError(f"adb shell failed: {res.stderr.decode(errors='ignore')[:200]}")
        return res.stdout.decode("utf-8", errors="ignore").strip()

    def open_app(self, package: str) -> str:
        # Resolve launcher intent for the package (confirm-gated by caller).
        return self.shell(["monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1"])

    def screencap_png(self) -> bytes:
        res = self._run(["exec-out", "screencap", "-p"])
        if res.returncode != 0 or not res.stdout.startswith(b"\x89PNG"):
            raise RuntimeError("adb screencap failed (no PNG returned).")
        return res.stdout
