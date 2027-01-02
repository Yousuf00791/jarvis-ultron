"""Tool registry + approval gate — the 'hands', safety-first.

Risk levels: safe (read-only/local) | confirm (side effect, reversible) |
dangerous (destructive/external send). Gate policy by persona:
  JARVIS  - confirm+dangerous need explicit approval ('approve' next turn)
  FRIDAY  - confirm auto if --allow-actions; dangerous always needs approval
  ULTRON  - all auto if --allow-actions; otherwise approval needed
Without --allow-actions, confirm/dangerous always need a spoken 'approve'.
"""
from __future__ import annotations

import base64
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .modes import Mode, Persona
from .tools import ToolResult, weather as weather_fn, web_search as web_search_fn

RISK_ORDER = {"safe": 0, "confirm": 1, "dangerous": 2}


@dataclass
class ToolSpec:
    name: str
    risk: str
    func: Callable[..., str]
    description: str = ""


@dataclass
class ToolContext:
    settings: object = None
    memory: object = None
    google: object = None
    adb: object = None
    brain: object = None
    embedder: object = None
    workspace: str = ""
    command_runner: object = None
    browser_session: object = None
    browser_factory: object = None
    launch_app: Callable[[str], str] | None = None
    open_url_fn: Callable[[str], bool] | None = None
    clipboard_set: Callable[[str], None] | None = None
    clipboard_get: Callable[[], str] | None = None
    media_key_fn: Callable[[str], None] | None = None
    screenshot_fn: Callable[[str], str] | None = None
    opener: object = None  # injectable urllib opener for web/weather tests


def gate_allows(risk: str, persona: Persona, allow_actions: bool, approved: bool = False) -> bool:
    if approved or risk == "safe":
        return True
    if not allow_actions:
        return False
    if persona.mode is Mode.FRIDAY and risk == "dangerous":
        return False
    return True


class ToolRegistry:
    def __init__(self, ctx: ToolContext):
        self.ctx = ctx
        self.tools: dict[str, ToolSpec] = {}

    def register(self, name: str, risk: str, func, description: str = ""):
        self.tools[name] = ToolSpec(name, risk, func, description)

    def call(self, name: str, args: dict) -> ToolResult:
        spec = self.tools.get(name)
        if spec is None:
            return ToolResult(name, f"Unknown tool: {name}")
        try:
            return ToolResult(name, str(spec.func(**args)))
        except Exception as e:  # tools report errors, never crash the assistant
            return ToolResult(name, f"Tool {name} failed: {e}")


# --- default tool implementations -------------------------------------------

_APP_MAP = {
    "notepad": "notepad.exe", "calculator": "calc.exe", "calc": "calc.exe",
    "paint": "mspaint.exe", "explorer": "explorer.exe", "terminal": "wt.exe",
    "vscode": "code", "code": "code", "spotify": "spotify", "chrome": "chrome",
    "firefox": "firefox", "edge": "msedge",
}


def _default_launch(app: str) -> str:
    exe = _APP_MAP.get(app.lower(), app)
    resolved = exe if os.path.isabs(exe) else shutil.which(exe)
    if not resolved:
        # Windows .exe names resolve via startfile/search path without which()
        if sys.platform.startswith("win") and exe.lower().endswith(".exe"):
            resolved = exe
        else:
            return f"I don't know how to open '{app}' on this system."
    if sys.platform.startswith("win") and resolved.lower().endswith(".exe"):
        os.startfile(resolved)  # noqa: S606 - fixed app map / which()-resolved path
    else:
        subprocess.Popen([resolved])  # noqa: S603 - argv list, no shell
    return f"Opening {app}."


def _default_clipboard_set(text: str) -> None:
    try:
        import pyperclip  # type: ignore

        pyperclip.copy(text)
        return
    except ImportError:
        pass
    import tkinter

    root = tkinter.Tk()
    root.withdraw()
    root.clipboard_clear()
    root.clipboard_append(text)
    root.update()
    root.destroy()


def _default_clipboard_get() -> str:
    try:
        import pyperclip  # type: ignore

        return str(pyperclip.paste())
    except ImportError:
        pass
    import tkinter

    root = tkinter.Tk()
    root.withdraw()
    try:
        return str(root.clipboard_get())
    finally:
        root.destroy()


_MEDIA_VK = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1, "stop": 0xB2,
             "mute": 0xAD, "volume_up": 0xAF, "volume_down": 0xAE}


def _temp_png(prefix: str) -> str:
    """Unique temp path per call so concurrent screenshots never collide."""
    import tempfile
    import uuid

    return os.path.join(tempfile.gettempdir(), f"{prefix}_{uuid.uuid4().hex[:12]}.png")


def _default_media_key(key: str) -> None:
    if not sys.platform.startswith("win"):
        raise RuntimeError("media keys are Windows-only in this build")
    import ctypes

    vk = _MEDIA_VK[key]
    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    user32.keybd_event(vk, 0, 0, 0)
    user32.keybd_event(vk, 0, 2, 0)  # KEYEVENTF_KEYUP


def _default_screenshot(path: str) -> str:
    try:
        from PIL import ImageGrab  # type: ignore
    except ImportError as e:
        raise RuntimeError("Pillow is not installed. Run: uv sync --extra tools") from e
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    ImageGrab.grab().save(path)
    return path


_CPU_SAMPLE: tuple[int, int] | None = None


def _cpu_percent() -> int:
    """Best-effort CPU utilisation (0-100) with no hard dependency.

    psutil is used when present (tiny 50 ms probe); otherwise Windows
    GetSystemTimes is sampled between calls so the gauge still moves.
    """
    global _CPU_SAMPLE
    try:
        import psutil  # type: ignore

        return max(0, min(100, int(round(psutil.cpu_percent(interval=0.05)))))
    except Exception:
        pass
    try:
        import ctypes
        from ctypes import wintypes

        class _FT(ctypes.Structure):
            _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

        def _val(ft) -> int:
            return (ft.dwHighDateTime << 32) | ft.dwLowDateTime  # type: ignore[attr-defined]

        idle, kernel, user = _FT(), _FT(), _FT()
        if ctypes.windll.kernel32.GetSystemTimes(  # type: ignore[attr-defined]
            ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
        ):
            total = _val(kernel) + _val(user)  # kernel time includes idle time
            idle_v = _val(idle)
            prev, _CPU_SAMPLE = _CPU_SAMPLE, (total, idle_v)
            if prev:
                dt = total - prev[0]
                di = idle_v - prev[1]
                if dt > 0:
                    return max(0, min(100, int(round((1 - di / dt) * 100))))
    except Exception:
        pass
    return 0


def telemetry() -> dict:
    """Small, always-available system snapshot for the HUD telemetry panel."""
    disk = shutil.disk_usage(Path.home().anchor or ".")
    data = {
        "system": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "python": platform.python_version(),
        "cpu_cores": os.cpu_count() or 0,
        "cpu_percent": 0,
        "disk_used_gb": round(disk.used / 1e9, 1),
        "disk_total_gb": round(disk.total / 1e9, 1),
        "memory_percent": 0,
        "memory_available_gb": 0.0,
        "time": datetime.now().strftime("%A %B %d, %I:%M %p"),
    }
    try:
        import ctypes

        class _MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        ms = _MS()
        ms.dwLength = ctypes.sizeof(ms)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):  # type: ignore[attr-defined]
            data["memory_percent"] = int(ms.dwMemoryLoad)
            data["memory_available_gb"] = round(ms.ullAvailPhys / 1e9, 1)
    except Exception:
        pass
    data["cpu_percent"] = _cpu_percent()
    return data


def system_info() -> str:
    d = telemetry()
    lines = [
        f"System: {d['system']}",
        f"Python: {d['python']} | CPU cores: {d['cpu_cores']}",
        f"Disk: {d['disk_used_gb']:.0f} GB used of {d['disk_total_gb']:.0f} GB",
        f"Time: {d['time']}",
    ]
    if d["memory_percent"]:
        lines.append(f"Memory: {d['memory_percent']}% used ({d['memory_available_gb']:.1f} GB available)")
    return "\n".join(lines)


def _image_file_to_b64(path: str) -> str:
    """Downscale an image file to <=1024px JPEG base64 for local vision."""
    try:
        import io

        from PIL import Image

        img = Image.open(path).convert("RGB")
        img.thumbnail((1024, 1024))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=70)
        return base64.b64encode(buf.getvalue()).decode()
    except ImportError:
        with open(path, "rb") as f:
            return base64.b64encode(f.read()).decode()


def _vision_describe(ctx: ToolContext, b64: str, fallback_note: str) -> str:
    settings = ctx.settings
    base = getattr(settings, "ollama_base", "http://127.0.0.1:11434").rstrip("/")
    model = getattr(settings, "ollama_model", "qwen3.5:2b")
    try:
        payload = json.dumps({
            "model": model, "stream": False, "think": False,
            "messages": [{"role": "user", "content": "Describe this image briefly. Read any visible text.", "images": [b64]}],
        }).encode()
        req = urllib.request.Request(f"{base}/api/chat", data=payload,
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=300) as resp:  # noqa: S310 - local Ollama only
            data = json.loads(resp.read())
        return (data.get("message") or {}).get("content") or fallback_note
    except Exception:
        return fallback_note + " (Local vision unavailable — is Ollama running?)"


def describe_screen(ctx: ToolContext) -> str:
    shot = _temp_png("jarvis_screen")
    (ctx.screenshot_fn or _default_screenshot)(shot)
    return _vision_describe(ctx, _image_file_to_b64(shot), f"Screenshot saved to {shot}.")


def describe_image_file(ctx: ToolContext, path: str) -> str:
    target = _safe_path(ctx, path)
    if not target.exists():
        return f"No such file: {path}"
    return _vision_describe(ctx, _image_file_to_b64(str(target)), f"Image: {target}")


# --- Workspace file + shell tools (sandboxed to workspace root) -------------

_SKIP_DIRS = {".venv", ".git", "__pycache__", "node_modules", "dist", "build", ".mypy_cache"}


def _workspace(ctx: ToolContext) -> Path:
    return Path(ctx.workspace or os.getcwd()).resolve()


def _safe_path(ctx: ToolContext, rel: str) -> Path:
    ws = _workspace(ctx)
    target = (ws / rel).resolve()
    if target != ws and ws not in target.parents:
        raise ValueError(f"Path '{rel}' is outside the workspace ({ws}).")
    return target


def _walk_files(ws: Path):
    for root, dirs, files in os.walk(ws):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        for name in files:
            yield Path(root) / name


def _list_files(ctx: ToolContext, pattern: str = "") -> str:
    import fnmatch

    ws = _workspace(ctx)
    out = []
    for p in _walk_files(ws):
        rel = p.relative_to(ws).as_posix()
        if pattern and not (fnmatch.fnmatch(rel, pattern) or pattern.lower() in rel.lower()):
            continue
        out.append(rel)
        if len(out) >= 200:
            break
    return "\n".join(out) if out else "(no files)"


def _read_file(ctx: ToolContext, path: str) -> str:
    target = _safe_path(ctx, path)
    if not target.is_file():
        return f"No such file: {path}"
    data = target.read_bytes()[:200_000]
    return data.decode("utf-8", errors="ignore")[:6000]


def _search_files(ctx: ToolContext, query: str) -> str:
    ws = _workspace(ctx)
    q = query.lower()
    hits = []
    for p in _walk_files(ws):
        try:
            if p.stat().st_size > 1_000_000:
                continue
            text = p.read_bytes()[:200_000].decode("utf-8", errors="ignore")
        except OSError:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            if q in line.lower():
                hits.append(f"{p.relative_to(ws).as_posix()}:{i}: {line.strip()[:160]}")
                if len(hits) >= 20:
                    return "\n".join(hits)
    return "\n".join(hits) if hits else "(no matches)"


def _write_file(ctx: ToolContext, path: str, content: str) -> str:
    target = _safe_path(ctx, path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"Wrote {len(content)} chars to {target.relative_to(_workspace(ctx)).as_posix()}."


def _run_command(ctx: ToolContext, argv: list) -> str:
    argv = [str(a) for a in (argv or [])]
    if not argv:
        return "No command given."
    runner = ctx.command_runner
    if runner is not None:
        proc = runner(argv, cwd=str(_workspace(ctx)), timeout=60)
        out = (proc.stdout or "") + (proc.stderr or "")
        return (out[:3000] or "(no output)") + ("" if getattr(proc, "returncode", 0) == 0 else f"\n[exit {proc.returncode}]")
    proc = subprocess.run(argv, cwd=str(_workspace(ctx)), capture_output=True, text=True, timeout=60)  # noqa: S603 - argv list, no shell, gated dangerous
    out = (proc.stdout or "") + (proc.stderr or "")
    return (out[:3000] or "(no output)") + ("" if proc.returncode == 0 else f"\n[exit {proc.returncode}]")


def _ask_opencode(ctx: ToolContext, query: str, model: str = "") -> str:
    from .presets import OpenCodeAdapter

    chosen = model or getattr(getattr(ctx, "settings", None), "opencode_model", "") or None
    try:
        return OpenCodeAdapter(model=chosen).ask(query)
    except Exception as e:
        return f"OpenCode unavailable: {e}"


def _memory_search(ctx: ToolContext, query: str) -> str:
    mem = ctx.memory
    if mem is None:
        return "Memory is not available."
    results: dict[str, str] = {}
    if ctx.embedder is not None:
        for key, val, score in mem.search_semantic(query, ctx.embedder):
            results[key] = f"{val} (relevance {score})"
    for key, val in mem.search_facts(query):
        results.setdefault(key, val)
    if not results:
        return f"Nothing in memory matches '{query}'."
    return "\n".join(f"- {k}: {v}" for k, v in results.items())


def build_registry(ctx: ToolContext, mcp_clients=()) -> ToolRegistry:
    reg = ToolRegistry(ctx)
    opener = ctx.opener

    reg.register("open_app", "confirm", lambda app: (ctx.launch_app or _default_launch)(app), "Open a desktop app by name")
    reg.register("open_url", "confirm",
                 lambda url: ("Opened " + url) if (ctx.open_url_fn or _open_url)(url) else f"Couldn't open {url}",
                 "Open a URL in the default browser")
    reg.register("browser_fetch", "safe", lambda url: _browser_fetch(url), "Fetch a web page and return its text")
    reg.register("browser_screenshot", "safe", lambda url: _browser_screenshot(url), "Screenshot a web page as an image")
    reg.register("browser_goto", "safe", lambda url: _get_browser_session(ctx).goto(url), "Navigate the shared browser session")
    reg.register("browser_click", "confirm", lambda text: _get_browser_session(ctx).click_text(text), "Click the first element matching text")
    reg.register("browser_fill", "confirm", lambda selector, text: _get_browser_session(ctx).fill(selector, text), "Fill a form field in the browser")
    reg.register("browser_snapshot", "safe", lambda: _get_browser_session(ctx).content(), "Read the current page markup")
    reg.register("code_assistant", "safe", lambda: _code_assistant(ctx), "Suggest code for the current clipboard context")
    reg.register("ask_opencode", "confirm", lambda query, model="": _ask_opencode(ctx, query, model),
                 "Delegate a coding task to the local OpenCode CLI (routes via OmniRoute)")
    reg.register("web_search", "safe",
                 lambda query: _fmt_search(web_search_fn(query, opener=opener)), "Search the web and return result links")
    reg.register("weather", "safe", lambda city="": weather_fn(city, opener=opener), "Current weather for a city")
    reg.register("system_info", "safe", lambda: system_info(), "OS, CPU, memory and disk snapshot")
    reg.register("screenshot", "safe", lambda: _shot(ctx), "Capture the screen to a file")
    reg.register("describe_screen", "safe", lambda: describe_screen(ctx), "Describe what is on screen right now")
    reg.register("clipboard_copy", "confirm",
                 lambda text: _clip_set(ctx, text) or "Copied to clipboard.", "Overwrite the system clipboard")
    reg.register("clipboard_get", "safe", lambda: (ctx.clipboard_get or _default_clipboard_get)(), "Read the system clipboard")
    reg.register(
        "media_key",
        "safe",
        lambda key: _media(ctx, key),
        "Press a media key: play_pause, next, previous, stop, mute, volume_up, volume_down",
    )
    reg.register("morning_brief", "safe", lambda: _morning_brief(ctx), "Assemble the morning briefing")
    reg.register("deep_research", "safe", lambda query: _research(ctx, query), "Run a multi-source research pass on a topic")
    reg.register("gmail_list", "safe", lambda: _gmail_list(ctx), "List recent Gmail messages")
    reg.register("calendar_list", "safe", lambda: _calendar_list(ctx), "List upcoming calendar events")
    reg.register("gmail_draft", "dangerous", lambda to, subject, body: _gmail_draft(ctx, to, subject, body), "Create a Gmail draft (never sends)")
    reg.register("calendar_create", "confirm", lambda summary, start_iso, end_iso: _calendar_create(ctx, summary, start_iso, end_iso), "Create a calendar event")
    reg.register("memory_search", "safe", lambda query: _memory_search(ctx, query), "Search stored memory facts")
    reg.register("describe_image", "safe", lambda path: describe_image_file(ctx, path), "Describe an image file")
    reg.register("list_files", "safe", lambda pattern="": _list_files(ctx, pattern), "List files matching a glob pattern")
    reg.register("read_file", "safe", lambda path: _read_file(ctx, path), "Read a text file")
    reg.register("search_files", "safe", lambda query: _search_files(ctx, query), "Grep file contents for a phrase")
    reg.register("write_file", "confirm", lambda path, content: _write_file(ctx, path, content), "Write or overwrite a file")
    reg.register("run_command", "dangerous", lambda argv: _run_command(ctx, argv), "Run a shell command")
    reg.register("adb_devices", "safe", lambda: _adb_devices(ctx), "List connected Android devices")
    reg.register("adb_screenshot", "confirm", lambda: _adb_screenshot(ctx), "Capture an Android device screen")
    reg.register("adb_open_app", "confirm", lambda package: _adb_open(ctx, package), "Launch an Android app by package")

    for client in mcp_clients or ():
        try:
            discovered = client.list_tools()
        except Exception as e:
            print(f"[warn] MCP server '{client.name}' unavailable: {e}")
            continue
        for tool in discovered:
            tname = tool.get("name", "tool") if isinstance(tool, dict) else str(tool)
            reg.register(f"mcp_{client.name}_{tname}", "confirm",
                         (lambda c, t: (lambda arguments=None, **kw: c.call_tool(t, arguments or kw)))(client, tname),
                         f"MCP {client.name}:{tname}")
    return reg


def _playwright_page(_factory=None):
    import contextlib

    @contextlib.contextmanager
    def _ctx():
        try:
            from playwright.sync_api import sync_playwright  # type: ignore
        except ImportError as e:
            raise RuntimeError("Playwright is not installed. Run: uv sync --extra browser") from e
        factory = _factory or sync_playwright
        with factory() as pw:
            # channel="chromium": the default headless-shell build crashes on some Windows setups
            browser = pw.chromium.launch(channel="chromium", headless=True,
                                         args=["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"])
            try:
                yield browser.new_page()
            finally:
                browser.close()

    return _ctx()


def _browser_fetch(url: str, _factory=None) -> str:
    """Headless page fetch via Playwright (extra `browser`).

    Needs browsers installed once: uv run playwright install chromium
    """
    with _playwright_page(_factory) as page:
        page.goto(url, timeout=30000)
        return f"{page.title()}\n{page.inner_text('body')[:3000]}"


class BrowserSession:
    """Stateful Playwright session: goto/click/fill/screenshot across turns."""

    def __init__(self, _factory=None):
        self._factory = _factory
        self._pw = None
        self._browser = None
        self.page = None

    def _ensure(self):
        if self.page is not None:
            return self.page
        try:
            from playwright.sync_api import sync_playwright  # type: ignore
        except ImportError as e:
            raise RuntimeError("Playwright is not installed. Run: uv sync --extra browser") from e
        factory = self._factory or sync_playwright
        self._pw_cm = factory()
        self._pw = self._pw_cm.__enter__()
        self._browser = self._pw.chromium.launch(channel="chromium", headless=True,
                                                  args=["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"])
        self.page = self._browser.new_page()
        return self.page

    def goto(self, url: str) -> str:
        page = self._ensure()
        page.goto(url, timeout=30000)
        return f"{page.title()} — {page.url}"

    def click_text(self, text: str) -> str:
        page = self._ensure()
        try:
            page.get_by_text(text, exact=False).first.click(timeout=10000)
        except Exception as e:
            raise RuntimeError(f"Couldn't find/click text '{text}' on {page.url}.") from e
        try:
            page.wait_for_load_state(timeout=10000)
        except Exception:
            pass
        return f"Clicked '{text}' -> {page.url} ({page.title()})"

    def fill(self, selector: str, text: str) -> str:
        page = self._ensure()
        page.fill(selector, text, timeout=10000)
        return f"Filled {selector}."

    def content(self, limit: int = 3000) -> str:
        page = self._ensure()
        return f"{page.title()}\n{page.inner_text('body')[:limit]}"

    def screenshot(self) -> str:
        path = _temp_png("jarvis_browser_session")
        self._ensure().screenshot(path=path)
        return path

    def close(self):
        try:
            if self._browser:
                self._browser.close()
        finally:
            if getattr(self, "_pw_cm", None):
                self._pw_cm.__exit__(None, None, None)
            self.page = self._browser = self._pw = self._pw_cm = None


def _get_browser_session(ctx: ToolContext) -> BrowserSession:
    if ctx.browser_session is None:
        ctx.browser_session = BrowserSession(_factory=ctx.browser_factory)
    return ctx.browser_session


def _browser_screenshot(url: str, _factory=None) -> str:
    path = _temp_png("jarvis_browser")
    with _playwright_page(_factory) as page:
        page.goto(url, timeout=30000)
        page.screenshot(path=path)
    return path


def _code_assistant(ctx: ToolContext) -> str:
    from .presets import run_code_assistant

    return run_code_assistant(ctx)


def _open_url(url: str) -> bool:
    import webbrowser

    return bool(webbrowser.open(url))


def _fmt_search(results: list[dict]) -> str:
    if not results:
        return "No results found."
    return "\n".join(f"{i+1}. {r['title']} — {r['url']}" for i, r in enumerate(results))


def _shot(ctx: ToolContext) -> str:
    path = _temp_png("jarvis_screen")
    saved = (ctx.screenshot_fn or _default_screenshot)(path)
    return f"Screenshot saved to {saved}"


def _clip_set(ctx: ToolContext, text: str) -> str:
    (ctx.clipboard_set or _default_clipboard_set)(text)
    return ""


def _media(ctx: ToolContext, key: str) -> str:
    (ctx.media_key_fn or _default_media_key)(key)
    return f"Media: {key.replace('_', ' ')}."


def _morning_brief(ctx: ToolContext) -> str:
    mem = ctx.memory
    city = mem.recall("city") if mem else None
    parts = [f"Good morning. {datetime.now().strftime('%A %B %d, %I:%M %p')}."]
    try:
        if city:
            parts.append(weather_fn(city, opener=ctx.opener))
    except Exception:
        pass
    try:
        parts.append(_calendar_list(ctx))
    except Exception:
        pass
    if mem:
        pending = mem.pending_reminders()
        if pending:
            parts.append("Pending reminders: " + "; ".join(r["text"] for r in pending[:5]) + ".")
    return " ".join(parts)


def _research(ctx: ToolContext, query: str) -> str:
    from .research import deep_research

    return deep_research(query, brain=ctx.brain, opener=ctx.opener)


def _google(ctx: ToolContext):
    if ctx.google is None:
        from .google import GoogleClient

        return GoogleClient()
    return ctx.google


def _gmail_list(ctx: ToolContext) -> str:
    msgs = _google(ctx).list_messages()
    if not msgs:
        return "Your inbox is empty (of matching mail)."
    return "\n".join(f"- {m['from']}: {m['subject']} — {m['snippet'][:100]}" for m in msgs)


def _calendar_list(ctx: ToolContext) -> str:
    events = _google(ctx).list_events()
    if not events:
        return "No upcoming calendar events."
    return "\n".join(f"- {e['start']}: {e['summary']}" for e in events)


def _calendar_create(ctx: ToolContext, summary: str, start_iso: str, end_iso: str) -> str:
    event_id = _google(ctx).create_event(summary, start_iso, end_iso)
    return f"Calendar event created (id: {event_id}): {summary} at {start_iso}."


def _gmail_draft(ctx: ToolContext, to: str, subject: str, body: str) -> str:
    draft_id = _google(ctx).create_draft(to, subject, body)
    return f"Draft created (id: {draft_id}). Review it in Gmail before sending."


def _adb(ctx: ToolContext):
    if ctx.adb is None:
        from .adb import AdbClient

        return AdbClient()
    return ctx.adb


def _adb_devices(ctx: ToolContext) -> str:
    devs = _adb(ctx).devices()
    return ("Android devices: " + ", ".join(devs)) if devs else "No Android devices connected via ADB."


def _adb_screenshot(ctx: ToolContext) -> str:
    png = _adb(ctx).screencap_png()
    path = _temp_png("jarvis_android")
    with open(path, "wb") as f:
        f.write(png)
    return f"Android screenshot saved to {path} ({len(png)} bytes)."


def _adb_open(ctx: ToolContext, package: str) -> str:
    _adb(ctx).open_app(package)
    return f"Launched {package} on Android."
