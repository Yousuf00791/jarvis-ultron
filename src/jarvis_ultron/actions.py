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


def system_info() -> str:
    disk = shutil.disk_usage(Path.home().anchor or ".")
    total_gb = disk.total / 1e9
    used_gb = disk.used / 1e9
    lines = [
        f"System: {platform.system()} {platform.release()} ({platform.machine()})",
        f"Python: {platform.python_version()} | CPU cores: {os.cpu_count()}",
        f"Disk: {used_gb:.0f} GB used of {total_gb:.0f} GB",
        f"Time: {datetime.now().strftime('%A %B %d, %I:%M %p')}",
    ]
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
            lines.append(f"Memory: {ms.dwMemoryLoad}% used ({ms.ullAvailPhys / 1e9:.1f} GB available)")
    except Exception:
        pass
    return "\n".join(lines)


def describe_screen(ctx: ToolContext) -> str:
    import tempfile

    shot = os.path.join(tempfile.gettempdir(), "jarvis_screen.png")
    (ctx.screenshot_fn or _default_screenshot)(shot)
    settings = ctx.settings
    base = getattr(settings, "ollama_base", "http://127.0.0.1:11434").rstrip("/")
    model = getattr(settings, "ollama_model", "qwen3.5:2b")
    try:
        # Downscale before sending: full-res screenshots make local vision
        # encode for minutes on CPU. 1024px JPEG keeps plenty of detail.
        try:
            import io

            from PIL import Image

            img = Image.open(shot).convert("RGB")
            img.thumbnail((1024, 1024))
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=70)
            b64 = base64.b64encode(buf.getvalue()).decode()
        except ImportError:
            with open(shot, "rb") as f:
                b64 = base64.b64encode(f.read()).decode()
        payload = json.dumps({
            "model": model, "stream": False, "think": False,
            "messages": [{"role": "user", "content": "Describe what is on this screen briefly. Read any visible text.", "images": [b64]}],
        }).encode()
        req = urllib.request.Request(f"{base}/api/chat", data=payload,
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=300) as resp:  # noqa: S310 - local Ollama only
            data = json.loads(resp.read())
        return (data.get("message") or {}).get("content") or f"Screenshot saved to {shot}."
    except Exception:
        return f"Screenshot saved to {shot}. (Local vision unavailable — is Ollama running?)"


def build_registry(ctx: ToolContext, mcp_clients=()) -> ToolRegistry:
    reg = ToolRegistry(ctx)
    opener = ctx.opener

    reg.register("open_app", "confirm", lambda app: (ctx.launch_app or _default_launch)(app), "Open a desktop app")
    reg.register("open_url", "confirm",
                 lambda url: ("Opened " + url) if (ctx.open_url_fn or _open_url)(url) else f"Couldn't open {url}")
    reg.register("browser_fetch", "safe", lambda url: _browser_fetch(url))
    reg.register("web_search", "safe",
                 lambda query: _fmt_search(web_search_fn(query, opener=opener)))
    reg.register("weather", "safe", lambda city="": weather_fn(city, opener=opener))
    reg.register("system_info", "safe", lambda: system_info())
    reg.register("screenshot", "safe", lambda: _shot(ctx))
    reg.register("describe_screen", "safe", lambda: describe_screen(ctx))
    reg.register("clipboard_copy", "confirm",
                 lambda text: _clip_set(ctx, text) or "Copied to clipboard.")
    reg.register("clipboard_get", "safe", lambda: (ctx.clipboard_get or _default_clipboard_get)())
    reg.register("media_key", "safe", lambda key: _media(ctx, key))
    reg.register("morning_brief", "safe", lambda: _morning_brief(ctx))
    reg.register("deep_research", "safe", lambda query: _research(ctx, query))
    reg.register("gmail_list", "safe", lambda: _gmail_list(ctx))
    reg.register("calendar_list", "safe", lambda: _calendar_list(ctx))
    reg.register("gmail_draft", "dangerous", lambda to, subject, body: _gmail_draft(ctx, to, subject, body))
    reg.register("adb_devices", "safe", lambda: _adb_devices(ctx))
    reg.register("adb_screenshot", "confirm", lambda: _adb_screenshot(ctx))
    reg.register("adb_open_app", "confirm", lambda package: _adb_open(ctx, package))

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


def _browser_fetch(url: str, _factory=None) -> str:
    """Headless page fetch via Playwright (extra `browser`).

    Needs browsers installed once: uv run playwright install chromium
    """
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except ImportError as e:
        raise RuntimeError("Playwright is not installed. Run: uv sync --extra browser") from e
    factory = _factory or sync_playwright
    with factory() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(url, timeout=30000)
            title = page.title()
            text = page.inner_text("body")[:3000]
        finally:
            browser.close()
    return f"{title}\n{text}"


def _open_url(url: str) -> bool:
    import webbrowser

    return bool(webbrowser.open(url))


def _fmt_search(results: list[dict]) -> str:
    if not results:
        return "No results found."
    return "\n".join(f"{i+1}. {r['title']} — {r['url']}" for i, r in enumerate(results))


def _shot(ctx: ToolContext) -> str:
    import tempfile

    path = os.path.join(tempfile.gettempdir(), "jarvis_screen.png")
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
    import tempfile

    png = _adb(ctx).screencap_png()
    path = os.path.join(tempfile.gettempdir(), "jarvis_android.png")
    with open(path, "wb") as f:
        f.write(png)
    return f"Android screenshot saved to {path} ({len(png)} bytes)."


def _adb_open(ctx: ToolContext, package: str) -> str:
    _adb(ctx).open_app(package)
    return f"Launched {package} on Android."
