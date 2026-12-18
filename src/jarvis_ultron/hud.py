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
<title>STARK INDUSTRIES // ENERGY CORE</title>
<link rel="stylesheet" href="/static/app.css">
<style>
  :root { font-family:ui-monospace, "Cascadia Code", "SFMono-Regular", Consolas, monospace; }
  @media (prefers-reduced-motion: reduce) { *,*::before,*::after { animation:none !important; } }
</style>
<script type="importmap">
{ "imports": { "three": "/static/three.module.js", "three/addons/": "/static/three-addons/" } }
</script>
</head>
<body class="bg-base-100 text-base-content state-idle">
<div id="bg"></div><div class="vignette"></div><div class="scanline"></div>
<canvas id="orb" aria-hidden="true"></canvas>

<div id="boot" class="boot">
  <h2>ENERGY CORE BOOT</h2>
  <div class="boot-bar"></div>
  <small>INITIALIZING STARK INDUSTRIES INTERFACE</small>
</div>

<header>
  <div class="brand">STARK INDUSTRIES <span>// ENERGY CORE</span></div>
  <div class="status-island hud-glass" role="status" aria-live="polite" aria-atomic="true">
    <i aria-hidden="true"></i><span>CORE</span><b id="statePill">IDLE</b>
  </div>
  <div class="status-chips">
    <span id="modeChip">JARVIS</span>
    <span>CPU <b id="tmCpu">--</b></span>
    <span>MEM <b id="tmMem">--</b></span>
    <span id="tmDisk">--</span>
  </div>
</header>

<aside class="mode-rail" aria-label="Persona selection">
  <button class="mode-btn active" data-mode="jarvis" aria-pressed="true">JARVIS</button>
  <button class="mode-btn" data-mode="friday" aria-pressed="false">FRIDAY</button>
  <button class="mode-btn" data-mode="ultron" aria-pressed="false">ULTRON</button>
</aside>

<main class="title"><h1 id="name">JARVIS</h1><p id="tagline">Composed. Dry. Efficient.</p></main>

<div class="waveform" aria-hidden="true">
  <span class="wave-bar" style="animation-delay:-.1s"></span><span class="wave-bar" style="animation-delay:-.4s"></span>
  <span class="wave-bar" style="animation-delay:-.2s"></span><span class="wave-bar" style="animation-delay:-.7s"></span>
  <span class="wave-bar" style="animation-delay:-.3s"></span><span class="wave-bar" style="animation-delay:-.9s"></span>
  <span class="wave-bar" style="animation-delay:-.5s"></span><span class="wave-bar" style="animation-delay:-.15s"></span>
  <span class="wave-bar" style="animation-delay:-.8s"></span><span class="wave-bar" style="animation-delay:-.35s"></span>
  <span class="wave-bar" style="animation-delay:-.6s"></span><span class="wave-bar" style="animation-delay:-.25s"></span>
  <span class="wave-bar" style="animation-delay:-.95s"></span><span class="wave-bar" style="animation-delay:-.45s"></span>
  <span class="wave-bar" style="animation-delay:-.75s"></span><span class="wave-bar" style="animation-delay:-.05s"></span>
</div>

<footer role="region" aria-label="Conversation and command input">
  <div id="log" class="transcript" aria-live="polite" aria-label="Conversation transcript"
       role="log" tabindex="0"></div>
  <div class="in">
    <label class="sr-only" for="msg">Command input</label><span aria-hidden="true">&gt;</span>
    <input id="msg" placeholder="issue a command" autocomplete="off">
    <button id="send">EXECUTE</button>
  </div>
</footer>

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
