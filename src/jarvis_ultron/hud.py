from __future__ import annotations

import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .actions import telemetry
from .app import Assistant
from .modes import PERSONAS

STATIC_DIR = Path(__file__).resolve().parent / "static"

_PAGE = """<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>STARK INDUSTRIES // BRIDGE</title>
<link rel="stylesheet" href="/static/app.css">
<style>
  :root { font-family:ui-monospace, "Cascadia Code", "SFMono-Regular", Consolas, monospace; }
  @media (prefers-reduced-motion: reduce) { *,*::before,*::after { animation:none !important; } }
</style>
</head>
<body class="bg-base-100 text-base-content state-idle">
<canvas id="scene" class="scene" aria-hidden="true"></canvas>
<div class="scanline"></div><div class="bg-grid"></div>

<div id="boot" class="boot">
  <h2>BOOT SEQUENCE</h2>
  <div class="boot-track"><div class="boot-bar"></div></div>
  <small>INITIALIZING ARC REACTOR // STARK INDUSTRIES</small>
</div>

<header class="top-rail hud-glass">
  <div class="text-[11px] tracking-[.26em] text-[color:var(--c)]">STARK INDUSTRIES <span class="text-base-content/50 tracking-[.18em]">// BRIDGE INTERFACE</span></div>
  <div class="flex items-center gap-2">
    <span class="badge badge-outline badge-xs"><i class="mr-1 inline-block h-1.5 w-1.5 rounded-full bg-[color:var(--c)]"></i>CORE ONLINE</span>
    <span class="badge badge-outline badge-xs" id="modeChip">MODE: <b>JARVIS</b></span>
    <span class="badge badge-outline badge-xs" id="clockChip">--:--:--</span>
  </div>
</header>

<aside class="persona-rail hud-glass" aria-label="Persona selection">
  <p class="mb-2 ml-2 text-[8px] tracking-[.28em] text-base-content/50">PERSONA SELECT</p>
  <button class="mode-btn" data-mode="jarvis" aria-pressed="true"><i>01</i>JARVIS</button>
  <button class="mode-btn" data-mode="friday" aria-pressed="false"><i>02</i>FRIDAY</button>
  <button class="mode-btn" data-mode="ultron" aria-pressed="false"><i>03</i>ULTRON</button>
  <div class="systems mt-auto pl-2 text-[8px] tracking-[.14em] leading-loose text-base-content/50">
    SYSTEMS<br>MIC <em class="not-italic text-[color:var(--c)]">ONLINE</em><br>STT <em class="not-italic text-[color:var(--c)]">READY</em><br>
    LLM <em class="not-italic text-[color:var(--c)]">LOCAL</em><br>TTS <em class="not-italic text-[color:var(--c)]">READY</em>
  </div>
</aside>

<aside class="telemetry-rail hud-glass" aria-label="System telemetry">
  <p class="mb-2 text-[8px] tracking-[.26em] text-base-content/50">TELEMETRY</p>
  <div class="telemetry-row"><span>SYS</span><span class="telemetry-val" id="tmSystem">--</span></div>
  <div class="telemetry-row"><span>CPU</span><span class="telemetry-val" id="tmCpu">--</span></div>
  <div class="telemetry-row"><span>MEM</span><span class="telemetry-val" id="tmMem">--</span></div>
  <div class="telemetry-bar"><div class="telemetry-fill" id="memFill"></div></div>
  <div class="telemetry-row"><span>DISK</span><span class="telemetry-val" id="tmDisk">--</span></div>
  <div class="telemetry-bar"><div class="telemetry-fill" id="diskFill"></div></div>
  <div class="telemetry-row"><span>TIME</span><span class="telemetry-val" id="tmTime">--</span></div>
</aside>

<main class="hud-stage">
  <div class="stage">
    <div class="radar"></div>
    <div class="reticle"><span class="corner tl"></span><span class="corner tr"></span>
      <span class="corner bl"></span><span class="corner br"></span></div>
    <div class="ticks"></div>
    <div class="orb-label"><h1 id="name">JARVIS</h1><p id="tagline">Composed. Dry. Efficient.</p></div>
  </div>
</main>

<div class="waveform" aria-hidden="true">
  <span class="wave-bar" style="animation-delay:-.1s"></span><span class="wave-bar" style="animation-delay:-.4s"></span>
  <span class="wave-bar" style="animation-delay:-.2s"></span><span class="wave-bar" style="animation-delay:-.7s"></span>
  <span class="wave-bar" style="animation-delay:-.3s"></span><span class="wave-bar" style="animation-delay:-.9s"></span>
  <span class="wave-bar" style="animation-delay:-.5s"></span><span class="wave-bar" style="animation-delay:-.15s"></span>
  <span class="wave-bar" style="animation-delay:-.8s"></span><span class="wave-bar" style="animation-delay:-.35s"></span>
  <span class="wave-bar" style="animation-delay:-.6s"></span><span class="wave-bar" style="animation-delay:-.25s"></span>
  <span class="wave-bar" style="animation-delay:-.95s"></span><span class="wave-bar" style="animation-delay:-.45s"></span>
  <span class="wave-bar" style="animation-delay:-.75s"></span><span class="wave-bar" style="animation-delay:-.05s"></span>
  <span class="wave-bar" style="animation-delay:-.55s"></span><span class="wave-bar" style="animation-delay:-.85s"></span>
  <span class="wave-bar" style="animation-delay:-.3s"></span><span class="wave-bar" style="animation-delay:-.65s"></span>
</div>

<div id="reminders" class="fixed right-5 top-16 z-20 text-[9px] tracking-[.12em] text-warning"></div>

<section class="console hud-glass">
  <div class="console-head"><span>COMMAND LOG</span><span id="deckMode">JARVIS MODE</span></div>
  <div id="log" aria-live="polite" role="log"></div>
  <div class="input-row">
    <label class="sr-only" for="msg">Command input</label><span class="prompt">&gt;</span>
    <input id="msg" class="input input-ghost input-xs flex-1" placeholder="type a command and press Enter" autocomplete="off">
    <button id="send" class="btn btn-xs">EXECUTE</button>
  </div>
</section>

<script src="/static/gsap.min.js"></script>
<script type="module" src="/static/hud.js"></script>
</body></html>
"""


def _state(assistant: Assistant) -> dict:
    p = assistant.persona
    return {
        "mode": assistant.mode.value,
        "display": p.display,
        "color": p.color,
        "tagline": p.tagline,
        "greeting": p.greeting,
        "autonomy": p.autonomy,
    }


def make_server(host: str, port: int, assistant: Assistant) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # quiet
            pass

        def _json(self, payload: dict, status: int = 200):
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _static(self, rel: str):
            try:
                target = (STATIC_DIR / rel).resolve()
            except (OSError, ValueError):
                self._json({"error": "bad path"}, 400)
                return
            if STATIC_DIR not in target.parents or not target.is_file():
                self._json({"error": "not found"}, 404)
                return
            try:
                body = target.read_bytes()
            except OSError:
                self._json({"error": "not found"}, 404)
                return
            ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            if ctype.startswith("text/") or "javascript" in ctype:
                ctype += "; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/api/state":
                self._json(_state(assistant))
            elif self.path == "/api/telemetry":
                self._json(telemetry())
            elif self.path == "/api/reminders":
                try:
                    pending = assistant.memory.pending_reminders()
                except Exception:
                    pending = []
                self._json({"pending": pending})
            elif self.path.startswith("/static/"):
                self._static(self.path[len("/static/"):])
            elif self.path in ("/", "/index.html"):
                body = _PAGE.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self._json({"error": "not found"}, 404)

        def do_POST(self):
            if self.path in ("/api/chat", "/api/trigger"):
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    text = str(data.get("text") or data.get("query") or "").strip()
                    if not text:
                        self._json({"error": "empty text"}, 400)
                        return
                    reply = assistant.handle(text, speak=False)
                    self._json({**_state(assistant), "reply": reply})
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/mode":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    from .modes import parse_mode

                    target = parse_mode(str(data.get("mode", "")))
                    if target is None:
                        self._json({"error": "unknown mode"}, 400)
                        return
                    assistant.switch_mode(target)
                    self._json(_state(assistant))
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            else:
                self._json({"error": "not found"}, 404)

    return ThreadingHTTPServer((host, port), Handler)
