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
const PERSONA = {
  jarvis: { spin: 0.4, morph: 0.35, bloom: 0.18 },
  friday: { spin: 0.75, morph: 0.5, bloom: 0.2 },
  ultron: { spin: 0.22, morph: 0.18, bloom: 0.24 },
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

/* Volumetric particle core: a morphing nebula inside a thin projection ring. */
const canvas = document.getElementById('orb');
const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: false });
renderer.setClearColor(0x000000, 0);
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
camera.position.set(0, 0, 4.6);

const orb = new THREE.Group();
scene.add(orb);

const CLOUD_COUNT = 5200;
const cloudGeo = new THREE.BufferGeometry();
const cloudPos = new Float32Array(CLOUD_COUNT * 3);
const cloudSeed = new Float32Array(CLOUD_COUNT);
const cloudSize = new Float32Array(CLOUD_COUNT);
for (let i = 0; i < CLOUD_COUNT; i++) {
  const th = Math.random() * Math.PI * 2;
  const ph = Math.acos(2 * Math.random() - 1);
  const r = 0.5 + Math.pow(Math.random(), 0.35) * 0.55;
  cloudPos[i * 3] = r * Math.sin(ph) * Math.cos(th);
  cloudPos[i * 3 + 1] = r * Math.sin(ph) * Math.sin(th);
  cloudPos[i * 3 + 2] = r * Math.cos(ph) * 0.85;
  cloudSeed[i] = Math.random();
  cloudSize[i] = 1.1 + Math.random() * 2.4;
}
cloudGeo.setAttribute('position', new THREE.BufferAttribute(cloudPos, 3));
cloudGeo.setAttribute('aSeed', new THREE.BufferAttribute(cloudSeed, 1));
cloudGeo.setAttribute('aSize', new THREE.BufferAttribute(cloudSize, 1));

const cloudUniforms = {
  uTime: { value: 0 }, uMorph: { value: 0.35 }, uBrightness: { value: 0.95 },
  uCore: { value: new THREE.Color('#ffb347').lerp(new THREE.Color('#5ff2ff'), 0.25) },
  uEdge: { value: new THREE.Color('#5ff2ff') },
};
const cloudMat = new THREE.ShaderMaterial({
  uniforms: cloudUniforms,
  vertexShader: `uniform float uTime; uniform float uMorph; uniform float uBrightness;
    attribute float aSeed; attribute float aSize;
    varying float vRad; varying float vSeed;
    void main(){
      float s = aSeed;
      float ang = s * 6.2831853;
      float radius = length(position.xy);
      float swirl = uTime * (0.35 + fract(s * 13.7) * 0.25) + radius * 2.8;
      vec3 disc = vec3(cos(ang + swirl) * radius * 1.15,
                       sin(ang + swirl) * radius * 1.15,
                       position.z * 0.18 + sin(ang * 3.0 + uTime * 0.7) * 0.12);
      float n = sin(position.x * 3.1 + uTime * 0.9 + s * 10.0)
              * cos(position.y * 2.7 - uTime * 0.7 + s * 6.0);
      vec3 blob = position * (1.0 + 0.18 * n);
      float morph = clamp(uMorph + 0.22 * sin(uTime * 0.18), 0.0, 1.0);
      vec3 p = mix(blob, disc, morph);
      p *= 1.0 + 0.05 * sin(uTime * 0.8 + s * 20.0);
      vRad = clamp(length(p.xy) / 1.15, 0.0, 1.0);
      vSeed = s;
      vec4 mv = modelViewMatrix * vec4(p, 1.0);
      gl_PointSize = aSize * (14.0 / -mv.z) * (0.7 + 0.5 * uBrightness);
      gl_Position = projectionMatrix * mv;
    }`,
  fragmentShader: `uniform vec3 uCore; uniform vec3 uEdge; uniform float uBrightness;
    varying float vRad; varying float vSeed;
    void main(){
      float d = length(gl_PointCoord - 0.5);
      if (d > 0.5) discard;
      float soft = pow(smoothstep(0.5, 0.0, d), 1.6);
      vec3 col = mix(uCore, uEdge, vRad * 0.85);
      col += uCore * 0.3 * (0.5 + 0.5 * sin(vSeed * 41.0));
      gl_FragColor = vec4(col, soft * 0.055 * uBrightness);
    }`,
  transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
});
orb.add(new THREE.Points(cloudGeo, cloudMat));

const ringPts = [];
for (let a = 0; a <= 160; a++) {
  const th = a / 160 * Math.PI * 2;
  ringPts.push(new THREE.Vector3(Math.cos(th) * 1.28, Math.sin(th) * 1.28, 0));
}
const ringMat = new THREE.LineBasicMaterial({ color: 0xe0b878, transparent: true, opacity: 0.5 });
orb.add(new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(ringPts), ringMat));
const ring2Pts = ringPts.map(p => p.clone().multiplyScalar(1.14));
const ring2Mat = new THREE.LineBasicMaterial({ color: 0xff453a, transparent: true, opacity: 0 });
const ring2 = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(ring2Pts), ring2Mat);
orb.add(ring2);

const starGeo = new THREE.BufferGeometry();
const starPos = [];
for (let i = 0; i < 260; i++) {
  starPos.push((Math.random() - 0.5) * 9, (Math.random() - 0.5) * 9, -3 - Math.random() * 2);
}
starGeo.setAttribute('position', new THREE.Float32BufferAttribute(starPos, 3));
scene.add(new THREE.Points(starGeo, new THREE.PointsMaterial({
  color: 0xbfe9f5, size: 0.018, transparent: true, opacity: 0.5, depthWrite: false,
})));

const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
const bloom = new UnrealBloomPass(new THREE.Vector2(140, 140), 0.18, 0.5, 0.2);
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
let motionPaused = motionQuery.matches;
let glitchArmed = false;
let speakSeq = 0;
let activitySeq = 0;
let pendingAiLine = null;
let objectUrl = null;
const motionOff = () => motionPaused;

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
  const seq = ++speakSeq;
  const actSeq = activitySeq;
  if ('speechSynthesis' in window) speechSynthesis.cancel();
  ensureAudioGraph();
  if (audioCtx && audioCtx.state === 'suspended') { try { await audioCtx.resume(); } catch (e) { /* no gesture */ } }
  audio.onended = null;
  audio.pause();
  clearTimeout(stateTimer);
  stateTimer = null;
  const finish = () => {
    if (seq !== speakSeq) return;
    audioActive = false;
    if (activitySeq === actSeq && activity === 'speaking') setState('idle');
  };
  try {
    const r = await fetch('/api/tts', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }),
    });
    if (!r.ok) throw new Error('tts unavailable');
    const url = URL.createObjectURL(await r.blob());
    if (seq !== speakSeq) { URL.revokeObjectURL(url); return; }
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    objectUrl = url;
    audio.src = objectUrl;
    audio.onended = finish;
    audioActive = true;
    setState('speaking');
    await audio.play();
  } catch (e) {
    if (seq !== speakSeq) return;
    audioActive = false;
    if (pendingAiLine) { pendingAiLine.removeAttribute('aria-hidden'); pendingAiLine = null; }
    if (!('speechSynthesis' in window)) { setState('idle'); return; }
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.onend = finish;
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
  const edge = new THREE.Color(hex);
  const core = new THREE.Color('#ffb347').lerp(edge, 0.25);
  const ring = edge.clone().lerp(new THREE.Color('#ffffff'), 0.12);
  ring2Mat.color.copy(edge);
  ring2Mat.opacity = state.mode === 'ultron' ? 0.55 : 0;
  const animate = hasGsap && !immediate && !motionOff();
  for (const [uniform, target] of [[cloudUniforms.uEdge, edge], [cloudUniforms.uCore, core]]) {
    if (animate) gsap.to(uniform.value, { r: target.r, g: target.g, b: target.b, duration: 0.35, overwrite: true });
    else uniform.value.copy(target);
  }
  if (animate) gsap.to(ringMat.color, { r: ring.r, g: ring.g, b: ring.b, duration: 0.35, overwrite: true });
  else ringMat.color.copy(ring);
  /* The backdrop keeps its own palette — only the orb carries persona color. */
  if (motionOff()) composer.render();
}

function scheduleIdle(delay) {
  if (stateTimer) clearTimeout(stateTimer);
  stateTimer = setTimeout(() => { stateTimer = null; if (activity !== 'idle') setState('idle'); }, delay);
}

function setState(next) {
  if (next === activity) return;
  activity = next;
  activitySeq++;
  const pill = document.getElementById('statePill');
  if (pill) pill.textContent = next.toUpperCase();
  const announcer = document.getElementById('stateAnnounce');
  const noticeNode = document.getElementById('notice');
  if (announcer && noticeNode && !noticeNode.textContent) {
    announcer.textContent = state.display + ' is ' + next;
  }
  document.body.classList.remove('state-idle', 'state-listening', 'state-thinking', 'state-speaking');
  document.body.classList.add('state-' + next);
  if (bgMount) bgMount.setSpeed(motionOff() ? 0 : (next === 'thinking' ? 0.05 : next === 'speaking' ? 0.14 : 0.1));
  /* Glitch is an explicit accent, not a metronome for every state change. */
  if (glitchArmed && !motionOff() && holo) {
    holo.classList.remove('glitch');
    void holo.offsetWidth;
    holo.classList.add('glitch');
    clearTimeout(glitchTimer);
    glitchTimer = setTimeout(() => holo.classList.remove('glitch'), 320);
    glitchArmed = false;
  }
  if (next === 'speaking' && !audioActive) scheduleIdle(1600);
  else if (stateTimer) { clearTimeout(stateTimer); stateTimer = null; }
  if (motionOff() || !hasGsap) { if (motionOff()) composer.render(); return; }
  const m = MOTION[state.mode] || MOTION.jarvis;
  gsap.killTweensOf([cloudUniforms.uMorph, cloudUniforms.uBrightness, bloom, chroma.uniforms.amount, orb.scale]);
  if (next === 'idle') {
    const fx = PERSONA[state.mode] || PERSONA.jarvis;
    gsap.to(cloudUniforms.uMorph, { value: fx.morph, duration: m.duration, ease: m.ease, overwrite: true });
    gsap.to(cloudUniforms.uBrightness, { value: 0.95, duration: m.duration, overwrite: true });
    gsap.to(bloom, { strength: fx.bloom, duration: m.duration, overwrite: true });
    gsap.to(chroma.uniforms.amount, { value: 0.0008, duration: m.duration, overwrite: true });
    gsap.to(orb.scale, { x: 1, y: 1, z: 1, duration: m.duration, ease: m.ease, overwrite: true });
  } else if (next === 'listening') {
    gsap.to(cloudUniforms.uMorph, { value: 0.72, duration: m.duration, ease: m.ease, overwrite: true });
    gsap.to(cloudUniforms.uBrightness, { value: 1.25, duration: m.duration, overwrite: true });
    gsap.to(bloom, { strength: 0.35, duration: m.duration, overwrite: true });
    gsap.to(orb.scale, { x: 1 + m.scale, y: 1 + m.scale, z: 1 + m.scale, duration: m.duration, ease: m.ease, overwrite: true });
  } else if (next === 'thinking') {
    gsap.to(cloudUniforms.uMorph, { value: 0.12, duration: m.duration, ease: m.ease, overwrite: true });
    gsap.to(cloudUniforms.uBrightness, { value: 0.8, duration: m.duration, overwrite: true });
    gsap.to(bloom, { strength: 0.15, duration: m.duration, overwrite: true });
    gsap.to(chroma.uniforms.amount, { value: 0.002, duration: m.duration, overwrite: true });
    gsap.to(orb.scale, { x: 0.9, y: 0.9, z: 0.9, duration: m.duration, ease: m.ease, overwrite: true });
  } else if (next === 'speaking') {
    gsap.timeline({ repeat: 2, yoyo: true })
      .to(orb.scale, { x: 1 + m.scale, y: 1 + m.scale, z: 1 + m.scale, duration: 0.16 })
      .to(orb.scale, { x: 1, y: 1, z: 1, duration: 0.16 });
    gsap.to(cloudUniforms.uBrightness, { value: 1.2, duration: 0.2, overwrite: true });
    gsap.to(bloom, { strength: 0.3, duration: 0.2, overwrite: true });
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
  /* Piper reads AI replies aloud; keep the log live but hide that one node
     from assistive tech so the same sentence isn't announced twice. */
  if (cls === 'ai' && speakEnabled) { el.setAttribute('aria-hidden', 'true'); pendingAiLine = el; }
  log.appendChild(el);
  while (log.children.length > 30) log.removeChild(log.firstChild);
  if (atBottom) log.scrollTop = log.scrollHeight;
  if (hasGsap && !motionOff()) gsap.from(el, { y: 6, opacity: 0, duration: 0.22 });
}

function applyState(s) {
  state = s;
  document.body.dataset.mode = state.mode;
  ring2Mat.opacity = state.mode === 'ultron' ? 0.55 : 0;
  if (state.color !== color) applyColor(state.color);
  const orbName = document.getElementById('orbName');
  const orbTag = document.getElementById('orbTag');
  if (orbName) orbName.textContent = state.display;
  if (orbTag) orbTag.textContent = state.tagline;
  const mobileInitial = document.getElementById('mobileInitial');
  if (mobileInitial) mobileInitial.textContent = state.display[0];
  document.querySelectorAll('.mode-btn').forEach(b => {
    const active = b.dataset.mode === state.mode;
    b.classList.toggle('active', active);
    b.setAttribute('aria-pressed', String(active));
  });
  /* The backend knows what it is actually doing; only promote non-idle states so
     a locally-animated speaking state isn't cut off by an idle poll. */
  if (s.activity && s.activity !== 'idle' && s.activity !== activity &&
      (!audioActive || s.activity === 'speaking')) setState(s.activity);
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
    glitchArmed = true;
    if (hasGsap && !motionOff()) {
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
  if (!speakEnabled) {
    speakSeq++; /* invalidate any in-flight utterance */
    audio.onended = null;
    audio.pause();
    audio.removeAttribute('src');
    audio.load();
    if (objectUrl) { URL.revokeObjectURL(objectUrl); objectUrl = null; }
    if ('speechSynthesis' in window) speechSynthesis.cancel();
    audioActive = false;
    clearTimeout(stateTimer);
    stateTimer = null;
    if (pendingAiLine) { pendingAiLine.removeAttribute('aria-hidden'); pendingAiLine = null; }
    if (activity === 'speaking') setState('idle');
  }
};
const motionBtn = document.getElementById('motion');
function syncMotionButton() {
  if (!motionBtn) return;
  const off = motionOff();
  motionBtn.setAttribute('aria-pressed', String(!off));
  motionBtn.setAttribute('aria-label', off ? 'MOTION — resume interface motion' : 'MOTION — pause interface motion');
  motionBtn.textContent = off ? 'STILL' : 'MOTION';
  document.body.classList.toggle('motion-paused', off);
}
if (motionBtn) motionBtn.onclick = () => {
  motionPaused = !motionPaused;
  syncMotionButton();
  document.body.classList.toggle('motion-allowed', !motionOff());
  if (bgMount) bgMount.setSpeed(motionOff() ? 0 : 0.1);
  if (!motionOff()) animate();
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
  motionPaused = e.matches;
  syncMotionButton();
  document.body.classList.toggle('motion-allowed', !motionOff());
  if (motionOff() && bgMount) bgMount.setSpeed(0);
  if (!motionOff()) animate();
});

let animating = false;
function animate() {
  if (motionOff() || animating) return;
  animating = true;
  requestAnimationFrame(function frame() {
    if (motionOff()) { animating = false; return; }
    requestAnimationFrame(frame);
    if (holo) {
      holo.style.setProperty('--tiltY', holoX.toFixed(2) + 'deg');
      holo.style.setProperty('--tiltX', holoY.toFixed(2) + 'deg');
    }
    t += 0.01;
    cloudUniforms.uTime.value = t;
    orb.rotation.y += (MOTION[state.mode]?.ring || 0.0025) * (PERSONA[state.mode]?.spin || 0.4);
    ring2.rotation.z -= (MOTION[state.mode]?.ring || 0.0025) * 1.6;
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
  if (!motionOff() && holo) {
    setTimeout(() => {
      holo.classList.add('projecting');
      setTimeout(() => holo.classList.remove('projecting'), 1100);
    }, 1050);
  }
  if (motionOff() || !hasGsap) { overlay.style.display = 'none'; return; }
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
syncMotionButton();
applyColor('#5ff2ff', true);
animate();
boot();
notice('COMMAND INTERFACE ONLINE - AWAITING INPUT');
refresh();
updateTelemetry();
setInterval(refresh, 2200);
setInterval(updateTelemetry, 6000);
