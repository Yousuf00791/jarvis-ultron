"""Presets (OpenJarvis-inspired) + optional external agent delegation.

Native presets run on this assistant; the OpenJarvis adapter delegates to an
external command when configured (OPENJARVIS_COMMAND env, JSON list), e.g.
pointing at a clone of https://github.com/open-jarvis/OpenJarvis.

OpenCodeAdapter delegates a coding prompt to the local OpenCode CLI, which can
route its models through OmniRoute (the same local gateway used by
``--brain omniroute``).
"""
from __future__ import annotations

import glob
import json
import os
import re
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
    """Delegate a query to an external OpenJarvis install, if configured.

    Real OpenJarvis CLI (verified against the repo): entry point `jarvis`,
    subcommand `jarvis ask <query...>`. Resolution order:
    explicit command > OPENJARVIS_COMMAND (JSON list) > OPENJARVIS_PATH clone
    (.venv jarvis.exe) > `jarvis` on PATH.
    """

    def __init__(self, command: list[str] | None = None, runner=None):
        env_cmd = os.environ.get("OPENJARVIS_COMMAND", "")
        if command is None and env_cmd:
            try:
                command = json.loads(env_cmd)
            except ValueError:
                command = shlex.split(env_cmd)
        self.command = command
        self._runner = runner

    def _resolve_base(self) -> list[str] | None:
        if self.command:
            base = list(self.command)
        else:
            base = None
            root = os.environ.get("OPENJARVIS_PATH", "")
            if root:
                for cand in (os.path.join(root, ".venv", "Scripts", "jarvis.exe"),
                             os.path.join(root, ".venv", "bin", "jarvis"),
                             os.path.join(root, "Scripts", "jarvis.exe")):
                    if os.path.exists(cand):
                        base = [cand]
                        break
            if base is None and shutil.which("jarvis"):
                base = ["jarvis"]
        if base and "ask" not in base:
            base = [*base, "ask"]
        return base

    def available(self) -> bool:
        return self._resolve_base() is not None

    def ask(self, query: str, timeout: int = 300) -> str:
        cmd = self._resolve_base()
        if not cmd:
            raise RuntimeError(
                "OpenJarvis is not configured. Clone https://github.com/open-jarvis/OpenJarvis, "
                "install it (uv sync in the clone), then set OPENJARVIS_PATH to the clone or "
                "OPENJARVIS_COMMAND='[\"jarvis\",\"ask\"]'. Native presets (--preset) work without it."
            )
        argv = [*cmd, query]
        if self._runner is not None:
            proc = self._runner(argv, timeout)
        else:
            proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)  # noqa: S603 - user-configured command, no shell
        out = ((proc.stdout or "") + (proc.stderr or "")).strip()
        return out[:6000] or "(OpenJarvis returned no output)"


_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


class OpenCodeAdapter:
    """Delegate a prompt to the local OpenCode CLI.

    Resolution order for the executable: explicit command > OPENCODE_COMMAND
    (JSON list or shell string) > OPENCODE_PATH (exe or install dir) >
    ``~/.opencode/bin/opencode(.exe)`` > ``opencode`` on PATH > the Rune
    desktop's bundled ``opencode-cli.exe``. Runs use ``--standalone`` (a
    private CLI server, no desktop app needed) unless OPENCODE_NO_STANDALONE=1.
    ``OPENCODE_MODEL`` (or the ``model`` argument) is passed as ``--model``;
    leave it empty to use OpenCode's configured default model.
    """

    def __init__(self, command: list[str] | None = None, model: str | None = None,
                 runner=None, timeout: int = 300):
        if command is None:
            env_cmd = os.environ.get("OPENCODE_COMMAND", "").strip()
            if env_cmd:
                if env_cmd.startswith("["):
                    try:
                        command = json.loads(env_cmd)
                    except ValueError:
                        command = shlex.split(env_cmd)
                elif os.path.exists(env_cmd):
                    command = [env_cmd]
                else:
                    command = shlex.split(env_cmd)
        self.command = [str(c) for c in command] if command else None
        self.model = model
        self._runner = runner
        self.timeout = timeout

    def _resolve_base(self) -> list[str] | None:
        if self.command:
            return list(self.command)
        candidates: list[str] = []
        env_path = os.environ.get("OPENCODE_PATH", "").strip()
        if env_path:
            expanded = os.path.expanduser(env_path)
            if os.path.isdir(expanded):
                candidates.extend([
                    os.path.join(expanded, "opencode.exe"),
                    os.path.join(expanded, "opencode"),
                    os.path.join(expanded, "bin", "opencode.exe"),
                    os.path.join(expanded, "bin", "opencode"),
                ])
            else:
                candidates.append(expanded)
        home = os.path.expanduser("~")
        candidates.extend([
            os.path.join(home, ".opencode", "bin", "opencode.exe"),
            os.path.join(home, ".opencode", "bin", "opencode"),
        ])
        for cand in candidates:
            if cand and os.path.exists(cand):
                return [cand]
        found = shutil.which("opencode")
        if found:
            return [found]
        rune_root = os.path.join(home, "AppData", "Roaming", "rune-opencode.stable", "cli")
        for pat in ("*/opencode-cli.exe", "*/opencode-cli"):
            matches = sorted(glob.glob(os.path.join(rune_root, pat)), reverse=True)
            if matches:
                return [matches[0]]
        return None

    def available(self) -> bool:
        return self._resolve_base() is not None

    def ask(self, query: str, timeout: int | None = None) -> str:
        base = self._resolve_base()
        if not base:
            raise RuntimeError(
                "OpenCode is not configured. Install OpenCode or set OPENCODE_PATH / "
                "OPENCODE_COMMAND (e.g. '[\"opencode\"]'). Set OPENCODE_MODEL "
                "(e.g. 'omniroute/kiro/claude-sonnet-4.5') to choose a routed model."
            )
        model = self.model if self.model is not None else os.environ.get("OPENCODE_MODEL", "")
        argv = [*base, "run"]
        if os.environ.get("OPENCODE_NO_STANDALONE", "").strip() not in ("1", "true", "yes"):
            argv.append("--standalone")
        if model:
            argv += ["--model", model]
        argv.append(query)
        if self._runner is not None:
            proc = self._runner(argv, timeout or self.timeout)
        else:
            proc = subprocess.run(  # noqa: S603 - local CLI, argv list, no shell
                argv, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=timeout or self.timeout,
            )
        stdout = _ANSI_RE.sub("", proc.stdout or "").strip()
        stderr = _ANSI_RE.sub("", proc.stderr or "").strip()
        text = stdout or stderr
        if getattr(proc, "returncode", 0) not in (0, None) and not stdout:
            text = text or f"OpenCode exited with code {proc.returncode}"
        return text[:6000] or "(OpenCode returned no output)"
