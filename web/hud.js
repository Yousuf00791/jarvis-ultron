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
/* Persona profiles drive both the WebGL core and the ring system:
   JARVIS is a precise single ringed instrument, FRIDAY a warm double halo,
   ULTRON a cold dense core inside two counter-rotating rings. */
const PERSONA = {
  jarvis: { spin: 0.4, morph: 0.3, bloom: 0.2, core: '#f4ffff', ring: '#9df9ff',
    ring2: 0, ticks: 0.55, dust: 0.42, halo: 0.4, ringOpacity: 0.55, ring2Speed: 0 },
  friday: { spin: 0.85, morph: 0.56, bloom: 0.24, core: '#ffe9c2', ring: '#ffd27a',
    ring2: 0.3, ticks: 0.22, dust: 0.55, halo: 0.46, ringOpacity: 0.5, ring2Speed: 0.45 },
  ultron: { spin: 0.26, morph: 0.14, bloom: 0.3, core: '#ffd9d2', ring: '#ff6a5c',
    ring2: 0.5, ticks: 0.34, dust: 0.22, halo: 0.34, ringOpacity: 0.58, ring2Speed: 1.7 },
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
renderer.setClearAlpha(0);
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
  /* 42% of particles form a tight, hot nucleus; the rest are the outer nebula. */
  const core = i < CLOUD_COUNT * 0.42;
  const u = Math.random();
  const r = core ? Math.pow(u, 0.75) * 0.46 : 0.42 + Math.pow(u, 0.55) * 0.68;
  cloudPos[i * 3] = r * Math.sin(ph) * Math.cos(th);
  cloudPos[i * 3 + 1] = r * Math.sin(ph) * Math.sin(th);
  cloudPos[i * 3 + 2] = r * Math.cos(ph) * 0.82;
  cloudSeed[i] = Math.random();
  cloudSize[i] = core ? 1.3 + Math.random() * 1.8 : 0.8 + Math.random() * 2.5;
}
cloudGeo.setAttribute('position', new THREE.BufferAttribute(cloudPos, 3));
cloudGeo.setAttribute('aSeed', new THREE.BufferAttribute(cloudSeed, 1));
cloudGeo.setAttribute('aSize', new THREE.BufferAttribute(cloudSize, 1));

const cloudUniforms = {
  uTime: { value: 0 }, uMorph: { value: 0.35 }, uBrightness: { value: 0.95 }, uVoice: { value: 0 },
  uCore: { value: new THREE.Color('#f4ffff') },
  uEdge: { value: new THREE.Color('#5ff2ff') },
};
const cloudMat = new THREE.ShaderMaterial({
  uniforms: cloudUniforms,
  vertexShader: `uniform float uTime; uniform float uMorph; uniform float uBrightness; uniform float uVoice;
    attribute float aSeed; attribute float aSize;
    varying float vRad; varying float vSeed;
    void main(){
      float s = aSeed;
      float ang = s * 6.2831853;
      float radius = length(position.xy);
      float swirl = uTime * (0.26 + fract(s * 13.7) * 0.34) + radius * 2.6;
      vec3 disc = vec3(cos(ang + swirl) * radius * 1.22,
                       sin(ang + swirl) * radius * 1.22,
                       position.z * 0.2 + sin(ang * 3.0 + uTime * 0.7) * 0.1);
      float n = sin(position.x * 3.1 + uTime * 0.9 + s * 10.0)
              * cos(position.y * 2.7 - uTime * 0.7 + s * 6.0);
      vec3 blob = position * (1.0 + 0.18 * n);
      float morph = clamp(uMorph + 0.2 * sin(uTime * 0.18), 0.0, 1.0);
      vec3 p = mix(blob, disc, morph);
      p *= 1.0 + 0.05 * sin(uTime * 0.8 + s * 20.0) + uVoice * 0.04 * sin(s * 31.0);
      vRad = clamp(length(p.xy) / 1.12, 0.0, 1.0);
      vSeed = s;
      vec4 mv = modelViewMatrix * vec4(p, 1.0);
      gl_PointSize = aSize * (15.0 / -mv.z) * (0.72 + 0.5 * uBrightness) * (1.0 + uVoice * 0.35);
      gl_Position = projectionMatrix * mv;
    }`,
  fragmentShader: `uniform vec3 uCore; uniform vec3 uEdge; uniform float uBrightness;
    uniform float uVoice; uniform float uTime;
    varying float vRad; varying float vSeed;
    void main(){
      float d = length(gl_PointCoord - 0.5);
      if (d > 0.5) discard;
      float soft = pow(smoothstep(0.5, 0.0, d), 1.8);
      float k = smoothstep(0.0, 1.0, vRad);
      vec3 col = mix(uCore, uEdge, k * 0.9);
      float spark = 0.78 + 0.22 * sin(vSeed * 47.0 + uTime * 2.2);
      float heat = 1.0 + (1.0 - k) * 0.45;
      float alpha = soft * uBrightness * (0.056 + 0.012 * uVoice) * (0.5 + 0.55 * k);
      gl_FragColor = vec4(col * spark * heat, alpha);
    }`,
  transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
});
const cloud = new THREE.Points(cloudGeo, cloudMat);
orb.add(cloud);

/* Soft volumetric halo so the nucleus reads as a light source, not a spray of dots. */
function makeHaloTexture() {
  const cv = document.createElement('canvas');
  cv.width = cv.height = 128;
  const g = cv.getContext('2d');
  const grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  grd.addColorStop(0, 'rgba(255,255,255,.95)');
  grd.addColorStop(0.18, 'rgba(255,255,255,.5)');
  grd.addColorStop(0.42, 'rgba(255,255,255,.16)');
  grd.addColorStop(0.72, 'rgba(255,255,255,.04)');
  grd.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = grd;
  g.fillRect(0, 0, 128, 128);
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}
const haloMat = new THREE.SpriteMaterial({
  map: makeHaloTexture(), color: 0x5ff2ff, blending: THREE.AdditiveBlending,
  transparent: true, opacity: 0.4, depthWrite: false,
});
const halo = new THREE.Sprite(haloMat);
halo.scale.set(2.75, 2.75, 1);
halo.position.z = -0.4;
orb.add(halo);

/* Orbital dust: sparse motes circling just outside the nebula for depth. */
const DUST_COUNT = 900;
const dustGeo = new THREE.BufferGeometry();
const dustPos = new Float32Array(DUST_COUNT * 3);
for (let i = 0; i < DUST_COUNT; i++) {
  const th = Math.random() * Math.PI * 2;
  const r = 1.1 + Math.pow(Math.random(), 0.7) * 0.62;
  dustPos[i * 3] = Math.cos(th) * r;
  dustPos[i * 3 + 1] = Math.sin(th) * r;
  dustPos[i * 3 + 2] = (Math.random() - 0.5) * 0.22;
}
dustGeo.setAttribute('position', new THREE.BufferAttribute(dustPos, 3));
const dustMat = new THREE.PointsMaterial({
  color: 0x9df9ff, size: 0.022, transparent: true, opacity: 0.4,
  blending: THREE.AdditiveBlending, depthWrite: false,
});
const dust = new THREE.Points(dustGeo, dustMat);
orb.add(dust);

function ringArc(radius, startDeg, sweepDeg, steps = 22) {
  const pts = [];
  for (let i = 0; i <= steps; i++) {
    const th = (startDeg + sweepDeg * i / steps) * Math.PI / 180;
    pts.push(new THREE.Vector3(Math.cos(th) * radius, Math.sin(th) * radius, 0));
  }
  return pts;
}
const ringPts = [];
for (let a = 0; a <= 180; a++) {
  const th = a / 180 * Math.PI * 2;
  ringPts.push(new THREE.Vector3(Math.cos(th) * 1.42, Math.sin(th) * 1.42, 0));
}
const ringMat = new THREE.LineBasicMaterial({ color: 0x9df9ff, transparent: true, opacity: 0.55 });
orb.add(new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(ringPts), ringMat));
/* The second ring is a segmented orbit: its counter-rotation is readable,
   unlike a featureless circle turning on its own axis. */
const ring2Pts = [];
for (const start of [4, 94, 184, 274]) {
  const arc = ringArc(1.66, start, 62);
  for (let i = 0; i < arc.length - 1; i++) ring2Pts.push(arc[i], arc[i + 1]);
}
const ring2Mat = new THREE.LineBasicMaterial({ color: 0x5ff2ff, transparent: true, opacity: 0 });
const ring2 = new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(ring2Pts), ring2Mat);
orb.add(ring2);

/* Instrument ticks between the rings — JARVIS's precision scale. */
const tickPts = [];
for (let i = 0; i < 60; i++) {
  const th = i / 60 * Math.PI * 2;
  const r1 = 1.49;
  const r2 = i % 5 === 0 ? 1.57 : 1.53;
  tickPts.push(new THREE.Vector3(Math.cos(th) * r1, Math.sin(th) * r1, 0));
  tickPts.push(new THREE.Vector3(Math.cos(th) * r2, Math.sin(th) * r2, 0));
}
const tickMat = new THREE.LineBasicMaterial({ color: 0x9df9ff, transparent: true, opacity: 0.55 });
const ticks = new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(tickPts), tickMat);
orb.add(ticks);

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
let modeSeq = 0;
let pendingAiLine = null;
let objectUrl = null;
let voiceEnergy = 0;
let haloBase = 0.4;
let ringBase = 0.55;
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

function revealAiLine() {
  if (pendingAiLine) { pendingAiLine.removeAttribute('aria-hidden'); pendingAiLine = null; }
}

/* Barge-in: stop whatever is currently being spoken and hand the spoken line
   back to assistive tech immediately. */
function stopSpeech() {
  speakSeq++;
  audio.onended = null;
  audio.pause();
  audio.removeAttribute('src');
  audio.load();
  if (objectUrl) { URL.revokeObjectURL(objectUrl); objectUrl = null; }
  if ('speechSynthesis' in window) speechSynthesis.cancel();
  audioActive = false;
  voiceEnergy = 0;
  cloudUniforms.uVoice.value = 0;
  clearTimeout(stateTimer);
  stateTimer = null;
  revealAiLine();
}

async function speak(text) {
  if (!speakEnabled || !text) return;
  const seq = ++speakSeq;
  /* Cancel any pending idle fallback before any await: TTS synthesis can outlast
     the grace timer and would otherwise flash IDLE over a hidden line. */
  clearTimeout(stateTimer);
  stateTimer = null;
  if ('speechSynthesis' in window) speechSynthesis.cancel();
  ensureAudioGraph();
  if (audioCtx && audioCtx.state === 'suspended') { try { await audioCtx.resume(); } catch (e) { /* no gesture */ } }
  audio.onended = null;
  audio.pause();
  /* seq already invalidates superseded utterances (new speak / stopSpeech). */
  const finish = () => {
    if (seq !== speakSeq) return;
    audioActive = false;
    revealAiLine();
    if (activity === 'speaking') setState('idle');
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
    revealAiLine();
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

function personaFx() {
  const fx = PERSONA[state.mode] || PERSONA.jarvis;
  ring2Mat.opacity = fx.ring2;
  tickMat.opacity = fx.ticks;
  dustMat.opacity = fx.dust;
  haloBase = fx.halo;
  ringBase = fx.ringOpacity;
  haloMat.opacity = haloBase;
  ringMat.opacity = ringBase;
}

function applyColor(hex, immediate = false) {
  color = hex;
  document.documentElement.style.setProperty('--c', hex);
  const fx = PERSONA[state.mode] || PERSONA.jarvis;
  const edge = new THREE.Color(hex);
  const core = new THREE.Color(fx.core);
  const ring = new THREE.Color(fx.ring);
  const animate = hasGsap && !immediate && !motionOff();
  for (const [uniform, target] of [[cloudUniforms.uEdge, edge], [cloudUniforms.uCore, core]]) {
    if (animate) gsap.to(uniform.value, { r: target.r, g: target.g, b: target.b, duration: 0.35, overwrite: true });
    else uniform.value.copy(target);
  }
  if (animate) {
    gsap.to(ringMat.color, { r: ring.r, g: ring.g, b: ring.b, duration: 0.35, overwrite: true });
    gsap.to(haloMat.color, { r: edge.r, g: edge.g, b: edge.b, duration: 0.35, overwrite: true });
  } else {
    ringMat.color.copy(ring);
    haloMat.color.copy(edge);
  }
  ring2Mat.color.copy(edge);
  tickMat.color.copy(ring);
  dustMat.color.copy(ring);
  personaFx();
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
  const pill = document.getElementById('statePill');
  if (pill) pill.textContent = next.toUpperCase();
  /* One polite channel: announce intent states only. Going back to idle is
     either self-evident or covered by the notice that caused it. */
  if (next === 'listening' || next === 'thinking') announce(state.display + ' is ' + next);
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
    gsap.to(cloudUniforms.uBrightness, { value: 1.15, duration: m.duration, overwrite: true });
    gsap.to(bloom, { strength: 0.33, duration: m.duration, overwrite: true });
    gsap.to(orb.scale, { x: 1 + m.scale, y: 1 + m.scale, z: 1 + m.scale, duration: m.duration, ease: m.ease, overwrite: true });
  } else if (next === 'thinking') {
    gsap.to(cloudUniforms.uMorph, { value: 0.12, duration: m.duration, ease: m.ease, overwrite: true });
    gsap.to(cloudUniforms.uBrightness, { value: 0.82, duration: m.duration, overwrite: true });
    gsap.to(bloom, { strength: 0.15, duration: m.duration, overwrite: true });
    gsap.to(chroma.uniforms.amount, { value: 0.002, duration: m.duration, overwrite: true });
    gsap.to(orb.scale, { x: 0.9, y: 0.9, z: 0.9, duration: m.duration, ease: m.ease, overwrite: true });
  } else if (next === 'speaking') {
    gsap.timeline({ repeat: 2, yoyo: true })
      .to(orb.scale, { x: 1 + m.scale, y: 1 + m.scale, z: 1 + m.scale, duration: 0.16 })
      .to(orb.scale, { x: 1, y: 1, z: 1, duration: 0.16 });
    gsap.to(cloudUniforms.uBrightness, { value: 1.06, duration: 0.2, overwrite: true });
    gsap.to(bloom, { strength: 0.26, duration: 0.2, overwrite: true });
  }
}

let noticeTimer = null;

/* Single screen-reader status channel (#announce). #notice is the visual echo. */
function announce(text) {
  const a = document.getElementById('announce');
  if (a) a.textContent = text;
}

function notice(text, spoken = text) {
  const n = document.getElementById('notice');
  if (n) {
    n.textContent = text;
    n.classList.add('show');
    clearTimeout(noticeTimer);
    noticeTimer = setTimeout(() => { n.classList.remove('show'); n.textContent = ''; }, 4200);
  }
  if (text) announce(spoken);
}

function line(text, who, cls) {
  const log = document.getElementById('log');
  const standby = document.getElementById('standby');
  if (cls === 'you' || cls === 'ai') {
    if (standby) standby.classList.add('hidden');
    /* First directive: let the core step back and give the dialogue the stage. */
    if (!document.body.classList.contains('has-lines')) {
      document.body.classList.add('has-lines');
      requestAnimationFrame(resize);
    }
  }
  const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
  const el = document.createElement('div');
  el.className = 'line ' + cls;
  /* Speaker is announced to assistive tech, never printed in the visual transcript. */
  if (who) { const w = document.createElement('span'); w.className = 'sr-only'; w.textContent = who + ' said: '; el.appendChild(w); }
  const txt = document.createElement('span');
  txt.textContent = text;
  el.appendChild(txt);
  /* Piper reads AI replies aloud; keep the log live but hide that one node
     from assistive tech so the same sentence isn't announced twice. It is
     revealed again as soon as speech ends, fails, is muted or is interrupted. */
  if (cls === 'ai' && speakEnabled && text) {
    revealAiLine();
    el.setAttribute('aria-hidden', 'true');
    pendingAiLine = el;
  }
  log.appendChild(el);
  while (log.children.length > 30) log.removeChild(log.firstChild);
  if (atBottom) log.scrollTop = log.scrollHeight;
  if (hasGsap && !motionOff()) gsap.from(el, { y: 6, opacity: 0, duration: 0.22 });
}

function applyState(s) {
  state = s;
  document.body.dataset.mode = state.mode;
  if (state.color !== color) applyColor(state.color);
  else personaFx();
  const orbName = document.getElementById('orbName');
  const orbTag = document.getElementById('orbTag');
  if (orbName) orbName.textContent = state.display;
  if (orbTag) orbTag.textContent = state.tagline;
  const mobileInitial = document.getElementById('mobileInitial');
  if (mobileInitial) mobileInitial.textContent = state.display[0];
  /* The idle suggestion cycles away from the persona the user is already in. */
  const modeHint = document.querySelector('.hint[data-hint-mode]');
  if (modeHint) {
    const label = 'switch to ' + (state.mode === 'ultron' ? 'jarvis' : 'ultron');
    modeHint.dataset.hint = label;
    modeHint.textContent = label;
  }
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
  const hadFocus = document.activeElement === input;
  chatBusy = true;
  input.value = '';
  input.disabled = true;
  send.disabled = true;
  if (activity === 'speaking' || audioActive) stopSpeech();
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
    notice('NO RESPONSE - command failed. Retry.', 'No response. Command failed. Retry.');
    setState('idle');
  } finally {
    chatBusy = false;
    input.disabled = false;
    send.disabled = false;
    /* Only return focus if the user was in the input, never steal it from MIC or VOL. */
    if (hadFocus) input.focus();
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
    notice('LISTENING STOPPED', 'Listening stopped.');
    setState('idle');
    return;
  }
  /* Pressing MIC while a reply is being read interrupts it (barge-in). */
  if (activity === 'speaking' || audioActive) stopSpeech();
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
    if (r.cancelled) { notice('LISTENING STOPPED', 'Listening stopped.'); setState('idle'); }
    else if (r.error) { notice('MIC ERROR - ' + r.error, 'Microphone error. ' + r.error); setState('idle'); }
    else {
      if (r.transcript) line(r.transcript, 'YOU', 'you');
      else notice('No speech detected.');
      if (r.reply) { line(r.reply, state.display, 'ai'); speak(r.reply); }
    }
  } catch (e) {
    if (seq !== micSeq || e.name === 'AbortError') return;
    notice('MIC FAILED - ' + (e.detail || 'retry command.'), 'Microphone failed. ' + (e.detail || 'Retry command.'));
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
    const seq = ++modeSeq;
    glitchArmed = true;
    if (activity === 'speaking' || audioActive) stopSpeech();
    if (hasGsap && !motionOff()) {
      gsap.fromTo(orb.scale, { x: 0.7, y: 0.7, z: 0.7 }, { x: 1, y: 1, z: 1, duration: 0.5, ease: 'back.out(2)' });
    }
    setState('thinking');
    scheduleIdle(600);
    try {
      const result = await fetchJson('/api/mode', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode: b.dataset.mode }),
      }, 8000);
      if (seq !== modeSeq) return;
      applyState(result);
      line(result.greeting, result.display, 'ai');
      speak(result.greeting);
    } catch (e) {
      if (seq === modeSeq) notice('MODE CHANGE FAILED - retry.', 'Mode change failed. Retry.');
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
    stopSpeech(); /* invalidates any in-flight utterance and reveals the AI line */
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
if (window.ResizeObserver) new ResizeObserver(resize).observe(canvas);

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
    const fx = PERSONA[state.mode] || PERSONA.jarvis;
    const ringSpin = MOTION[state.mode]?.ring || 0.0025;
    t += 0.01;
    cloudUniforms.uTime.value = t;
    /* The nucleus turns in 3D; the instrument rings stay square to the viewer. */
    cloud.rotation.y += ringSpin * fx.spin;
    cloud.rotation.x = Math.sin(t * 0.22) * 0.12;
    ring2.rotation.z -= ringSpin * fx.ring2Speed;
    ticks.rotation.z += ringSpin * 0.5;
    dust.rotation.z -= 0.0012 * fx.spin;
    if (audioActive && analyser) {
      analyser.getByteFrequencyData(freqData);
      /* Bass energy drives a restrained core pulse and halo flare. */
      let low = 0;
      const bins = Math.min(10, freqData.length);
      for (let i = 0; i < bins; i++) low += freqData[i];
      voiceEnergy += (Math.min(1, low / (bins * 255) * 1.15) - voiceEnergy) * 0.18;
      waveBars.forEach((bar, i) => {
        const v = freqData[Math.floor(i * freqData.length / waveBars.length)] / 255;
        bar.style.transform = 'scaleY(' + (0.4 + v * 5).toFixed(2) + ')';
      });
    } else {
      voiceEnergy += (0 - voiceEnergy) * 0.1;
      waveBars.forEach(bar => { bar.style.transform = 'scaleY(0.6)'; });
    }
    cloudUniforms.uVoice.value = voiceEnergy;
    haloMat.opacity = haloBase + voiceEnergy * 0.1 + 0.025 * Math.sin(t * 1.5);
    halo.scale.setScalar(2.75 + 0.12 * Math.sin(t * 1.2) + voiceEnergy * 0.16);
    ringMat.opacity = ringBase + voiceEnergy * 0.08;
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
notice('COMMAND INTERFACE ONLINE - AWAITING INPUT', 'Command interface online. Awaiting input.');
refresh();
updateTelemetry();
setInterval(refresh, 2200);
setInterval(updateTelemetry, 6000);
