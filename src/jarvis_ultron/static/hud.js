import * as THREE from './three.module.js';

const gsap = window.gsap;
const canvas = document.getElementById('orb');
const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 100);
camera.position.set(0, 0, 4.2);

const group = new THREE.Group();
scene.add(group);

const mats = [];
const wireMat = new THREE.MeshBasicMaterial({ color: 0x5ff2ff, wireframe: true, transparent: true, opacity: 0.75 });
mats.push(wireMat);
const core = new THREE.Mesh(new THREE.IcosahedronGeometry(1, 1), wireMat);
group.add(core);

const innerMat = new THREE.MeshBasicMaterial({ color: 0x5ff2ff, transparent: true, opacity: 0.07, side: THREE.BackSide });
mats.push(innerMat);
group.add(new THREE.Mesh(new THREE.SphereGeometry(1.02, 32, 32), innerMat));

const rings = [];
for (let i = 0; i < 3; i++) {
  const points = [];
  for (let a = 0; a <= 128; a++) {
    const theta = (a / 128) * Math.PI * 2;
    const radius = 1.36 + i * 0.27;
    points.push(new THREE.Vector3(Math.cos(theta) * radius, Math.sin(theta) * radius, 0));
  }
  const geo = new THREE.BufferGeometry().setFromPoints(points);
  const mat = new THREE.LineBasicMaterial({ color: 0x5ff2ff, transparent: true, opacity: 0.42 - i * 0.09 });
  mats.push(mat);
  const ring = new THREE.LineLoop(geo, mat);
  ring.rotation.x = (i - 1) * 0.6;
  ring.rotation.y = i * 0.5;
  group.add(ring);
  rings.push(ring);
}

const positions = [];
for (let i = 0; i < 130; i++) {
  const u = Math.random();
  const v = Math.random();
  const theta = 2 * Math.PI * u;
  const phi = Math.acos(2 * v - 1);
  const r = 1.35 + Math.random() * 0.45;
  positions.push(r * Math.sin(phi) * Math.cos(theta), r * Math.sin(phi) * Math.sin(theta), r * Math.cos(phi));
}
const particleGeo = new THREE.BufferGeometry();
particleGeo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
const particleMat = new THREE.PointsMaterial({ color: 0x5ff2ff, size: 0.026, transparent: true, opacity: 0.7 });
mats.push(particleMat);
const particles = new THREE.Points(particleGeo, particleMat);
group.add(particles);

const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
let color = '#5ff2ff';
let state = { mode: 'jarvis' };
let t = 0;

function resize() {
  const w = canvas.clientWidth || 410;
  const h = canvas.clientHeight || 410;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  renderer.render(scene, camera);
}

function applyColor(hex, immediate = false) {
  color = hex;
  document.documentElement.style.setProperty('--c', hex);
  const target = new THREE.Color(hex);
  for (const mat of mats) {
    if (gsap && !immediate) {
      gsap.to(mat.color, { r: target.r, g: target.g, b: target.b, duration: 0.35, overwrite: true });
    } else {
      mat.color.set(hex);
    }
  }
  if (reduceMotion) renderer.render(scene, camera);
}

function animate() {
  if (reduceMotion) return;
  requestAnimationFrame(animate);
  t += 0.01;
  core.rotation.y += 0.004;
  core.rotation.x = Math.sin(t * 0.42) * 0.12;
  core.scale.setScalar(1 + Math.sin(t * 2.1) * 0.025);
  rings.forEach((ring, i) => {
    ring.rotation.z += (i % 2 ? -1 : 1) * 0.0025;
    ring.rotation.y += 0.0015;
  });
  particles.rotation.y -= 0.0012;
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
  return { el, textNode, whoNode };
}

async function refresh() {
  try {
    state = await (await fetch('/api/state')).json();
  } catch (e) {
    return;
  }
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
  document.getElementById('clockChip').textContent = new Date().toLocaleTimeString('en-GB', { hour12: false });
  const rem = await (await fetch('/api/reminders')).json().catch(() => ({ pending: [] }));
  document.getElementById('reminders').textContent = rem.pending.length
    ? rem.pending.length + ' REMINDER(S) PENDING'
    : '';
}

document.querySelectorAll('.mode-btn').forEach((b) => {
  b.onclick = async () => {
    await fetch('/api/mode', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode: b.dataset.mode }),
    });
    line('MODE -> ' + b.dataset.mode.toUpperCase(), 'SYS', 'sys');
    refresh();
  };
});

async function sendChat() {
  const input = document.getElementById('msg');
  const text = input.value.trim();
  if (!text) return;
  line(text, 'YOU', 'you');
  input.value = '';
  const pending = line('working...', 'SYS', 'sys');
  try {
    const r = await (await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    })).json();
    if (pending.whoNode) pending.whoNode.textContent = r.display + '>';
    pending.textNode.textContent = r.reply;
    pending.el.className = 'line ai';
    refresh();
  } catch (e) {
    pending.textNode.textContent = 'LINK FAILURE - retry command.';
    pending.el.className = 'line sys';
  }
}

document.getElementById('send').onclick = sendChat;
document.getElementById('msg').addEventListener('keydown', (e) => {
  if (e.key === 'Enter') sendChat();
});
window.addEventListener('resize', resize);

resize();
applyColor('#5ff2ff', true);
animate();
line('STARK INDUSTRIES INTERFACE ONLINE. AWAITING INPUT.', 'SYS', 'sys');
refresh();
setInterval(refresh, 2000);
