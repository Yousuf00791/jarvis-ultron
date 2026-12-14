from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .app import Assistant
from .modes import PERSONAS

_PAGE = """<!doctype html>
<meta charset="utf-8">
<title>JARVIS / FRIDAY / ULTRON</title>
<style>
  body { background:#05070d; color:#e2e8f0; font-family:system-ui; display:grid; place-items:center; height:100vh; margin:0; }
  #orb { width:220px; height:220px; border-radius:50%; margin:auto;
         background:radial-gradient(circle at 35% 35%, var(--c), transparent 65%);
         box-shadow:0 0 80px var(--c); animation:pulse 2.4s ease-in-out infinite; }
  @keyframes pulse { 0%,100%{transform:scale(1)} 50%{transform:scale(1.06)} }
  .modes button { background:#0f172a; color:#e2e8f0; border:1px solid #334155; border-radius:999px; padding:.5rem 1rem; margin:.25rem; cursor:pointer; }
  .modes button.active { border-color:var(--c); color:var(--c); }
</style>
<div style="text-align:center">
  <div id="orb"></div>
  <h1 id="name">JARVIS</h1><p id="tagline"></p>
  <div class="modes">
    <button data-mode="jarvis">JARVIS</button><button data-mode="friday">FRIDAY</button><button data-mode="ultron">ULTRON</button>
  </div>
  <p style="opacity:.6">POST /api/mode {&quot;mode&quot;:&quot;ultron&quot;} or click — scaffold HUD, stdlib only.</p>
</div>
<script>
async function refresh(){
  const s = await (await fetch('/api/state')).json();
  document.documentElement.style.setProperty('--c', s.color);
  document.getElementById('name').textContent = s.display;
  document.getElementById('tagline').textContent = s.tagline;
  document.querySelectorAll('button').forEach(b=>b.classList.toggle('active', b.dataset.mode===s.mode));
}
document.querySelectorAll('button').forEach(b=>b.onclick=async()=>{
  await fetch('/api/mode',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:b.dataset.mode})});
  refresh();
});
refresh(); setInterval(refresh, 2000);
</script>
"""


def _state(assistant: Assistant) -> dict:
    p = assistant.persona
    return {"mode": assistant.mode.value, "display": p.display, "color": p.color, "tagline": p.tagline, "greeting": p.greeting}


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

        def do_GET(self):
            if self.path == "/api/state":
                self._json(_state(assistant))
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
            if self.path == "/api/mode":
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
