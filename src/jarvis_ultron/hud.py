from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .app import Assistant
from .modes import PERSONAS

_PAGE = """<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>JARVIS / FRIDAY / ULTRON — command deck</title>
<style>
  :root { --c: #38bdf8; --bg: #04070e; --panel: rgba(12,18,32,.72); --line: rgba(148,163,184,.18); }
  * { box-sizing: border-box; }
  body { margin:0; min-height:100vh; overflow:hidden; color:#dbe6f4;
    font:14px/1.5 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;
    background:
      radial-gradient(1200px 700px at 50% 42%, color-mix(in srgb, var(--c) 10%, transparent), transparent 60%),
      radial-gradient(800px 500px at 85% 100%, #131c33, transparent 70%), var(--bg);
    transition: background .8s ease; }
  body::before { content:""; position:fixed; inset:0; pointer-events:none; opacity:.16;
    background-image:linear-gradient(rgba(255,255,255,.04) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.04) 1px,transparent 1px);
    background-size:48px 48px; mask-image:radial-gradient(ellipse at center,#000 10%,transparent 75%); }
  header { position:fixed; inset:0 0 auto 0; display:flex; justify-content:space-between; align-items:center;
    padding:18px 26px; z-index:5; }
  .brand { letter-spacing:.28em; font-size:11px; text-transform:uppercase; color:#7f93ae; }
  .brand b { color:var(--c); font-weight:700; }
  .status { display:flex; gap:8px; font-size:11px; color:#8ea3c0; }
  .chip { border:1px solid var(--line); background:rgba(8,14,26,.6); border-radius:999px; padding:5px 11px; backdrop-filter:blur(6px); }
  .chip i { display:inline-block; width:6px; height:6px; border-radius:50%; background:#34d399; margin-right:6px; box-shadow:0 0 8px #34d399; }
  main { height:100vh; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:0; padding:70px 16px 190px; }
  #orbWrap { position:relative; width:300px; height:300px; }
  #orb { width:100%; height:100%; display:block; }
  .core-label { position:absolute; inset:0; display:grid; place-content:center; text-align:center; pointer-events:none; }
  .core-label small { letter-spacing:.35em; font-size:9px; color:#7f93ae; }
  h1 { margin:4px 0 0; font-size:30px; font-weight:600; letter-spacing:.34em; text-indent:.34em;
    color:var(--c); text-shadow:0 0 28px color-mix(in srgb, var(--c) 45%, transparent); transition:color .5s; }
  #tagline { margin:2px 0 0; font-size:12px; letter-spacing:.18em; color:#93a4bf; }
  .modes { margin-top:14px; display:flex; gap:8px; }
  .modes button { font:inherit; font-size:11px; letter-spacing:.16em; color:#93a4bf; cursor:pointer;
    background:rgba(10,16,30,.7); border:1px solid var(--line); border-radius:999px; padding:7px 16px; transition:.25s; }
  .modes button:hover { color:#fff; border-color:#64748b; transform:translateY(-1px); }
  .modes button.active { color:var(--c); border-color:var(--c); box-shadow:0 0 18px color-mix(in srgb,var(--c) 28%,transparent) inset; }
  #reminders { position:fixed; top:64px; right:26px; font-size:11px; color:#fbbf24; z-index:5; }
  section.deck { position:fixed; left:50%; transform:translateX(-50%); bottom:18px; width:min(760px,calc(100% - 32px));
    background:var(--panel); border:1px solid var(--line); border-radius:16px; backdrop-filter:blur(14px); overflow:hidden;
    box-shadow:0 24px 70px rgba(0,0,0,.55); }
  .deck-head { display:flex; justify-content:space-between; padding:9px 16px; font-size:10px; letter-spacing:.22em;
    text-transform:uppercase; color:#6f829e; border-bottom:1px solid var(--line); }
  #log { height:130px; overflow-y:auto; padding:12px 16px; display:flex; flex-direction:column; gap:7px; scrollbar-width:thin; }
  .msg { max-width:78%; padding:6px 11px; border-radius:11px; font-size:13px; white-space:pre-wrap; word-break:break-word; }
  .msg.you { align-self:flex-end; background:rgba(51,65,85,.55); color:#dbe6f4; }
  .msg.ai { align-self:flex-start; border:1px solid color-mix(in srgb,var(--c) 35%,transparent); color:#e8f1ff; }
  .msg .who { display:block; font-size:9px; letter-spacing:.2em; color:var(--c); opacity:.8; }
  .row { display:flex; gap:8px; padding:10px 12px; border-top:1px solid var(--line); }
  #msg { flex:1; background:rgba(5,10,20,.7); border:1px solid var(--line); border-radius:10px; padding:10px 13px; color:#e6eefb; font:inherit; outline:none; }
  #msg:focus { border-color:var(--c); box-shadow:0 0 0 3px color-mix(in srgb,var(--c) 12%,transparent); }
  #send { border:1px solid var(--c); color:#04121c; background:var(--c); border-radius:10px; padding:0 20px; font-weight:700; cursor:pointer; }
  #send:hover { filter:brightness(1.12); }
  #send:active { transform:scale(.97); }
  :focus-visible { outline:2px solid var(--c); outline-offset:3px; }
  .msg.pending { opacity:.6; font-style:italic; }
  .hint { font-size:11px; color:#8497b4; padding:0 14px 9px; }
  @media (max-width:600px){ #orbWrap{width:220px;height:220px} h1{font-size:22px} main{padding-bottom:210px} }
  @media (max-height:720px){ main{padding:52px 16px 172px;gap:0} #orbWrap{width:180px;height:180px} h1{font-size:21px;margin-top:2px} #tagline{font-size:11px} .modes{margin-top:7px} section.deck{bottom:10px} #log{height:96px} .hint{display:none} }
  @media (max-height:560px){ main{padding:48px 16px 150px} #orbWrap{width:126px;height:126px} h1{font-size:17px} #tagline{font-size:10px} .modes button{padding:4px 10px;font-size:10px} #log{height:72px} }
  @media (prefers-reduced-motion: reduce){ #orbWrap{animation:none} *{scroll-behavior:auto !important} }
</style></head>
<body>
<header><div class="brand">J.A.R.V.I.S <b>command deck</b></div><div class="status"><span class="chip"><i></i>core online</span><span class="chip" id="brainChip">brain: local</span></div></header>
<div id="reminders"></div>
<main>
  <div id="orbWrap"><canvas id="orb" width="600" height="600"></canvas><div class="core-label"><small>STANDBY</small></div></div>
  <h1 id="name">JARVIS</h1><p id="tagline"></p>
  <div class="modes"><button data-mode="jarvis">JARVIS</button><button data-mode="friday">FRIDAY</button><button data-mode="ultron">ULTRON</button></div>
</main>
<section class="deck">
  <div class="deck-head"><span>conversation</span><span id="deckMode">jarvis mode</span></div>
  <div id="log"></div>
  <div class="row"><input id="msg" placeholder="Speak or type a command…" autocomplete="off"><button id="send">Send</button></div>
  <div class="hint">Try: “switch to ultron” · “weather in Dubai” · “plan and do: check system info” · Enter to send</div>
</section>
<script>
const cv = document.getElementById('orb'), cx = cv.getContext('2d');
let color = '#38bdf8', t = 0, state = {mode:'jarvis'};
const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
function hex2rgb(h){const n=parseInt(h.slice(1),16);return [n>>16&255,n>>8&255,n&255];}
function draw(){
  t += .012; const W=cv.width,H=cv.height,[r,g,b]=hex2rgb(color);
  cx.clearRect(0,0,W,H); cx.save(); cx.translate(W/2,H/2);
  const glow=cx.createRadialGradient(0,0,10,0,0,230);
  glow.addColorStop(0,`rgba(${r},${g},${b},.32)`);glow.addColorStop(.55,`rgba(${r},${g},${b},.09)`);glow.addColorStop(1,'transparent');
  cx.fillStyle=glow;cx.beginPath();cx.arc(0,0,230,0,7);cx.fill();
  for(let ring=0;ring<4;ring++){
    const rad=68+ring*24+Math.sin(t*1.2+ring)*5;
    cx.beginPath();cx.arc(0,0,rad,0,7);
    cx.strokeStyle=`rgba(${r},${g},${b},${.5-ring*.1})`;cx.lineWidth=ring===0?2:1;cx.stroke();
  }
  for(let i=0;i<26;i++){
    const a=i*.241+t*(i%3===0?-.35:.28), d=95+(i%7)*13+Math.sin(t+i)*9;
    const x=Math.cos(a)*d,y=Math.sin(a)*d*.85;
    cx.beginPath();cx.arc(x,y,i%5===0?2.6:1.4,0,7);cx.fillStyle=`rgba(${r},${g},${b},${.25+(i%4)*.16})`;cx.fill();
  }
  cx.restore(); if(!reduceMotion) requestAnimationFrame(draw);
}
draw();
function bubble(text,who,cls){
  const log=document.getElementById('log'), el=document.createElement('div');
  el.className='msg '+cls;el.innerHTML=(who?`<span class="who">${who}</span>`:'')+text.replace(/&/g,'&amp;').replace(/</g,'&lt;');
  log.appendChild(el);log.scrollTop=log.scrollHeight;return el;
}
async function refresh(){
  try{ state=await(await fetch('/api/state')).json(); }catch(e){return;}
  const changed = color !== state.color;
  color=state.color; document.documentElement.style.setProperty('--c',color);
  if(changed && reduceMotion) draw();
  document.getElementById('name').textContent=state.display;
  document.getElementById('tagline').textContent=state.tagline;
  document.getElementById('deckMode').textContent=state.mode+' mode';
  document.querySelectorAll('.modes button').forEach(b=>b.classList.toggle('active',b.dataset.mode===state.mode));
  const rem=await(await fetch('/api/reminders')).json().catch(()=>({pending:[]}));
  document.getElementById('reminders').textContent=rem.pending.length?`⏰ ${rem.pending.length} reminder(s) pending`:'';
}
document.querySelectorAll('.modes button').forEach(b=>b.onclick=async()=>{
  await fetch('/api/mode',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:b.dataset.mode})});
  bubble(`Mode → ${b.dataset.mode.toUpperCase()}`,'system','ai'); refresh();
});
async function sendChat(){
  const input=document.getElementById('msg'), text=input.value.trim();if(!text)return;
  bubble(text,'you','you');input.value='';
  const pending=bubble('working…','','ai pending');
  try{
    const r=await(await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text})})).json();
    pending.textContent=''; pending.innerHTML=`<span class="who">${r.display}</span>`+r.reply.replace(/&/g,'&amp;').replace(/</g,'&lt;');
    pending.className='msg ai'; refresh();
  }catch(e){ pending.textContent='Could not reach the assistant. Try again.'; }
}
document.getElementById('send').onclick=sendChat;
document.getElementById('msg').addEventListener('keydown',e=>{if(e.key==='Enter')sendChat();});
refresh();setInterval(refresh,2500);
</script></body></html>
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

        def do_GET(self):
            if self.path == "/api/state":
                self._json(_state(assistant))
            elif self.path == "/api/reminders":
                try:
                    pending = assistant.memory.pending_reminders()
                except Exception:
                    pending = []
                self._json({"pending": pending})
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
