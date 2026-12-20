import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { ShaderMount, godRaysFragmentShader, getShaderColorFromString, getShaderNoiseTexture } from './paper/index.js';

const gsap = window.gsap;
const hasGsap = !!window.gsap;
const motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
let reduceMotion = motionQuery.matches;

const MOTION = {
  jarvis: { duration: 0.18, ease: 'power3.out', ring: 0.0025, scale: 0.06 },
  friday: { duration: 0.12, ease: 'back.out(2)', ring: 0.0045, scale: 0.09 },
  ultron: { duration: 0.42, ease: 'power2.inOut', ring: 0.0012, scale: 0.12 },
};

/* Ambient Paper Shader backdrop (capped resolution) */
const bgUniforms = {
  u_colorBack: getShaderColorFromString('#03060b'),
  u_colorBloom: getShaderColorFromString('#0b3a4a'),
  u_colors: [getShaderColorFromString('#136f82'), getShaderColorFromString('#3b2f6b'), getShaderColorFromString('#6b4218')],
  u_colorsCount: 3, u_spotty: 0.82, u_midSize: 1.1, u_midIntensity: 0.18,
  u_density: 0.48, u_intensity: 0.16, u_bloom: 0.1,
};
let bgMount = null;
async function startBackdrop() {
  const noise = getShaderNoiseTexture();
  if (noise && (!noise.complete || noise.naturalWidth === 0)) {
    await new Promise(r => { noise.onload = r; noise.onerror = r; });
  }
  bgUniforms.u_noiseTexture = noise;
  bgMount = new ShaderMount(document.getElementById('bg'), godRaysFragmentShader, bgUniforms, {},
    reduceMotion ? 0 : 0.1, undefined, 1, 1400000);
}
startBackdrop().catch(err => console.warn('Paper Shaders backdrop unavailable:', err));

/* Small Fresnel status eye */
const canvas = document.getElementById('orb');
const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: false });
renderer.setClearColor(0x000000, 0);
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
camera.position.set(0, 0, 4.6);

const fresnelUniforms = {
  uTime: { value: 0 }, uColor: { value: new THREE.Color('#5ff2ff') },
  uFresnel: { value: 2.6 }, uBrightness: { value: 0.95 },
  uScan: { value: 1.0 }, uOpacity: { value: 0.9 },
};
const fresnelMat = new THREE.ShaderMaterial({
  uniforms: fresnelUniforms,
  vertexShader: `varying vec3 vN; varying vec3 vV; varying vec2 vUv;
    void main(){ vUv=uv; vec4 mv=modelViewMatrix*vec4(position,1.0);
      vN=normalize(normalMatrix*normal); vV=normalize(-mv.xyz);
      gl_Position=projectionMatrix*mv; }`,
  fragmentShader: `uniform float uTime; uniform vec3 uColor; uniform float uFresnel;
    uniform float uBrightness; uniform float uScan; uniform float uOpacity;
    varying vec3 vN; varying vec3 vV; varying vec2 vUv;
    void main(){ float f=pow(1.0-abs(dot(normalize(vN),normalize(vV))),uFresnel);
      float scan=sin(vUv.y*220.0+uTime*5.0)*0.5+0.5;
      /* Keep the persona hue saturated: no white additive term, no clipping. */
      vec3 col=uColor*(0.32+1.2*f);
      float a=(f*0.85+0.06)*uOpacity*min(uBrightness,1.0)*(0.75+0.25*scan*uScan);
      gl_FragColor=vec4(col,a); }`,
  transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide,
});
const orb = new THREE.Group();
scene.add(orb);
orb.add(new THREE.Mesh(new THREE.SphereGeometry(1.0, 48, 48), fresnelMat));
const coreMat = new THREE.MeshBasicMaterial({ color: 0x04121a, transparent: true, opacity: 0.85 });
orb.add(new THREE.Mesh(new THREE.SphereGeometry(0.94, 24, 24), coreMat));
const irisMat = new THREE.MeshBasicMaterial({ color: 0x5ff2ff, transparent: true, opacity: 0.7,
  blending: THREE.AdditiveBlending, depthWrite: false });
orb.add(new THREE.Mesh(new THREE.SphereGeometry(0.15, 16, 16), irisMat));
let wireMode = 'jarvis';
const wire = new THREE.Mesh(new THREE.IcosahedronGeometry(0.78, 1),
  new THREE.MeshBasicMaterial({ color: 0x5ff2ff, wireframe: true, transparent: true, opacity: 0.4 }));
orb.add(wire);

function setWireGeometry(mode) {
  let geo;
  if (mode === 'ultron') geo = new THREE.OctahedronGeometry(0.84, 1);
  else if (mode === 'friday') geo = new THREE.DodecahedronGeometry(0.8, 0);
  else geo = new THREE.IcosahedronGeometry(0.78, 1);
  wire.geometry.dispose();
  wire.geometry = geo;
  wireMode = mode;
}

const ringMats = [];
for (let i = 0; i < 3; i++) {
  const pts = [];
  for (let a = 0; a <= 128; a++) {
    const th = a / 128 * Math.PI * 2, r = 1.25 + i * 0.22;
    pts.push(new THREE.Vector3(Math.cos(th) * r, Math.sin(th) * r, 0));
  }
  const mat = new THREE.LineDashedMaterial({ color: 0x5ff2ff, transparent: true,
    opacity: 0.5 - i * 0.12, dashSize: 0.05, gapSize: 0.1 });
  const line = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(pts), mat);
  line.computeLineDistances();
  line.rotation.x = (i - 1) * 0.6;
  orb.add(line);
  ringMats.push(mat);
}

const moteGeo = new THREE.BufferGeometry();
const motePos = [];
for (let i = 0; i < 220; i++) {
  const th = Math.random() * Math.PI * 2, ph = Math.acos(2 * Math.random() - 1);
  const r = 1.25 + Math.random() * 0.7;
  motePos.push(r * Math.sin(ph) * Math.cos(th), r * Math.sin(ph) * Math.sin(th), r * Math.cos(ph));
}
moteGeo.setAttribute('position', new THREE.Float32BufferAttribute(motePos, 3));
const moteMat = new THREE.PointsMaterial({ color: 0x5ff2ff, size: 0.02, transparent: true,
  opacity: 0.6, blending: THREE.AdditiveBlending, depthWrite: false });
orb.add(new THREE.Points(moteGeo, moteMat));

const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
const bloom = new UnrealBloomPass(new THREE.Vector2(140, 140), 0.28, 0.5, 0.2);
composer.addPass(bloom);
const ChromaticShader = {
  uniforms: { tDiffuse: { value: null }, amount: { value: 0.0008 } },
  vertexShader: `varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`,
  fragmentShader: `uniform sampler2D tDiffuse; uniform float amount; varying vec2 vUv;
    void main(){ vec2 o=amount*vec2(vUv.x-.5,vUv.y-.5);
      float r=texture2D(tDiffuse,vUv+o).r; float g=texture2D(tDiffuse,vUv).g;
      float b=texture2D(tDiffuse,vUv-o).b; float a=texture2D(tDiffuse,vUv).a;
      gl_FragColor = vec4(r, g, b, a); }`,
};
const chroma = new ShaderPass(ChromaticShader);
composer.addPass(chroma);

let color = '#5ff2ff';
let state = { mode: 'jarvis', display: 'JARVIS', greeting: 'At your service.' };
let activity = 'idle';
let t = 0;
let holoX = 0;
let holoY = 0;
const holo = document.getElementById('holo');
let refreshSeq = 0;   // refresh() only — never invalidates other operations
let stateTimer = null;
let glitchTimer = null;
let micBusy = false;
let micSeq = 0;
let micController = null;
let chatBusy = false;
let partialSeq = 0;

/* Real voice output: Piper WAV served by the HUD, analysed for the waveform. */
const audio = new Audio();
const waveBars = [...document.querySelectorAll('.wave-bar')];
let audioCtx = null;
let analyser = null;
let freqData = null;
let audioActive = false;
let speakEnabled = true;

function ensureAudioGraph() {
  if (audioCtx) return;
  const AC = window.AudioContext || window.webkitAudioContext;
  if (!AC) return;
  audioCtx = new AC();
  try {
    analyser = audioCtx.createAnalyser();
    analyser.fftSize = 128;
    freqData = new Uint8Array(analyser.frequencyBinCount);
    audioCtx.createMediaElementSource(audio).connect(analyser);
    analyser.connect(audioCtx.destination);
  } catch (e) { analyser = null; }
}

async function speak(text) {
  if (!speakEnabled || !text) return;
  ensureAudioGraph();
  if (audioCtx && audioCtx.state === 'suspended') { try { await audioCtx.resume(); } catch (e) { /* no gesture */ } }
  audio.onended = null;
  audio.pause();
  try {
    const r = await fetch('/api/tts', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }),
    });
    if (!r.ok) throw new Error('tts unavailable');
    audio.src = URL.createObjectURL(await r.blob());
    audio.onended = () => { audioActive = false; setState('idle'); };
    audioActive = true;
    setState('speaking');
    await audio.play();
  } catch (e) {
    audioActive = false;
    if (!('speechSynthesis' in window)) { setState('idle'); return; }
    const u = new SpeechSynthesisUtterance(text);
    u.onend = () => { audioActive = false; setState('idle'); };
    audioActive = true;
    setState('speaking');
    speechSynthesis.speak(u);
  }
}

function fetchJson(url, options = {}, timeoutMs = 10000, externalSignal = null) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  if (externalSignal) {
    if (externalSignal.aborted) controller.abort();
    else externalSignal.addEventListener('abort', () => controller.abort(), { once: true });
  }
  return fetch(url, { ...options, signal: controller.signal })
    .then(async r => {
      if (!r.ok) {
        let detail = '';
        try { detail = (await r.json()).error || ''; } catch (e) { /* no body */ }
        const err = new Error('HTTP ' + r.status);
        err.detail = detail;
        throw err;
      }
      return r.json();
    })
    .finally(() => clearTimeout(timer));
}

function applyColor(hex, immediate = false) {
  color = hex;
  document.documentElement.style.setProperty('--c', hex);
  const c = new THREE.Color(hex);
  const animate = hasGsap && !immediate && !reduceMotion;
  if (animate) gsap.to(fresnelUniforms.uColor.value, { r: c.r, g: c.g, b: c.b, duration: 0.3, overwrite: true });
  else fresnelUniforms.uColor.value.set(hex);
  for (const mat of [...ringMats, moteMat, wire.material, irisMat]) {
    if (animate) gsap.to(mat.color, { r: c.r, g: c.g, b: c.b, duration: 0.3, overwrite: true });
    else mat.color.set(hex);
  }
  const deep = new THREE.Color(hex).multiplyScalar(0.1);
  if (animate) gsap.to(coreMat.color, { r: deep.r, g: deep.g, b: deep.b, duration: 0.3, overwrite: true });
  else coreMat.color.copy(deep);
  if (bgMount) {
    bgUniforms.u_colors = [getShaderColorFromString(hex), getShaderColorFromString('#3b2f6b'), getShaderColorFromString('#6b4218')];
    bgMount.setUniforms({ u_colors: bgUniforms.u_colors });
  }
  if (reduceMotion) composer.render();
}

function scheduleIdle(delay) {
  if (stateTimer) clearTimeout(stateTimer);
  stateTimer = setTimeout(() => { stateTimer = null; if (activity !== 'idle') setState('idle'); }, delay);
}

function setState(next) {
  if (next === activity) return;
  activity = next;
  const pill = document.getElementById('statePill');
  if (pill) pill.textContent = next.toUpperCase();
  document.body.classList.remove('state-idle', 'state-listening', 'state-thinking', 'state-speaking');
  document.body.classList.add('state-' + next);
  if (bgMount) bgMount.setSpeed(reduceMotion ? 0 : (next === 'thinking' ? 0.05 : next === 'speaking' ? 0.14 : 0.1));
  if (!reduceMotion && holo) {
    holo.classList.remove('glitch');
    void holo.offsetWidth; /* restart the sweep on every transition */
    holo.classList.add('glitch');
    clearTimeout(glitchTimer);
    glitchTimer = setTimeout(() => holo.classList.remove('glitch'), 320);
  }
  if (next === 'speaking' && !audioActive) scheduleIdle(1600);
  else if (stateTimer) { clearTimeout(stateTimer); stateTimer = null; }
  if (reduceMotion || !hasGsap) { if (reduceMotion) composer.render(); return; }
  const m = MOTION[state.mode] || MOTION.jarvis;
  gsap.killTweensOf([fresnelUniforms.uFresnel, fresnelUniforms.uBrightness, fresnelUniforms.uColor.value, bloom, chroma.uniforms.amount, orb.scale]);
  if (next === 'idle') {
    const p = new THREE.Color(color);
    gsap.to(fresnelUniforms.uColor.value, { r: p.r, g: p.g, b: p.b, duration: 0.3, overwrite: true });
    gsap.to(fresnelUniforms.uFresnel, { value: 2.6, duration: m.duration, ease: m.ease, overwrite: true });
    gsap.to(fresnelUniforms.uBrightness, { value: 0.95, duration: m.duration, overwrite: true });
    gsap.to(bloom, { strength: 0.28, duration: m.duration, overwrite: true });
    gsap.to(chroma.uniforms.amount, { value: 0.0008, duration: m.duration, overwrite: true });
    gsap.to(orb.scale, { x: 1, y: 1, z: 1, duration: m.duration, ease: m.ease, overwrite: true });
  } else if (next === 'listening') {
    gsap.to(fresnelUniforms.uFresnel, { value: 1.9, duration: m.duration, ease: m.ease, overwrite: true });
    gsap.to(fresnelUniforms.uBrightness, { value: 1.3, duration: m.duration, overwrite: true });
    gsap.to(bloom, { strength: 0.5, duration: m.duration, overwrite: true });
    gsap.to(orb.scale, { x: 1 + m.scale, y: 1 + m.scale, z: 1 + m.scale, duration: m.duration, ease: m.ease, overwrite: true });
  } else if (next === 'thinking') {
    gsap.to(fresnelUniforms.uFresnel, { value: 3.3, duration: m.duration, ease: m.ease, overwrite: true });
    gsap.to(fresnelUniforms.uBrightness, { value: 0.75, duration: m.duration, overwrite: true });
    gsap.to(bloom, { strength: 0.22, duration: m.duration, overwrite: true });
    gsap.to(chroma.uniforms.amount, { value: 0.002, duration: m.duration, overwrite: true });
    gsap.to(orb.scale, { x: 0.9, y: 0.9, z: 0.9, duration: m.duration, ease: m.ease, overwrite: true });
  } else if (next === 'speaking') {
    gsap.timeline({ repeat: 2, yoyo: true })
      .to(orb.scale, { x: 1 + m.scale, y: 1 + m.scale, z: 1 + m.scale, duration: 0.16 })
      .to(orb.scale, { x: 1, y: 1, z: 1, duration: 0.16 });
    gsap.to(fresnelUniforms.uBrightness, { value: 1.2, duration: 0.2, overwrite: true });
    gsap.to(bloom, { strength: 0.45, duration: 0.2, overwrite: true });
  }
}

let noticeTimer = null;

function notice(text) {
  const n = document.getElementById('notice');
  if (!n) return;
  n.textContent = text;
  n.classList.add('show');
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { n.classList.remove('show'); n.textContent = ''; }, 4200);
}

function line(text, who, cls) {
  const log = document.getElementById('log');
  const standby = document.getElementById('standby');
  if (standby && (cls === 'you' || cls === 'ai')) standby.classList.add('hidden');
  const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
  const el = document.createElement('div');
  el.className = 'line ' + cls;
  /* Speaker is announced to assistive tech, never printed in the visual transcript. */
  if (who) { const w = document.createElement('span'); w.className = 'sr-only'; w.textContent = who + ' said: '; el.appendChild(w); }
  const txt = document.createElement('span');
  txt.textContent = text;
  el.appendChild(txt);
  log.appendChild(el);
  while (log.children.length > 30) log.removeChild(log.firstChild);
  if (atBottom) log.scrollTop = log.scrollHeight;
  if (hasGsap && !reduceMotion) gsap.from(el, { y: 6, opacity: 0, duration: 0.22 });
}

function applyState(s) {
  state = s;
  document.body.dataset.mode = state.mode;
  if (state.color !== color) applyColor(state.color);
  document.getElementById('name').textContent = state.display;
  document.getElementById('tagline').textContent = state.tagline;
  const orbName = document.getElementById('orbName');
  const orbTag = document.getElementById('orbTag');
  if (orbName) orbName.textContent = state.display;
  if (orbTag) orbTag.textContent = state.tagline;
  const mobileInitial = document.getElementById('mobileInitial');
  if (mobileInitial) mobileInitial.textContent = state.display[0];
  if (wireMode !== state.mode) setWireGeometry(state.mode);
  document.querySelectorAll('.mode-btn').forEach(b => {
    const active = b.dataset.mode === state.mode;
    b.classList.toggle('active', active);
    b.setAttribute('aria-pressed', String(active));
  });
  /* The backend knows what it is actually doing; only promote non-idle states so
     a locally-animated speaking state isn't cut off by an idle poll. */
  if (s.activity && s.activity !== 'idle' && s.activity !== activity) setState(s.activity);
}

async function refresh() {
  const seq = ++refreshSeq;
  let next;
  try { next = await fetchJson('/api/state', {}, 5000); } catch (e) { return; }
  if (seq !== refreshSeq) return;
  applyState(next);
}

async function updateTelemetry() {
  try {
    const d = await fetchJson('/api/telemetry', {}, 5000);
    for (const [id, value] of Object.entries({
      tmCpu: d.cpu_cores + ' cores', tmMem: d.memory_percent + '%', tmDisk: d.disk_used_gb + ' GB',
    })) {
      const n = document.getElementById(id);
      if (n) n.textContent = value;
    }
    const rem = await fetchJson('/api/reminders', {}, 5000).catch(() => ({ pending: [] }));
    document.getElementById('reminders').textContent = rem.pending.length ? rem.pending.length + ' PENDING' : '';
  } catch (e) { /* non-critical */ }
}

async function sendChat() {
  const input = document.getElementById('msg');
  const send = document.getElementById('send');
  const text = input.value.trim();
  if (!text || chatBusy) return;
  chatBusy = true;
  input.value = '';
  input.disabled = true;
  send.disabled = true;
  line(text, 'YOU', 'you');
  setState('thinking');
  let delivered = false;
  try {
    const r = await fetchJson('/api/chat', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }),
    }, 20000);
    applyState(r);
    line(r.reply, r.display, 'ai');
    delivered = true;
    speak(r.reply);
  } catch (e) {
    notice('NO RESPONSE - command failed. Retry.');
    setState('idle');
  } finally {
    chatBusy = false;
    input.disabled = false;
    send.disabled = false;
    input.focus();
    if (!delivered && activity === 'thinking') setState('idle');
  }
}

async function pollPartial() {
  const seq = partialSeq;
  const node = document.getElementById('partial');
  if (!micBusy || seq !== partialSeq) { node.textContent = ''; return; }
  try {
    const d = await fetchJson('/api/partial', {}, 2000);
    if (!micBusy || seq !== partialSeq) return;
    node.textContent = d.activity === 'listening' && d.text ? 'hearing: ' + d.text : '';
  } catch (e) { /* non-critical */ }
}

async function listenOnce() {
  const mic = document.getElementById('mic');
  if (micBusy) {
    /* Second activation really stops the turn — the label promises it. */
    micController?.abort();
    try { await fetchJson('/api/listen-cancel', { method: 'POST' }, 3000); } catch (e) { /* best effort */ }
    micSeq++;
    partialSeq++;
    micBusy = false;
    micController = null;
    mic.classList.remove('active');
    mic.setAttribute('aria-pressed', 'false');
    mic.setAttribute('aria-label', 'MIC — activate to listen');
    document.getElementById('partial').textContent = '';
    notice('LISTENING STOPPED');
    setState('idle');
    return;
  }
  micBusy = true;
  const seq = ++micSeq;
  partialSeq++;
  micController = new AbortController();
  mic.classList.add('active');
  mic.setAttribute('aria-pressed', 'true');
  mic.setAttribute('aria-label', 'MIC — listening, activate to stop');
  document.getElementById('partial').textContent = 'listening...';
  setState('listening');
  const timer = setInterval(pollPartial, 600);
  try {
    const r = await fetchJson('/api/listen-once', { method: 'POST' }, 120000, micController.signal);
    if (seq !== micSeq) return;
    if (r.cancelled) { notice('LISTENING STOPPED'); setState('idle'); }
    else if (r.error) { notice('MIC ERROR - ' + r.error); setState('idle'); }
    else {
      if (r.transcript) line(r.transcript, 'YOU', 'you');
      else notice('No speech detected.');
      if (r.reply) { line(r.reply, state.display, 'ai'); speak(r.reply); }
    }
  } catch (e) {
    if (seq !== micSeq || e.name === 'AbortError') return;
    notice('MIC FAILED - ' + (e.detail || 'retry command.'));
    setState('idle');
  } finally {
    clearInterval(timer);
    if (seq === micSeq) {
      partialSeq++;
      micBusy = false;
      micController = null;
      mic.classList.remove('active');
      mic.setAttribute('aria-pressed', 'false');
      mic.setAttribute('aria-label', 'MIC — activate to listen');
      document.getElementById('partial').textContent = '';
      if (activity !== 'idle') scheduleIdle(900);
    }
  }
}

document.querySelectorAll('.mode-btn').forEach(b => {
  b.onclick = async () => {
    if (b.classList.contains('active')) return;
    if (hasGsap && !reduceMotion) {
      gsap.fromTo(orb.scale, { x: 0.7, y: 0.7, z: 0.7 }, { x: 1, y: 1, z: 1, duration: 0.5, ease: 'back.out(2)' });
    }
    setState('thinking');
    scheduleIdle(600);
    try {
      const result = await fetchJson('/api/mode', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode: b.dataset.mode }),
      }, 8000);
      applyState(result);
      line(result.greeting, result.display, 'ai');
      speak(result.greeting);
    } catch (e) {
      notice('MODE CHANGE FAILED - retry.');
    }
  };
});

document.getElementById('send').onclick = sendChat;
document.getElementById('msg').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.isComposing) sendChat(); });
document.getElementById('mic').onclick = listenOnce;
const soundBtn = document.getElementById('sound');
if (soundBtn) soundBtn.onclick = () => {
  speakEnabled = !speakEnabled;
  soundBtn.setAttribute('aria-pressed', String(speakEnabled));
  soundBtn.setAttribute('aria-label', speakEnabled ? 'VOL — voice output on' : 'MUTE — voice output off');
  soundBtn.textContent = speakEnabled ? 'VOL' : 'MUTE';
  if (!speakEnabled) { audio.pause(); audioActive = false; }
};
document.querySelectorAll('.hint').forEach(h => {
  h.onclick = () => {
    const input = document.getElementById('msg');
    input.value = h.dataset.hint;
    input.focus();
  };
});

function resize() {
  const size = canvas.clientWidth || 140;
  renderer.setSize(size, size, false);
  composer.setSize(size, size);
  camera.aspect = 1;
  camera.updateProjectionMatrix();
  composer.render();
}
window.addEventListener('resize', resize);

window.addEventListener('pointermove', (e) => {
  /* Never move the hit targets under the user's cursor. */
  if (e.target.closest && e.target.closest('main, aside, header, button, input')) {
    holoX = 0; holoY = 0;
    return;
  }
  holoX = (0.5 - e.clientX / window.innerWidth) * 5;
  holoY = (e.clientY / window.innerHeight - 0.5) * 4;
});

motionQuery.addEventListener('change', (e) => {
  reduceMotion = e.matches;
  if (reduceMotion && bgMount) bgMount.setSpeed(0);
  if (!reduceMotion) animate();
});

let animating = false;
function animate() {
  if (reduceMotion || animating) return;
  animating = true;
  requestAnimationFrame(function frame() {
    if (reduceMotion) { animating = false; return; }
    requestAnimationFrame(frame);
    if (holo) {
      holo.style.setProperty('--tiltY', holoX.toFixed(2) + 'deg');
      holo.style.setProperty('--tiltX', holoY.toFixed(2) + 'deg');
    }
    t += 0.01;
    fresnelUniforms.uTime.value = t;
    wire.rotation.y += MOTION[state.mode]?.ring || 0.0025;
    wire.rotation.x += 0.001;
    orb.rotation.y += (MOTION[state.mode]?.ring || 0.0025) * 0.5;
    ringMats.forEach((m, i) => { m.opacity = Math.max(0.1, (0.5 - i * 0.12) + Math.sin(t + i) * 0.08); });
    if (audioActive && analyser) {
      analyser.getByteFrequencyData(freqData);
      waveBars.forEach((bar, i) => {
        const v = freqData[Math.floor(i * freqData.length / waveBars.length)] / 255;
        bar.style.transform = 'scaleY(' + (0.4 + v * 5).toFixed(2) + ')';
      });
    } else {
      waveBars.forEach(bar => { bar.style.transform = 'scaleY(0.6)'; });
    }
    composer.render();
  });
}

function boot() {
  const overlay = document.getElementById('boot');
  if (!reduceMotion && holo) {
    setTimeout(() => {
      holo.classList.add('projecting');
      setTimeout(() => holo.classList.remove('projecting'), 1100);
    }, 1050);
  }
  if (reduceMotion || !hasGsap) { overlay.style.display = 'none'; return; }
  setTimeout(() => {
    overlay.style.display = 'none';
    gsap.set('.mode-btn', { clearProps: 'opacity,transform,translate,rotate,scale' });
    gsap.set(orb.scale, { x: 1, y: 1, z: 1 });
  }, 1500);
  gsap.timeline({ onComplete: () => { overlay.style.display = 'none'; } })
    .from('.boot-bar', { scaleX: 0, duration: 1, ease: 'power2.inOut' })
    .to(overlay, { autoAlpha: 0, duration: 0.3 })
    .from('.mode-btn', { x: -12, opacity: 0, stagger: 0.06, duration: 0.3 }, '-=.1');
}

resize();
applyColor('#5ff2ff', true);
animate();
boot();
notice('COMMAND INTERFACE ONLINE - AWAITING INPUT');
refresh();
updateTelemetry();
setInterval(refresh, 2200);
setInterval(updateTelemetry, 6000);
