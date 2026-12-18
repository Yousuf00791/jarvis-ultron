import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import {
  ShaderMount, godRaysFragmentShader,
  getShaderColorFromString, getShaderNoiseTexture
} from './paper/index.js';

const gsap = window.gsap;
const hasGsap = !!window.gsap;
const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/* Full-viewport ambient backdrop from paper-design/shaders (vanilla WebGL) */
const bgUniforms = {
  u_colorBack: getShaderColorFromString('#03060b'),
  u_colorBloom: getShaderColorFromString('#0b3a4a'),
  u_colors: [getShaderColorFromString('#136f82'), getShaderColorFromString('#3b2f6b'), getShaderColorFromString('#6b4218')],
  u_colorsCount: 3, u_spotty: 0.82, u_midSize: 1.1, u_midIntensity: 0.18,
  u_density: 0.48, u_intensity: 0.16, u_bloom: 0.1
};
const noise = getShaderNoiseTexture();
let bgMount = null;

async function startBackdrop() {
  if (noise && (!noise.complete || noise.naturalWidth === 0)) {
    await new Promise(r => { noise.onload = r; noise.onerror = r; });
  }
  bgUniforms.u_noiseTexture = noise;
  bgMount = new ShaderMount(
    document.getElementById('bg'), godRaysFragmentShader, bgUniforms, {},
    reduceMotion ? 0 : 0.12, undefined, 1, 2100000
  );
}
startBackdrop().catch(err => console.warn('Paper Shaders backdrop unavailable:', err));

/* three.js Fresnel hologram orb with bloom + chromatic aberration */
const canvas = document.getElementById('orb');
const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
renderer.setClearColor(0x000000, 0);
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
renderer.setSize(window.innerWidth, window.innerHeight, false);
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(45, window.innerWidth / window.innerHeight, 0.1, 100);
camera.position.set(0, 0, 5.6);
const world = new THREE.Group();
scene.add(world);

const fresnelUniforms = {
  uTime: { value: 0 },
  uColor: { value: new THREE.Color('#5ff2ff') },
  uFresnel: { value: 2.6 },
  uBrightness: { value: 0.95 },
  uScan: { value: 1.0 },
  uOpacity: { value: 0.9 }
};
const fresnelMat = new THREE.ShaderMaterial({
  uniforms: fresnelUniforms,
  vertexShader: `
    varying vec3 vN; varying vec3 vV; varying vec2 vUv;
    void main() {
      vUv = uv;
      vec4 mv = modelViewMatrix * vec4(position, 1.0);
      vN = normalize(normalMatrix * normal);
      vV = normalize(-mv.xyz);
      gl_Position = projectionMatrix * mv;
    }`,
  fragmentShader: `
    uniform float uTime; uniform vec3 uColor; uniform float uFresnel;
    uniform float uBrightness; uniform float uScan; uniform float uOpacity;
    varying vec3 vN; varying vec3 vV; varying vec2 vUv;
    void main() {
      float f = pow(1.0 - abs(dot(normalize(vN), normalize(vV))), uFresnel);
      float scan = sin(vUv.y * 220.0 + uTime * 5.0) * 0.5 + 0.5;
      float edge = smoothstep(0.0, 0.4, f);
      vec3 col = uColor * (0.35 + 1.5 * f) + vec3(0.2) * f * uBrightness;
      float a = (f * 0.85 + 0.06) * uOpacity * (0.75 + 0.25 * scan * uScan) * edge;
      gl_FragColor = vec4(col, a);
    }`,
  transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide
});

const orb = new THREE.Group();
world.add(orb);
orb.add(new THREE.Mesh(new THREE.SphereGeometry(1.32, 64, 64), fresnelMat));
const inner = new THREE.Mesh(
  new THREE.SphereGeometry(1.24, 32, 32),
  new THREE.MeshBasicMaterial({ color: 0x031019, transparent: true, opacity: 0.72 })
);
orb.add(inner);
const wire = new THREE.Mesh(
  new THREE.IcosahedronGeometry(1.02, 1),
  new THREE.MeshBasicMaterial({ color: 0x5ff2ff, wireframe: true, transparent: true, opacity: 0.18 })
);
orb.add(wire);

const ringMats = [];
for (let i = 0; i < 4; i++) {
  const pts = [];
  for (let a = 0; a <= 180; a++) {
    const th = a / 180 * Math.PI * 2;
    const r = 1.75 + i * 0.32;
    pts.push(new THREE.Vector3(Math.cos(th) * r, Math.sin(th) * r, 0));
  }
  const mat = new THREE.LineDashedMaterial({ color: 0x5ff2ff, transparent: true, opacity: 0.42 - i * 0.07, dashSize: 0.06, gapSize: 0.14 });
  const line = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(pts), mat);
  line.computeLineDistances();
  line.rotation.x = (i - 1.5) * 0.5;
  line.rotation.y = i * 0.35;
  world.add(line);
  ringMats.push(mat);
}

const motePos = [];
for (let i = 0; i < 600; i++) {
  const u = Math.random(), v = Math.random();
  const th = 2 * Math.PI * u, ph = Math.acos(2 * v - 1);
  const r = 1.9 + Math.random() * 1.4;
  motePos.push(r * Math.sin(ph) * Math.cos(th), r * Math.sin(ph) * Math.sin(th), r * Math.cos(ph));
}
const moteGeo = new THREE.BufferGeometry();
moteGeo.setAttribute('position', new THREE.Float32BufferAttribute(motePos, 3));
const moteMat = new THREE.PointsMaterial({ color: 0x5ff2ff, size: 0.022, transparent: true, opacity: 0.55, blending: THREE.AdditiveBlending, depthWrite: false });
const motes = new THREE.Points(moteGeo, moteMat);
world.add(motes);

const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
const bloom = new UnrealBloomPass(new THREE.Vector2(window.innerWidth, window.innerHeight), 0.38, 0.55, 0.22);
composer.addPass(bloom);
const ChromaticShader = {
  uniforms: { tDiffuse: { value: null }, amount: { value: 0.0008 } },
  vertexShader: `varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`,
  fragmentShader: `uniform sampler2D tDiffuse; uniform float amount; varying vec2 vUv;
    void main(){ vec2 o=amount*vec2(vUv.x-.5,vUv.y-.5);
      float r=texture2D(tDiffuse,vUv+o).r; float g=texture2D(tDiffuse,vUv).g;
      float b=texture2D(tDiffuse,vUv-o).b; float a=texture2D(tDiffuse,vUv).a;
      gl_FragColor = vec4(r, g, b, a); }`
};
const chroma = new ShaderPass(ChromaticShader);
composer.addPass(chroma);

let color = '#5ff2ff';
let state = { mode: 'jarvis' };
let activity = 'idle';
let t = 0;

let stateTimer = null;
let refreshSeq = 0;

function fetchJson(url, options = {}, timeoutMs = 10000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  return fetch(url, { ...options, signal: controller.signal })
    .then(async r => {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    })
    .finally(() => clearTimeout(timer));
}

function applyColor(hex, immediate = false) {
  color = hex;
  document.documentElement.style.setProperty('--c', hex);
  const c = new THREE.Color(hex);
  const animate = hasGsap && !immediate && !reduceMotion;
  if (animate) gsap.to(fresnelUniforms.uColor.value, { r: c.r, g: c.g, b: c.b, duration: 0.4, overwrite: true });
  else fresnelUniforms.uColor.value.set(hex);
  for (const mat of [...ringMats, moteMat, wire.material]) {
    if (animate) gsap.to(mat.color, { r: c.r, g: c.g, b: c.b, duration: 0.4, overwrite: true });
    else mat.color.set(hex);
  }
  if (bgMount) {
    bgUniforms.u_colors = [
      getShaderColorFromString(hex),
      getShaderColorFromString('#3b2f6b'),
      getShaderColorFromString('#6b4218')
    ];
    bgMount.setUniforms({ u_colors: bgUniforms.u_colors });
  }
  if (reduceMotion) composer.render();
}

function scheduleIdle(delay) {
  if (stateTimer) clearTimeout(stateTimer);
  stateTimer = setTimeout(() => {
    stateTimer = null;
    if (activity !== 'idle') setState('idle');
  }, delay);
}

/* idle / listening / thinking / speaking */
function setState(next) {
  if (next === activity) return;
  activity = next;
  const pill = document.getElementById('statePill');
  if (pill) pill.textContent = next.toUpperCase();
  document.body.classList.remove('state-idle', 'state-listening', 'state-thinking', 'state-speaking');
  document.body.classList.add('state-' + next);
  if (bgMount) bgMount.setSpeed(reduceMotion ? 0 : (next === 'thinking' ? 0.05 : next === 'speaking' ? 0.2 : 0.12));
  if (next === 'speaking') scheduleIdle(1700);
  else if (stateTimer) { clearTimeout(stateTimer); stateTimer = null; }
  if (reduceMotion || !hasGsap) { if (reduceMotion) composer.render(); return; }
  gsap.killTweensOf([
    fresnelUniforms.uFresnel, fresnelUniforms.uBrightness, fresnelUniforms.uColor.value,
    bloom, chroma.uniforms.amount, orb.scale
  ]);
  if (next === 'idle') {
    const persona = new THREE.Color(color);
    gsap.to(fresnelUniforms.uColor.value, { r: persona.r, g: persona.g, b: persona.b, duration: 0.4, overwrite: true });
    gsap.to(fresnelUniforms.uFresnel, { value: 2.6, duration: 0.5, overwrite: true });
    gsap.to(fresnelUniforms.uBrightness, { value: 0.95, duration: 0.5, overwrite: true });
    gsap.to(bloom, { strength: 0.38, duration: 0.5, overwrite: true });
    gsap.to(chroma.uniforms.amount, { value: 0.0008, duration: 0.5, overwrite: true });
    gsap.to(orb.scale, { x: 1, y: 1, z: 1, duration: 0.5, overwrite: true });
  } else if (next === 'listening') {
    gsap.to(fresnelUniforms.uFresnel, { value: 1.8, duration: 0.3, overwrite: true });
    gsap.to(fresnelUniforms.uBrightness, { value: 1.35, duration: 0.3, overwrite: true });
    gsap.to(bloom, { strength: 0.7, duration: 0.3, overwrite: true });
    gsap.to(chroma.uniforms.amount, { value: 0.0015, duration: 0.3, overwrite: true });
    gsap.to(orb.scale, { x: 1.06, y: 1.06, z: 1.06, duration: 0.3, ease: 'back.out(2)', overwrite: true });
  } else if (next === 'thinking') {
    gsap.to(fresnelUniforms.uFresnel, { value: 3.4, duration: 0.5, overwrite: true });
    gsap.to(fresnelUniforms.uBrightness, { value: 0.7, duration: 0.5, overwrite: true });
    gsap.to(bloom, { strength: 0.35, duration: 0.5, overwrite: true });
    gsap.to(chroma.uniforms.amount, { value: 0.0022, duration: 0.5, overwrite: true });
    gsap.to(orb.scale, { x: 0.92, y: 0.92, z: 0.92, duration: 0.6, ease: 'power2.inOut', overwrite: true });
  } else if (next === 'speaking') {
    gsap.timeline({ repeat: 2, yoyo: true })
      .to(orb.scale, { x: 1.12, y: 1.12, z: 1.12, duration: 0.18 })
      .to(orb.scale, { x: 1.02, y: 1.02, z: 1.02, duration: 0.18 });
    gsap.to(fresnelUniforms.uBrightness, { value: 1.25, duration: 0.25, overwrite: true });
    gsap.to(bloom, { strength: 0.65, duration: 0.25, overwrite: true });
  }
}

/* parallax: pointer drives camera and orb tilt, coalesced in animate() */
let pointerX = 0;
let pointerY = 0;
window.addEventListener('pointermove', (e) => {
  if (reduceMotion) return;
  pointerX = e.clientX / window.innerWidth - 0.5;
  pointerY = e.clientY / window.innerHeight - 0.5;
});

function resize() {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight, false);
  composer.setSize(window.innerWidth, window.innerHeight);
  composer.render();
}
window.addEventListener('resize', resize);

function animate() {
  if (reduceMotion) return;
  requestAnimationFrame(animate);
  t += 0.01;
  fresnelUniforms.uTime.value = t;
  camera.position.x += (pointerX * 0.45 - camera.position.x) * 0.06;
  camera.position.y += (-pointerY * 0.3 - camera.position.y) * 0.06;
  orb.rotation.y += (pointerX * 0.25 - orb.rotation.y) * 0.04;
  orb.rotation.x += (-pointerY * 0.18 - orb.rotation.x) * 0.04;
  wire.rotation.y += 0.003;
  wire.rotation.x += 0.0015;
  ringMats.forEach((m, i) => {
    const base = 0.42 - i * 0.07;
    m.opacity = Math.max(0.08, base + Math.sin(t * 0.7 + i) * 0.08);
  });
  motes.rotation.y -= 0.0008;
  motes.rotation.x += 0.0003;
  composer.render();
}

function line(text, who, cls) {
  const log = document.getElementById('log');
  const el = document.createElement('div');
  el.className = 'line ' + cls;
  if (who) {
    const w = document.createElement('span');
    w.className = 'who';
    w.textContent = who + '>';
    el.appendChild(w);
  }
  const txt = document.createElement('span');
  txt.textContent = text;
  el.appendChild(txt);
  log.appendChild(el);
  while (log.children.length > 20) log.removeChild(log.firstChild);
  log.scrollTop = log.scrollHeight;
  if (hasGsap && !reduceMotion) gsap.from(el, { y: 8, opacity: 0, duration: 0.25 });
}

async function updateTelemetry() {
  try {
    const d = await fetchJson('/api/telemetry', {}, 5000);
    const map = { tmCpu: d.cpu_cores + ' cores', tmMem: d.memory_percent + '%', tmDisk: d.disk_used_gb + ' GB' };
    for (const [id, value] of Object.entries(map)) {
      const n = document.getElementById(id);
      if (n) n.textContent = value;
    }
  } catch (e) { /* non-critical */ }
}

function applyState(s) {
  state = s;
  if (state.color !== color) applyColor(state.color);
  document.getElementById('name').textContent = state.display;
  document.getElementById('tagline').textContent = state.tagline;
  document.getElementById('modeChip').textContent = state.display;
  document.querySelectorAll('.mode-btn').forEach(b => {
    const active = b.dataset.mode === state.mode;
    b.classList.toggle('active', active);
    b.setAttribute('aria-pressed', String(active));
  });
}

async function refresh() {
  const seq = ++refreshSeq;
  let next;
  try {
    next = await fetchJson('/api/state', {}, 5000);
  } catch (e) { return; }
  if (seq !== refreshSeq) return;
  applyState(next);
}

document.querySelectorAll('.mode-btn').forEach(b => {
  b.onclick = async () => {
    if (hasGsap && !reduceMotion) {
      gsap.fromTo(orb.scale, { x: 0.9, y: 0.9, z: 0.9 }, { x: 1, y: 1, z: 1, duration: 0.6, ease: 'back.out(2)' });
    }
    setState('thinking');
    scheduleIdle(700);
    try {
      const result = await fetchJson('/api/mode', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mode: b.dataset.mode })
      }, 8000);
      refreshSeq++;
      applyState(result);
      line('MODE -> ' + b.dataset.mode.toUpperCase(), 'SYS', 'sys');
    } catch (e) {
      line('MODE CHANGE FAILED - retry.', 'SYS', 'sys');
    }
  };
});

async function sendChat() {
  const input = document.getElementById('msg');
  const text = input.value.trim();
  if (!text) return;
  line(text, 'YOU', 'you');
  input.value = '';
  setState('listening');
  const thinkingTimer = setTimeout(() => {
    if (activity === 'listening') setState('thinking');
  }, 450);
  try {
    const r = await fetchJson('/api/chat', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text })
    }, 12000);
    line(r.reply, r.display, 'ai');
    setState('speaking');
    await refresh();
  } catch (e) {
    line('NO RESPONSE - command failed. Retry.', 'SYS', 'sys');
    setState('idle');
  } finally {
    clearTimeout(thinkingTimer);
  }
}
document.getElementById('send').onclick = sendChat;
document.getElementById('msg').addEventListener('keydown', e => { if (e.key === 'Enter') sendChat(); });

function boot() {
  const overlay = document.getElementById('boot');
  if (reduceMotion || !hasGsap) { overlay.style.display = 'none'; return; }
  // Plain timer guarantee: GSAP ticker can be throttled in headless/background tabs.
  setTimeout(() => {
    overlay.style.display = 'none';
    gsap.set('.mode-btn', { clearProps: 'opacity,transform,translate,rotate,scale' });
    gsap.set(orb.scale, { x: 1, y: 1, z: 1 });
  }, 1600);
  gsap.timeline({ onComplete: () => { overlay.style.display = 'none'; } })
    .from('.boot-bar', { scaleX: 0, duration: 1, ease: 'power2.inOut' })
    .to(overlay, { autoAlpha: 0, duration: 0.3 })
    .from('.mode-btn', { x: -16, opacity: 0, stagger: 0.08, duration: 0.35 }, '-=.1')
    .from(orb.scale, { x: 0.2, y: 0.2, z: 0.2, duration: 0.8, ease: 'back.out(1.7)' }, '-=.7');
}

resize();
applyColor('#5ff2ff', true);
animate();
boot();
line('STARK INDUSTRIES ENERGY CORE ONLINE. AWAITING INPUT.', 'SYS', 'sys');
refresh();
updateTelemetry();
setInterval(refresh, 2200);
setInterval(updateTelemetry, 5000);
