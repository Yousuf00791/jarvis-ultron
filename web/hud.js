import * as THREE from './three.module.js';

const gsap = window.gsap;
const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const canvas = document.getElementById('scene');
const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.setSize(window.innerWidth, window.innerHeight, false);

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(50, window.innerWidth / window.innerHeight, 0.1, 100);
camera.position.set(0, 0, 7);
const world = new THREE.Group();
scene.add(world);

function radialTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 256;
  const x = c.getContext('2d');
  const g = x.createRadialGradient(128, 128, 4, 128, 128, 128);
  g.addColorStop(0, 'rgba(255,255,255,.85)');
  g.addColorStop(.25, 'rgba(255,255,255,.28)');
  g.addColorStop(1, 'rgba(255,255,255,0)');
  x.fillStyle = g;
  x.fillRect(0, 0, 256, 256);
  return new THREE.CanvasTexture(c);
}
function radarTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 256;
  const x = c.getContext('2d');
  const g = x.createConicGradient(0, 128, 128);
  g.addColorStop(0, 'rgba(255,255,255,0)');
  g.addColorStop(.82, 'rgba(255,255,255,0)');
  g.addColorStop(.98, 'rgba(255,255,255,.7)');
  g.addColorStop(1, 'rgba(255,255,255,0)');
  x.fillStyle = g;
  x.fillRect(0, 0, 256, 256);
  return new THREE.CanvasTexture(c);
}

const starPositions = [];
for (let i = 0; i < 1200; i++) {
  const u = Math.random(), v = Math.random();
  const theta = 2 * Math.PI * u, phi = Math.acos(2 * v - 1);
  const r = 9 + Math.random() * 22;
  starPositions.push(r * Math.sin(phi) * Math.cos(theta), r * Math.sin(phi) * Math.sin(theta), r * Math.cos(phi));
}
const starGeo = new THREE.BufferGeometry();
starGeo.setAttribute('position', new THREE.Float32BufferAttribute(starPositions, 3));
const starMat = new THREE.PointsMaterial({ color: 0x5ff2ff, size: 0.045, transparent: true, opacity: .55, blending: THREE.AdditiveBlending });
const stars = new THREE.Points(starGeo, starMat);
world.add(stars);

const coreMat = new THREE.MeshBasicMaterial({ color: 0x5ff2ff, wireframe: true, transparent: true, opacity: .85 });
const core = new THREE.Mesh(new THREE.IcosahedronGeometry(1.2, 2), coreMat);
world.add(core);

const glowMat = new THREE.SpriteMaterial({ map: radialTexture(), color: 0x5ff2ff, transparent: true, opacity: .55, blending: THREE.AdditiveBlending, depthWrite: false });
const glow = new THREE.Sprite(glowMat);
glow.scale.set(6.4, 6.4, 1);
world.add(glow);

const radarMat = new THREE.MeshBasicMaterial({ map: radarTexture(), color: 0x5ff2ff, transparent: true, opacity: .18, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, depthWrite: false });
const radar = new THREE.Mesh(new THREE.PlaneGeometry(6.3, 6.3), radarMat);
radar.position.z = -0.2;
world.add(radar);

const rings = [];
for (let i = 0; i < 4; i++) {
  const pts = [];
  for (let a = 0; a <= 160; a++) {
    const th = a / 160 * Math.PI * 2;
    const r = 1.62 + i * 0.36;
    pts.push(new THREE.Vector3(Math.cos(th) * r, Math.sin(th) * r, 0));
  }
  const mat = new THREE.LineDashedMaterial({ color: 0x5ff2ff, transparent: true, opacity: .5 - i * .08, dashSize: .08, gapSize: .12 });
  const geo = new THREE.BufferGeometry().setFromPoints(pts);
  const line = new THREE.LineLoop(geo, mat);
  line.computeLineDistances();
  line.rotation.x = (i - 1.5) * .55;
  line.rotation.y = i * .4;
  world.add(line);
  rings.push({ line, mat, base: .5 - i * .08 });
}

const motes = [];
for (let i = 0; i < 220; i++) {
  const u = Math.random(), v = Math.random();
  const theta = 2 * Math.PI * u, phi = Math.acos(2 * v - 1);
  const r = 2 + Math.random() * 1.6;
  motes.push(new THREE.Vector3(r * Math.sin(phi) * Math.cos(theta), r * Math.sin(phi) * Math.sin(theta), r * Math.cos(phi)));
}
const moteGeo = new THREE.BufferGeometry().setFromPoints(motes);
const moteMat = new THREE.PointsMaterial({ color: 0x5ff2ff, size: .035, transparent: true, opacity: .75, blending: THREE.AdditiveBlending });
const moteField = new THREE.Points(moteGeo, moteMat);
world.add(moteField);

let state = { mode: 'jarvis' };
let color = '#5ff2ff';
let activity = 'idle';

function hexToThree(hex) { return new THREE.Color(hex); }

function applyColor(hex, immediate = false) {
  color = hex;
  document.documentElement.style.setProperty('--c', hex);
  const target = hexToThree(hex);
  const mats = [coreMat, starMat, glowMat, radarMat, moteMat, ...rings.map(r => r.mat)];
  for (const mat of mats) {
    if (gsap && !immediate) gsap.to(mat.color, { r: target.r, g: target.g, b: target.b, duration: .35, overwrite: true });
    else mat.color.set(hex);
  }
  if (reduceMotion) renderer.render(scene, camera);
}

/* State choreography: idle / listening / thinking / speaking */
function setState(next) {
  if (next === activity) return;
  activity = next;
  document.body.classList.remove('state-idle', 'state-listening', 'state-thinking', 'state-speaking');
  document.body.classList.add('state-' + next);
  if (reduceMotion || !gsap) return;
  gsap.killTweensOf([core.scale, glowMat, radarMat, moteMat, ...rings.map(r => r.mat)]);
  if (next === 'idle') {
    gsap.to(core.scale, { x: 1, y: 1, z: 1, duration: .6, ease: 'power2.out' });
    gsap.to(glowMat, { opacity: .55, duration: .4 });
    gsap.to(radarMat, { opacity: .18, duration: .4 });
    rings.forEach(r => gsap.to(r.mat, { opacity: r.base, duration: .4 }));
  } else if (next === 'listening') {
    gsap.to(core.scale, { x: 1.1, y: 1.1, z: 1.1, duration: .3, ease: 'back.out(2)' });
    gsap.to(glowMat, { opacity: .85, duration: .3 });
    gsap.to(radarMat, { opacity: .35, duration: .3 });
    rings.forEach(r => gsap.to(r.mat, { opacity: .9, duration: .3 }));
    gsap.to(moteMat, { size: .06, duration: .3 });
  } else if (next === 'thinking') {
    const v = hexToThree('#a78bfa');
    gsap.to(core.scale, { x: .86, y: .86, z: .86, duration: .5, ease: 'power2.inOut' });
    gsap.to(coreMat.color, { r: v.r, g: v.g, b: v.b, duration: .4, overwrite: true });
    gsap.to(glowMat, { opacity: .35, duration: .4 });
    gsap.to(radarMat, { opacity: .6, duration: .4 });
    gsap.to(moteMat, { size: .02, duration: .4 });
  } else if (next === 'speaking') {
    gsap.timeline({ repeat: 2, yoyo: true })
      .to(core.scale, { x: 1.14, y: 1.14, z: 1.14, duration: .18, ease: 'power2.out' })
      .to(core.scale, { x: 1.02, y: 1.02, z: 1.02, duration: .18, ease: 'power2.in' });
    gsap.to(glowMat, { opacity: .9, duration: .25 });
    rings.forEach((r, i) => gsap.fromTo(r.mat, { opacity: 1 }, { opacity: r.base, duration: .5, delay: i * .06 }));
    gsap.delayedCall(1.6, () => { if (activity === 'speaking') setState('idle'); });
  }
}

function burst() {
  if (reduceMotion || !gsap) return;
  gsap.fromTo(glow.scale, { x: 5, y: 5 }, { x: 8.5, y: 8.5, duration: .5, ease: 'power3.out', yoyo: true, repeat: 1 });
  gsap.fromTo(core.rotation, { z: core.rotation.z - .5 }, { z: core.rotation.z + .5, duration: .6, ease: 'power2.out' });
}

/* parallax: pointer movement nudges the camera for depth */
window.addEventListener('pointermove', (e) => {
  const nx = e.clientX / window.innerWidth - .5;
  const ny = e.clientY / window.innerHeight - .5;
  gsap.to(camera.position, { x: nx * .7, y: -ny * .45, duration: .9, ease: 'power2.out' });
});

function resize() {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight, false);
  renderer.render(scene, camera);
}
window.addEventListener('resize', resize);

function animate() {
  if (reduceMotion) return;
  requestAnimationFrame(animate);
  stars.rotation.y += .00035;
  world.rotation.y += .0004;
  core.rotation.x += .0022;
  core.rotation.y += .0031;
  radar.rotation.z += .006;
  moteField.rotation.y -= .0015;
  moteField.rotation.x += .0006;
  rings.forEach((r, i) => {
    r.line.rotation.z += (i % 2 ? -.002 : .0025);
    r.line.rotation.y += .001;
  });
  renderer.render(scene, camera);
}

function line(text, who, cls) {
  const log = document.getElementById('log');
  const el = document.createElement('div');
  el.className = 'line ' + cls;
  let whoNode = null;
  if (who) {
    whoNode = document.createElement('span');
    whoNode.className = 'who';
    whoNode.textContent = who + '>';
    el.appendChild(whoNode);
  }
  const textNode = document.createElement('span');
  textNode.textContent = text;
  el.appendChild(textNode);
  log.appendChild(el);
  log.scrollTop = log.scrollHeight;
  if (gsap && !reduceMotion) gsap.from(el, { x: -14, opacity: 0, duration: .25, ease: 'power2.out' });
  return { el, textNode, whoNode };
}

async function updateTelemetry() {
  try {
    const d = await (await fetch('/api/telemetry')).json();
    const map = {
      tmSystem: d.system,
      tmCpu: d.cpu_cores + ' cores',
      tmMem: d.memory_percent + '%',
      tmDisk: d.disk_used_gb + ' / ' + d.disk_total_gb + ' GB',
      tmTime: d.time,
      clockChip: d.time,
    };
    for (const [id, value] of Object.entries(map)) {
      const node = document.getElementById(id);
      if (node) node.textContent = value;
    }
    const memFill = document.getElementById('memFill');
    const diskFill = document.getElementById('diskFill');
    if (memFill && gsap) gsap.to(memFill, { width: Math.min(100, d.memory_percent) + '%', duration: .6 });
    if (diskFill && d.disk_total_gb && gsap) {
      gsap.to(diskFill, { width: (d.disk_used_gb / d.disk_total_gb * 100).toFixed(1) + '%', duration: .6 });
    }
  } catch (e) { /* telemetry is non-critical */ }
}

async function refresh() {
  try {
    state = await (await fetch('/api/state')).json();
  } catch (e) { return; }
  if (state.color !== color) applyColor(state.color);
  document.getElementById('name').textContent = state.display;
  document.getElementById('tagline').textContent = state.tagline;
  document.getElementById('modeChip').innerHTML = 'MODE: <b>' + state.display + '</b>';
  document.getElementById('deckMode').textContent = state.display + ' MODE';
  document.querySelectorAll('.mode-btn').forEach((b) => {
    const active = b.dataset.mode === state.mode;
    b.classList.toggle('active', active);
    b.setAttribute('aria-pressed', String(active));
  });
  const rem = await (await fetch('/api/reminders')).json().catch(() => ({ pending: [] }));
  document.getElementById('reminders').textContent = rem.pending.length ? rem.pending.length + ' PENDING' : '';
}

document.querySelectorAll('.mode-btn').forEach((b) => {
  b.onclick = async () => {
    burst();
    setState('thinking');
    await fetch('/api/mode', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode: b.dataset.mode }),
    });
    line('MODE -> ' + b.dataset.mode.toUpperCase(), 'SYS', 'sys');
    refresh();
    gsap.delayedCall(.7, () => setState('idle'));
  };
});

async function sendChat() {
  const input = document.getElementById('msg');
  const text = input.value.trim();
  if (!text) return;
  line(text, 'YOU', 'you');
  input.value = '';
  setState('listening');
  const pending = line('working...', 'SYS', 'sys');
  gsap.delayedCall(.5, () => setState('thinking'));
  try {
    const r = await (await fetch('/api/chat', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    })).json();
    if (pending.whoNode) pending.whoNode.textContent = r.display + '>';
    pending.textNode.textContent = r.reply;
    pending.el.className = 'line ai';
    setState('speaking');
    refresh();
  } catch (e) {
    pending.textNode.textContent = 'LINK FAILURE - retry command.';
    pending.el.className = 'line sys';
    setState('idle');
  }
}

document.getElementById('send').onclick = sendChat;
document.getElementById('msg').addEventListener('keydown', (e) => { if (e.key === 'Enter') sendChat(); });

function boot() {
  const overlay = document.getElementById('boot');
  if (reduceMotion || !gsap) { overlay.style.display = 'none'; return; }
  const tl = gsap.timeline({ onComplete: () => { overlay.style.display = 'none'; } });
  tl.from('.boot-bar', { scaleX: 0, duration: 1, ease: 'power2.inOut' })
    .to(overlay, { autoAlpha: 0, duration: .3 })
    .from('.hud-glass', { y: 18, opacity: 0, stagger: .07, duration: .4, ease: 'power3.out' }, '-=.1')
    .from(core.scale, { x: 0, y: 0, z: 0, duration: .7, ease: 'back.out(1.8)' }, '-=.6');
}

resize();
applyColor('#5ff2ff', true);
animate();
boot();
line('STARK INDUSTRIES BRIDGE ONLINE. AWAITING INPUT.', 'SYS', 'sys');
refresh();
updateTelemetry();
setInterval(refresh, 2200);
setInterval(updateTelemetry, 4000);
