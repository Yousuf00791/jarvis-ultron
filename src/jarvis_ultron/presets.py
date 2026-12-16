"""Presets (OpenJarvis-inspired) + optional external OpenJarvis delegation.

Native presets run on this assistant; the OpenJarvis adapter delegates to an
external command when configured (OPENJARVIS_COMMAND env, JSON list), e.g.
pointing at a clone of https://github.com/open-jarvis/OpenJarvis.
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess

PRESETS = ("morning-digest", "deep-research", "code-assistant", "scheduled-monitor")


def run_code_assistant(ctx) -> str:
    from .actions import _list_files, _read_file

    listing = _list_files(ctx, "")[:3000]
    try:
        readme = _read_file(ctx, "README.md")[:3000]
    except Exception:
        readme = "(no README.md)"
    system = "You are a code assistant. Summarize this codebase: purpose, layout, entry points, how to run it."
    user = f"Files:\n{listing}\n\nREADME.md:\n{readme}"
    from .brain import MockBrain
    from .modes import Mode

    return (ctx.brain or MockBrain()).complete(system, user, Mode.JARVIS)


def run_preset(name: str, assistant, query: str = "") -> str:
    if name == "morning-digest":
        return assistant.handle("give me a morning brief", speak=False)
    if name == "deep-research":
        if not query:
            raise ValueError("deep-research preset needs --preset-query")
        return assistant.handle(f"research {query}", speak=False)
    if name == "code-assistant":
        return assistant.registry.call("code_assistant", {}).output
    if name == "scheduled-monitor":
        return assistant.check_jobs(speak=False) or "No jobs due."
    raise ValueError(f"Unknown preset {name!r}. Known: {', '.join(PRESETS)}")


class OpenJarvisAdapter:
    """Delegate a query to an external OpenJarvis install, if configured."""

    def __init__(self, command: list[str] | None = None, runner=None):
        env_cmd = os.environ.get("OPENJARVIS_COMMAND", "")
        if command is None and env_cmd:
            try:
                command = json.loads(env_cmd)
            except ValueError:
                command = shlex.split(env_cmd)
        self.command = command
        self._runner = runner

    def available(self) -> bool:
        if self.command:
            return True
        return shutil.which("openjarvis") is not None

    def ask(self, query: str, timeout: int = 300) -> str:
        cmd = list(self.command) if self.command else (["openjarvis"] if shutil.which("openjarvis") else None)
        if not cmd:
            raise RuntimeError(
                "OpenJarvis is not configured. Clone https://github.com/open-jarvis/OpenJarvis, "
                "install it, and set OPENJARVIS_COMMAND='[\"openjarvis\",\"ask\"]' (JSON list). "
                "Native presets (--preset) work without it."
            )
        argv = [*cmd, query]
        if self._runner is not None:
            proc = self._runner(argv, timeout)
        else:
            proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)  # noqa: S603 - user-configured command, no shell
        out = ((proc.stdout or "") + (proc.stderr or "")).strip()
        return out[:6000] or "(OpenJarvis returned no output)"
