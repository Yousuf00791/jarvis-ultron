from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .app import Assistant
from .modes import PERSONAS

_PAGE = """<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>STARK INDUSTRIES // J.A.R.V.I.S</title>
<style>
  :root { --c:#5ff2ff; --bg:#040509; --text:#d9f6ff; --muted:#6f93a6; --line:rgba(95,242,255,.22); }
  * { box-sizing:border-box; }
  html,body { height:100%; }
  body { margin:0; overflow:hidden; color:var(--text); background:
      radial-gradient(900px 620px at 50% 44%, rgba(95,242,255,.07), transparent 62%),
      radial-gradient(600px 420px at 90% 100%, rgba(255,181,69,.05), transparent 70%), var(--bg);
    font-family:ui-monospace,"Cascadia Code","SFMono-Regular",Consolas,"Liberation Mono",monospace; }
  .scanline { position:fixed; inset:0; z-index:1; pointer-events:none; opacity:.45;
    background:repeating-linear-gradient(0deg,rgba(95,242,255,.035) 0 1px,transparent 1px 4px);
    animation:scan 9s linear infinite; }
  @keyframes scan { to { background-position:0 180px; } }
  .grid { position:fixed; inset:0; z-index:0; pointer-events:none; opacity:.2;
    background-image:linear-gradient(rgba(95,242,255,.07) 1px,transparent 1px),
                     linear-gradient(90deg,rgba(95,242,255,.07) 1px,transparent 1px);
    background-size:52px 52px; mask-image:radial-gradient(ellipse at center,#000 8%,transparent 72%); }
  .top { position:fixed; left:0; right:0; top:0; height:52px; z-index:6; display:flex;
    align-items:center; justify-content:space-between; padding:0 22px; border-bottom:1px solid var(--line);
    background:linear-gradient(180deg,rgba(4,9,15,.96),rgba(4,9,15,.6)); }
  .brand { font-size:11px; letter-spacing:.26em; color:var(--c); }
  .brand span { color:var(--muted); letter-spacing:.18em; }
  .chips { display:flex; gap:7px; align-items:center; font-size:9px; letter-spacing:.14em; color:var(--muted); }
  .chip { border:1px solid var(--line); padding:5px 9px; background:rgba(4,9,15,.75); white-space:nowrap; }
  .chip b { color:var(--c); font-weight:600; }
  .chip i { display:inline-block; width:5px; height:5px; border-radius:50%; background:#5ff2ff;
    margin-right:6px; box-shadow:0 0 8px #5ff2ff; }
  .rail { position:fixed; left:0; top:52px; bottom:0; width:124px; z-index:6; padding:26px 10px 18px;
    border-right:1px solid var(--line); background:rgba(4,9,15,.62); display:flex; flex-direction:column; }
  .rail-title { font-size:8px; letter-spacing:.28em; color:var(--muted); margin:0 0 12px 8px; }
  .mode-btn { font:inherit; font-size:10px; letter-spacing:.16em; text-align:left; color:var(--muted);
    background:transparent; border:1px solid transparent; border-left:2px solid transparent;
    padding:10px 8px; margin-bottom:4px; cursor:pointer; transition:color .2s,border-color .2s,background .2s; }
  .mode-btn i { font-style:normal; opacity:.45; margin-right:8px; font-size:8px; }
  .mode-btn:hover { color:var(--text); border-left-color:var(--line); }
  .mode-btn.active { color:var(--c); border-color:var(--line); border-left-color:var(--c);
    background:rgba(95,242,255,.06); }
  .systems { margin-top:auto; padding-left:8px; font-size:8px; letter-spacing:.14em; line-height:2.1; color:var(--muted); }
  .systems em { font-style:normal; color:var(--c); }
  main { position:relative; z-index:2; margin-left:124px; height:100vh; padding:52px 0 190px;
    display:grid; place-items:center; }
  .stage { position:relative; width:min(46vh,410px); aspect-ratio:1; }
  canvas { width:100%; height:100%; display:block; }
  .reticle { position:absolute; inset:-6%; pointer-events:none; }
  .reticle::before,.reticle::after { content:""; position:absolute; left:0; right:0; height:1px;
    background:linear-gradient(90deg,transparent,var(--c),transparent); opacity:.4; }
  .reticle::before { top:0; } .reticle::after { bottom:0; }
  .corner { position:absolute; width:24px; height:24px; border:1px solid var(--c); opacity:.55; }
  .corner.tl { top:0; left:0; border-right:0; border-bottom:0; }
  .corner.tr { top:0; right:0; border-left:0; border-bottom:0; }
  .corner.bl { bottom:0; left:0; border-right:0; border-top:0; }
  .corner.br { bottom:0; right:0; border-left:0; border-top:0; }
  .ticks { position:absolute; inset:-14%; border:1px dashed rgba(95,242,255,.13); border-radius:50%; }
  .label { position:absolute; left:50%; bottom:-44px; transform:translateX(-50%); text-align:center; white-space:nowrap; }
  .label h1 { margin:0; font-size:20px; font-weight:500; letter-spacing:.36em; text-indent:.36em;
    color:var(--c); text-shadow:0 0 24px rgba(95,242,255,.55); }
  .label p { margin:5px 0 0; font-size:9px; letter-spacing:.2em; color:var(--muted); }
  .reminders { position:fixed; top:62px; right:22px; z-index:7; font-size:9px; letter-spacing:.12em; color:#ffb545; }
  .console { position:fixed; z-index:7; left:124px; right:0; bottom:0; height:176px;
    border-top:1px solid var(--line); background:rgba(4,9,15,.9); display:flex; flex-direction:column; }
  .console-head { display:flex; justify-content:space-between; padding:8px 18px;
    border-bottom:1px solid var(--line); font-size:8px; letter-spacing:.26em; color:var(--muted); }
  #log { flex:1; overflow-y:auto; padding:10px 18px; font-size:11px; line-height:1.7; }
  .line { white-space:pre-wrap; word-break:break-word; }
  .line.you { color:var(--text); } .line.ai { color:var(--c); }
  .line.sys { color:var(--muted); font-style:italic; }
  .line .who { color:var(--muted); margin-right:8px; }
  .input-row { display:flex; align-items:center; gap:10px; padding:8px 18px 12px; border-top:1px solid var(--line); }
  .prompt { color:var(--c); font-size:13px; }
  #msg { flex:1; background:transparent; border:0; outline:0; color:var(--text); font:inherit; font-size:11px; }
  #msg::placeholder { color:var(--muted); }
  #send { font:inherit; font-size:9px; letter-spacing:.18em; color:var(--bg); background:var(--c);
    border:1px solid var(--c); padding:6px 14px; cursor:pointer; transition:filter .15s,transform .15s; }
  #send:hover { filter:brightness(1.15); }
  #send:active { transform:scale(.97); }
  :focus-visible { outline:1px solid var(--c); outline-offset:3px; }
  .sr-only { position:absolute; width:1px; height:1px; padding:0; margin:-1px; overflow:hidden;
    clip:rect(0,0,0,0); white-space:nowrap; border:0; }
  @media (max-height:720px){ .stage{width:min(38vh,300px)} .console{height:150px} .rail{width:108px}
    main{margin-left:108px;padding-bottom:154px} .label{bottom:-36px} .label h1{font-size:16px} }
  @media (max-height:560px){ .stage{width:min(32vh,210px)} .console{height:126px} .label h1{font-size:13px}
    .label p{font-size:8px} .systems{display:none} }
  @media (prefers-reduced-motion: reduce){ .scanline{animation:none} *{scroll-behavior:auto !important} }
</style></head>
<body>
<div class="scanline"></div><div class="grid"></div>
<header class="top">
  <div class="brand">STARK INDUSTRIES <span>// J.A.R.V.I.S INTERFACE</span></div>
  <div class="chips"><span class="chip"><i></i>CORE ONLINE</span>
    <span class="chip" id="modeChip">MODE: <b>JARVIS</b></span>
    <span class="chip" id="clockChip">--:--:--</span></div>
</header>
<aside class="rail">
  <p class="rail-title">PERSONA SELECT</p>
  <button class="mode-btn" data-mode="jarvis" aria-pressed="true"><i>01</i>JARVIS</button>
  <button class="mode-btn" data-mode="friday" aria-pressed="false"><i>02</i>FRIDAY</button>
  <button class="mode-btn" data-mode="ultron" aria-pressed="false"><i>03</i>ULTRON</button>
  <div class="systems">SYSTEMS<br>MIC <em>ONLINE</em><br>STT <em>READY</em><br>LLM <em>LOCAL</em><br>TTS <em>READY</em></div>
</aside>
<div id="reminders" class="reminders"></div>
<main>
  <div class="stage">
    <canvas id="orb" width="640" height="640" aria-hidden="true"></canvas>
    <div class="reticle"><span class="corner tl"></span><span class="corner tr"></span>
      <span class="corner bl"></span><span class="corner br"></span></div>
    <div class="ticks"></div>
    <div class="label"><h1 id="name">JARVIS</h1><p id="tagline">Composed. Dry. Efficient.</p></div>
  </div>
</main>
<section class="console">
  <div class="console-head"><span>COMMAND LOG</span><span id="deckMode">JARVIS MODE</span></div>
  <div id="log" aria-live="polite" role="log"></div>
  <div class="input-row"><label class="sr-only" for="msg">Command input</label><span class="prompt">&gt;</span>
    <input id="msg" placeholder="type a command and press Enter" autocomplete="off">
    <button id="send">EXECUTE</button></div>
</section>
<script>
const cv=document.getElementById('orb'), cx=cv.getContext('2d');
let color='#5ff2ff', t=0, level=0, state={mode:'jarvis'};
const reduceMotion=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
function hex2rgb(h){const n=parseInt(h.slice(1),16);return [n>>16&255,n>>8&255,n&255];}
function draw(){
  t+=.008; level=.5+.5*Math.sin(t*2.1);
  const W=cv.width,H=cv.height,[r,g,b]=hex2rgb(color);
  cx.clearRect(0,0,W,H);cx.save();cx.translate(W/2,H/2);
  const glow=cx.createRadialGradient(0,0,8,0,0,240);
  glow.addColorStop(0,`rgba(${r},${g},${b},.20)`);glow.addColorStop(.5,`rgba(${r},${g},${b},.06)`);
  glow.addColorStop(1,'transparent');cx.fillStyle=glow;cx.beginPath();cx.arc(0,0,240,0,7);cx.fill();
  for(let ring=0;ring<3;ring++){
    const rad=80+ring*44+Math.sin(t+ring)*4;
    cx.setLineDash(ring===1?[3,11]:[1,6]);cx.lineDashOffset=t*(ring%2?18:-18);
    cx.beginPath();cx.arc(0,0,rad,0,7);
    cx.strokeStyle=`rgba(${r},${g},${b},${.42-ring*.1})`;cx.lineWidth=ring===0?1.6:1;cx.stroke();
  }
  cx.setLineDash([]);
  const spikes=14, base=62+level*8;
  cx.beginPath();
  for(let i=0;i<=spikes;i++){
    const a=i/spikes*Math.PI*2 + t*.12;
    const rr=base+(i%2?14+level*16:0);
    const x=Math.cos(a)*rr,y=Math.sin(a)*rr;
    if(i===0)cx.moveTo(x,y);else cx.lineTo(x,y);
  }
  cx.strokeStyle=`rgba(${r},${g},${b},.85)`;cx.lineWidth=1.4;cx.stroke();
  cx.beginPath();cx.arc(0,0,33+level*5,0,7);cx.strokeStyle=`rgba(${r},${g},${b},.6)`;cx.lineWidth=1;cx.stroke();
  cx.beginPath();cx.moveTo(-16,0);cx.lineTo(16,0);cx.moveTo(0,-16);cx.lineTo(0,16);
  cx.strokeStyle=`rgba(${r},${g},${b},.35)`;cx.stroke();
  for(let i=0;i<20;i++){
    const a=i*.314+t*(i%2?-.22:.3), d=110+(i%6)*15;
    cx.beginPath();cx.arc(Math.cos(a)*d,Math.sin(a)*d,1.6,0,7);
    cx.fillStyle=`rgba(${r},${g},${b},${.2+(i%3)*.18})`;cx.fill();
  }
  cx.restore(); if(!reduceMotion) requestAnimationFrame(draw);
}
draw();
function line(text,who,cls){
  const log=document.getElementById('log'), el=document.createElement('div');
  el.className='line '+cls;
  let whoNode=null;
  if(who){whoNode=document.createElement('span');whoNode.className='who';whoNode.textContent=who+'>';el.appendChild(whoNode);}
  const textNode=document.createElement('span');textNode.textContent=text;el.appendChild(textNode);
  log.appendChild(el);log.scrollTop=log.scrollHeight;return {el,textNode,whoNode};
}
async function refresh(){
  try{state=await(await fetch('/api/state')).json();}catch(e){return;}
  const changed=color!==state.color;color=state.color;
  document.documentElement.style.setProperty('--c',color);
  if(changed&&reduceMotion)draw();
  document.getElementById('name').textContent=state.display;
  document.getElementById('tagline').textContent=state.tagline;
  document.getElementById('modeChip').innerHTML='MODE: <b>'+state.display+'</b>';
  document.getElementById('deckMode').textContent=state.display+' MODE';
  document.querySelectorAll('.mode-btn').forEach(b=>b.classList.toggle('active',b.dataset.mode===state.mode));
  document.querySelectorAll('.mode-btn').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.mode===state.mode)));
  document.getElementById('clockChip').textContent=new Date().toLocaleTimeString('en-GB',{hour12:false});
  const rem=await(await fetch('/api/reminders')).json().catch(()=>({pending:[]}));
  document.getElementById('reminders').textContent=rem.pending.length?rem.pending.length+' REMINDER(S) PENDING':'';
}
document.querySelectorAll('.mode-btn').forEach(b=>b.onclick=async()=>{
  await fetch('/api/mode',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({mode:b.dataset.mode})});
  line('MODE -> '+b.dataset.mode.toUpperCase(),'SYS','sys');refresh();
});
async function sendChat(){
  const input=document.getElementById('msg'),text=input.value.trim();if(!text)return;
  line(text,'YOU','you');input.value='';
  const pending=line('working...','SYS','sys');
  try{
    const r=await(await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({text})})).json();
    if(pending.whoNode)pending.whoNode.textContent=r.display+'>';
    pending.textNode.textContent=r.reply;pending.el.className='line ai';refresh();
  }catch(e){pending.textNode.textContent='LINK FAILURE - retry command.';pending.el.className='line sys';}
}
document.getElementById('send').onclick=sendChat;
document.getElementById('msg').addEventListener('keydown',e=>{if(e.key==='Enter')sendChat();});
line('STARK INDUSTRIES INTERFACE ONLINE. AWAITING INPUT.','SYS','sys');
refresh();setInterval(refresh,2000);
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
