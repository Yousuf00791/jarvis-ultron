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
    ring2: 0, ticks: 0.55, dust: 0.42, halo: 0.4, ringOpacity: 0.55, ring2Speed: 0,
    orbit: 0.46, orbitSpeed: 3.0, glint: 0.26, bezel: 0.3, bezelSpeed: 1.1 },
  friday: { spin: 0.85, morph: 0.56, bloom: 0.24, core: '#ffe9c2', ring: '#ffd27a',
    ring2: 0.3, ticks: 0.22, dust: 0.55, halo: 0.46, ringOpacity: 0.5, ring2Speed: 0.45,
    orbit: 0.56, orbitSpeed: 2.2, glint: 0.3, bezel: 0.26, bezelSpeed: -0.75 },
  ultron: { spin: 0.26, morph: 0.14, bloom: 0.3, core: '#ffd9d2', ring: '#ff6a5c',
    ring2: 0.5, ticks: 0.34, dust: 0.22, halo: 0.34, ringOpacity: 0.58, ring2Speed: 1.7,
    orbit: 0.72, orbitSpeed: 6.4, glint: 0.34, bezel: 0.4, bezelSpeed: 1.9 },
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
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
/* Mobile fill-rate guard: high-DPI phones cap the backing store at 1.5x so
   the bloom and chromatic passes stay inside the frame budget. Desktop and
   1x displays keep the 2x cap above untouched. */
if (window.matchMedia('(pointer: coarse)').matches || window.matchMedia('(max-width: 700px)').matches) {
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
}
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

/* Light-trail geometry: brightness ramps along each path so arcs read as
   travelling light rather than flat wireframe. Vertex colour is a grayscale
   factor multiplied by the material's persona hue (additive: black vanishes). */
function trailGeometry(items, steps = 56) {
  const pos = [], col = [];
  for (const it of items) {
    let prevP = null, prevC = 0;
    for (let i = 0; i <= steps; i++) {
      const f = i / steps;
      const th = (it.start + it.sweep * f) * Math.PI / 180;
      const px = Math.cos(th) * it.radius, py = Math.sin(th) * it.radius, pz = it.z || 0;
      const c = it.peak != null
        ? it.edge + (it.peak - it.edge) * Math.pow(1 - Math.abs(2 * f - 1), 0.8)
        : it.from + (it.to - it.from) * f;
      if (prevP) {
        pos.push(prevP[0], prevP[1], prevP[2], px, py, pz);
        col.push(prevC, prevC, prevC, c, c, c);
      }
      prevP = [px, py, pz]; prevC = c;
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  return g;
}
function trailMaterial(color, opacity = 0) {
  return new THREE.LineBasicMaterial({ color, vertexColors: true, transparent: true, opacity,
    blending: THREE.AdditiveBlending, depthWrite: false });
}

/* Main ring: four bright arcs broken at the cardinals — a calibrated instrument ring. */
const ringItems = [0, 90, 180, 270].map(base => ({
  radius: 1.42, start: base + 3, sweep: 84, edge: 0.12, peak: 0.92,
}));
const ringMat = trailMaterial(0x9df9ff, 0.55);
orb.add(new THREE.LineSegments(trailGeometry(ringItems), ringMat));
/* The second ring is a segmented orbit: each arc is a comet trail, so its
   counter-rotation is readable, unlike a featureless circle turning on its axis. */
const ring2Items = [4, 94, 184, 274].map(start => ({
  radius: 1.66, start, sweep: 62, from: 0.06, to: 0.9,
}));
const ring2Mat = trailMaterial(0x5ff2ff, 0);
const ring2 = new THREE.LineSegments(trailGeometry(ring2Items), ring2Mat);
orb.add(ring2);

/* Instrument ticks between the rings — major ticks carry more light. */
const tickPos = [], tickCol = [];
for (let i = 0; i < 60; i++) {
  const th = i / 60 * Math.PI * 2;
  const r1 = 1.49;
  const r2 = i % 5 === 0 ? 1.57 : 1.53;
  const b = i % 5 === 0 ? 1.0 : 0.42;
  tickPos.push(Math.cos(th) * r1, Math.sin(th) * r1, 0, Math.cos(th) * r2, Math.sin(th) * r2, 0);
  tickCol.push(b, b, b, b, b, b);
}
const tickGeo = new THREE.BufferGeometry();
tickGeo.setAttribute('position', new THREE.Float32BufferAttribute(tickPos, 3));
tickGeo.setAttribute('color', new THREE.Float32BufferAttribute(tickCol, 3));
const tickMat = trailMaterial(0x9df9ff, 0.55);
const ticks = new THREE.LineSegments(tickGeo, tickMat);
orb.add(ticks);

/* Outer bezel: a fine dashed circumference plus three lens clamps that creep
   around the instrument ring, giving the compass a visible frame. */
const bezelItems = [];
for (let i = 0; i < 84; i++) {
  bezelItems.push({ radius: 1.74, start: i * (360 / 84), sweep: 1.6, from: 0.8, to: 0.8 });
}
for (const base of [20, 140, 260]) {
  bezelItems.push({ radius: 1.79, start: base, sweep: 20, edge: 0.08, peak: 1.0 });
}
const bezelMat = trailMaterial(0x9df9ff, 0.3);
const bezel = new THREE.LineSegments(trailGeometry(bezelItems, 8), bezelMat);
orb.add(bezel);

/* State ripple: a ring that expands out of the core while listening or speaking. */
const pulseMat = trailMaterial(0x5ff2ff, 0);
const pulse = new THREE.LineSegments(trailGeometry([
  { radius: 1.0, start: 0, sweep: 360, from: 1.0, to: 1.0 },
], 72), pulseMat);
orb.add(pulse);

/* Two inclined light-trail orbits give the nucleus real 3D depth: they sweep in
   front of the cloud and pass behind it. Each group spins in its own plane. */
const orbitA = new THREE.Group();
orbitA.rotation.set(1.17, 0, -0.34);
const orbitAMat = trailMaterial(0x9df9ff, 0.46);
orbitA.add(new THREE.LineSegments(trailGeometry([
  { radius: 0.99, start: 14, sweep: 292, from: 0.0, to: 0.95 },
  { radius: 1.05, start: 200, sweep: 96, from: 0.0, to: 0.4 },
]), orbitAMat));
orb.add(orbitA);
const orbitB = new THREE.Group();
orbitB.rotation.set(1.27, 0.32, 1.15);
const orbitBMat = trailMaterial(0x5ff2ff, 0.36);
orbitB.add(new THREE.LineSegments(trailGeometry([
  { radius: 1.13, start: 60, sweep: 250, from: 0.0, to: 0.85 },
]), orbitBMat));
orb.add(orbitB);
/* A third, near-polar orbit completes the gyroscope: it cuts across the other
   two so the nucleus reads as a instrumented body, not a flat disc. */
const orbitC = new THREE.Group();
orbitC.rotation.set(0.34, 0.9, -0.7);
const orbitCMat = trailMaterial(0x9df9ff, 0.26);
orbitC.add(new THREE.LineSegments(trailGeometry([
  { radius: 1.2, start: 130, sweep: 210, from: 0.0, to: 0.7 },
]), orbitCMat));
orb.add(orbitC);
/* Comet-head beacons: a bright mote rides the leading end of each orbit trail. */
function makeBeacon(group, radius, angleDeg, size) {
  const mat = new THREE.SpriteMaterial({
    map: haloMat.map, color: 0x9df9ff, blending: THREE.AdditiveBlending,
    transparent: true, opacity: 0.62, depthWrite: false,
  });
  const s = new THREE.Sprite(mat);
  s.scale.set(size, size, 1);
  const th = angleDeg * Math.PI / 180;
  s.position.set(Math.cos(th) * radius, Math.sin(th) * radius, 0);
  group.add(s);
  return mat;
}
const beaconAMat = makeBeacon(orbitA, 1.0, 306, 0.17);
const beaconBMat = makeBeacon(orbitB, 1.13, 310, 0.13);
const beaconCMat = makeBeacon(orbitC, 1.2, 118, 0.11);

/* Containment cage: a geodesic wireframe shell around the hot nucleus so the
   core reads as energy held inside a field, not loose dust. */
const cageMat = new THREE.LineBasicMaterial({
  color: 0x9df9ff, transparent: true, opacity: 0.28,
  blending: THREE.AdditiveBlending, depthWrite: false,
});
const cage = new THREE.LineSegments(
  new THREE.WireframeGeometry(new THREE.IcosahedronGeometry(0.72, 1)), cageMat);
orb.add(cage);

/* Telemetry band: a ring of hex readouts and tick rails orbiting the core like
   an instrument label strip. It brightens while the system is thinking. */
function makeTelemetryTexture() {
  const cv = document.createElement('canvas');
  cv.width = cv.height = 512;
  const g = cv.getContext('2d');
  g.clearRect(0, 0, 512, 512);
  g.translate(256, 256);
  g.font = '600 15px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.strokeStyle = 'rgba(255,255,255,.3)';
  g.lineWidth = 1.5;
  g.beginPath(); g.arc(0, 0, 212, 0, Math.PI * 2); g.stroke();
  g.beginPath(); g.arc(0, 0, 250, 0, Math.PI * 2); g.stroke();
  const hex = '0123456789ABCDEF';
  const N = 48;
  const step = (Math.PI * 2) / N;
  g.lineWidth = 2;
  for (let i = 0; i < N; i++) {
    g.save();
    g.rotate(i * step);
    g.strokeStyle = i % 4 === 0 ? 'rgba(255,255,255,.85)' : 'rgba(255,255,255,.4)';
    g.beginPath();
    g.moveTo(0, -212);
    g.lineTo(0, -(i % 4 === 0 ? 250 : 228));
    g.stroke();
    g.restore();
    g.save();
    g.rotate(i * step + step / 2);
    g.fillStyle = i % 4 === 0 ? 'rgba(255,255,255,.95)' : 'rgba(255,255,255,.5)';
    g.fillText(hex[(i * 7 + 3) % 16] + hex[(i * 11 + 5) % 16], 0, -231);
    g.restore();
  }
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}
const teleMat = new THREE.MeshBasicMaterial({
  map: makeTelemetryTexture(), color: 0x5ff2ff, transparent: true, opacity: 0.36,
  blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide,
});
const teleRing = new THREE.Mesh(new THREE.PlaneGeometry(3.36, 3.36), teleMat);
orb.add(teleRing);

/* Thinking scan: a fast sweep around the instrument ring. */
const scanMat = trailMaterial(0x5ff2ff, 0);
const scan = new THREE.LineSegments(trailGeometry([
  { radius: 1.36, start: 0, sweep: 78, from: 0.0, to: 1.0 },
]), scanMat);
orb.add(scan);

/* Anamorphic lens glint: a thin horizontal streak through the core. */
function makeGlintTexture() {
  const cv = document.createElement('canvas');
  cv.width = 256; cv.height = 64;
  const g = cv.getContext('2d');
  g.translate(128, 32);
  g.scale(1, 0.25);
  const grd = g.createRadialGradient(0, 0, 0, 0, 0, 126);
  grd.addColorStop(0, 'rgba(255,255,255,.95)');
  grd.addColorStop(0.25, 'rgba(255,255,255,.38)');
  grd.addColorStop(0.6, 'rgba(255,255,255,.09)');
  grd.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = grd;
  g.beginPath(); g.arc(0, 0, 126, 0, Math.PI * 2); g.fill();
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}
const glintMat = new THREE.SpriteMaterial({
  map: makeGlintTexture(), color: 0x5ff2ff, blending: THREE.AdditiveBlending,
  transparent: true, opacity: 0.3, depthWrite: false, depthTest: false,
});
const glint = new THREE.Sprite(glintMat);
glint.scale.set(2.35, 0.5, 1);
glint.position.z = 0.2;
glint.renderOrder = 4;
orb.add(glint);
/* Cross-star spike: the glint turned upright reads as a faint four-point flare. */
const spikeMat = new THREE.SpriteMaterial({
  map: glintMat.map, color: 0x5ff2ff, blending: THREE.AdditiveBlending,
  transparent: true, opacity: 0.12, depthWrite: false, depthTest: false,
});
spikeMat.rotation = Math.PI / 2;
const spike = new THREE.Sprite(spikeMat);
spike.scale.set(1.5, 0.26, 1);
spike.position.z = 0.18;
spike.renderOrder = 3;
orb.add(spike);

/* Two star layers: distant pinpoints drift slowly behind a brighter near field. */
const starGeo = new THREE.BufferGeometry();
const starPos = [];
for (let i = 0; i < 380; i++) {
  starPos.push((Math.random() - 0.5) * 11, (Math.random() - 0.5) * 11, -3.4 - Math.random() * 3);
}
starGeo.setAttribute('position', new THREE.Float32BufferAttribute(starPos, 3));
const starsFar = new THREE.Points(starGeo, new THREE.PointsMaterial({
  color: 0xbfe9f5, size: 0.016, transparent: true, opacity: 0.5, depthWrite: false,
}));
scene.add(starsFar);
const starNearGeo = new THREE.BufferGeometry();
const starNearPos = [];
for (let i = 0; i < 90; i++) {
  starNearPos.push((Math.random() - 0.5) * 7, (Math.random() - 0.5) * 7, -1.6 - Math.random() * 1.8);
}
starNearGeo.setAttribute('position', new THREE.Float32BufferAttribute(starNearPos, 3));
const starsNear = new THREE.Points(starNearGeo, new THREE.PointsMaterial({
  color: 0xe6f7ff, size: 0.03, transparent: true, opacity: 0.36, depthWrite: false,
}));
scene.add(starsNear);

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
/* Pass 20: the persona accent from /api/state, kept apart from `color` (the
   effective accent after any skin pack) so state polling only re-runs
   applyColor when the persona colour itself changes. */
let personaColor = '#5ff2ff';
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
let lastOutPct = 34;        // coOut callout only repaints on a real change
/* Per-frame HUD writes are cached so identical values skip style invalidation
   (settled pointer parallax, idle voice energy, held meter swings). */
let lastPxStr = '', lastPyStr = '', lastVoiceStr = '', lastFloorVoiceStr = '';
let audioFrame = 0;
let voiceTargetEnergy = 0;
let cachedAccent = '';
let haloBase = 0.4;
let ringBase = 0.55;
let glintBase = 0.26;
let bezelBase = 0.3;
let cageBase = 0.28;
let teleBase = 0.36;
let pulsePhase = 0;
let fpsFrames = 0;
let fpsLast = 0;
const fpsEl = document.getElementById('fps');
const clockEl = document.getElementById('clock');
const clockDateEl = document.getElementById('clockDate');
/* Pass 18: cinema slate readouts (decorative; the slate layer is aria-hidden). */
const cineModeEl = document.getElementById('cineMode');
const cineStateEl = document.getElementById('cineState');
const cineTimeEl = document.getElementById('cineTime');
const mTurns = document.getElementById('mTurns');
const mLatency = document.getElementById('mLatency');
const mUptime = document.getElementById('mUptime');
const motionOff = () => motionPaused;

/* Real voice output: Piper WAV served by the HUD, analysed for the waveform. */
const audio = new Audio();
const waveBars = [...document.querySelectorAll('.wave-bar')];
/* Pass 12: status-island signal meter bars (voice/activity driven when motion is live). */
const siMeter = document.querySelector('.si-meter');
const siBars = siMeter ? [...siMeter.querySelectorAll('b')] : [];
/* Session instruments: turns, response latency, uptime and the voice VU. */
const vuEl = document.getElementById('vu');
const vuBars = [];
if (vuEl) for (let i = 0; i < 12; i++) { const bar = document.createElement('i'); vuEl.appendChild(bar); vuBars.push(bar); }
const sTurns = document.getElementById('sTurns');
const sLatency = document.getElementById('sLatency');
const sUptime = document.getElementById('sUptime');
const coOut = document.getElementById('coOut');
const turnMeta = document.getElementById('turnMeta');
const mCpu = document.getElementById('mCpu');
const mMem = document.getElementById('mMem');
const mDisk = document.getElementById('mDisk');
const autonomyTag = document.getElementById('autonomyTag');
const sLog = document.getElementById('sLog');
const sLogCount = document.getElementById('sLogCount');
const recentList = document.getElementById('recentList');
const stageFloor = document.querySelector('.stage-floor');
const rootStyle = document.documentElement.style;
let turns = 0;
/* Command recall: the deck keeps every directive this session issued. */
const cmdHistory = [];
let histCaret = 0;
let histDraft = '';
let latencyMs = null;
let loggedMode = null;
let linkUp = true;          // refresh() link transitions
let logCount = 0;           // activity stream: lifetime event counter
let recentCmds = [];        // recent directives, newest last (re-runnable)
let lastAiText = '';        // most recent reply line, for /copy
let remSeen = 0;            // updateTelemetry() pending-reminder changes
let remCache = [];          // latest pending reminders for the live countdown chip
let remKnown = false;       // true after the first /api/reminders poll lands
let macroCache = [];        // saved directives / macros
let memSeen = -1;           // updateTelemetry() first sample / real movement
let notifyHistory = [];     // notification center: persistent toast list
let notifySeen = 0;         // unread notification count
let notifySeq = 0;          // disambiguates rapid notifications in the same ms
const NOTIFY_CAP = 100;     // max notifications to keep in memory
const sessionStart = Date.now();
function paintSession() {
  const label = String(turns).padStart(2, '0');
  if (sTurns) sTurns.textContent = label;
  if (mTurns) mTurns.textContent = label;
  if (turnMeta) turnMeta.textContent = label;
  const lat = latencyMs == null ? '--' : String(latencyMs);
  if (sLatency) sLatency.textContent = lat;
  if (mLatency) mLatency.textContent = lat;
}
/* Event kinds for the console: directives, link alerts and system events. */
function logKindOf(kind) {
  return kind === 'cmd' || kind === 'alert' ? kind : 'sys';
}
function logMatches(kind) {
  return logFilter === 'all' || logFilter === kind;
}
/* Compact rail labels for the activity stream. */
const ACTIVITY_TAG = {
  idle: 'IDLE', listening: 'LISTENING', thinking: 'THINKING', speaking: 'SPEAKING',
};
function logEvent(text, kind) {
  if (!sLog) return;
  const d = new Date();
  const stamp = String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
  const precise = stamp + ':' + String(d.getSeconds()).padStart(2, '0');
  const top = sLog.firstElementChild;
  const topText = top && top.lastElementChild;
  /* The rail is a live stream, not a tally: a repeated event re-stamps the
     current entry instead of flooding the list with duplicates. */
  const dup = !!(topText && topText.textContent === text);
  if (dup) {
    const live = top.firstElementChild;
    if (live) live.textContent = stamp;
  } else {
    const li = document.createElement('li');
    if (kind) li.className = 'k-' + kind;
    const b = document.createElement('b'); b.textContent = stamp;
    const sp = document.createElement('span'); sp.textContent = text;
    li.title = text;
    li.append(b, sp);
    sLog.prepend(li);
    while (sLog.children.length > 6) sLog.removeChild(sLog.lastChild);
    logCount++;
    if (sLogCount) sLogCount.textContent = String(logCount);
  }
  /* The rail list stays capped at six, but the console keeps the full buffer. */
  const entry = { t: precise, text: String(text), kind: logKindOf(kind) };
  logHistory.push(entry);
  while (logHistory.length > LOG_CAP) logHistory.shift();
  paintLogHud();
  if (logDrawer && logDrawer.classList.contains('open')) {
    if (logList && logMatches(entry.kind)) {
      const empty = logList.querySelector('.log-empty');
      if (empty) empty.remove();
      logList.prepend(logRow(entry));
      paintLogCount(logList.querySelectorAll('li').length);
    }
  } else if (performance.now() >= logLiveAt) {
    logUnread++;
  }
  paintLogBadge();
  /* Feed the live dashboard recent-activity widget. */
  if (dashboardCache) {
    dashboardCache.recent = dashboardCache.recent || [];
    dashboardCache.recent.push({ ts: Date.now() / 1000, kind: logKindOf(kind), message: String(text), meta: {} });
    if (dashboardCache.recent.length > 50) dashboardCache.recent = dashboardCache.recent.slice(-50);
    paintDashboardActivity(dashboardCache.recent);
  }
}
function recordTurn(ms) {
  turns++;
  if (typeof ms === 'number' && isFinite(ms)) latencyMs = Math.max(0, Math.round(ms));
  if (latencyMs != null) pushTrend('lat', latencyMs);
  paintSession();
  logEvent('TURN ' + String(turns).padStart(2, '0'));
}
/* Meter bar scales are cached off-DOM so settled swings skip style writes
   without adding an attribute mutation next to every changed transform. */
const meterScales = new WeakMap();
function setMeterScale(bar, scale) {
  if (meterScales.get(bar) === scale) return;
  meterScales.set(bar, scale);
  bar.style.transform = 'scaleY(' + scale + ')';
}
/* A paused interface shows rested meters, never a mid-swing needle. */
function calmMeters() {
  waveBars.forEach(bar => setMeterScale(bar, '0.60'));
  vuBars.forEach(bar => setMeterScale(bar, '0.12'));
  /* Pass 12: hand the island meter back to its resting bars and CSS pause. */
  if (siMeter) {
    siMeter.classList.remove('si-live');
    siBars.forEach((bar, i) => setMeterScale(bar, (0.3 + (i % 3) * 0.12).toFixed(2)));
  }
}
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
  /* Piper reads AI replies aloud, so hide only the line that is actually about
     to be spoken from assistive tech (revealed again on end, failure, mute or
     interruption). Slash readouts never reach speak() and stay announced. */
  const el = document.querySelector('#log > .line.ai:last-child');
  if (el) { revealAiLine(); el.setAttribute('aria-hidden', 'true'); pendingAiLine = el; }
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
  orbitAMat.opacity = fx.orbit;
  orbitBMat.opacity = fx.orbit * 0.78;
  orbitCMat.opacity = fx.orbit * 0.6;
  glintBase = fx.glint;
  bezelBase = fx.bezel;
  cageBase = 0.14 + fx.orbit * 0.3;
  teleBase = 0.2 + fx.orbit * 0.35;
  spikeMat.opacity = fx.glint * 0.55;
  beaconAMat.opacity = 0.62;
  beaconBMat.opacity = 0.52;
  beaconCMat.opacity = 0.44;
}

/* Browser chrome follows the active persona and activity: tab title, theme
   colour and favicon stay in step with the accent instead of a static seed. */
function paintTitle() {
  const who = (state && state.display) || 'JARVIS';
  document.title = who + ' // ' + (activity === 'idle' ? 'STARK INDUSTRIES' : activity.toUpperCase())
    + ' // COMMAND INTERFACE';
}
function paintPersonaChrome(hex) {
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = hex;
  const icon = document.querySelector('link[rel="icon"]');
  if (icon) {
    const c = encodeURIComponent(hex);
    icon.href = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
      + "%3Ccircle cx='16' cy='16' r='14.5' fill='%2303060b' stroke='" + c + "' stroke-width='1.4'/%3E"
      + "%3Ccircle cx='16' cy='16' r='6' fill='" + c + "'/%3E%3C/svg%3E";
  }
}

/* Pass 20: orb skins (accent theme packs). "standard" follows the active
   persona palette; every other pack overrides the accent, ring and core tint
   while leaving the orb geometry, rings and Pass 8 layout untouched. */
const SKINS = [
  { id: 'standard', label: 'PERSONA', note: 'Active persona accent' },
  { id: 'ember', label: 'EMBER', note: 'Warm ember glow', accent: '#ff8a3d', ring: '#ffb066', core: '#fff0dc' },
  { id: 'arctic', label: 'ARCTIC', note: 'Cool arctic cyan', accent: '#9fe8ff', ring: '#d6f7ff', core: '#ffffff' },
  { id: 'violet', label: 'VIOLET', note: 'Ultraviolet drift', accent: '#c084fc', ring: '#d8b4fe', core: '#faf0ff' },
  { id: 'solar', label: 'SOLAR', note: 'Solar gold flare', accent: '#ffd166', ring: '#ffe29a', core: '#fffbe6' },
];
/* Null-prototype lookup so crafted pref values ("constructor", "__proto__")
   miss the map instead of resolving to Object.prototype members. */
function listById(list) {
  const m = Object.create(null);
  for (const it of list) m[it.id] = it;
  return m;
}
const SKIN_BY_ID = listById(SKINS);
let skin = 'standard';
function skinPack() { return SKIN_BY_ID[skin] || SKIN_BY_ID.standard; }

/* Pass 20: stage scene presets. Backdrop only - the ambient field hue shifts
   while the persona accent and the core keep their identity. */
const SCENES = [
  { id: 'bridge', label: 'BRIDGE', note: 'Clean command deck' },
  { id: 'nebula', label: 'NEBULA', note: 'Violet deep-space field' },
  { id: 'reactor', label: 'REACTOR', note: 'Amber core glow' },
  { id: 'abyss', label: 'ABYSS', note: 'Cold steel starlight' },
];
const SCENE_BY_ID = listById(SCENES);
let stageScene = 'bridge';

function applyColor(hex, immediate = false) {
  /* A non-standard skin swaps the accent for its pack colour; "standard"
     falls straight through to the persona colour exactly as before. */
  personaColor = hex;
  const pack = skinPack();
  const accent = pack.accent || hex;
  color = accent;
  cachedAccent = accent;
  document.documentElement.style.setProperty('--c', accent);
  paintPersonaChrome(accent);
  if (typeof window.applyPersonaBehavior === 'function') {
    window.applyPersonaBehavior(state.mode);
  }
  const fx = PERSONA[state.mode] || PERSONA.jarvis;
  const edge = new THREE.Color(accent);
  const core = new THREE.Color(pack.core || fx.core);
  const ring = new THREE.Color(pack.ring || fx.ring);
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
  /* Every instrument layer follows the persona hue: rings take the ring tone,
     orbits, glint, scan, bezel and ripple take the edge tone. */
  for (const [mat, target] of [[ring2Mat, ring], [tickMat, ring], [orbitAMat, ring],
                               [orbitBMat, edge], [orbitCMat, ring], [glintMat, edge], [spikeMat, edge],
                               [scanMat, edge], [bezelMat, ring], [pulseMat, edge], [beaconAMat, ring],
                               [beaconBMat, edge], [beaconCMat, ring], [cageMat, ring], [teleMat, edge]]) {
    if (animate) gsap.to(mat.color, { r: target.r, g: target.g, b: target.b, duration: 0.35, overwrite: true });
    else mat.color.copy(target);
  }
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
  if (cineStateEl) cineStateEl.textContent = next.toUpperCase();
  paintTitle();
  /* One polite channel: announce intent states only. Going back to idle is
     either self-evident or covered by the notice that caused it. */
  if (next === 'listening' || next === 'thinking') announce(state.display + ' is ' + next);
  /* Every transition is an event — including the drift back to idle, which is
     what keeps the activity rail moving without the user asking for it. */
  logEvent(ACTIVITY_TAG[next] || next.toUpperCase());
  document.body.classList.remove('state-idle', 'state-listening', 'state-thinking', 'state-speaking');
  document.body.classList.add('state-' + next);
  if (bgMount) bgMount.setSpeed(motionOff() ? 0 : (next === 'thinking' ? 0.05 : next === 'speaking' ? 0.14 : 0.1));
  /* Glitch is an explicit accent, not a metronome for every state change. */
  if (glitchArmed && !motionOff() && holo) {
    holo.classList.remove('glitch');
    void holo.offsetWidth;
    holo.classList.add('glitch');
    clearTimeout(glitchTimer);
    glitchTimer = setTimeout(() => holo.classList.remove('glitch'), 660);
    glitchArmed = false;
  }
  if (next === 'speaking' && !audioActive) scheduleIdle(1600);
  else if (stateTimer) { clearTimeout(stateTimer); stateTimer = null; }
  /* The thinking scan fades in directly when motion is paused so a still frame is honest. */
  const scanTarget = next === 'thinking' ? 0.95 : 0;
  if (!hasGsap || motionOff()) scanMat.opacity = scanTarget;
  else gsap.to(scanMat, { opacity: scanTarget, duration: 0.25, overwrite: true });
  if (motionOff() || !hasGsap) {
    if (motionOff()) {
      /* Static frame: no in-flight ripple or sweep may linger when motion stops. */
      pulsePhase = 0;
      pulse.scale.setScalar(1);
      pulseMat.opacity = 0;
      calmMeters();
      composer.render();
    }
    return;
  }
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

/* ---- Pass 16: voice-first stage -----------------------------------------
   Voice mode is the default stage: the orb, the mic dock and one live
   caption line replace the transcript and the text composer. The command
   line stays one click, one key (C) or one directive (/voice) away. */
let voiceOnly = true;
function paintVoiceToggle() {
  const btn = document.getElementById('voiceToggle');
  if (btn) {
    btn.textContent = voiceOnly ? 'TYPE' : 'VOICE';
    btn.setAttribute('aria-label', voiceOnly ? 'TYPE - show command line (C)' : 'VOICE - switch to voice-only mode (C)');
    btn.title = voiceOnly ? 'Show command line (C)' : 'Voice-only mode (C)';
  }
  const skip = document.querySelector('.skip-link');
  if (skip) {
    skip.setAttribute('href', voiceOnly ? '#mic' : '#log');
    skip.textContent = voiceOnly ? 'Skip to voice control' : 'Skip to conversation';
  }
}
function setVoiceLine(text, isReply) {
  const cap = document.getElementById('voiceCaption');
  const ln = document.getElementById('voiceLine');
  if (!cap || !ln) return;
  ln.textContent = text || '';
  cap.classList.toggle('has-line', !!text);
  cap.classList.toggle('is-reply', !!text && !!isReply);
}
function setVoiceOnly(on, opts) {
  const next = !!on;
  const prev = voiceOnly;
  const o = opts || {};
  voiceOnly = next;
  document.body.classList.toggle('voice-only', next);
  paintVoiceToggle();
  const input = document.getElementById('msg');
  if (next) {
    hideSlash();
    /* Collapsing to voice-only hides the input: hand focus to MIC so a
       keyboard user keeps a visible target instead of dropping to <body>. */
    if (document.activeElement === input) {
      const mic = document.getElementById('mic');
      if (mic) mic.focus({ preventScroll: true });
    }
  }
  if (o.persist !== false) savePrefs({ voiceOnly: next });
  if (next !== prev) logEvent(next ? 'VOICE MODE ON' : 'COMMAND LINE ON', 'cmd');
  if (!o.silent && next !== prev) {
    notice(next ? 'VOICE MODE - TAP MIC TO SPEAK' : 'COMMAND LINE - TYPE A DIRECTIVE OR /COMMAND',
      next ? 'Voice mode on. Tap mic to speak.' : 'Command line shown. Type a directive or slash command.');
    if (!next && input) input.focus({ preventScroll: true });
  }
  return next;
}
const voiceToggleBtn = document.getElementById('voiceToggle');
if (voiceToggleBtn) voiceToggleBtn.addEventListener('click', () => setVoiceOnly(!voiceOnly));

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
  if (cls === 'ai' && text) { lastAiText = text; setVoiceLine(text, true); }
  else if (cls === 'you' && text) setVoiceLine('\u203A ' + text, false);
  /* Pass 13: every reply carries its own copy affordance (44px hit target). */
  if (cls === 'ai' && text) {
    const copy = document.createElement('button');
    copy.type = 'button';
    copy.className = 'line-copy';
    copy.textContent = 'COPY';
    copy.setAttribute('aria-label', 'Copy reply');
    copy.title = 'Copy reply';
    copy.onclick = async () => {
      const ok = await copyText(text);
      if (ok) {
        copy.textContent = 'COPIED';
        copy.classList.add('is-done');
        copy.setAttribute('aria-label', 'Reply copied');
        clearTimeout(copy._resetTimer);
        copy._resetTimer = setTimeout(() => {
          copy.textContent = 'COPY';
          copy.classList.remove('is-done');
          copy.setAttribute('aria-label', 'Copy reply');
        }, 1600);
      }
      notice(ok ? 'REPLY COPIED - ' + text.length + ' CHARS' : 'COPY BLOCKED - clipboard unavailable',
        ok ? 'Reply copied. ' + text.length + ' characters.' : 'Copy blocked. Clipboard unavailable.');
    };
    el.appendChild(copy);
  }
  log.appendChild(el);
  while (log.children.length > 30) log.removeChild(log.firstChild);
  if (atBottom) log.scrollTop = log.scrollHeight;
  if (hasGsap && !motionOff()) gsap.from(el, { y: 6, opacity: 0, duration: 0.22 });
}

function applyState(s) {
  state = s;
  document.body.dataset.mode = state.mode;
  paintTitle();
  if (state.color !== personaColor) applyColor(state.color);
  else personaFx();
  if (autonomyTag) autonomyTag.textContent = String(state.autonomy || 'confirm').toUpperCase();
  if (loggedMode !== state.mode) { logEvent('MODE ' + state.display); loggedMode = state.mode; }
  const orbName = document.getElementById('orbName');
  const orbTag = document.getElementById('orbTag');
  if (orbName) orbName.textContent = state.display;
  if (orbTag) orbTag.textContent = state.tagline;
  if (memMapOn) placeMemMapTag();
  if (cineModeEl) cineModeEl.textContent = state.display;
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
  const modeAt = modeSeq;
  const t0 = performance.now();
  let next;
  try { next = await fetchJson('/api/state', {}, 5000); } catch (e) {
    if (seq !== refreshSeq) return;
    const rtt = document.getElementById('linkRtt');
    if (rtt) rtt.textContent = '-- MS';
    /* Log the transition once, never on every failed poll. */
    if (linkUp) { linkUp = false; logEvent('LINK LOST', 'alert'); setLink(false); }
    sentinelCheck();
    return;
  }
  if (seq !== refreshSeq || modeAt !== modeSeq) return;
  const rttEl = document.getElementById('linkRtt');
  if (rttEl) rttEl.textContent = Math.max(1, Math.round(performance.now() - t0)) + ' MS';
  if (!linkUp) { linkUp = true; logEvent('LINK RESTORED'); setLink(true); }
  applyState(next);
  sentinelCheck();
}

/* Link health is a visible condition, not just a log line: the voice-link
   meter and the system meta flag go red while the backend is unreachable. */
function setLink(up) {
  document.body.classList.toggle('link-down', !up);
  const meta = document.getElementById('sysMeta');
  if (meta) meta.textContent = up ? 'SYS // ONLINE' : 'SYS // OFFLINE';
}

/* The top-right reminder chip counts down to the next due reminder; the
   pending list itself lives in the memory store and /api/reminders. */
function paintReminderChip() {
  const el = document.getElementById('reminders');
  if (!el) return;
  const n = remCache.length;
  if (!n) {
    el.textContent = '';
    el.classList.remove('has-pending');
    return;
  }
  el.classList.add('has-pending');
  let next = null;
  for (const r of remCache) {
    const t = Date.parse(r && r.due_at);
    if (!isNaN(t) && (next == null || t < next)) next = t;
  }
  let tail = 'PENDING';
  if (next != null) {
    const left = Math.max(0, Math.round((next - Date.now()) / 1000));
    if (left === 0) tail = 'DUE NOW';
    else {
      const h = Math.floor(left / 3600);
      const m = Math.floor((left % 3600) / 60);
      const s = left % 60;
      const p = x => String(x).padStart(2, '0');
      tail = 'NEXT ' + (h ? h + ':' + p(m) + ':' + p(s) : p(m) + ':' + p(s));
    }
  }
  el.textContent = n + ' PENDING // ' + tail;
}

async function refreshReminders() {
  const rem = await fetchJson('/api/reminders', {}, 5000).catch(() => ({ pending: [] }));
  remCache = rem.pending || [];
  remKnown = true;
  paintReminderChip();
  paintHealthCounts();
  const pending = remCache.length;
  if (pending !== remSeen) {
    logEvent(pending ? String(pending) + ' PENDING' : 'REMINDERS CLEAR');
    remSeen = pending;
  }
  paintHealthQuadrant();
  return remCache;
}

async function refreshMacros() {
  const d = await fetchJson('/api/macros', {}, 5000).catch(() => ({ macros: [] }));
  macroCache = d.macros || [];
  renderMacroChips();
  return macroCache;
}

function renderMacroChips() {
  const container = document.getElementById('macro-chips');
  if (!container) return;
  container.replaceChildren();
  if (!macroCache.length) { container.hidden = true; return; }
  container.hidden = false;
  macroCache.forEach(m => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'macro-chip';
    btn.title = 'Run macro: ' + m.text;
    btn.textContent = m.name;
    btn.onclick = () => {
      const input = document.getElementById('msg');
      if (input) { input.value = m.text; sendChat(); }
    };
    container.append(btn);
  });
}

async function refreshTools() {
  const d = await fetchJson('/api/tools', { method: 'POST' }, 6000).catch(() => ({ tools: [] }));
  toolCache = Array.isArray(d.tools) ? d.tools : [];
  if (typeof paintHealthQuadrant === 'function') paintHealthQuadrant();
  return toolCache;
}

/* System health quadrant: link RTT, tool risk, voice energy, uptime, jobs, reminders.
   Paints from caches the poll cycle already refreshes - it never fetches on its
   own, so a telemetry tick no longer fans out into three extra requests. */
function paintHealthQuadrant() {
  const linkEl = document.getElementById('hqLink');
  const toolsEl = document.getElementById('hqTools');
  const voiceEl = document.getElementById('hqVoice');
  const upEl = document.getElementById('hqUptime');
  if (!linkEl && !toolsEl && !voiceEl) return;
  try {
    if (linkEl) {
      linkEl.textContent = linkUp ? 'OK' : 'DOWN';
      linkEl.className = 'hq-value ' + (linkUp ? 'ok' : 'danger');
    }
    if (toolsEl && toolCache.length) {
      const rows = toolCache;
      const risks = { safe: 0, confirm: 0, dangerous: 0 };
      rows.forEach(x => { const k = risks[x.risk] === undefined ? 'safe' : x.risk; risks[k]++; });
      /* Colour-coded breakdown + proportional risk bar; textContent stays "N safe · N ask · N risk". */
      const breakdown = [
        [risks.safe, 'safe', 'safe'],
        [risks.confirm, 'ask', 'confirm'],
        [risks.dangerous, 'risk', 'danger'],
      ];
      toolsEl.textContent = '';
      const line = document.createElement('span');
      line.className = 'hq-risk-line';
      const bar = document.createElement('span');
      bar.className = 'hq-risk-bar';
      bar.setAttribute('aria-hidden', 'true');
      breakdown.forEach(([n, label, kind], idx) => {
        if (idx) {
          const sep = document.createElement('span');
          sep.className = 'hq-risk-sep';
          sep.setAttribute('aria-hidden', 'true');
          sep.textContent = ' \u00b7 ';
          line.appendChild(sep);
        }
        const part = document.createElement('span');
        part.className = 'hq-risk hq-risk-' + kind;
        part.textContent = n + ' ' + label;
        line.appendChild(part);
        if (n > 0) {
          const seg = document.createElement('i');
          seg.className = 'hq-risk-seg ' + kind;
          seg.style.flexGrow = String(n);
          bar.appendChild(seg);
        }
      });
      toolsEl.appendChild(line);
      toolsEl.appendChild(bar);
      toolsEl.title = risks.safe + ' safe, ' + risks.confirm + ' need confirmation, ' + risks.dangerous + ' dangerous';
      toolsEl.className = 'hq-value hq-tools-value';
    }
    if (voiceEl) {
      const pct = Math.round((0.34 + (voiceEnergy || 0) * 0.66) * 100);
      voiceEl.textContent = pct + '%';
      voiceEl.className = 'hq-value ' + (pct > 60 ? 'danger' : pct > 25 ? 'warn' : 'ok');
    }
    if (upEl) upEl.textContent = uptimeText();
    paintHealthCounts();
  } catch (e) { /* non-critical */ }
}

/* Pass 14: jobs / pending reminders read the same dashboard payload the ops
   deck renders, so the health quadrant stops reporting a hard-coded zero.
   Falls back to the local caches before the first dashboard poll lands. */
function paintHealthCounts() {
  const jobsEl = document.getElementById('hqJobs');
  const remEl = document.getElementById('hqReminders');
  const d = dashboardCache || {};
  const dashJobs = d.jobs ? Number(d.jobs.total) : NaN;
  const dashRem = d.reminders ? Number(d.reminders.total) : NaN;
  /* Once a live cache has been loaded it wins over the 5 s dashboard poll,
     so delete/complete actions reflect in the quadrant immediately. */
  const jobTotal = jobsKnown ? jobCache.length : (Number.isFinite(dashJobs) ? dashJobs : 0);
  const remTotal = remKnown ? remCache.length : (Number.isFinite(dashRem) ? dashRem : 0);
  if (jobsEl) jobsEl.textContent = String(jobTotal);
  if (remEl) remEl.textContent = String(remTotal);
}

window.serviceAction = async function(name, action) {
  /* Chips carry their name in a dataset attribute, so look them up by value
     instead of building a CSS selector out of untrusted text. */
  const btn = [...document.querySelectorAll('#serviceHealth .hq-chip')].find(b => b.dataset.name === String(name));
  if (btn) {
    const dot = btn.querySelector('.hq-chip-dot');
    if (dot) dot.className = 'hq-chip-dot warn';
    const st = btn.querySelector('.hq-chip-status');
    if (st) st.textContent = 'acting…';
  }
  try {
    const d = await fetchJson('/api/services', {
      method: 'POST',
      body: JSON.stringify({ name: name, action: action }),
    }, 8000);
    if (d.error) {
      toast('alert', 'Service action failed: ' + d.error);
    } else if (currentService === name) {
      const svc = await fetchServiceDetail(name);
      if (svc) { renderServiceDetail(svc); focusPanel('svcDrawerClose'); }
    }
  } catch (e) {
    toast('alert', 'Service action error: ' + (e.detail || e.message));
  } finally {
    await refreshServices();
  }
};

async function refreshServices() {
  const d = await fetchJson('/api/services', {}, 5000).catch(() => ({ services: [] }));
  serviceCache = d.services || [];
  paintServiceHealth();
  sentinelCheck();
}

function paintServiceHealth() {
  const container = document.getElementById('serviceHealth');
  if (!container) return;
  /* Only touch the DOM when the rendered result actually changes: a 10 s poll
     must not detach a focused chip or interrupt hover. */
  if (!serviceCache.length) {
    setHtmlIfChanged(container, '<div class="hq-chip hq-chip-empty">no services registered</div>');
    return;
  }
  let html = '';
  serviceCache.forEach(s => {
    const name = String(s.name == null ? '' : s.name);
    const status = String(s.status == null ? 'unknown' : s.status);
    const cls = status === 'online' ? 'ok' : status === 'offline' ? 'danger' : 'warn';
    const title = String(s.description || '') + ' \u00b7 pid ' + (s.pid != null ? s.pid : '-') +
      ' \u00b7 restarts ' + (s.restart_count != null ? s.restart_count : 0);
    /* No inline handlers: the delegated click listener below reads data-name. */
    html += '<button type="button" class="hq-chip hq-service" data-name="' + escapeHtml(name) + '" ' +
      'title="' + escapeHtml(title) + '">' +
      '<span class="hq-chip-dot ' + cls + '"></span>' +
      '<span class="hq-chip-name">' + escapeHtml(name) + '</span>' +
      '<span class="hq-chip-status">' + escapeHtml(status) + '</span>' +
      '</button>';
  });
  setHtmlIfChanged(container, html);
}

/* Buttons fire click on Enter/Space natively, so one delegated listener covers
   pointer and keyboard activation of every service chip. */
const serviceHealthEl = document.getElementById('serviceHealth');
if (serviceHealthEl) {
  serviceHealthEl.addEventListener('click', e => {
    const chip = e.target.closest ? e.target.closest('.hq-service') : null;
    if (chip && chip.dataset.name) openServiceDrawer(chip.dataset.name);
  });
}

/* ---- V18 Phase 3: Agent roster ---- */
let agentCache = [];

async function refreshAgents() {
  const d = await fetchJson('/api/agents', {}, 5000).catch(() => ({ agents: [], last: null }));
  agentCache = d.agents || [];
  paintAgentTag(d.last || null);
}

function paintAgentTag(lastAgent) {
  const tag = document.getElementById('agentTag');
  if (!tag) return;
  const name = (lastAgent || 'general').toUpperCase();
  tag.textContent = name;
  tag.className = 'side-value agent-' + (lastAgent || 'general');
  tag.dataset.agentCls = 'agent-' + (lastAgent || 'general');
  if (!tag.dataset.base) tag.dataset.base = name;
}

async function fetchServiceDetail(name) {
  try {
    const d = await fetchJson('/api/services/' + encodeURIComponent(name), {}, 5000);
    return d;
  } catch (e) {
    return null;
  }
}

function updateOrbState(d) {
  /* The orb is the master gauge: color shifts with service health,
     pulse reflects memory load, ring speed reflects CPU. */
  const h = d.health || {};
  const s = d.services || {};
  const mem = Number(h.memory_percent) || 0;
  const cpu = Number(h.cpu_percent) || 0;
  const offline = s.offline || 0;
  const error = s.error || 0;

  /* Orb color: green = all good, amber = warnings, red = errors/offline */
  let orbColor = '#5ff2ff';
  if (error > 0 || offline > 0) orbColor = '#ff453a';
  else if (mem > 70 || cpu > 70) orbColor = '#ffb545';

  const body = document.body;
  body.style.setProperty('--orb-color-override', orbColor);

  /* Pulse rate: faster under load */
  const pulseRate = 0.4 + (mem / 100) * 0.8;
  if (cloudUniforms) {
    cloudUniforms.uVoice.value = Math.min(1, mem / 100);
    cloudUniforms.uMorph.value = Math.min(1, 0.3 + (cpu / 100) * 0.4);
  }
}

/* Name of the service whose detail drawer is open; toggles refresh it in place. */
let currentService = null;

async function openServiceDrawer(name) {
  const drawer = document.getElementById('serviceDrawer');
  const content = document.getElementById('svcDrawerContent');
  const title = document.getElementById('svcDrawerTitle');
  if (!drawer || !content) return;
  const svcName = String(name == null ? '' : name);
  /* One detail drawer at a time; remember the opener before moving focus. */
  closeAgentDrawer();
  closeWorkflowDrawer();
  if (drawer.hidden) rememberOpener(document.querySelector('#serviceHealth .hq-service'));
  currentService = svcName;
  content.innerHTML = '<div class="svc-empty">loading…</div>';
  drawer.hidden = false;
  drawer.classList.add('open');
  if (title) title.textContent = 'SERVICE // ' + svcName.toUpperCase();
  focusPanel('svcDrawerClose');
  try {
    const svc = await fetchServiceDetail(svcName);
    if (currentService !== svcName) return;
    if (!svc) {
      content.innerHTML = '<div class="svc-empty">service not found</div>';
      return;
    }
    renderServiceDetail(svc);
  } catch (e) {
    content.innerHTML = '<div class="svc-empty">error loading service</div>';
  }
}

function closeServiceDrawer() {
  const drawer = document.getElementById('serviceDrawer');
  const wasOpen = !!(drawer && !drawer.hidden);
  if (drawer) {
    drawer.hidden = true;
    drawer.classList.remove('open');
  }
  currentService = null;
  if (wasOpen) returnFocus();
}

function renderServiceDetail(svc) {
  const content = document.getElementById('svcDrawerContent');
  if (!content) return;
  const status = String(svc.status == null ? 'unknown' : svc.status);
  const statusCls = 'status-' + (['online', 'offline', 'error'].includes(status) ? status : 'unknown');
  const isOnline = status === 'online';
  const uptime = svc.uptime_seconds != null ? formatUptime(Number(svc.uptime_seconds) || 0) : '—';
  const pid = svc.pid != null ? String(svc.pid) : '—';
  const lastCheck = svc.last_check != null ? new Date(svc.last_check * 1000).toLocaleTimeString() : '—';
  const restartCount = svc.restart_count != null ? Number(svc.restart_count) || 0 : 0;
  const errorMsg = svc.error_message ? String(svc.error_message) : '';
  const enabled = svc.enabled !== false;
  const autoRestart = svc.auto_restart === true;

  /* All dynamic values are HTML-escaped and every control is wired through
     data-* attributes + the delegated listeners below (no inline JS). */
  content.innerHTML = '' +
    '<div class="svc-header">' +
    '<span class="svc-name">' + escapeHtml(svc.name) + '</span>' +
    '<span class="svc-status-chip ' + statusCls + '">' + escapeHtml(status.toUpperCase()) + '</span>' +
    '</div>' +
    '<div class="svc-detail-grid">' +
    '<div class="svc-detail-row"><span class="svc-detail-label">Status</span><span class="svc-detail-value">' + escapeHtml(status) + '</span></div>' +
    '<div class="svc-detail-row"><span class="svc-detail-label">PID</span><span class="svc-detail-value pid">' + escapeHtml(pid) + '</span></div>' +
    '<div class="svc-detail-row"><span class="svc-detail-label">Uptime</span><span class="svc-detail-value">' + escapeHtml(uptime) + '</span></div>' +
    '<div class="svc-detail-row"><span class="svc-detail-label">Restarts</span><span class="svc-detail-value">' + restartCount + '</span></div>' +
    '<div class="svc-detail-row"><span class="svc-detail-label">Interval</span><span class="svc-detail-value">' + (Number(svc.interval) || 0) + 's</span></div>' +
    '<div class="svc-detail-row"><span class="svc-detail-label">Last Check</span><span class="svc-detail-value">' + escapeHtml(lastCheck) + '</span></div>' +
    '</div>' +
    (errorMsg ? '<div class="svc-detail-row"><span class="svc-detail-label">Error</span><span class="svc-detail-value" style="color:var(--color-ultron)">' + escapeHtml(errorMsg) + '</span></div>' : '') +
    '<div class="svc-toggle-row">' +
    '<span class="svc-toggle-label" aria-hidden="true">Enabled</span>' +
    '<div class="svc-toggle-switch"><input type="checkbox" id="svcToggleEnabled" aria-label="Service enabled" data-svc-field="enabled" ' + (enabled ? 'checked' : '') + '><div class="svc-toggle-slider"></div></div>' +
    '</div>' +
    '<div class="svc-toggle-row">' +
    '<span class="svc-toggle-label" aria-hidden="true">Auto Restart</span>' +
    '<div class="svc-toggle-switch"><input type="checkbox" id="svcToggleAutoRestart" aria-label="Auto restart" data-svc-field="auto_restart" ' + (autoRestart ? 'checked' : '') + '><div class="svc-toggle-slider"></div></div>' +
    '</div>' +
    '<div class="svc-actions">' +
    '<button type="button" class="svc-btn ' + (isOnline ? 'stop' : 'start') + '" data-svc-action="' + (isOnline ? 'stop' : 'start') + '">' + (isOnline ? 'STOP' : 'START') + '</button>' +
    '<button type="button" class="svc-btn restart" data-svc-action="restart">RESTART</button>' +
    '<button type="button" class="svc-btn toggle" data-svc-close="1">CLOSE</button>' +
    '</div>' +
    (errorMsg ? '<div class="svc-output">' + escapeHtml(errorMsg) + '</div>' : '<div class="svc-output empty">no output</div>');
}

/* Delegated wiring for the service drawer (replaces inline onchange/onclick). */
const svcDrawerContentEl = document.getElementById('svcDrawerContent');
if (svcDrawerContentEl) {
  svcDrawerContentEl.addEventListener('click', e => {
    const t = e.target;
    if (!t || !t.closest) return;
    const act = t.closest('[data-svc-action]');
    if (act) {
      if (currentService) serviceAction(currentService, act.dataset.svcAction);
      return;
    }
    if (t.closest('[data-svc-close]')) {
      closeServiceDrawer();
      toast('sys', 'Service drawer closed');
    }
  });
  svcDrawerContentEl.addEventListener('change', e => {
    const t = e.target;
    if (t && t.matches && t.matches('input[data-svc-field]') && currentService) {
      serviceToggle(currentService, t.dataset.svcField);
    }
  });
}

function formatUptime(seconds) {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = Math.floor(seconds % 60);
  return (h > 0 ? h + 'h ' : '') + (m > 0 ? m + 'm ' : '') + s + 's';
}

window.serviceToggle = async function(name, field) {
  const action = field === 'enabled' ? 'toggle_enable' : 'toggle_auto_restart';
  try {
    const d = await fetchJson('/api/services', {
      method: 'POST',
      body: JSON.stringify({ name: name, action: action }),
    }, 8000);
    if (d.error) {
      toast('alert', 'Toggle failed: ' + d.error);
    } else {
      toast('success', field + ' ' + (d[field] !== false ? 'ON' : 'OFF'));
    }
    await refreshServices();
    if (currentService === name) {
      const svc = await fetchServiceDetail(name);
      if (svc) {
        renderServiceDetail(svc);
        /* Re-rendering replaces the checkbox; keep keyboard focus on it. */
        focusPanel(field === 'enabled' ? 'svcToggleEnabled' : 'svcToggleAutoRestart');
      }
    }
  } catch (e) {
    toast('alert', 'Toggle error: ' + e.message);
  }
};

window.closeServiceDrawer = closeServiceDrawer;
window.openServiceDrawer = openServiceDrawer;

/* ---- V19 Phase 1: Agent detail drawer ---- */
let agentDetailCache = {};

async function fetchAgentDetail(name) {
  try {
    const d = await fetchJson('/api/agents/' + encodeURIComponent(name), {}, 5000);
    return d;
  } catch (e) {
    return null;
  }
}

/* Agent whose detail drawer is open; approve/deny re-render uses this directly
   instead of reverse-parsing the (uppercased) title. */
let currentAgent = null;

async function openAgentDrawer(name) {
  const drawer = document.getElementById('agentDrawer');
  const content = document.getElementById('agtDrawerContent');
  const title = document.getElementById('agtDrawerTitle');
  if (!drawer || !content) return;
  const agtName = String(name == null ? '' : name);
  closeServiceDrawer();
  closeWorkflowDrawer();
  if (drawer.hidden) rememberOpener(document.getElementById('agentTag'));
  currentAgent = agtName;
  content.innerHTML = '<div class="agt-empty">loading…</div>';
  drawer.hidden = false;
  drawer.classList.add('open');
  if (title) title.textContent = 'AGENT // ' + agtName.toUpperCase();
  focusPanel('agtDrawerClose');
  try {
    const agt = await fetchAgentDetail(agtName);
    if (currentAgent !== agtName) return;
    if (!agt) {
      content.innerHTML = '<div class="agt-empty">agent not found</div>';
      return;
    }
    renderAgentDetail(agt);
  } catch (e) {
    content.innerHTML = '<div class="agt-empty">error loading agent</div>';
  }
}

function closeAgentDrawer() {
  const drawer = document.getElementById('agentDrawer');
  const wasOpen = !!(drawer && !drawer.hidden);
  if (drawer) {
    drawer.hidden = true;
    drawer.classList.remove('open');
  }
  currentAgent = null;
  if (wasOpen) returnFocus();
}

function renderAgentDetail(agt) {
  const content = document.getElementById('agtDrawerContent');
  if (!content) return;
  const agtName = String(agt.name == null ? 'general' : agt.name);
  const confColor = agtName === 'research' ? 'var(--color-jarvis)' :
    agtName === 'code' ? 'var(--color-friday)' :
    agtName === 'automation' ? 'var(--color-ultron)' : 'var(--muted)';
  const confidence = Number(agt.confidence);

  let historyHtml = '';
  if (agt.recent_history && agt.recent_history.length) {
    historyHtml = agt.recent_history.map(h => {
      h = h || {};
      const ts = h.ts ? new Date(h.ts * 1000).toLocaleTimeString() : '--:--:--';
      const tools = h.tools_used && h.tools_used.length ? h.tools_used.map(String).join(', ') : '—';
      const duration = Number(h.duration_ms) ? Math.round(Number(h.duration_ms)) + 'ms' : '—';
      return '<div class="agt-history-item">' +
        '<div class="agt-history-ts">' + escapeHtml(ts) + '</div>' +
        '<div class="agt-history-text">' + escapeHtml(h.text == null ? '' : h.text) + '</div>' +
        '<div class="agt-history-reasoning">' + escapeHtml(h.reasoning == null ? '' : h.reasoning) + '</div>' +
        '<div class="agt-history-tools">tools: ' + escapeHtml(tools) + '</div>' +
        '<div class="agt-history-duration">' + escapeHtml(duration) + '</div>' +
        '</div>';
    }).join('');
  } else {
    historyHtml = '<div class="agt-empty">no history yet</div>';
  }

  let pendingHtml = '';
  if (agt.pending_tools && agt.pending_tools.length) {
    pendingHtml = '<div class="agt-pending">' +
      agt.pending_tools.map(p => {
        p = p || {};
        const id = String(p.id == null ? '' : p.id);
        return '<div class="agt-pending-item">' +
          '<span class="agt-pending-tool">' + escapeHtml(p.tool == null ? '' : p.tool) + '</span>' +
          '<span class="agt-pending-reason">' + escapeHtml(p.reason == null ? '' : p.reason) + '</span>' +
          '<div class="agt-pending-actions">' +
          '<button type="button" class="approve" data-pending-id="' + escapeHtml(id) + '" data-verdict="approve">APPROVE</button>' +
          '<button type="button" class="deny" data-pending-id="' + escapeHtml(id) + '" data-verdict="deny">DENY</button>' +
          '</div>' +
          '</div>';
      }).join('') + '</div>';
  }

  content.innerHTML = '' +
    '<div class="agt-header">' +
    '<span class="agt-name">' + escapeHtml(agtName) + '</span>' +
    '<span class="agt-confidence" style="color:' + confColor + '">' + (agt.confidence ? Math.round(confidence * 100) + '%' : '—') + '</span>' +
    '</div>' +
    '<div class="agt-detail-row"><span>Total handled</span><b>' + (Number(agt.total_handled) || 0) + '</b></div>' +
    '<div class="agt-history">' +
    '<div style="font-size:8px; font-weight:600; letter-spacing:.1em; color:var(--muted); text-transform:uppercase; margin-bottom:4px;">RECENT HANDLINGS</div>' +
    historyHtml +
    '</div>' +
    pendingHtml;
}

/* Delegated approve/deny wiring for the agent drawer (no inline JS). */
const agtDrawerContentEl = document.getElementById('agtDrawerContent');
if (agtDrawerContentEl) {
  agtDrawerContentEl.addEventListener('click', e => {
    const btn = e.target && e.target.closest ? e.target.closest('[data-pending-id]') : null;
    if (!btn) return;
    const id = btn.dataset.pendingId;
    if (!id) return;
    if (btn.dataset.verdict === 'approve') approvePendingTool(id);
    else if (btn.dataset.verdict === 'deny') denyPendingTool(id);
  });
}

async function loadPendingTools() {
  try {
    const d = await fetchJson('/api/pending-tools', {}, 5000);
    return d.pending || [];
  } catch (e) {
    return [];
  }
}

window.approvePendingTool = async function(id) {
  try {
    const d = await fetchJson('/api/pending-tools/' + encodeURIComponent(id) + '/approve', {
      method: 'POST',
    }, 5000);
    if (d.error) {
      toast('alert', 'Approve failed: ' + d.error);
    } else {
      toast('success', 'Tool approved');
    }
    // Re-render current agent drawer if open; keep focus inside the dialog.
    const drawer = document.getElementById('agentDrawer');
    if (drawer && !drawer.hidden && currentAgent) {
      const agt = await fetchAgentDetail(currentAgent);
      if (agt) {
        renderAgentDetail(agt);
        const next = drawer.querySelector('.agt-pending-actions button');
        if (next) next.focus({ preventScroll: true });
        else focusPanel('agtDrawerClose');
      }
    }
    refreshPendingTools();
  } catch (e) {
    toast('alert', 'Approve error: ' + e.message);
  }
};

window.denyPendingTool = async function(id) {
  try {
    const d = await fetchJson('/api/pending-tools/' + encodeURIComponent(id) + '/deny', {
      method: 'POST',
    }, 5000);
    if (d.error) {
      toast('alert', 'Deny failed: ' + d.error);
    } else {
      toast('success', 'Tool denied');
    }
    const drawer = document.getElementById('agentDrawer');
    if (drawer && !drawer.hidden && currentAgent) {
      const agt = await fetchAgentDetail(currentAgent);
      if (agt) {
        renderAgentDetail(agt);
        const next = drawer.querySelector('.agt-pending-actions button');
        if (next) next.focus({ preventScroll: true });
        else focusPanel('agtDrawerClose');
      }
    }
    refreshPendingTools();
  } catch (e) {
    toast('alert', 'Deny error: ' + e.message);
  }
};

window.closeAgentDrawer = closeAgentDrawer;
window.openAgentDrawer = openAgentDrawer;

/* ---- V19 Phase 2: Workflow Chaining ---- */
let workflowCache = [];
let workflowRunCache = [];
let currentWorkflow = null;

async function refreshWorkflows() {
  const d = await fetchJson('/api/workflows', {}, 5000).catch(() => ({ workflows: [] }));
  workflowCache = d.workflows || [];
  if (typeof paintWorkflowDrawer === 'function') paintWorkflowDrawer();
}

async function refreshWorkflowHistory() {
  const d = await fetchJson('/api/workflows/history', {}, 5000).catch(() => ({ history: [] }));
  workflowRunCache = d.history || [];
  if (typeof paintWorkflowHistory === 'function') paintWorkflowHistory();
}

async function executeWorkflow(name, inputText) {
  try {
    const d = await fetchJson('/api/workflows/execute', {
      method: 'POST',
      body: JSON.stringify({ name: name, input: inputText }),
    }, 15000);
    if (d.error) {
      toast('alert', 'Workflow failed: ' + d.error);
      return null;
    }
    toast('success', 'Workflow completed: ' + name);
    await refreshWorkflowHistory();
    if (currentWorkflow === name) {
      const wf = workflowCache.find(w => w.name === name);
      if (wf) renderWorkflowDetail(wf);
    }
    return d;
  } catch (e) {
    toast('alert', 'Workflow error: ' + e.message);
    return null;
  }
}

async function fetchWorkflowRun(runId) {
  try {
    const d = await fetchJson('/api/workflows/' + encodeURIComponent(runId), {}, 5000);
    return d;
  } catch (e) {
    return null;
  }
}

async function openWorkflowDrawer(name) {
  const drawer = document.getElementById('workflowDrawer');
  const content = document.getElementById('wfDrawerContent');
  const title = document.getElementById('wfDrawerTitle');
  if (!drawer || !content) return;
  const wfName = String(name == null ? '' : name);
  closeServiceDrawer();
  closeAgentDrawer();
  if (drawer.hidden) rememberOpener(null);
  currentWorkflow = wfName;
  content.innerHTML = '<div class="wf-empty">loading…</div>';
  drawer.hidden = false;
  drawer.classList.add('open');
  if (title) title.textContent = 'WORKFLOW // ' + wfName.toUpperCase();
  focusPanel('wfDrawerClose');
  const wf = workflowCache.find(w => w.name === wfName);
  if (wf) renderWorkflowDetail(wf);
}

function closeWorkflowDrawer() {
  const drawer = document.getElementById('workflowDrawer');
  const wasOpen = !!(drawer && !drawer.hidden);
  if (drawer) {
    drawer.hidden = true;
    drawer.classList.remove('open');
  }
  currentWorkflow = null;
  if (wasOpen) returnFocus();
}

function renderWorkflowDetail(wf) {
  const content = document.getElementById('wfDrawerContent');
  if (!content) return;

  let stepsHtml = '';
  if (wf.steps && wf.steps.length) {
    stepsHtml = wf.steps.map((s, i) => {
      s = s || {};
      return '<div class="wf-step">' +
        (i > 0 ? '<span class="wf-step-arrow">▶</span>' : '<span class="wf-step-arrow">▪</span>') +
        '<span class="wf-step-agent">' + escapeHtml(String(s.agent == null ? '' : s.agent).toUpperCase()) + '</span>' +
        '<span class="wf-step-template">' + escapeHtml(s.input_template == null ? '' : s.input_template) + '</span>' +
        '<span class="wf-step-status">READY</span>' +
        '</div>';
    }).join('');
  } else {
    stepsHtml = '<div class="wf-empty">no steps defined</div>';
  }

  let runsHtml = '';
  const wfRuns = workflowRunCache.filter(r => r && r.workflow_name === wf.name);
  if (wfRuns.length) {
    runsHtml = '<div class="wf-runs">' +
      wfRuns.map(r => {
        const rid = String(r.id == null ? '' : r.id);
        const status = String(r.status == null ? 'running' : r.status);
        const statusCls = status === 'completed' ? 'completed' :
          status === 'failed' ? 'failed' : 'running';
        const started = r.started_at ? new Date(r.started_at * 1000).toLocaleTimeString() : '--:--:--';
        return '<div class="wf-run" role="button" tabindex="0" data-run-id="' + escapeHtml(rid) + '">' +
          '<span class="wf-run-id">' + escapeHtml(rid) + '</span>' +
          '<span class="wf-run-status ' + statusCls + '">' + escapeHtml(status.toUpperCase()) + '</span>' +
          '<span class="wf-run-input">' + escapeHtml(r.input_text == null ? '' : r.input_text) + '</span>' +
          '<span class="wf-run-time">' + escapeHtml(started) + '</span>' +
          '</div>';
      }).join('') + '</div>';
  }

  content.innerHTML = '' +
    '<div class="wf-header">' +
    '<span class="wf-name">' + escapeHtml(wf.name == null ? '' : wf.name) + '</span>' +
    '</div>' +
    '<div class="wf-desc">' + escapeHtml(wf.description == null ? '' : wf.description) + '</div>' +
    '<div class="wf-steps">' +
    '<div style="font-size:8px; font-weight:600; letter-spacing:.1em; color:var(--muted); text-transform:uppercase; margin-bottom:4px;">PIPELINE STEPS</div>' +
    stepsHtml +
    '</div>' +
    runsHtml +
    '<div class="wf-execute" style="margin-top:10px; padding-top:10px; border-top:1px solid color-mix(in srgb, var(--c) 14%, transparent);">' +
    '<div style="font-size:8px; font-weight:600; letter-spacing:.1em; color:var(--muted); text-transform:uppercase; margin-bottom:6px;">EXECUTE WORKFLOW</div>' +
    '<input type="text" id="wfExecuteInput" aria-label="Workflow input" placeholder="Enter input for this workflow..." style="width:100%; padding:6px 8px; border:1px solid color-mix(in srgb, var(--c) 24%, transparent); border-radius:4px; background:color-mix(in srgb, var(--bg) 80%, transparent); color:#eef9ff; font:inherit; font-size:9px; margin-bottom:6px;">' +
    '<button type="button" class="wf-btn" data-wf-run="' + escapeHtml(wf.name == null ? '' : wf.name) + '">RUN WORKFLOW</button>' +
    '</div>' +
    '<div class="wf-actions">' +
    '<button type="button" class="wf-btn" data-wf-close="1">CLOSE</button>' +
    '</div>';
}

async function viewWorkflowRun(runId) {
  const run = await fetchWorkflowRun(runId);
  if (!run) {
    toast('alert', 'Workflow run not found');
    return;
  }
  let stepsHtml = '';
  if (run.results && run.results.length) {
    stepsHtml = run.results.map(r => {
      r = r || {};
      const agent = String(r.agent == null ? '' : r.agent);
      const confidence = Number(r.confidence);
      const duration = Number(r.duration_ms);
      return '<div class="wf-step">' +
        '<span class="wf-step-arrow">▶</span>' +
        '<span class="wf-step-agent">' + escapeHtml(agent.toUpperCase()) + '</span>' +
        '<span class="wf-step-template">' + escapeHtml(r.input == null ? '' : r.input) + '</span>' +
        '<span class="wf-step-status">' + (r.confidence ? Math.round(confidence * 100) + '%' : '—') + '</span>' +
        '</div>' +
        '<div class="wf-step" style="background:color-mix(in srgb, var(--c) 2%, transparent); margin-left:20px;">' +
        '<span class="wf-step-arrow">▪</span>' +
        '<span class="wf-step-agent">OUTPUT</span>' +
        '<span class="wf-step-template">' + escapeHtml(r.output == null ? '' : r.output) + '</span>' +
        '<span class="wf-step-status">' + (r.duration_ms ? Math.round(duration) + 'ms' : '—') + '</span>' +
        '</div>';
    }).join('');
  }

  const content = document.getElementById('wfDrawerContent');
  if (content) {
    const status = String(run.status == null ? 'unknown' : run.status);
    content.innerHTML = '' +
      '<div class="wf-header">' +
      '<span class="wf-name">RUN #' + escapeHtml(run.id == null ? '' : run.id) + '</span>' +
      '</div>' +
      '<div class="wf-desc">Workflow: ' + escapeHtml(run.workflow_name == null ? '' : run.workflow_name) + ' • Status: ' + escapeHtml(status.toUpperCase()) + '</div>' +
      '<div class="wf-desc">Input: ' + escapeHtml(run.input_text == null ? '' : run.input_text) + '</div>' +
      '<div class="wf-steps">' +
      '<div style="font-size:8px; font-weight:600; letter-spacing:.1em; color:var(--muted); text-transform:uppercase; margin-bottom:4px;">EXECUTION TRACE</div>' +
      stepsHtml +
      '</div>' +
      (run.final_output ? '<div class="wf-desc" style="margin-top:8px;"><b>Final Output:</b> ' + escapeHtml(run.final_output) + '</div>' : '') +
      (run.error ? '<div class="wf-desc" style="color:var(--color-ultron); margin-top:8px;"><b>Error:</b> ' + escapeHtml(run.error) + '</div>' : '') +
      '<div class="wf-actions">' +
      '<button type="button" class="wf-btn" data-wf-close="1">CLOSE</button>' +
      '</div>';
  }
}

/* Delegated wiring for the workflow drawer (no inline JS in rendered markup). */
const wfDrawerContentEl = document.getElementById('wfDrawerContent');
if (wfDrawerContentEl) {
  wfDrawerContentEl.addEventListener('click', e => {
    const t = e.target;
    if (!t || !t.closest) return;
    const runBtn = t.closest('[data-wf-run]');
    if (runBtn) {
      const input = document.getElementById('wfExecuteInput');
      executeWorkflow(runBtn.dataset.wfRun, (input && input.value) || '');
      return;
    }
    if (t.closest('[data-wf-close]')) {
      closeWorkflowDrawer();
      toast('sys', 'Workflow drawer closed');
      return;
    }
    const runRow = t.closest('[data-run-id]');
    if (runRow && runRow.dataset.runId) viewWorkflowRun(runRow.dataset.runId);
  });
  wfDrawerContentEl.addEventListener('keydown', e => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const row = e.target && e.target.closest ? e.target.closest('.wf-run[data-run-id]') : null;
    if (!row) return;
    e.preventDefault();
    viewWorkflowRun(row.dataset.runId);
  });
}

window.closeWorkflowDrawer = closeWorkflowDrawer;
window.openWorkflowDrawer = openWorkflowDrawer;
window.executeWorkflow = executeWorkflow;
window.viewWorkflowRun = viewWorkflowRun;

/* ---- V18 Phase 2A: Live dashboard widgets ---- */
let dashboardCache = null;

async function refreshDashboard() {
  const d = await fetchJson('/api/dashboard', {}, 5000).catch(() => ({}));
  dashboardCache = d;
  paintHealthCounts();
  paintDashboardHealth(d.health || {}, d);
  paintDashboardServices(d.services || {});
  paintDashboardJobs(d.jobs || {});
  paintDashboardReminders(d.reminders || {});
  paintDashboardActivity(d.recent || []);
  paintDashboardTools(d.tools || {});
  updateOrbState(d);
  /* Pass 12: sentinel watches the same caches; neural core has its own lane. */
  sentinelCheck();
  requestAnimationFrame(syncDashScroll);
}

/* Pass 12: Neural core card — brain health, active model and embed provider. */
let brainCache = null;
async function refreshBrain() {
  const d = await fetchJson('/api/brain/health', {}, 5000).catch(() => null);
  if (d) brainCache = d;
  paintNeuralCore(d);
}
function paintNeuralCore(d) {
  const setText = (id, text) => { const el = document.getElementById(id); if (el) el.textContent = text; };
  const online = !!(d && d.online);
  setText('dashBrainBackend', d ? String(d.backend || 'unknown').toUpperCase() : '--');
  setText('dashBrainOnline', d ? (online ? 'ONLINE' : 'OFFLINE') : 'NO RESPONSE');
  const st = document.getElementById('dashBrainOnline');
  if (st) { st.classList.toggle('ok', online); st.classList.toggle('danger', !!d && !online); }
  setText('dashBrainModel', d ? String(d.current_model || 'NONE') : '--');
  const provider = d ? String(d.embed_provider || 'hash').toUpperCase() : '--';
  setText('dashBrainEmbed', d ? provider + ' // ' + String(d.embed_model || 'hash-256') : '--');
  setText('dashBrainModels', d && Array.isArray(d.models) ? d.models.length + ' LOADED' : '0');
}

/* System load gauges: a conic sweep from 12 o'clock with a rounded, honest value.
   The sweep is driven by --sweep/--ring-color so the track always stays visible. */
function paintDashboardHealth(h, payload) {
  const setRing = (id, pct, label) => {
    const ring = document.getElementById(id);
    const val = document.getElementById(label);
    if (!ring || !val) return;
    const p = Math.max(0, Math.min(100, Math.round(Number(pct) || 0)));
    ring.style.setProperty('--sweep', (p * 3.6).toFixed(1) + 'deg');
    ring.style.setProperty('--ring-color', p >= 90 ? 'var(--color-ultron)' : p >= 70 ? 'var(--color-friday)' : 'var(--c)');
    ring.setAttribute('data-level', String(p));
    val.textContent = p + '%';
  };
  setRing('ringCpu', h.cpu_percent || 0, 'dashCpu');
  setRing('ringMem', h.memory_percent || 0, 'dashMem');
  setRing('ringDisk', h.disk_percent || 0, 'dashDisk');
  /* Pass 13: feed the inline sparkline under each gauge. */
  pushTrend('cpu', Number(h.cpu_percent) || 0);
  pushTrend('mem', Number(h.memory_percent) || 0);
  pushTrend('disk', Number(h.disk_percent) || 0);
  ['dvCpu', 'dvMem', 'dvDisk'].forEach(id => {
    const cv = document.getElementById(id);
    if (!cv) return;
    const label = id === 'dvCpu' ? 'CPU load' : id === 'dvMem' ? 'Memory load' : 'Disk usage';
    const key = id === 'dvCpu' ? 'cpu' : id === 'dvMem' ? 'mem' : 'disk';
    const arr = trendData[key];
    const last = arr && arr.length ? Math.round(arr[arr.length - 1]) + '%' : '--';
    cv.setAttribute('aria-label', label + ' trend sparkline, now ' + last);
  });
  const cpuMeta = document.getElementById('dashCpuMeta');
  if (cpuMeta) cpuMeta.textContent = (h.cpu_cores || 0) + ' CORES';
  const memMeta = document.getElementById('dashMemMeta');
  if (memMeta) memMeta.textContent = 'OF SYSTEM RAM';
  const diskMeta = document.getElementById('dashDiskMeta');
  if (diskMeta) {
    const used = Number(h.disk_used_gb) || 0;
    const total = Number(h.disk_total_gb) || 0;
    diskMeta.textContent = total ? used.toFixed(0) + ' / ' + total.toFixed(0) + ' GB' : 'LOCAL DISK';
  }
  const sync = document.getElementById('dashSync');
  if (sync) {
    const ts = payload && payload.ts ? new Date(payload.ts * 1000) : new Date();
    const stamp = ts.toLocaleTimeString('en-US', { hour12: false });
    sync.textContent = 'SYNC ' + stamp + ' \u00b7 LINK ' + (h.link_up ? 'OK' : 'DOWN');
    sync.classList.toggle('down', !h.link_up);
  }
}

function paintDashboardServices(s) {
  const list = document.getElementById('dashServices');
  if (!list) return;
  const items = s.items || [];
  if (!items.length) {
    setHtmlIfChanged(list, '<div class="dash-empty">NO MANAGED SERVICES</div>');
    return;
  }
  setHtmlIfChanged(list, items.map(svc => {
    svc = svc || {};
    const status = String(svc.status || 'unknown');
    const cls = status === 'online' ? 'ok' : status === 'offline' ? 'danger' : 'warn';
    const name = String(svc.name || '');
    return '<button type="button" class="dash-svc-item" data-open-service="' + escapeHtml(name) + '" ' +
      'title="' + escapeAttr(String(svc.description || 'open service detail')) + '">' +
      '<span class="dash-svc-dot ' + cls + '"></span>' +
      '<span class="dash-svc-name">' + escapeHtml(name) + '</span>' +
      '<span class="dash-svc-status ' + cls + '">' + escapeHtml(status) + '</span>' +
      '</button>';
  }).join(''));
}

/* Delegated open-service wiring for the ops deck. */
const dashServicesEl = document.getElementById('dashServices');
if (dashServicesEl) {
  dashServicesEl.addEventListener('click', e => {
    const btn = e.target && e.target.closest ? e.target.closest('[data-open-service]') : null;
    if (btn) openServiceDrawer(btn.dataset.openService);
  });
}

function paintDashboardJobs(j) {
  const list = document.getElementById('dashJobs');
  if (!list) return;
  const items = j.items || [];
  if (!items.length) {
    setHtmlIfChanged(list, '<div class="dash-empty">NO SCHEDULED JOBS</div>');
    return;
  }
  setHtmlIfChanged(list, items.map(job => {
    const hint = job.query ? 'query: ' + String(job.query) : 'scheduled directive';
    return '<div class="dash-job-item" title="' + escapeAttr(hint) + '">' +
      '<span class="dash-job-name">' + escapeHtml(String(job.name || 'job')) + '</span>' +
      '<span class="dash-job-interval">' + (Number(job.interval_minutes) || 0) + 'm</span>' +
      '</div>';
  }).join(''));
}

function paintDashboardReminders(r) {
  const list = document.getElementById('dashReminders');
  if (!list) return;
  const items = r.items || [];
  if (!items.length) {
    setHtmlIfChanged(list, '<div class="dash-empty">NO PENDING REMINDERS</div>');
    return;
  }
  setHtmlIfChanged(list, items.map(rem => {
    const due = String(rem.due_at || '').replace('T', ' ').slice(5, 16);
    const text = String(rem.message || rem.text || 'reminder');
    const rid = Number(rem.id);
    /* Pass 14: complete a reminder straight from the ops deck. */
    /* p14 harness contract: the DONE button carries onclick="completeReminder(<numeric id>)". */
    const done = Number.isInteger(rid) && rid > 0
      ? '<button type="button" class="dash-rem-done" onclick="completeReminder(' + rid + ')" ' +
        'aria-label="Mark reminder done: ' + escapeAttr(text) + '">DONE</button>'
      : '';
    return '<div class="dash-rem-item">' +
      '<span class="dash-rem-text">' + escapeHtml(text) + '</span>' +
      '<span class="dash-rem-time">' + escapeHtml(due) + '</span>' + done +
      '</div>';
  }).join(''));
}

/* Pass 14: ops-deck reminder completion — same endpoint and cache discipline
   as the memory drawer's DONE button, with focus handed to the deck close
   control when the clicked row re-renders away. */
window.completeReminder = async function(id) {
  const rid = Number(id);
  if (!Number.isInteger(rid) || rid <= 0) return;
  const r = await fetchJson('/api/reminders/complete', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ id: rid }),
  }, 6000).catch(() => null);
  if (r && r.completed) {
    logEvent('REMINDER DONE');
    remCache = remCache.filter(x => Number(x.id) !== rid);
    paintReminderChip();
    if (memDrawer && memDrawer.classList.contains('open')) renderMemory();
    await Promise.all([refreshReminders(), refreshDashboard()]);
    if (dashGrid && !dashGrid.hasAttribute('hidden') && document.activeElement === document.body) {
      focusPanel('dashClose');
    }
  } else {
    notice('REMINDER NOT FOUND - refresh memory.', 'Reminder not found. Refresh memory.');
  }
};

function paintDashboardActivity(events) {
  const list = document.getElementById('dashActivity');
  if (!list) return;
  const src = document.getElementById('dashActivitySrc');
  let rows = Array.isArray(events) ? events.slice() : [];
  let local = false;
  /* Pass 13: the server feed only knows server-side events. Until one lands,
     echo the client's own event buffer so the card is never a dead panel. */
  if (!rows.length && logHistory.length) {
    rows = logHistory.slice(-10).map(e => ({ ts: 0, kind: e.kind, message: e.text, stamp: e.t }));
    local = true;
  }
  list.dataset.source = local ? 'local' : 'link';
  if (src) {
    src.hidden = !rows.length;
    src.textContent = rows.length ? (local ? '// LOCAL BUFFER' : '// LINK FEED') : '';
  }
  if (!rows.length) {
    setHtmlIfChanged(list, '<div class="dash-empty">NO RECENT ACTIVITY</div>');
    return;
  }
  setHtmlIfChanged(list, rows.slice(-10).reverse().map(ev => {
    const ts = ev.stamp ? String(ev.stamp)
      : new Date((Number(ev.ts) || 0) * 1000).toLocaleTimeString('en-US', { hour12: false }).slice(0, 8);
    const kind = String(ev.kind || 'sys');
    const cls = 'k-' + kind.replace(/[^a-z]/gi, '');
    return '<div class="dash-activity-item ' + cls + '">' +
      '<span class="dash-activity-ts">' + escapeHtml(ts) + '</span>' +
      '<span class="dash-activity-kind">' + escapeHtml(kind) + '</span>' +
      '<span class="dash-activity-msg">' + escapeHtml(String(ev.message || '')) + '</span>' +
      '</div>';
  }).join(''));
}

function paintDashboardTools(t) {
  const safe = document.getElementById('dashToolsSafe');
  const confirm = document.getElementById('dashToolsConfirm');
  const danger = document.getElementById('dashToolsDanger');
  const total = Number(t.total) || 0;
  const c = Number(t.confirm) || 0;
  const d = Number(t.dangerous) || 0;
  const s = Math.max(0, total - c - d);
  if (safe) safe.textContent = s;
  if (confirm) confirm.textContent = c;
  if (danger) danger.textContent = d;
  const bar = document.getElementById('dashToolBar');
  if (bar) {
    const pct = n => (total ? (n / total) * 100 : 0).toFixed(1) + '%';
    bar.style.setProperty('--safe', pct(s));
    bar.style.setProperty('--confirm', pct(c));
    bar.style.setProperty('--danger', pct(d));
  }
}

function toast(kind, message, duration = 4000) {
  announce(message);
  /* Pass 14: toasts are transient, so mirror them into the persistent
     notification center; otherwise only Sentinel alerts ever landed there. */
  recordNotification(message, kind === 'alert' ? 'alert' : kind === 'cmd' ? 'cmd' : 'sys');
  const container = document.getElementById('toastContainer') || createToastContainer();
  const el = document.createElement('div');
  el.className = 'toast k-' + kind;
  el.innerHTML = '<span class="toast-msg">' + escapeHtml(message) + '</span>' +
    '<button type="button" class="toast-dismiss" aria-label="Dismiss notification">✕</button>';
  container.appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transform = 'translateX(20px)';
    setTimeout(() => el.remove(), 240); }, duration);
}

function createToastContainer() {
  const c = document.createElement('div');
  c.id = 'toastContainer';
  c.className = 'toast-container';
  /* Toasts are announced once through #announce; a second live region here
     would make screen readers read every toast twice. */
  c.addEventListener('click', e => {
    const btn = e.target && e.target.closest ? e.target.closest('.toast-dismiss') : null;
    if (btn && btn.parentElement) btn.parentElement.remove();
  });
  document.body.appendChild(c);
  return c;
}

/* HTML text/attribute escaping (covers & < > " ' so a value is safe in both
   quoted attributes and text nodes). */
function escapeHtml(text) {
  return String(text == null ? '' : text)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

/* Kept as the attribute-position escaper; it no longer emits JS-string escapes
   because rendered markup carries values in data-* attributes, not inline JS. */
function escapeAttr(text) {
  return escapeHtml(text);
}

/* Poll-driven lists only rewrite the DOM when the rendered HTML changed. This
   keeps keyboard focus, hover and scroll positions stable between ticks. */
function setHtmlIfChanged(el, html) {
  if (!el || el._paintedHtml === html) return false;
  el._paintedHtml = html;
  el.innerHTML = html;
  return true;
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
    if (mCpu && !mCpu.childElementCount) {
      const pips = Math.max(1, Math.min(12, Number(d.cpu_cores) || 0));
      for (let i = 0; i < pips; i++) mCpu.appendChild(document.createElement('i'));
    }
    if (mMem) mMem.style.width = Math.max(0, Math.min(100, Number(d.memory_percent) || 0)) + '%';
    pushTrend('mem', Number(d.memory_percent) || 0);
    if (typeof d.cpu_percent === 'number') pushTrend('cpu', d.cpu_percent);
    pushTrend('disk', (Number(d.disk_used_gb) / (Number(d.disk_total_gb) || 1)) * 100);
    /* Telemetry is the heartbeat: report the first sample and then only real
       movement, so the rail proves it is alive without becoming a metronome. */
    const memNow = Number(d.memory_percent) || 0;
    if (memSeen < 0) { memSeen = memNow; logEvent('CORE NOMINAL'); }
    else if (Math.abs(memNow - memSeen) >= 4) { memSeen = memNow; logEvent('MEM ' + memNow + '%'); }
    if (mDisk) mDisk.style.width = Math.max(0, Math.min(100,
      (Number(d.disk_used_gb) / (Number(d.disk_total_gb) || 1)) * 100)) + '%';
    /* Pass 19: mirror the same sample into the tactical load arcs. */
    paintTacticalArcs(Number(d.cpu_percent) || 0, memNow,
      (Number(d.disk_used_gb) / (Number(d.disk_total_gb) || 1)) * 100);
    /* Telemetry only paints itself; the other polls run in their own lanes. */
  } catch (e) { /* non-critical */ }
}

let pendingToolCount = 0;

async function refreshPendingTools() {
  const d = await fetchJson('/api/pending-tools', {}, 5000).catch(() => ({ pending: [] }));
  const pending = d.pending || [];
  pendingToolCount = pending.length;
  const tag = document.getElementById('agentTag');
  if (tag) {
    const base = tag.dataset.base || tag.textContent.replace(/ \u2022.*/, '');
    if (!tag.dataset.base) tag.dataset.base = base;
    tag.textContent = pendingToolCount ? base + ' • ' + pendingToolCount + ' PENDING' : base;
    tag.className = 'side-value ' + (pendingToolCount ? 'danger' : '') + ' ' + (tag.dataset.agentCls || 'agent-general');
  }
}

async function sendChat() {
  const input = document.getElementById('msg');
  const send = document.getElementById('send');
  const text = input.value.trim();
  if (!text || chatBusy) return;
  let outgoing = text;
  pushRecent(text);
  if (cmdHistory[cmdHistory.length - 1] !== text) cmdHistory.push(text);
  histCaret = cmdHistory.length;
  /* Slash directives are handled locally; /remind is sugar for the brain's
     own "remind me to ... in N minutes" pattern, so it keeps the timer store. */
  if (text.charAt(0) === '/') {
    const remind = text.match(/^\/remind\s+(.+?)\s+in\s+(\d+)\s+(seconds?|minutes?|hours?)\.?$/i);
    if (remind) {
      outgoing = 'remind me to ' + remind[1] + ' in ' + remind[2] + ' ' + remind[3];
      logEvent('CMD /remind', 'cmd');
      recordNotification('CMD /remind', 'cmd');
    } else if (/^\/remind\b/i.test(text)) {
      input.value = '';
      hideSlash();
      logEvent('CMD /remind', 'cmd');
      notice('USAGE - /remind <text> in <N> seconds|minutes|hours', 'Usage: slash remind text in number seconds, minutes or hours.');
      return;
    } else {
      input.value = '';
      hideSlash();
      execSlash(text);
      return;
    }
  }
  const hadFocus = document.activeElement === input;
  chatBusy = true;
  const loadingOverlay = document.getElementById('loadingOverlay');
  if (loadingOverlay) loadingOverlay.hidden = false;
  input.value = '';
  input.disabled = true;
  send.disabled = true;
  if (activity === 'speaking' || audioActive) stopSpeech();
  line(text, 'YOU', 'you');
  pulseShock('tx');
  setState('thinking');
  let delivered = false;
  const t0 = performance.now();
  try {
    const r = await fetchJson('/api/chat', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: outgoing }),
    }, 20000);
    applyState(r);
    recordTurn(performance.now() - t0);
    line(r.reply, r.display, 'ai');
    pulseShock('rx');
    delivered = true;
    if (outgoing !== text) {
      refreshReminders();
      if (memDrawer && memDrawer.classList.contains('open')) renderMemory();
    }
    speak(r.reply);
  } catch (e) {
    notice('NO RESPONSE - command failed. Retry.', 'No response. Command failed. Retry.');
    setState('idle');
  } finally {
    chatBusy = false;
    const loadingOverlay = document.getElementById('loadingOverlay');
    if (loadingOverlay) loadingOverlay.hidden = true;
    input.disabled = false;
    send.disabled = false;
    /* Only return focus if the user was in the input, never steal it from MIC or VOL. */
    if (hadFocus) input.focus();
    /* A suggested directive runs from a chip that leaves with the standby card;
       hand the command line back instead of dropping focus onto <body>. */
    else if (!voiceOnly && (!document.activeElement || document.activeElement === document.body)) input.focus();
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
    /* A live browser capture owns its own teardown (Escape route). */
    if (browserMicStop) { browserMicStop(true); return; }
    /* Second activation really stops the turn - the label promises it. */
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
    logEvent('MIC CLOSED');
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
  logEvent('MIC OPEN');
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
      if (r.transcript || r.reply) recordTurn();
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
      logEvent('MIC CLOSED');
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
document.getElementById('msg').addEventListener('keydown', e => {
  if (e.key === 'Escape' && slashPop && !slashPop.hidden) { e.stopPropagation(); hideSlash(); return; }
  if (e.key === 'Enter' && !e.isComposing) {
    /* Pass 15: always consume Enter. Without preventDefault, a slash command
       that moves focus to a button (e.g. /dashboard focuses the deck's CLOSE)
       got activated by the same Enter press and closed itself immediately. */
    e.preventDefault();
    if (slashPop && !slashPop.hidden && slashMatches.length) { chooseSlash(slashIdx); return; }
    sendChat(); return;
  }
  if (e.isComposing) return;
  /* The command menu owns the arrows while it is open. */
  if (slashPop && !slashPop.hidden && slashMatches.length) {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      slashIdx = (slashIdx + 1) % slashMatches.length;
      highlightSlash();
      return;
    }
    if (e.key === 'ArrowUp') {
      e.preventDefault();
      slashIdx = (slashIdx - 1 + slashMatches.length) % slashMatches.length;
      highlightSlash();
      return;
    }
    if (e.key === 'Tab') { hideSlash(); return; }
  }
  /* Recall: the command line replays this session's directives. */
  if (e.key === 'ArrowUp' && cmdHistory.length) {
    e.preventDefault();
    if (histCaret >= cmdHistory.length) histDraft = e.target.value;
    histCaret = Math.max(0, histCaret - 1);
    e.target.value = cmdHistory[histCaret];
  } else if (e.key === 'ArrowDown' && histCaret < cmdHistory.length) {
    e.preventDefault();
    histCaret += 1;
    e.target.value = histCaret >= cmdHistory.length ? histDraft : cmdHistory[histCaret];
  }
});
/* ---- Browser-based voice: MediaRecorder -> STT -> chat -> speak() ----
   Works in HUD-only mode (no --listen flag). Captures microphone audio in the
   browser, sends to /api/stt, then /api/chat, then hands the reply to the one
   speech pipeline (speak) so the reply is never played twice. */
let mediaRecorder = null;
let recordedChunks = [];
/* Stops an in-flight browser recording: false = finish and transcribe, true = cancel. */
let browserMicStop = null;

async function listenOnceBrowser() {
  const mic = document.getElementById('mic');
  if (micBusy) {
    if (browserMicStop) browserMicStop(false);
    return;
  }

  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    mediaRecorder = new MediaRecorder(stream, { mimeType: 'audio/webm;codecs=opus' });
    recordedChunks = [];
    let finishStop;
    const stopped = new Promise(resolve => { finishStop = resolve; });
    mediaRecorder.ondataavailable = e => { if (e.data.size > 0) recordedChunks.push(e.data); };
    mediaRecorder.onstop = () => { browserMicStop = null; finishStop(); };
    /* Pass 16: the second MIC tap (or Escape) really ends the capture. The old
       rAF poll waited for micBusy/seq, which only changed for the server path,
       so a browser recording never reached STT. onstop now resolves the turn
       after the final dataavailable chunk is flushed. */
    browserMicStop = (cancel) => {
      if (!mediaRecorder) { browserMicStop = null; finishStop(); return; }
      if (cancel) micSeq++;
      const rec = mediaRecorder;
      stream.getTracks().forEach(t => t.stop());
      if (rec.state !== 'inactive') rec.stop();
      else { browserMicStop = null; finishStop(); }
    };
    mediaRecorder.start();

    micBusy = true;
    const seq = ++micSeq;
    mic.classList.add('active');
    mic.setAttribute('aria-pressed', 'true');
    mic.setAttribute('aria-label', 'MIC - listening, activate to stop');
    document.getElementById('partial').textContent = 'listening...';
    logEvent('MIC OPEN (browser)');
    setState('listening');

    await stopped;

    if (seq !== micSeq) {
      notice('LISTENING STOPPED', 'Listening stopped.');
      setState('idle');
      return;
    }

    stream.getTracks().forEach(t => t.stop());
    mediaRecorder = null;

    const audioBlob = new Blob(recordedChunks, { type: 'audio/webm' });
    recordedChunks = [];

    const sttResp = await fetch('/api/stt', {
      method: 'POST',
      body: audioBlob,
    });
    if (!sttResp.ok) throw new Error('STT failed: ' + sttResp.status);
    const sttData = await sttResp.json();
    const transcript = sttData.text || '';

    document.getElementById('partial').textContent = '';
    if (transcript) {
      line(transcript, 'YOU', 'you');
      logEvent('MIC TRANSCRIPT: ' + transcript);
    } else {
      notice('No speech detected.');
      setState('idle');
      micBusy = false;
      mic.classList.remove('active');
      mic.setAttribute('aria-pressed', 'false');
      mic.setAttribute('aria-label', 'MIC — activate to listen');
      logEvent('MIC CLOSED (browser)');
      return;
    }

    const chatResp = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: transcript }),
    });
    if (!chatResp.ok) throw new Error('Chat failed: ' + chatResp.status);
    const chatData = await chatResp.json();
    const reply = chatData.reply || '';

    if (reply) {
      line(reply, state.display, 'ai');
      speak(reply);
    }

    setState('idle');
  } catch (e) {
    notice('MIC FAILED - ' + (e.message || 'browser voice error'), 'Browser voice failed.');
    setState('idle');
  } finally {
    micBusy = false;
    micController = null;
    mic.classList.remove('active');
    mic.setAttribute('aria-pressed', 'false');
    mic.setAttribute('aria-label', 'MIC — activate to listen');
    document.getElementById('partial').textContent = '';
    logEvent('MIC CLOSED (browser)');
    if (activity !== 'idle') scheduleIdle(900);
  }
};

document.getElementById('mic').onclick = async () => {
  /* Server-side capture remains the fallback only when the browser cannot
     record at all; a denied microphone is a real failure, not a reason to
     ask the backend to listen on its own. */
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || typeof MediaRecorder === 'undefined') {
    listenOnce();
    return;
  }
  await listenOnceBrowser();
};

const soundBtn = document.getElementById('sound');
if (soundBtn) soundBtn.onclick = () => {
  speakEnabled = !speakEnabled;
  soundEnabled = speakEnabled;
  soundBtn.setAttribute('aria-pressed', String(speakEnabled));
  soundBtn.setAttribute('aria-label', speakEnabled ? 'VOL — voice output on' : 'MUTE — voice output off');
  soundBtn.textContent = speakEnabled ? 'VOL' : 'MUTE';
  const muteChip = document.getElementById('chipMute');
  if (muteChip) muteChip.setAttribute('aria-pressed', String(speakEnabled));
  savePrefs({ mute: !speakEnabled });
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
  /* The accessible name carries the visible label too: when the button reads
     STILL the name must contain STILL, or it fails label-content-name-mismatch. */
  motionBtn.setAttribute('aria-label', off ? 'STILL — resume interface motion' : 'MOTION — pause interface motion');
  motionBtn.textContent = off ? 'STILL' : 'MOTION';
  const motionChip = document.getElementById('chipMotion');
  if (motionChip) motionChip.setAttribute('aria-pressed', String(!off));
  document.body.classList.toggle('motion-paused', off);
  if (off) {
    /* Depth parallax is motion: flatten it the instant motion stops. */
    pxTarget = 0; pyTarget = 0; pxNow = 0; pyNow = 0;
    rootStyle.setProperty('--px', '0');
    rootStyle.setProperty('--py', '0');
    rootStyle.setProperty('--voice', '.4');
    /* Keep the per-frame write guards in step with the flattened values so
       resuming motion writes the live values again instead of skipping them. */
    lastPxStr = '0'; lastPyStr = '0'; lastVoiceStr = '.4';
  }
}
if (motionBtn) motionBtn.onclick = () => {
  motionPaused = !motionPaused;
  syncMotionButton();
  document.body.classList.toggle('motion-allowed', !motionOff());
  if (bgMount) bgMount.setSpeed(motionOff() ? 0 : 0.1);
  if (!motionOff()) animate();
  else { pulsePhase = 0; pulse.scale.setScalar(1); pulseMat.opacity = 0; calmMeters(); composer.render(); }
  savePrefs({ motionPaused: !!motionPaused });
};
document.querySelectorAll('.hint').forEach(h => {
  h.onclick = () => {
    /* The standby chip is a launcher, not a directive: it opens the palette. */
    if (h.dataset.palette !== undefined) { setPalette(true); return; }
    const input = document.getElementById('msg');
    input.value = h.dataset.hint;
    /* A suggested directive runs on click — it is a command, not a draft. */
    sendChat();
  };
});
/* ---- Deck tools: memory store, transcript export, focus mode, key legend ---- */
const memBtn = document.getElementById('memBtn');
const memDrawer = document.getElementById('memDrawer');
const memList = document.getElementById('memList');
const memCount = document.getElementById('memCount');
const memSearch = document.getElementById('memSearch');
const memSearchClear = document.getElementById('memSearchClear');
const keysOverlay = document.getElementById('keysOverlay');
const keysBtn = document.getElementById('keysBtn');
const focusBtn = document.getElementById('focusBtn');

/* Pass 14: memory store search. The fetched store is cached here so typing
   filters client-side without re-fetching or stealing focus from the input. */
let memQuery = '';
let memCache = { facts: [], pending: [] };

function memMatches(q, ...parts) {
  const hay = parts.join(' ').toLowerCase();
  return q.split(/\s+/).every(w => hay.includes(w));
}

function paintMemory() {
  if (!memList) return;
  const q = memQuery.trim().toLowerCase();
  const facts = memCache.facts.filter(f => !q || memMatches(q, f[0], f[1]));
  const pending = memCache.pending.filter(r => !q || memMatches(q, r.text || '', r.due_at || ''));
  if (memCount) {
    memCount.textContent = q
      ? facts.length + ' OF ' + memCache.facts.length + ' FACTS · ' + pending.length + ' OF ' + memCache.pending.length + ' PENDING'
      : memCache.facts.length + ' FACTS · ' + pending.length + ' PENDING';
  }
  if (memSearchClear) memSearchClear.hidden = !q;
  memList.replaceChildren();
  const add = (key, val, cls) => {
    const li = document.createElement('li');
    if (cls) li.className = cls;
    const k = document.createElement('span');
    k.className = 'mem-key';
    k.textContent = key;
    const v = document.createElement('span');
    v.className = 'mem-val';
    v.textContent = val;
    v.title = val;
    li.append(k, v);
    memList.append(li);
    return li;
  };
  facts.forEach(f => {
    const li = add(String(f[0]), String(f[1]));
    const del = document.createElement('button');
    del.type = 'button';
    del.className = 'mem-forget';
    del.dataset.key = String(f[0]);
    del.textContent = 'DROP';
    del.setAttribute('aria-label', 'DROP ' + String(f[0]));
    li.append(del);
  });
  pending.forEach(r => {
    const due = String(r.due_at || '').replace('T', ' ').slice(0, 16);
    const li = add('PENDING ' + due, String(r.text || ''), 'pending');
    const done = document.createElement('button');
    done.type = 'button';
    done.className = 'mem-done';
    done.dataset.id = String(r.id);
    done.textContent = 'DONE';
    done.setAttribute('aria-label', 'Mark reminder done: ' + String(r.text || ''));
    li.append(done);
    const cancel = document.createElement('button');
    cancel.type = 'button';
    cancel.className = 'mem-cancel';
    cancel.dataset.id = String(r.id);
    cancel.textContent = 'CANCEL';
    cancel.setAttribute('aria-label', 'Cancel reminder: ' + String(r.text || ''));
    li.append(cancel);
    const resched = document.createElement('button');
    resched.type = 'button';
    resched.className = 'mem-resched';
    resched.dataset.id = String(r.id);
    resched.textContent = 'RESCHEDULE';
    resched.setAttribute('aria-label', 'Reschedule reminder: ' + String(r.text || ''));
    li.append(resched);
    resched.onclick = () => rescheduleReminder(r, li);
  });
  if (!facts.length && !pending.length) {
    const li = document.createElement('li');
    li.className = 'mem-empty';
    li.textContent = q ? 'NO FACT OR REMINDER MATCHES "' + memQuery.trim().toUpperCase() + '"' : 'NO FACTS YET - TRY "REMEMBER ..."';
    memList.append(li);
  }
}

async function renderMemory() {
  const d = await fetchJson('/api/memory', {}, 6000).catch(() => null);
  if (!d || !memList) return;
  /* Session snapshots live in the fact table but are not teachable facts:
     keep them out of the store list (they stay reachable via /sessions). */
  memCache = {
    facts: (d.facts || []).filter(f => !String(f[0]).startsWith('session:')),
    pending: d.pending || [],
  };
  paintMemory();
  /* Pass 20: the constellation stage rides the same memory snapshot. */
  if (memMapOn) {
    memMapData = { facts: memCache.facts, pending: memCache.pending };
    paintMemMap();
  }
}

function setMemQuery(value) {
  memQuery = String(value || '');
  if (memSearch && memSearch.value !== memQuery) memSearch.value = memQuery;
  paintMemory();
}
memSearch && memSearch.addEventListener('input', () => { memQuery = memSearch.value; paintMemory(); });
memSearch && memSearch.addEventListener('keydown', e => {
  if (e.key === 'Escape' && memQuery) {
    e.preventDefault();
    e.stopPropagation();
    setMemQuery('');
  }
});
memSearchClear && (memSearchClear.onclick = () => {
  setMemQuery('');
  if (memSearch) memSearch.focus({ preventScroll: true });
});

/* Pass 15: memory store quick-add. Facts could only be stored via /remember
   or the brain before; the drawer now has an inline, labelled form. */
const memAddForm = document.getElementById('memAddForm');
const memAddKey = document.getElementById('memAddKey');
const memAddValue = document.getElementById('memAddValue');
memAddForm && memAddForm.addEventListener('submit', async e => {
  e.preventDefault();
  const key = (memAddKey && memAddKey.value || '').trim();
  const value = (memAddValue && memAddValue.value || '').trim();
  if (!key) {
    notice('FACT KEY REQUIRED', 'Fact key required.');
    if (memAddKey) memAddKey.focus({ preventScroll: true });
    return;
  }
  if (!value) {
    notice('FACT VALUE REQUIRED', 'Fact value required.');
    if (memAddValue) memAddValue.focus({ preventScroll: true });
    return;
  }
  const r = await fetchJson('/api/remember', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ key, value }),
  }, 6000).catch(() => null);
  if (r && r.stored) {
    logEvent('FACT STORED: ' + key);
    if (memAddKey) memAddKey.value = '';
    if (memAddValue) memAddValue.value = '';
    await renderMemory();
    notice('FACT STORED: ' + key, 'Fact stored: ' + key);
    if (memAddKey) memAddKey.focus({ preventScroll: true });
  } else notice('STORE FAILED - retry.', 'Store failed. Retry.');
});

/* Drawer focus discipline: opening moves focus to the panel's CLOSE control,
   closing hands it back to whatever opened the panel (never onto <body>). */
let drawerOpener = null;
function rememberOpener(fallback) {
  const a = document.activeElement;
  drawerOpener = (a && a !== document.body
    && !(a.closest && (a.closest('.mem-drawer,.keys-overlay') || a.closest('#paletteOverlay'))))
    ? a : fallback;
}
function returnFocus() {
  const t = drawerOpener;
  drawerOpener = null;
  if (t && t.isConnected
      && !(t.closest && (t.closest('.mem-drawer,.keys-overlay') || t.closest('#paletteOverlay')))) {
    t.focus({ preventScroll: true });
  }
}
function focusPanel(id) {
  const el = document.getElementById(id);
  if (el) el.focus({ preventScroll: true });
}

function setMemory(open) {
  if (!memDrawer || !memBtn) return;
  if (open) { setLegend(false); setTools(false); setLogs(false); setPalette(false); setDashboard(false); rememberOpener(memBtn); playToggle(); }
  const was = memDrawer.classList.contains('open');
  memDrawer.classList.toggle('open', open);
  memBtn.setAttribute('aria-expanded', String(open));
  if (open) { renderMemory(); focusPanel('memClose'); }
  else if (was) {
    if (memDrawer.contains(document.activeElement)) returnFocus();
    else drawerOpener = null;
  }
}

memList && memList.addEventListener('click', async e => {
  const done = e.target.closest('.mem-done');
  if (done) {
    const id = Number(done.dataset.id);
    const wasInList = memList.contains(document.activeElement);
    const r = await fetchJson('/api/reminders/complete', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id }),
    }, 6000).catch(() => null);
    if (r && r.completed) {
      logEvent('REMINDER DONE');
      remCache = remCache.filter(x => Number(x.id) !== id);
      paintReminderChip();
      await renderMemory();
      refreshReminders();
      if (wasInList || document.activeElement === document.body) focusPanel('memList');
    } else notice('REMINDER NOT FOUND - refresh memory.', 'Reminder not found. Refresh memory.');
    return;
  }
  const cancel = e.target.closest('.mem-cancel');
  if (cancel) {
    const id = Number(cancel.dataset.id);
    const r = await fetchJson('/api/reminders/' + id, { method: 'DELETE' }, 6000).catch(() => null);
    if (r && r.deleted) {
      logEvent('REMINDER CANCELED');
      remCache = remCache.filter(x => Number(x.id) !== id);
      paintReminderChip();
      await renderMemory();
      refreshReminders();
      if (memList.contains(document.activeElement)) focusPanel('memList');
    } else notice('REMINDER NOT FOUND - refresh memory.', 'Reminder not found.');
    return;
  }
  const btn = e.target.closest('.mem-forget');
  if (!btn) return;
  await fetchJson('/api/forget', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ key: btn.dataset.key }),
  }, 6000).catch(() => {});
  logEvent('MEMORY DROPPED');
  renderMemory();
});

/* ---- Reminder reschedule: inline datetime picker for pending reminders ---- */
function rescheduleReminder(r, li) {
  const id = Number(r.id);
  const existing = li.querySelector('.resched-wrap');
  if (existing) { existing.remove(); return; }
  const wrap = document.createElement('div');
  wrap.className = 'resched-wrap';
  wrap.innerHTML = `
    <input type="datetime-local" class="resched-input" value="${escapeHtml(String(r.due_at || '').replace(' ', 'T').slice(0, 16))}">
    <button type="button" class="resched-save">SET</button>
    <button type="button" class="resched-abort">CANCEL</button>
  `;
  li.append(wrap);
  const input = wrap.querySelector('.resched-input');
  const saveBtn = wrap.querySelector('.resched-save');
  const abortBtn = wrap.querySelector('.resched-abort');
  const doSave = async () => {
    const val = input.value;
    if (!val) return;
    const dueAt = new Date(val + 'Z').toISOString();
    const resp = await fetchJson('/api/reminders/' + id, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ due_at: dueAt }),
    }, 6000).catch(() => null);
    if (resp && resp.updated) {
      logEvent('REMINDER RESCHEDULED');
      wrap.remove();
      await renderMemory();
      refreshReminders();
    } else notice('RESCHEDULE FAILED - retry.', 'Reschedule failed.');
  };
  saveBtn.onclick = doSave;
  abortBtn.onclick = () => wrap.remove();
  input.onkeydown = e => { if (e.key === 'Enter') doSave(); if (e.key === 'Escape') wrap.remove(); };
  input.focus();
}

function setLegend(open) {
  if (!keysOverlay || !keysBtn) return;
  if (open) { setMemory(false); setTools(false); setLogs(false); setPalette(false); setDashboard(false); rememberOpener(keysBtn); }
  const was = keysOverlay.classList.contains('open');
  keysOverlay.classList.toggle('open', open);
  keysBtn.setAttribute('aria-expanded', String(open));
  if (open) {
    focusPanel('keysClose');
    loadKeybinds();
  } else if (was) {
    if (keysOverlay.contains(document.activeElement)) returnFocus();
    else drawerOpener = null;
  }
}

/* Pass 15: custom keybinds are key -> action (a slash command, a quick action
   name, or free text). They are loaded at boot, executed from the global
   keyboard handler, runnable from the legend and removable per row. */
let customBinds = {};

function normalizeBindKey(raw) {
  const k = String(raw || '').trim().toLowerCase();
  if (!k) return '';
  if (k.length === 1 && !/\s/.test(k)) return k;
  if (/^f([1-9]|1[0-2])$/.test(k)) return k;
  return '';
}

function runCustomBind(key) {
  const k = String(key || '').toLowerCase();
  const action = customBinds[k];
  if (!action) return false;
  const text = String(action).trim();
  if (!text) return false;
  logEvent('KEY ' + k.toUpperCase() + ' -> ' + text.toUpperCase(), 'cmd');
  if (text.charAt(0) === '/') { execSlash(text); return true; }
  if (['status', 'scan', 'clear', 'persona', 'mute', 'motion', 'crt', 'palette', 'audit'].includes(text)) {
    quickAction(text);
    return true;
  }
  const input = document.getElementById('msg');
  if (input) { input.value = text; sendChat(); }
  return true;
}

async function unbindCustomKey(key) {
  const k = String(key || '').toLowerCase();
  const r = await fetchJson('/api/keybinds/' + encodeURIComponent(k), { method: 'DELETE' }, 6000).catch(() => null);
  if (r && r.deleted) {
    delete customBinds[k];
    logEvent('KEY UNBOUND: ' + k.toUpperCase());
    loadKeybinds();
    notice('KEY UNBOUND: ' + k.toUpperCase(), 'Key unbound.');
  } else notice('KEY NOT BOUND - nothing to remove.', 'Key not bound.');
}

async function loadKeybinds() {
  const el = document.getElementById('keybind-list-items');
  if (!el) return;
  const d = await fetchJson('/api/keybinds', {}, 5000).catch(() => ({ keybinds: {} }));
  const binds = d.keybinds || {};
  customBinds = {};
  Object.keys(binds).forEach(k => {
    const nk = normalizeBindKey(k);
    if (nk && binds[k]) customBinds[nk] = String(binds[k]);
  });
  el.replaceChildren();
  const keys = Object.keys(customBinds).sort();
  if (!keys.length) {
    el.textContent = 'none yet — /bind <key> <command>';
    return;
  }
  keys.forEach(k => {
    const row = document.createElement('div');
    row.className = 'keys-bind-row';
    const kbtn = document.createElement('button');
    kbtn.type = 'button';
    kbtn.className = 'keys-bind-btn';
    kbtn.textContent = k.toUpperCase();
    kbtn.title = 'run bound action';
    kbtn.setAttribute('aria-label', 'Run key ' + k.toUpperCase() + ': ' + customBinds[k]);
    kbtn.onclick = () => runCustomBind(k);
    const val = document.createElement('span');
    val.className = 'keys-bind-val';
    val.textContent = '→ ' + customBinds[k];
    const remap = document.createElement('button');
    remap.type = 'button';
    remap.className = 'keys-bind-btn keys-remap';
    remap.textContent = 'REMAP';
    remap.setAttribute('aria-label', 'Remap key ' + k.toUpperCase());
    remap.onclick = () => enterBindMode(k);
    const del = document.createElement('button');
    del.type = 'button';
    del.className = 'keys-bind-btn keys-unbind';
    del.textContent = 'UNBIND';
    del.setAttribute('aria-label', 'Unbind key ' + k.toUpperCase());
    del.onclick = () => unbindCustomKey(k);
    row.append(kbtn, val, remap, del);
    el.append(row);
  });
}

/* Pass 15: remapping moves an existing action to a different key. The old key
   is captured in a local before the mode resets, so the confirmation notice
   names the real binding (the Pass 14 code read bindMode after nulling it). */
let bindMode = null; // key being remapped
let bindAction = '';
function enterBindMode(key) {
  bindMode = normalizeBindKey(key);
  if (!bindMode) return;
  bindAction = customBinds[bindMode] || '';
  document.querySelectorAll('.keys-bind-btn.bind-mode').forEach(b => b.classList.remove('bind-mode'));
  document.querySelectorAll('.keys-bind-btn').forEach(b => {
    if (b.textContent.trim().toUpperCase() === bindMode.toUpperCase()) b.classList.add('bind-mode');
  });
  notice('PRESS A NEW KEY FOR "' + bindMode.toUpperCase() + '" (ESC TO CANCEL)', 'Press a new key to remap ' + bindMode.toUpperCase() + '. Escape cancels.');
  document.addEventListener('keydown', onBindKey, { once: true });
}

function onBindKey(e) {
  const oldKey = bindMode;
  if (e.key === 'Escape') {
    bindMode = null; bindAction = '';
    notice('KEYBIND CANCELLED', 'Key remap cancelled.');
    return;
  }
  if (!oldKey) return;
  const newKey = normalizeBindKey(e.key);
  if (!newKey || newKey === oldKey) {
    bindMode = null; bindAction = '';
    notice(!newKey ? 'KEY NOT SUPPORTED - USE A LETTER, DIGIT OR F1-F12' : 'KEYBIND UNCHANGED', 'Key remap cancelled.');
    return;
  }
  e.preventDefault();
  bindMode = null;
  const action = bindAction;
  bindAction = '';
  fetchJson('/api/keybinds', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ key: newKey, value: action }),
  }, 6000).then(async r => {
    if (r && r.set) {
      if (oldKey !== newKey) {
        await fetchJson('/api/keybinds/' + encodeURIComponent(oldKey), { method: 'DELETE' }, 6000).catch(() => null);
      }
      logEvent('KEYBOUND ' + newKey.toUpperCase() + ' -> ' + action.toUpperCase());
      await loadKeybinds();
      notice('KEYBOUND: ' + newKey.toUpperCase() + ' -> ' + action.toUpperCase(), 'Key moved to ' + newKey.toUpperCase() + '.');
    } else notice('KEYBIND FAILED - retry.', 'Key bind failed.');
  }).catch(() => notice('KEYBIND FAILED - retry.', 'Key bind failed.'));
}

function setFocus(on) {
  document.body.classList.toggle('focus-mode', on);
  if (focusBtn) focusBtn.setAttribute('aria-pressed', String(on));
  logEvent(on ? 'FOCUS ENGAGED' : 'FOCUS RELEASED');
}

async function exportTranscript() {
  const d = await fetchJson('/api/transcript', {}, 6000).catch(() => null);
  const rows = (d && d.history) || [];
  const head = ['# JARVIS // ULTRON - SESSION TRANSCRIPT', '# exported ' + new Date().toISOString(), ''];
  const body = rows.map(r => {
    const who = r.role === 'user' ? 'YOU' : String(r.mode || 'AI').toUpperCase();
    const stamp = String(r.created_at || '').replace('T', ' ').slice(0, 16);
    return who + '  ' + stamp + '\n' + String(r.content || '');
  });
  const blob = new Blob([head.concat(body).join('\n\n') + '\n'], { type: 'text/plain' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  const stamp = new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-');
  a.href = url;
  a.download = 'jarvis-session-' + stamp + '.txt';
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
  notice('TRANSCRIPT EXPORTED - ' + rows.length + ' LINES', 'Transcript exported. ' + rows.length + ' lines.');
}

const exportBtn = document.getElementById('exportBtn');
exportBtn && (exportBtn.onclick = exportTranscript);

memBtn && (memBtn.onclick = () => setMemory(!memDrawer.classList.contains('open')));
const memClose = document.getElementById('memClose');
memClose && (memClose.onclick = () => setMemory(false));
keysBtn && (keysBtn.onclick = () => setLegend(!keysOverlay.classList.contains('open')));
const keysClose = document.getElementById('keysClose');
keysClose && (keysClose.onclick = () => setLegend(false));
focusBtn && (focusBtn.onclick = () => setFocus(!document.body.classList.contains('focus-mode')));
const cineBtn = document.getElementById('cineBtn');
cineBtn && (cineBtn.onclick = () => {
  const on = setCinema(!document.body.classList.contains('cinema'));
  logEvent(on ? 'CINEMA ON' : 'CINEMA OFF', 'sys');
});

/* ---- Dashboard toggle: the ops deck is a stage-level overlay ---- */
const dashBtn = document.getElementById('dashBtn');
const dashGrid = document.getElementById('dashboard');
const dashClose = document.getElementById('dashClose');
/* Pass 13: tell the operator when the ops deck has more below the fold.
   The class pair drives a soft bottom fade; the header chip is the hint. */
function syncDashScroll() {
  if (!dashGrid) return;
  const can = dashGrid.scrollHeight > dashGrid.clientHeight + 4;
  const more = can && (dashGrid.scrollHeight - dashGrid.scrollTop - dashGrid.clientHeight > 8);
  dashGrid.classList.toggle('can-scroll', can);
  dashGrid.classList.toggle('at-end', can && !more);
  const hint = document.getElementById('dashMore');
  if (hint) hint.hidden = !more;
}
function setDashboard(open) {
  if (!dashBtn || !dashGrid) return;
  if (open && !dashGrid.hasAttribute('hidden')) return;
  if (open) closeOverlays();    /* one overlay at a time */
  dashGrid.toggleAttribute('hidden', !open);
  dashBtn.setAttribute('aria-expanded', String(open));
  dashBtn.setAttribute('aria-pressed', String(open));
  document.body.classList.toggle('dash-open', open);
  if (open) {
    refreshDashboard();         /* paint fresh numbers before the deck is read */
    refreshBrain();
    requestAnimationFrame(syncDashScroll);
    focusPanel('dashClose');
  } else if (dashGrid.contains(document.activeElement)) {
    dashBtn.focus({ preventScroll: true });
  }
}
dashBtn && dashGrid && (dashBtn.onclick = () => setDashboard(dashGrid.hasAttribute('hidden')));
dashClose && (dashClose.onclick = () => setDashboard(false));
dashGrid && dashGrid.addEventListener('scroll', syncDashScroll, { passive: true });
window.addEventListener('resize', () => { if (dashGrid && !dashGrid.hasAttribute('hidden')) syncDashScroll(); });

/* ---- Tool registry: every action the assistant can actually take ---- */
const toolsBtn = document.getElementById('toolsBtn');
const toolsDrawer = document.getElementById('toolsDrawer');
const toolsList = document.getElementById('toolsList');
const toolsCount = document.getElementById('toolsCount');

let toolCache = [];
let serviceCache = [];
let toolFilter = 'all';
let toolQuery = '';
const toolsFilter = document.getElementById('toolsFilter');
const toolsSearch = document.getElementById('toolsSearch');
const toolsSearchClear = document.getElementById('toolsSearchClear');

/* Pass 14: every whitespace-separated word must appear in name, description or risk. */
function toolMatches(t, q) {
  const hay = (String(t.name || '') + ' ' + String(t.description || '') + ' ' + String(t.risk || 'safe')).toLowerCase();
  return q.split(/\s+/).every(w => hay.includes(w));
}

/* Risk filter + text search: 30+ registered tools are easier to scan by what
   needs approval and by what they are called. Both narrow the same list. */
function paintTools() {
  if (!toolsList) return;
  const risk = toolFilter;
  const q = toolQuery.trim().toLowerCase();
  const total = toolCache.length;
  const shown = toolCache.filter(t => (risk === 'all' || String(t.risk || 'safe') === risk)
    && (!q || toolMatches(t, q)));
  if (toolsCount) {
    const tags = [];
    if (risk !== 'all') tags.push(risk.toUpperCase());
    if (q) tags.push('MATCHING');
    toolsCount.textContent = tags.length
      ? shown.length + ' OF ' + total + ' // ' + tags.join(' + ')
      : total + ' REGISTERED';
  }
  if (toolsSearchClear) toolsSearchClear.hidden = !q;
  toolsList.replaceChildren();
  shown.forEach(t => {
    const li = document.createElement('li');
    const k = document.createElement('span');
    k.className = 'mem-key';
    k.textContent = t.name;
    const v = document.createElement('span');
    v.className = 'mem-val';
    v.textContent = t.description || 'no description';
    const r = document.createElement('span');
    r.className = 'risk ' + (t.risk || 'safe');
    r.textContent = String(t.risk || 'safe').toUpperCase();
    li.append(k, v, r);
    toolsList.append(li);
  });
  if (!shown.length) {
    const li = document.createElement('li');
    li.className = 'mem-empty';
    li.textContent = !total ? 'NO TOOLS REGISTERED'
      : q ? 'NO TOOLS MATCH "' + toolQuery.trim().toUpperCase() + '"'
      : 'NO ' + risk.toUpperCase() + ' TOOLS';
    toolsList.append(li);
  }
}

function setToolFilter(risk) {
  toolFilter = risk;
  if (toolsFilter) {
    [...toolsFilter.children].forEach(b => b.setAttribute('aria-pressed', String(b.dataset.risk === risk)));
  }
  paintTools();
}
toolsFilter && toolsFilter.addEventListener('click', e => {
  const chip = e.target.closest('.filter-chip');
  if (chip) setToolFilter(chip.dataset.risk);
});
function setToolQuery(value) {
  toolQuery = String(value || '');
  if (toolsSearch && toolsSearch.value !== toolQuery) toolsSearch.value = toolQuery;
  paintTools();
}
toolsSearch && toolsSearch.addEventListener('input', () => { toolQuery = toolsSearch.value; paintTools(); });
toolsSearch && toolsSearch.addEventListener('keydown', e => {
  if (e.key === 'Escape' && toolQuery) {
    e.preventDefault();
    e.stopPropagation();
    setToolQuery('');
  }
});
toolsSearchClear && (toolsSearchClear.onclick = () => {
  setToolQuery('');
  if (toolsSearch) toolsSearch.focus({ preventScroll: true });
});

async function renderTools() {
  const d = await fetchJson('/api/tools', { method: 'POST' }, 6000).catch(() => null);
  if (!d || !toolsList) return;
  const tools = d.tools || [];
  toolCache.length = 0;
  tools.forEach(t => toolCache.push(t));
  paintTools();
}

function setTools(open) {
  if (!toolsDrawer || !toolsBtn) return;
  if (open) { setMemory(false); setLegend(false); setLogs(false); setPalette(false); setDashboard(false); rememberOpener(toolsBtn); playToggle(); }
  const was = toolsDrawer.classList.contains('open');
  toolsDrawer.classList.toggle('open', open);
  toolsBtn.setAttribute('aria-expanded', String(open));
  if (open) { renderTools(); focusPanel('toolsClose'); }
  else if (was) {
    if (toolsDrawer.contains(document.activeElement)) returnFocus();
    else drawerOpener = null;
  }
}
toolsBtn && (toolsBtn.onclick = () => setTools(!toolsDrawer.classList.contains('open')));

/* ---- Event log console: the activity stream stays hidden until asked for.
   The rail list above keeps its six-line cap; the console keeps the full
   rolling buffer with kind filters, copy and live append while it is open. ---- */
const LOG_CAP = 200;
let logHistory = [];
let logFilter = 'all';
let logUnread = 0;
/* Boot sync (refresh + first telemetry) logs baseline events; they must not
   light the unread badge. Only events after the interface settles count. */
let logLiveAt = performance.now() + 2500;
const logBtn = document.getElementById('logBtn');
const logRailBtn = document.getElementById('logRailBtn');
const logDrawer = document.getElementById('logDrawer');
const logList = document.getElementById('logList');
const logCountEl = document.getElementById('logCount');
const logFilterEl = document.getElementById('logFilter');
const logBadge = document.getElementById('logBadge');
const logRailCount = document.getElementById('logRailCount');
const logBufferTag = document.getElementById('logBufferTag');

function logRow(entry) {
  const li = document.createElement('li');
  li.className = 'k-' + entry.kind;
  const tm = document.createElement('span');
  tm.className = 'log-time';
  tm.textContent = entry.t;
  const kd = document.createElement('span');
  kd.className = 'log-kind';
  kd.textContent = entry.kind === 'cmd' ? 'CMD' : entry.kind === 'alert' ? 'ALERT' : 'SYS';
  const msg = document.createElement('span');
  msg.className = 'log-msg';
  msg.textContent = entry.text;
  li.append(tm, kd, msg);
  return li;
}

function paintLogCount(shown) {
  if (!logCountEl) return;
  logCountEl.textContent = logFilter === 'all'
    ? logHistory.length + ' EVENTS // LIVE BUFFER'
    : shown + ' OF ' + logHistory.length + ' EVENTS // ' + logFilter.toUpperCase();
}

function paintLogBadge() {
  if (!logBadge) return;
  logBadge.hidden = logUnread <= 0;
  logBadge.textContent = logUnread > 99 ? '99+' : String(logUnread);
}

function paintLogHud() {
  if (logRailCount) logRailCount.textContent = String(logCount);
  if (logBufferTag) logBufferTag.textContent = logCount + ' HELD';
}

function renderLogs() {
  if (!logList) return;
  const rows = logHistory.filter(e => logMatches(e.kind)).reverse();
  logList.replaceChildren(...rows.map(logRow));
  if (!rows.length) {
    const li = document.createElement('li');
    li.className = 'log-empty';
    li.textContent = logHistory.length ? 'NO ' + logFilter.toUpperCase() + ' EVENTS' : 'NO EVENTS RECORDED YET';
    logList.append(li);
  }
  paintLogCount(rows.length);
  if (logFilterEl) {
    [...logFilterEl.children].forEach(b => b.setAttribute('aria-pressed', String(b.dataset.kind === logFilter)));
  }
}

/* Pass 16: on phones the log console shares the stage with the bottom-anchored
   conversation, so cap it 12px above the conversation top instead of letting a
   long history slide underneath the directive header. */
function sizeLogDrawer() {
  if (!logDrawer) return;
  if (logDrawer.classList.contains('open') && window.matchMedia('(max-width:700px)').matches) {
    const conv = document.querySelector('.conversation');
    const top = logDrawer.getBoundingClientRect().top;
    const limit = (conv ? conv.getBoundingClientRect().top : window.innerHeight) - 12;
    logDrawer.style.maxHeight = Math.max(140, Math.floor(limit - top)) + 'px';
  } else {
    logDrawer.style.maxHeight = '';
  }
}

function setLogs(open, opener) {
  if (!logDrawer || !logBtn) return;
  if (open) { setMemory(false); setLegend(false); setTools(false); setPalette(false); setDashboard(false); rememberOpener(opener || logBtn); playToggle(); }
  const was = logDrawer.classList.contains('open');
  logDrawer.classList.toggle('open', open);
  logBtn.setAttribute('aria-expanded', String(open));
  if (logRailBtn) logRailBtn.setAttribute('aria-expanded', String(open));
  if (open) {
    logUnread = 0; paintLogBadge();
    renderLogs(); sizeLogDrawer(); focusPanel('logClose');
  } else if (was) {
    sizeLogDrawer();
    if (logDrawer.contains(document.activeElement)) returnFocus();
    else drawerOpener = null;
  }
}

/* ---- Notification center: persistent toast list with per-item dismiss ---- */
/* Pass 15: notifyBtn / notifyDrawer were referenced but never declared in the
   module, so setNotify() threw a ReferenceError and the drawer never opened
   from the keyboard, the header or the palette. Declare them here. */
const notifyBtn = document.getElementById('notifyBtn');
const notifyDrawer = document.getElementById('notifyDrawer');
/* Pass 14: split storage from side effects so toast() can file an entry
   without re-announcing or playing the notification tone twice. */
/* Pass 15: notification history survives a reload within the same tab. */
const NOTIFY_KEY = 'jarvis.notify.v1';
function persistNotify() {
  try {
    sessionStorage.setItem(NOTIFY_KEY, JSON.stringify(notifyHistory.slice(0, NOTIFY_CAP).map(e => ({
      id: e.id, text: e.text, kind: e.kind,
      ts: e.ts instanceof Date ? e.ts.getTime() : new Date(e.ts).getTime(),
    }))));
  } catch (e) { /* storage unavailable: memory-only */ }
}
function restoreNotify() {
  try {
    const raw = JSON.parse(sessionStorage.getItem(NOTIFY_KEY) || '[]');
    if (Array.isArray(raw)) {
      notifyHistory = raw.slice(0, NOTIFY_CAP).filter(e => e && typeof e.text === 'string').map(e => ({
        id: Number(e.id) || Date.now() + (++notifySeq),
        text: String(e.text),
        kind: ['sys', 'alert', 'cmd'].includes(e.kind) ? e.kind : 'sys',
        ts: new Date(Number(e.ts) || Date.now()),
      }));
    }
  } catch (e) { notifyHistory = []; }
  notifySeen = 0;
  paintNotifyBadge();
  renderNotifications();
}
function recordNotification(text, kind) {
  const k = kind || 'sys';
  const entry = { id: Date.now() + (++notifySeq), text: String(text), kind: k, ts: new Date() };
  notifyHistory.unshift(entry);
  if (notifyHistory.length > NOTIFY_CAP) notifyHistory.pop();
  notifySeen++;
  paintNotifyBadge();
  renderNotifications();
  persistNotify();
  return entry.id;
}
function notify(text, kind) {
  const k = kind || 'sys';
  const id = recordNotification(text, k);
  logEvent('NOTIFY ' + k.toUpperCase(), 'sys');
  playNotify();
  if (k === 'alert') notice(text, text);
  return id;
}

function paintNotifyBadge() {
  const btn = document.getElementById('notifyBtn');
  if (!btn) return;
  /* Pass 19 deep-review: the name is computed from the button's own content
     (visible NOTIF + this sr-only count), not a static aria-label, so the
     unread badge can never drift out of the accessible name (axe
     label-content-name-mismatch). */
  const sr = document.getElementById('notifySr');
  if (sr) sr.textContent = notifySeen > 0 ? ' ' + notifySeen + ' unread' : '';
  const existing = btn.querySelector('.log-badge');
  if (notifySeen > 0) {
    if (!existing) {
      const b = document.createElement('b');
      b.className = 'log-badge';
      b.id = 'notifyBadge';
      b.setAttribute('aria-hidden', 'true');
      b.textContent = String(notifySeen);
      btn.append(b);
    } else {
      existing.textContent = String(notifySeen);
    }
  } else if (existing) {
    existing.remove();
  }
}

function renderNotifications() {
  const list = document.getElementById('notifyList');
  const count = document.getElementById('notifyCount');
  if (!list) return;
  const filter = document.getElementById('notifyFilter');
  const kindFilter = (filter && filter.getAttribute('data-kind')) || 'all';
  list.replaceChildren();
  let shown = 0;
  for (const e of notifyHistory) {
    if (kindFilter !== 'all' && e.kind !== kindFilter) continue;
    shown++;
    const li = document.createElement('li');
    li.className = 'notify-item k-' + e.kind;
    li.tabIndex = 0;
    const ts = document.createElement('span');
    ts.className = 'notify-ts';
    const p = x => String(x).padStart(2, '0');
    const d = new Date(e.ts);
    ts.textContent = p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds());
    const body = document.createElement('span');
    body.className = 'notify-body';
    body.textContent = e.text;
    const dismiss = document.createElement('button');
    dismiss.type = 'button';
    dismiss.className = 'notify-dismiss';
    dismiss.dataset.id = String(e.id);
    dismiss.textContent = 'DISMISS';
    dismiss.setAttribute('aria-label', 'Dismiss notification: ' + e.text);
    li.append(ts, body, dismiss);
    list.append(li);
  }
  if (count) {
    count.textContent = kindFilter === 'all'
      ? shown + ' NOTIFICATION' + (shown !== 1 ? 'S' : '')
      : shown + ' OF ' + notifyHistory.length + ' // ' + kindFilter.toUpperCase();
  }
  /* Pass 14: clear-all is only actionable when something is stored, and the
     empty copy names the kind that is missing instead of a generic blank. */
  const clearBtn = document.getElementById('notifyClear');
  if (clearBtn) clearBtn.disabled = notifyHistory.length === 0;
  if (shown === 0) {
    const labels = { all: 'NO NOTIFICATIONS YET', sys: 'NO SYSTEM NOTIFICATIONS', alert: 'NO ALERTS', cmd: 'NO COMMAND NOTIFICATIONS' };
    const empty = document.createElement('p');
    empty.className = 'notify-empty';
    const label = labels[kindFilter] || ('NO ' + String(kindFilter).toUpperCase() + ' NOTIFICATIONS');
    empty.textContent = notifyHistory.length ? label + ' // TRY ALL' : label;
    list.append(empty);
  }
}

function setNotify(open) {
  if (!notifyDrawer || !notifyBtn) return;
  if (open) { setMemory(false); setLegend(false); setTools(false); setLogs(false); setPalette(false); setDashboard(false); rememberOpener(notifyBtn); playToggle(); }
  const was = notifyDrawer.classList.contains('open');
  notifyDrawer.classList.toggle('open', open);
  notifyBtn.setAttribute('aria-expanded', String(open));
  if (open) {
    notifySeen = 0;
    paintNotifyBadge();
    renderNotifications();
    focusPanel('notifyClose');
  } else if (was) {
    if (notifyDrawer.contains(document.activeElement)) returnFocus();
    else drawerOpener = null;
  }
}

notifyBtn && (notifyBtn.onclick = () => setNotify(!notifyDrawer.classList.contains('open')));
const notifyCloseBtn = document.getElementById('notifyClose');
notifyCloseBtn && (notifyCloseBtn.onclick = () => setNotify(false));
const notifyClearBtn = document.getElementById('notifyClear');
notifyClearBtn && (notifyClearBtn.onclick = () => {
  notifyHistory = [];
  notifySeen = 0;
  paintNotifyBadge();
  renderNotifications();
  persistNotify();
  logEvent('NOTIFICATIONS CLEARED');
});
const notifyList = document.getElementById('notifyList');
notifyList && notifyList.addEventListener('click', e => {
  const dismiss = e.target.closest('.notify-dismiss');
  if (!dismiss) return;
  const id = Number(dismiss.dataset.id);
  notifyHistory = notifyHistory.filter(e => e.id !== id);
  paintNotifyBadge();
  renderNotifications();
  persistNotify();
});

/* Notification filter chips. */
const notifyFilterEl = document.getElementById('notifyFilter');
if (notifyFilterEl) {
  notifyFilterEl.addEventListener('click', e => {
    const chip = e.target.closest('.filter-chip[data-kind]');
    if (!chip) return;
    /* Pass 14: renderNotifications() reads the selected kind from this
       container attribute; the chips alone never changed it. */
    notifyFilterEl.setAttribute('data-kind', chip.dataset.kind);
    notifyFilterEl.querySelectorAll('[data-kind]').forEach(c => c.setAttribute('aria-pressed', 'false'));
    chip.setAttribute('aria-pressed', 'true');
    renderNotifications();
  });
}
logBtn && (logBtn.onclick = () => setLogs(!logDrawer.classList.contains('open'), logBtn));
logRailBtn && (logRailBtn.onclick = () => setLogs(!logDrawer.classList.contains('open'), logRailBtn));
const logCloseBtn = document.getElementById('logClose');
logCloseBtn && (logCloseBtn.onclick = () => setLogs(false));
logFilterEl && logFilterEl.addEventListener('click', e => {
  const chip = e.target.closest('.filter-chip');
  if (!chip) return;
  logFilter = chip.dataset.kind;
  renderLogs();
});
const logCopyBtn = document.getElementById('logCopy');
logCopyBtn && (logCopyBtn.onclick = async () => {
  const rows = logHistory.filter(e => logMatches(e.kind));
  if (!rows.length) { notice('LOG EMPTY - nothing to copy', 'Log empty. Nothing to copy.'); return; }
  const ok = await copyText(rows.map(e => '[' + e.t + '] ' + e.kind.toUpperCase().padEnd(5) + ' ' + e.text).join('\n'));
  notice(ok ? 'LOG COPIED - ' + rows.length + ' EVENTS' : 'COPY BLOCKED - clipboard unavailable',
    ok ? 'Event log copied. ' + rows.length + ' events.' : 'Copy blocked. Clipboard unavailable.');
});

const svcDrawerClose = document.getElementById('svcDrawerClose');
svcDrawerClose && (svcDrawerClose.onclick = closeServiceDrawer);
const agtDrawerClose = document.getElementById('agtDrawerClose');
agtDrawerClose && (agtDrawerClose.onclick = closeAgentDrawer);
const wfDrawerClose = document.getElementById('wfDrawerClose');
wfDrawerClose && (wfDrawerClose.onclick = closeWorkflowDrawer);

/* ---- Trend strip:48 samples of memory, response latency and frame rate ----
   Pass 13 also feeds the dashboard's SYSTEM LOAD sparklines (cpu/mem/disk). */
const trendData = { mem: [], lat: [], fps: [], cpu: [], disk: [] };
const TREND_MAX = 48;
const trendValue = { mem: 'trMemV', lat: 'trLatV', fps: 'trFpsV' };
const trendCanvas = { mem: ['trMem', 'dvMem'], lat: ['trLat'], fps: ['trFps'], cpu: ['dvCpu'], disk: ['dvDisk'] };
const trendCtx = new WeakMap();

function pushTrend(key, value) {
  if (typeof value !== 'number' || !isFinite(value)) return;
  const arr = trendData[key];
  if (!arr) return;
  /* Seed a second point on the first sample so a trace shows immediately. */
  if (!arr.length) arr.push(value);
  arr.push(value);
  while (arr.length > TREND_MAX) arr.shift();
  drawTrend(key);
  const label = document.getElementById(trendValue[key]);
  if (label) label.textContent = key === 'lat' ? String(Math.round(value)) : String(Math.round(value)) + (key === 'mem' ? '%' : '');
}

function drawTrend(key) {
  const data = trendData[key];
  if (!data || !data.length) return;
  const ids = trendCanvas[key] || ['tr' + key.charAt(0).toUpperCase() + key.slice(1)];
  if (!cachedAccent) cachedAccent = getComputedStyle(document.documentElement).getPropertyValue('--c').trim() || '#5ff2ff';
  const accent = cachedAccent;
  const hi = Math.max.apply(null, data);
  const lo = Math.min.apply(null, data);
  const span = Math.max(hi - lo, hi * 0.08, 1);
  for (const id of ids) {
    const cv = document.getElementById(id);
    if (!cv || !cv.getContext) continue;
    const w = cv.width;
    const h = cv.height;
    let ctx = trendCtx.get(cv);
    if (!ctx) {
      ctx = cv.getContext('2d');
      if (!ctx) continue;
      trendCtx.set(cv, ctx);
    }
    ctx.clearRect(0, 0, w, h);
    const x = i => (i / (TREND_MAX - 1)) * (w - 3) + 1.5;
    const y = v => h - 3 - ((v - lo) / span) * (h - 8);
    /* Instrument graticule: three faint rules give the trace a scale to read against. */
    ctx.save();
    ctx.globalAlpha = 0.16;
    ctx.strokeStyle = accent;
    ctx.lineWidth = 1;
    ctx.beginPath();
    [h - 3.5, h / 2, 3.5].forEach(gy => {
      const yy = Math.round(gy) + 0.5;
      ctx.moveTo(1, yy);
      ctx.lineTo(w - 1, yy);
    });
    ctx.stroke();
    ctx.restore();
    ctx.beginPath();
    ctx.moveTo(x(0), y(data[0]));
    for (let i = 1; i < data.length; i++) ctx.lineTo(x(i), y(data[i]));
    ctx.lineTo(x(data.length - 1), h);
    ctx.lineTo(x(0), h);
    ctx.closePath();
    ctx.globalAlpha = 0.22;
    ctx.fillStyle = accent;
    ctx.fill();
    ctx.globalAlpha = 1;
    ctx.beginPath();
    ctx.moveTo(x(0), y(data[0]));
    for (let i = 1; i < data.length; i++) ctx.lineTo(x(i), y(data[i]));
    ctx.strokeStyle = accent;
    ctx.lineWidth = 1.6;
    ctx.lineJoin = 'round';
    ctx.lineCap = 'round';
    ctx.stroke();
    const ex = x(data.length - 1);
    const ey = y(data[data.length - 1]);
    ctx.beginPath();
    ctx.arc(ex, ey, 4.2, 0, Math.PI * 2);
    ctx.strokeStyle = accent;
    ctx.globalAlpha = 0.45;
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.globalAlpha = 1;
    ctx.beginPath();
    ctx.arc(ex, ey, 2.2, 0, Math.PI * 2);
    ctx.fillStyle = accent;
    ctx.fill();
  }
}

/* ---- Slash command layer ---- */
const COMMANDS = [
  { cmd: '/status', desc: 'core, memory and session readout', tag: 'READ' },
  { cmd: '/scan', desc: 'run full-system diagnostics', tag: 'DIAG' },
  { cmd: '/diagnose', desc: 'open the diagnostic matrix self-test', tag: 'DIAG' },
  { cmd: '/link', desc: 'probe the backend link round-trip', tag: 'TEST' },
  { cmd: '/copy', desc: 'copy the last reply to the clipboard', tag: 'COPY' },
  { cmd: '/remember', desc: '/remember <key> <value>', tag: 'STORE', args: true },
  { cmd: '/forget', desc: '/forget <key>', tag: 'DROP', args: true },
  { cmd: '/clear', desc: 'wipe the directive log', tag: 'WIPE' },
  { cmd: '/export', desc: 'download this session as text', tag: 'SAVE' },
  { cmd: '/memory', desc: 'open the memory store', tag: 'OPEN' },
  { cmd: '/remind', desc: '/remind <text> in <N> seconds|minutes|hours', tag: 'TIMER', args: true },
  { cmd: '/tools', desc: 'open the tool registry', tag: 'OPEN' },
  { cmd: '/logs', desc: 'open the event log console', tag: 'OPEN' },
  { cmd: '/keys', desc: 'open the key legend', tag: 'OPEN' },
  { cmd: '/palette', desc: 'open the command palette', tag: 'OPEN' },
  { cmd: '/overlay', desc: '/overlay [telemetry|persona|ops|shell|all|none]', tag: 'HUD', args: true },
  { cmd: '/sentinel', desc: '/sentinel [on|off|status] — threat watch', tag: 'HUD', args: true },
  { cmd: '/focus', desc: 'toggle focus mode', tag: 'TOGGLE' },
  { cmd: '/motion', desc: 'toggle interface motion', tag: 'TOGGLE' },
  { cmd: '/mute', desc: 'toggle voice output', tag: 'TOGGLE' },
  { cmd: '/persona', desc: '/persona jarvis | friday | ultron', tag: 'SWITCH', args: true },
  { cmd: '/macro', desc: '/macro save <name> <text> | /macro delete <name>', tag: 'MACRO', args: true },
  { cmd: '/history', desc: '/history <search> — search past directives', tag: 'SEARCH', args: true },
  { cmd: '/dashboard', desc: 'toggle the ops deck dashboard', tag: 'OPEN' },
  { cmd: '/notify', desc: 'open the notification center', tag: 'OPEN' },
  { cmd: '/sessions', desc: 'list saved session snapshots', tag: 'LIST' },
  { cmd: '/session', desc: '/session save <name> | /session load <name>', tag: 'SAVE', args: true },
  { cmd: '/bind', desc: '/bind <key> <command or action>', tag: 'KEYS', args: true },
  { cmd: '/unbind', desc: '/unbind <key>', tag: 'KEYS', args: true },
  { cmd: '/crt', desc: 'toggle the CRT filter', tag: 'TOGGLE' },
  { cmd: '/cinema', desc: 'toggle the cinema stage', tag: 'TOGGLE' },
  { cmd: '/tactical', desc: '/tactical [on|off] — load arcs + reticle scan', tag: 'HUD' },
  { cmd: '/scene', desc: '/scene [bridge|nebula|reactor|abyss] — stage backdrop preset', tag: 'STAGE' },
  { cmd: '/skin', desc: '/skin [standard|ember|arctic|violet|solar] — orb accent pack', tag: 'SKIN' },
  { cmd: '/constellation', desc: '/constellation [on|off] — memory node map', tag: 'STAGE' },
  { cmd: '/voice', desc: '/voice [on|off] - voice stage or command line', tag: 'MODE', args: true },
  { cmd: '/audit', desc: 'export the audit log', tag: 'SAVE' },
  { cmd: '/help', desc: 'list every command', tag: 'LIST' },
];

const slashPop = document.getElementById('slashPop');
const msgInput = document.getElementById('msg');
let slashMatches = [];
let slashIdx = 0;
msgInput && msgInput.addEventListener('input', () => renderSlash(msgInput.value));
msgInput && msgInput.addEventListener('blur', () => setTimeout(hideSlash, 160));

function hideSlash() {
  if (!slashPop) return;
  slashPop.hidden = true;
  slashMatches = [];
  slashIdx = 0;
  if (msgInput) {
    msgInput.setAttribute('aria-expanded', 'false');
    msgInput.removeAttribute('aria-activedescendant');
  }
}

function renderSlash(value) {
  if (!slashPop || !msgInput) return;
  if (!value || value.charAt(0) !== '/' || /\s/.test(value)) { hideSlash(); return; }
  const head = value.trim().toLowerCase();
  slashMatches = COMMANDS.filter(c => c.cmd.indexOf(head) === 0);
  if (!slashMatches.length) { hideSlash(); return; }
  if (slashIdx >= slashMatches.length) slashIdx = 0;
  slashPop.replaceChildren();
  slashMatches.forEach((c, i) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'slash-item';
    b.id = 'slash-opt-' + i;
    b.setAttribute('role', 'option');
    b.setAttribute('aria-selected', String(i === slashIdx));
    const k = document.createElement('b');
    k.textContent = c.cmd;
    const s = document.createElement('span');
    s.textContent = c.desc;
    const t = document.createElement('kbd');
    t.textContent = c.tag;
    b.append(k, s, t);
    b.onclick = () => chooseSlash(i);
    slashPop.append(b);
  });
  slashPop.hidden = false;
  msgInput.setAttribute('aria-expanded', 'true');
  msgInput.setAttribute('aria-activedescendant', 'slash-opt-' + slashIdx);
}

function highlightSlash() {
  if (!slashPop || slashPop.hidden) return;
  [...slashPop.children].forEach((b, i) => b.setAttribute('aria-selected', String(i === slashIdx)));
  msgInput.setAttribute('aria-activedescendant', 'slash-opt-' + slashIdx);
  const active = slashPop.children[slashIdx];
  if (active && active.scrollIntoView) active.scrollIntoView({ block: 'nearest' });
}

function chooseSlash(i) {
  const item = slashMatches[i];
  if (!item || !msgInput) return;
  if (item.args) {
    /* Commands that take arguments hand the line back with the prefix in place. */
    msgInput.value = item.cmd + ' ';
    msgInput.focus();
    hideSlash();
    return;
  }
  msgInput.value = item.cmd;
  hideSlash();
  sendChat();
}

async function execSlash(raw) {
  const parts = raw.trim().split(/\s+/);
  const name = (parts[0] || '').toLowerCase();
  const args = parts.slice(1);
  const input = document.getElementById('msg');
  const usage = text => notice('USAGE - ' + text, 'Usage: ' + text);
  /* Directives are events too — the rail should show what was run, not just
     what the brain answered. */
  logEvent('CMD ' + name, 'cmd');
  /* Pass 15: commands also land in the notification center under COMMANDS,
     so that filter chip reflects real operator activity instead of sitting empty. */
  recordNotification('CMD ' + name, 'cmd');

  if (name === '/status') {
    const [t, s, rem, tools] = await Promise.all([
      fetchJson('/api/telemetry', {}, 5000).catch(() => null),
      fetchJson('/api/state', {}, 5000).catch(() => null),
      fetchJson('/api/reminders', {}, 5000).catch(() => null),
      fetchJson('/api/tools', { method: 'POST' }, 6000).catch(() => null),
    ]);
    const mem = t ? t.memory_percent + '%' : '--';
    const disk = t ? t.disk_used_gb + ' / ' + t.disk_total_gb + ' GB' : '--';
    const mode = s ? s.display : state.display;
    line('CORE ' + mode + ' // TURNS ' + String(turns).padStart(2, '0')
      + ' // LATENCY ' + (latencyMs == null ? '--' : latencyMs) + 'ms'
      + ' // MEM ' + mem + ' // DISK ' + disk
      + ' // FACTS ' + (await memoryCount()), mode, 'ai');
    line('UPTIME ' + uptimeText() + ' // LINK ' + (linkUp ? 'OK' : 'DOWN')
      + ' // TOOLS ' + (tools ? (tools.tools || []).length : '--')
      + ' // PENDING ' + (rem ? (rem.pending || []).length : '--')
      + ' // EVENTS ' + logCount, mode, 'ai');
    return;
  }
  if (name === '/link') {
    const t0 = performance.now();
    let ok = false;
    try { await fetchJson('/api/state', {}, 5000); ok = true; } catch (e) { ok = false; }
    const ms = Math.round(performance.now() - t0);
    if (ok) line('LINK OK // ' + ms + 'ms ROUND TRIP // ' + (linkUp ? 'STABLE' : 'RECOVERING'), state.display, 'ai');
    else {
      line('LINK DOWN // ' + ms + 'ms TIMEOUT // BACKEND UNREACHABLE', state.display, 'ai');
      notice('LINK DOWN - backend unreachable', 'Link down. Backend unreachable.');
    }
    return;
  }
  if (name === '/scan') {
    /* One diagnostic pass across every read-only endpoint the HUD relies on,
       so a fault in any subsystem shows up in a single directive. */
    const t0 = performance.now();
    const [st, tel, rem, tools, mem] = await Promise.all([
      fetchJson('/api/state', {}, 5000).catch(() => null),
      fetchJson('/api/telemetry', {}, 5000).catch(() => null),
      fetchJson('/api/reminders', {}, 5000).catch(() => null),
      fetchJson('/api/tools', { method: 'POST' }, 6000).catch(() => null),
      fetchJson('/api/memory', {}, 5000).catch(() => null),
    ]);
    const ms = Math.round(performance.now() - t0);
    const rows = (tools && tools.tools) || [];
    const risks = { safe: 0, confirm: 0, dangerous: 0 };
    rows.forEach(x => { const k = risks[x.risk] === undefined ? 'safe' : x.risk; risks[k]++; });
    let faults = 0;
    const check = (ok, label, detail) => {
      if (!ok) faults++;
      line((ok ? 'OK   // ' : 'WARN // ') + label + ' // ' + detail, state.display, 'ai');
    };
    check(!!st, 'CORE', st ? st.display + ' ' + String(st.activity || 'idle').toUpperCase() : 'NO RESPONSE');
    check(!!tel, 'TELEMETRY', tel ? tel.cpu_cores + ' CORES // MEM ' + tel.memory_percent + '% // DISK '
      + tel.disk_used_gb + '/' + tel.disk_total_gb + ' GB' : 'NO RESPONSE');
    check(!!tools, 'TOOLS', tools ? rows.length + ' REGISTERED // ' + risks.safe + ' SAFE // ' + risks.confirm
      + ' CONFIRM // ' + risks.dangerous + ' DANGER' : 'NO RESPONSE');
    check(!!mem, 'MEMORY', mem ? ((mem.facts || []).length + ' FACTS STORED') : 'NO RESPONSE');
    check(!!rem, 'REMINDERS', rem ? ((rem.pending || []).length + ' PENDING') : 'NO RESPONSE');
    check(linkUp, 'LINK', ms + 'ms ROUND TRIP');
    line('SCAN COMPLETE // ' + (faults ? faults + ' FAULT' + (faults > 1 ? 'S' : '') + ' FLAGGED' : 'ALL SYSTEMS NOMINAL')
      + ' // ' + ms + 'ms', state.display, 'ai');
    notice(faults ? 'SCAN COMPLETE - ' + faults + ' FAULT(S) FLAGGED' : 'SCAN COMPLETE - ALL SYSTEMS NOMINAL',
      faults ? 'Scan complete. ' + faults + ' faults flagged.' : 'Scan complete. All systems nominal.');
    return;
  }
  if (name === '/diagnose') {
    /* The matrix is the visual upgrade of /scan: same spirit, per-channel
       PASS/WARN/FAIL with latency, verdict and a downloadable report. */
    openDiagnostics();
    return;
  }
  if (name === '/remember') {
    if (args.length < 2) return usage('/remember <key> <value>');
    const key = args[0];
    const value = args.slice(1).join(' ');
    const r = await fetchJson('/api/remember', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ key, value }),
    }, 6000).catch(() => null);
    if (r && r.stored) {
      line('Noted: ' + key + ' = ' + value, state.display, 'ai');
      if (memDrawer && memDrawer.classList.contains('open')) renderMemory();
    } else notice('STORE FAILED - retry.', 'Store failed. Retry.');
    return;
  }
  if (name === '/forget') {
    if (args.length < 1) return usage('/forget <key>');
    const r = await fetchJson('/api/forget', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ key: args.join(' ') }),
    }, 6000).catch(() => null);
    if (r && r.forgotten) {
      line('Dropped: ' + args.join(' '), state.display, 'ai');
      if (memDrawer && memDrawer.classList.contains('open')) renderMemory();
    } else notice('NOT STORED - nothing to drop.', 'Not stored. Nothing to drop.');
    return;
  }
  if (name === '/clear') {
    const r = await fetchJson('/api/clear', { method: 'POST' }, 6000).catch(() => null);
    const log = document.getElementById('log');
    if (log) log.replaceChildren();
    document.getElementById('partial').textContent = '';
    const standby = document.getElementById('standby');
    if (standby) standby.classList.remove('hidden');
    document.body.classList.remove('has-lines');
    requestAnimationFrame(resize);
    /* A cleared directive log resets the session rails too: no stale turn
       count, recent rail or pending spoken line may outlive the wipe. */
    turns = 0; latencyMs = null; paintSession();
    lastAiText = '';
    pendingAiLine = null;
    setVoiceLine('', false);
    recentCmds = []; renderRecent();
    if (sLog) sLog.replaceChildren();
    logCount = 0;
    if (sLogCount) sLogCount.textContent = '0';
    /* The console buffer clears with the directive log; the wipe itself is recorded. */
    logHistory = [];
    logUnread = 0;
    paintLogBadge();
    if (logDrawer && logDrawer.classList.contains('open')) renderLogs();
    logEvent('LOG CLEARED');
    if (activity !== 'idle') setState('idle');
    notice('DIRECTIVE LOG CLEARED - ' + ((r && r.cleared) || 0) + ' LINES',
      'Directive log cleared.');
    return;
  }
  if (name === '/copy') {
    if (!lastAiText) { notice('NOTHING TO COPY - no reply yet.', 'Nothing to copy.'); return; }
    const ok = await copyText(lastAiText);
    notice(ok ? 'COPIED - ' + lastAiText.length + ' CHARS' : 'COPY BLOCKED - clipboard unavailable',
      ok ? 'Last reply copied.' : 'Copy blocked. Clipboard unavailable.');
    return;
  }
  if (name === '/export') { exportTranscript(); return; }
  if (name === '/memory') { setMemory(!memDrawer.classList.contains('open')); return; }
  if (name === '/tools') { setTools(!toolsDrawer.classList.contains('open')); return; }
  if (name === '/logs') { setLogs(!logDrawer.classList.contains('open')); return; }
  if (name === '/keys') { setLegend(!keysOverlay.classList.contains('open')); return; }
  if (name === '/palette') { setPalette(!paletteOverlay.classList.contains('open')); return; }
  if (name === '/focus') { setFocus(!document.body.classList.contains('focus-mode')); return; }
  if (name === '/motion') { const m = document.getElementById('motion'); if (m) m.click(); return; }
  if (name === '/mute') { const s = document.getElementById('sound'); if (s) s.click(); return; }
  if (name === '/dashboard') {
    setDashboard(!!(dashGrid && dashGrid.hasAttribute('hidden')));
    return;
  }
  if (name === '/notify') {
    if (notifyDrawer) setNotify(!notifyDrawer.classList.contains('open'));
    return;
  }
  if (name === '/crt') {
    const on = setCrt(!document.body.classList.contains('crt'));
    logEvent(on ? 'CRT ON' : 'CRT OFF', 'sys');
    toast('sys', on ? 'CRT filter enabled' : 'CRT filter disabled');
    return;
  }
  if (name === '/cinema' || name === '/cine') {
    const on = setCinema(!document.body.classList.contains('cinema'));
    logEvent(on ? 'CINEMA ON' : 'CINEMA OFF', 'sys');
    toast('sys', on ? 'Cinema stage engaged' : 'Cinema stage released');
    return;
  }
  if (name === '/tactical' || name === '/tac' || name === '/grid') {
    const want = (args[0] || '').toLowerCase();
    const next = want === 'on' ? true : want === 'off' ? false : !document.body.classList.contains('tactical');
    const on = setTactical(next);
    logEvent(on ? 'TACTICAL ON' : 'TACTICAL OFF', 'sys');
    toast('sys', on ? 'Tactical HUD engaged' : 'Tactical HUD released');
    return;
  }
  if (name === '/scene') {
    const want = (args[0] || '').toLowerCase();
    let next;
    if (!want) next = cycleScene(1);
    else if (SCENE_BY_ID[want]) next = setScene(want);
    else return usage('/scene bridge | nebula | reactor | abyss');
    logEvent('SCENE ' + SCENE_BY_ID[next].label, 'sys');
    toast('sys', 'Scene: ' + SCENE_BY_ID[next].label + ' — ' + SCENE_BY_ID[next].note);
    return;
  }
  if (name === '/skin') {
    const want = (args[0] || '').toLowerCase();
    let next;
    if (!want) next = cycleSkin(1);
    else if (SKIN_BY_ID[want]) next = setSkin(want);
    else return usage('/skin standard | ember | arctic | violet | solar');
    logEvent('SKIN ' + SKIN_BY_ID[next].label, 'sys');
    toast('sys', 'Skin: ' + SKIN_BY_ID[next].label + ' — ' + SKIN_BY_ID[next].note);
    return;
  }
  if (name === '/constellation' || name === '/memmap' || name === '/stars') {
    const want = (args[0] || '').toLowerCase();
    const next = want === 'on' ? true : want === 'off' ? false : !memMapOn;
    const on = setConstellation(next);
    logEvent(on ? 'CONSTELLATION ON' : 'CONSTELLATION OFF', 'sys');
    toast('sys', on ? 'Memory constellation engaged' : 'Memory constellation released');
    return;
  }
  if (name === '/voice') {
    const want = (args[0] || '').toLowerCase();
    if (!want || want === 'toggle') { setVoiceOnly(!voiceOnly); return; }
    if (want === 'on' || want === 'voice') { setVoiceOnly(true); return; }
    if (want === 'off' || want === 'type' || want === 'line') { setVoiceOnly(false); return; }
    return usage('/voice [on|off]');
  }
  if (name === '/audit') { export_audit(); return; }
  if (name === '/sessions') {
    const d = await fetchJson('/api/sessions', {}, 5000).catch(() => null);
    const rows = (d && d.sessions) || [];
    if (!rows.length) { line('NO SAVED SESSIONS - /session save <name>', state.display, 'ai'); return; }
    line('SESSIONS // ' + rows.length + ' SAVED // ' + rows.join(' // '), state.display, 'ai');
    return;
  }
  if (name === '/session') {
    const sub = (args[0] || '').toLowerCase();
    const sname = args.slice(1).join(' ').trim();
    if (sub === 'load') {
      if (!sname) return usage('/session load <name>');
      await loadSession(sname);
      return;
    }
    if (sub === 'save') {
      if (!sname) return usage('/session save <name>');
      const snapshot = await buildSessionSnapshot();
      const r = await fetchJson('/api/session/save', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: sname, snapshot }),
      }, 8000).catch(() => null);
      if (r && r.saved) {
        line('SESSION SAVED: ' + sname, state.display, 'ai');
        notice('SESSION SAVED: ' + sname, 'Session saved: ' + sname);
        loadSessions();
      } else notice('SESSION SAVE FAILED - retry.', 'Session save failed.');
      return;
    }
    return usage('/session save <name> | /session load <name>');
  }
  if (name === '/bind') {
    const key = normalizeBindKey(args[0]);
    const action = args.slice(1).join(' ').trim();
    if (!key || !action) return usage('/bind <key> <command or action>');
    const r = await fetchJson('/api/keybinds', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ key, value: action }),
    }, 6000).catch(() => null);
    if (r && r.set) {
      customBinds[key] = action;
      loadKeybinds();
      line('KEY BOUND: ' + key.toUpperCase() + ' -> ' + action, state.display, 'ai');
      notice('KEY BOUND: ' + key.toUpperCase() + ' -> ' + action, 'Key bound.');
    } else notice('KEYBIND FAILED - retry.', 'Key bind failed.');
    return;
  }
  if (name === '/unbind') {
    const key = normalizeBindKey(args[0]);
    if (!key) return usage('/unbind <key>');
    const r = await fetchJson('/api/keybinds/' + encodeURIComponent(key), { method: 'DELETE' }, 6000).catch(() => null);
    if (r && r.deleted) {
      delete customBinds[key];
      loadKeybinds();
      line('KEY UNBOUND: ' + key.toUpperCase(), state.display, 'ai');
    } else notice('KEY NOT BOUND - nothing to remove.', 'Key not bound.');
    return;
  }
  if (name === '/persona') {
    const want = (args[0] || '').toLowerCase();
    if (!['jarvis', 'friday', 'ultron'].includes(want)) return usage('/persona jarvis | friday | ultron');
    const btn = document.querySelector('.mode-btn[data-mode="' + want + '"]');
    if (btn && !btn.classList.contains('active')) btn.click();
    return;
  }
  if (name === '/overlay') {
    const want = (args[0] || '').toLowerCase();
    if (!want) { overlayMaster(true); return; }
    if (want === 'all') { applyOverlay(OVERLAY_ALL, true); return; }
    if (want === 'none' || want === 'off') { applyOverlay(0, true); return; }
    if (!overlayChannel(want)) return usage('/overlay [telemetry|persona|ops|shell|all|none]');
    return;
  }
  if (name === '/sentinel') {
    const want = (args[0] || 'status').toLowerCase();
    if (want === 'on' || want === 'off') { setSentinel(want === 'on'); return; }
    if (want !== 'status') return usage('/sentinel [on|off|status]');
    line('SENTINEL ' + (sentinelOn ? 'ARMED' : 'STANDBY')
      + ' // WATCHING ' + sentinelWatchedCount(sentinelSnap()) + ' SIGNALS'
      + ' // TRANSITIONS ' + sentinelAlerts
      + ' // BASELINE ' + (sentinelBaseline ? 'LOCKED' : 'PENDING')
      + ' // LAST ' + (sentinelLastCheck ? new Date(sentinelLastCheck).toLocaleTimeString('en-US', { hour12: false }) : '--'),
      state.display, 'ai');
    return;
  }
  if (name === '/help') {
    line(COMMANDS.map(c => c.cmd).join('   '), 'SYSTEM', 'ai');
    notice('TYPE / FOR THE COMMAND MENU', 'Type slash for the command menu.');
    return;
  }
  if (name === '/macro') {
    if (args.length < 2) {
      notice('USAGE - /macro save <name> <text> | /macro delete <name>', 'Macro usage: slash macro save name text, or slash macro delete name.');
      return;
    }
    const sub = args[0].toLowerCase();
    if (sub === 'save') {
      const mname = args[1];
      const mtext = args.slice(2).join(' ');
      if (!mtext) { notice('USAGE - /macro save <name> <text>', 'Macro text required.'); return; }
      const r = await fetchJson('/api/macros', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: 'add', name: mname, text: mtext }),
      }, 6000).catch(() => null);
      if (r && r.saved) {
        line('MACRO SAVED: ' + mname, state.display, 'ai');
        await refreshMacros();
      } else notice('MACRO SAVE FAILED - retry.', 'Macro save failed.');
    } else if (sub === 'delete') {
      const mname = args[1];
      const r = await fetchJson('/api/macros', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: 'delete', name: mname }),
      }, 6000).catch(() => null);
      if (r && r.deleted) {
        line('MACRO DELETED: ' + mname, state.display, 'ai');
        await refreshMacros();
      } else notice('MACRO NOT FOUND - nothing to delete.', 'Macro not found.');
    } else {
      notice('USAGE - /macro save <name> <text> | /macro delete <name>', 'Unknown macro subcommand.');
    }
    return;
  }
  if (name === '/history') {
    /* Pass 14: args already excludes the command word, so the first search
       word used to be dropped. A bare /history now lists the latest turns. */
    const query = args.join(' ').trim();
    fetchJson('/api/transcript', {}, 5000).then(d => {
      const rows = (d && d.history) || [];
      const matches = query
        ? rows.filter(r => r.content && String(r.content).toLowerCase().includes(query.toLowerCase()))
        : rows.slice(-8);
      if (!matches.length) {
        line(query ? 'HISTORY: no matches for "' + query + '"' : 'HISTORY: empty transcript', state.display, 'ai');
        return;
      }
      const capped = matches.slice(-8);
      let out = (query
        ? 'HISTORY // "' + query + '" // ' + matches.length + ' HIT' + (matches.length === 1 ? '' : 'S')
        : 'HISTORY // LAST ' + capped.length + ' TURNS') + '\n';
      capped.forEach(r => {
        const mode = String(r.mode || state.mode || 'ai').toUpperCase();
        const content = String(r.content || '').replace(/\s+/g, ' ').slice(0, 140);
        out += '  [' + mode + '] ' + content + '\n';
      });
      line(out.trim(), state.display, 'ai');
    }).catch(() => notice('HISTORY SEARCH FAILED - retry.', 'History search failed.'));
    return;
  }
  notice('UNKNOWN COMMAND - TRY /help', 'Unknown command. Try slash help.');
  if (input) input.value = '';
}

/* ---- Command palette: one keyboard-first surface over directives, personas,
   recent lines and free-form runs. Ctrl/⌘+K toggles it from anywhere. ---- */
const PALETTE_PERSONAS = [
  { mode: 'jarvis', name: 'JARVIS', desc: 'Composed. Dry. Efficient.' },
  { mode: 'friday', name: 'FRIDAY', desc: 'Fast. Direct. No preamble.' },
  { mode: 'ultron', name: 'ULTRON', desc: 'Cold. Clinical. Deliberate.' },
];
/* Pass 12: palette quick actions — one Enter runs a HUD operation directly. */
const PALETTE_ACTIONS = [
  { id: 'dashboard', tag: 'OPEN', title: 'Open dashboard', desc: 'ops deck: gauges, services, sentinel, neural core' },
  { id: 'memory', tag: 'OPEN', title: 'Open memory store', desc: 'searchable facts, pending reminders and reschedule controls' },
  { id: 'tools', tag: 'OPEN', title: 'Open tool registry', desc: 'search registered tools by risk, name or description' },
  { id: 'logs', tag: 'OPEN', title: 'Open event log', desc: 'filterable console over the full rolling event buffer' },
  { id: 'notify', tag: 'OPEN', title: 'Open notification center', desc: 'persistent alerts filtered by kind' },
  { id: 'diagnostics', tag: 'DIAG', title: 'Open diagnostic matrix', desc: 'run a self-test across every HUD channel' },
  { id: 'sentinel', tag: 'WATCH', title: 'Toggle Sentinel threat watch', desc: 'edge-triggered alerts on link, services and load' },
  { id: 'overlay', tag: 'HUD', title: 'Show / hide overlays', desc: 'reveal or clear the secondary chrome channels' },
  { id: 'focus', tag: 'FOCUS', title: 'Toggle focus mode', desc: 'dim everything but the core and the directive deck' },
  { id: 'voice', tag: 'MODE', title: 'Toggle voice-only mode', desc: 'voice stage with mic, caption and orb, or the full command line' },
  { id: 'crt', tag: 'CRT', title: 'Toggle CRT filter', desc: 'retro scanline and phosphor layer over the stage' },
  { id: 'cinema', tag: 'CINE', title: 'Toggle cinema stage', desc: 'letterbox frame, live slate and volumetric stage light' },
  { id: 'tactical', tag: 'TAC', title: 'Toggle tactical HUD', desc: 'radial CPU, memory and disk load arcs with a live reticle scan' },
  { id: 'scene', tag: 'STAGE', title: 'Cycle stage scene', desc: 'backdrop presets: bridge, nebula, reactor, abyss' },
  { id: 'skin', tag: 'SKIN', title: 'Cycle orb skin', desc: 'persona accent plus ember, arctic, violet and solar theme packs' },
  { id: 'constellation', tag: 'STAGE', title: 'Toggle memory constellation', desc: 'plot stored facts and reminders as linked nodes around the core' },
  { id: 'copy', tag: 'COPY', title: 'Copy last reply', desc: 'put the most recent answer on the clipboard' },
  { id: 'export', tag: 'SAVE', title: 'Export transcript', desc: 'download this session as a text file' },
  { id: 'audit', tag: 'SAVE', title: 'Export audit log', desc: 'download the assistant audit trail as a text file' },
  { id: 'motion', tag: 'TOGGLE', title: 'Toggle interface motion', desc: 'pause or resume all stage animation' },
  { id: 'mute', tag: 'TOGGLE', title: 'Toggle voice output', desc: 'mute or unmute spoken replies' },
];
const paletteOverlay = document.getElementById('paletteOverlay');
const paletteInput = document.getElementById('paletteInput');
const paletteList = document.getElementById('paletteList');
const paletteMeta = document.getElementById('paletteMeta');
const paletteQuery = document.getElementById('paletteQuery');
const paletteBtn = document.getElementById('paletteBtn');
const paletteClose = document.getElementById('paletteClose');
const standbyPalette = document.getElementById('standbyPalette');
let palItems = [];
let palNodes = [];
let palIdx = 0;
const PALETTE_RECENT_LIMIT = 4;
/* Match the legend and standby chip to the platform's real modifier key. */
const PALETTE_MOD = /Mac|iPhone|iPad|iPod/.test(navigator.platform || '') ? '⌘' : 'Ctrl';
for (const id of ['keysMod', 'standbyKey']) {
  const el = document.getElementById(id);
  if (el) el.textContent = PALETTE_MOD;
}

function palScore(query, hay) {
  const tokens = String(query || '').toLowerCase().split(/\s+/).filter(Boolean);
  if (!tokens.length) return 1;
  const t = String(hay || '').toLowerCase();
  /* A word start is index 0 or any index after a non-alphanumeric separator. */
  const startsWord = i => i === 0 || !/[a-z0-9]/.test(t.charAt(i - 1));
  let score = 0;
  for (const tok of tokens) {
    const at = t.indexOf(tok);
    if (at >= 0) {
      const boundary = startsWord(at);
      /* A leading slash is punctuation, not distance: /memory with "mem" is a clean hit. */
      const dist = t.charAt(0) === '/' && at > 0 ? at - 1 : at;
      score += (boundary ? 100 : 68) - Math.min(boundary ? 40 : 24, dist * 0.35);
      continue;
    }
    /* Abbreviations only for 3+ char tokens, anchored on a word start and
       with a tight gap budget - a short query must never match by accident. */
    if (tok.length < 3) return 0;
    let start = -1;
    for (let i = t.indexOf(tok[0]); i >= 0; i = t.indexOf(tok[0], i + 1)) {
      if (startsWord(i)) { start = i; break; }
    }
    if (start < 0) return 0;
    let pos = start + 1, gaps = 0;
    for (let k = 1; k < tok.length; k++) {
      const i = t.indexOf(tok[k], pos);
      if (i < 0) return 0;
      gaps += i - pos;
      pos = i + 1;
    }
    if (gaps > 4) return 0;
    score += Math.max(12, 36 - gaps * 2);
  }
  return score;
}

function paintPaletteSelection() {
  if (!paletteInput) return;
  palNodes.forEach((n, i) => n.setAttribute('aria-selected', String(i === palIdx)));
  const active = palNodes[palIdx];
  if (active) {
    paletteInput.setAttribute('aria-activedescendant', active.id);
    if (active.scrollIntoView) active.scrollIntoView({ block: 'nearest' });
  } else {
    paletteInput.removeAttribute('aria-activedescendant');
  }
}

/* Pass 13: wrap the parts of a label that the typed query actually hits so
   the eye lands on the reason a row matched. Returns a DocumentFragment. */
function palHighlight(text, query) {
  const raw = String(text || '');
  const tokens = String(query || '').toLowerCase().split(/\s+/).filter(t => t.length >= 2);
  if (!tokens.length) return document.createTextNode(raw);
  const esc = t => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const re = new RegExp('(' + tokens.slice().sort((a, b) => b.length - a.length).map(esc).join('|') + ')', 'gi');
  const frag = document.createDocumentFragment();
  let last = 0;
  raw.replace(re, (m, _g, idx) => {
    if (idx > last) frag.append(document.createTextNode(raw.slice(last, idx)));
    const mark = document.createElement('mark');
    mark.className = 'pal-hit';
    mark.textContent = m;
    frag.append(mark);
    last = idx + m.length;
    return m;
  });
  if (last < raw.length) frag.append(document.createTextNode(raw.slice(last)));
  return frag;
}

function renderPalette(query) {
  if (!paletteList || !paletteInput) return;
  const raw = String(query || '').trim();
  const q = raw.toLowerCase();
  const activeMode = document.querySelector('.mode-btn.active');
  const current = activeMode ? activeMode.dataset.mode : (state && state.mode);
  const scoreSort = list => {
    if (!q) return list;
    return list.map((it, i) => ({ it, i, s: palScore(q, it.hay) }))
      .filter(x => x.s > 0)
      .map(x => {
        /* A hit in the label itself outranks one buried in the description. */
        const primary = palScore(q, String(x.it.title || ''));
        x.it._s = x.s + primary * 0.8;
        return x;
      })
      .sort((a, b) => b.it._s - a.it._s || a.i - b.i)
      .map(x => x.it);
  };
  const directives = scoreSort(COMMANDS.map(c => ({
    type: 'cmd', tag: c.tag, title: c.cmd, desc: c.desc, cmd: c.cmd, args: !!c.args,
    key: '\u21B5', hay: c.cmd + ' ' + c.desc + ' ' + c.tag,
  })));
  // V17 palette item types: pal-opt.pal-model, pal-opt.pal-plugin, pal-opt.pal-webhook, pal-opt.pal-job
  const personas = scoreSort(PALETTE_PERSONAS.map((p, i) => ({
    type: 'persona', tag: 'PERSONA', title: p.name,
    desc: p.mode === current ? 'current persona' : p.desc,
    mode: p.mode, key: String(i + 1), hay: p.name + ' ' + p.desc + ' persona switch',
  })));
  const actions = scoreSort(PALETTE_ACTIONS.map(a => ({
    type: 'action', tag: a.tag, title: a.title, desc: a.desc, action: a.id,
    key: '\u21B5', hay: a.title + ' ' + a.desc + ' action quick ' + a.tag,
  })));
  const recents = scoreSort(recentCmds.slice(-PALETTE_RECENT_LIMIT).reverse()
    .filter(t => t.charAt(0) !== '/')
    .map(t => ({
      type: 'recent', tag: 'RECENT', title: t, desc: 're-run recent directive', text: t,
      key: '\u21B5', hay: t + ' recent directive',
    })));
  const exact = COMMANDS.some(c => c.cmd === q)
    || PALETTE_PERSONAS.some(p => p.mode === q || p.name.toLowerCase() === q);
  const slashed = q.charAt(0) === '/';
  const runItems = raw && !exact && !(slashed && directives.length) ? [{
    type: 'run', tag: 'RUN', title: raw, desc: 'send this directive to the core', text: raw,
    key: '\u21B5', hay: raw,
  }] : [];
  const prefixHit = q && !slashed && COMMANDS.some(c => c.cmd.slice(1).startsWith(q));
  const groups = [];
  /* The free-text fallback only leads when nothing real matched; otherwise a
     typed word like "diagnostic" would Enter-run as chat instead of the
     quick action or directive that names it. */
  const runGroup = runItems.length && !slashed && !prefixHit ? { label: 'DIRECTIVE', items: runItems } : null;
  const realHits = actions.length + directives.length + personas.length + recents.length;
  if (runGroup && !realHits) groups.push(runGroup);
  if (actions.length) groups.push({ label: 'QUICK ACTIONS', items: actions });
  groups.push({ label: 'DIRECTIVES', items: directives });
  groups.push({ label: 'PERSONAS', items: personas });
  if (runGroup && realHits) groups.push(runGroup);
  if (recents.length) groups.push({ label: 'RECENT', items: recents });
  if (macroCache.length) groups.push({ label: 'MACROS', items: scoreSort(macroCache.map(m => ({
    type: 'macro', tag: 'MACRO', title: m.name, desc: 'saved directive', text: m.text,
    key: '\u21B5', hay: m.name + ' ' + m.text,
  }))) });
  if (toolCache.length) groups.push({ label: 'TOOLS', items: scoreSort(toolCache.map(t => ({
    type: 'tool', tag: String(t.risk || 'safe').toUpperCase(), title: t.name, desc: t.description || 'registered tool',
    text: t.name, key: '\u21B5', hay: t.name + ' ' + t.description,
  }))) });
  const sessionCache = window.__sessionCache || [];
  if (sessionCache.length) groups.push({ label: 'SESSIONS', items: scoreSort(sessionCache.map(s => ({
    type: 'session', tag: 'SESS', title: s.name, desc: 'session snapshot',
    text: s.name, key: '\u21B5', hay: s.name,
  }))) });
  if (modelCache.length) groups.push({ label: 'MODELS', items: scoreSort(modelCache.map(m => ({
    type: 'model', tag: 'MODEL', title: m, desc: m === currentModel ? 'active model' : 'switch model',
    text: m, key: '\u21B5', hay: m + ' model',
  }))) });
  if (pluginCache.length) groups.push({ label: 'PLUGINS', items: scoreSort(pluginCache.map(p => ({
    type: 'plugin', tag: p.enabled ? 'ON' : 'OFF', title: p.name, desc: p.enabled ? 'enabled' : 'disabled',
    text: p.name, key: '\u21B5', hay: p.name + ' plugin',
  }))) });
  if (webhookCache.length) groups.push({ label: 'WEBHOOKS', items: scoreSort(webhookCache.map(w => ({
    type: 'webhook', tag: 'HOOK', title: w.url, desc: 'webhook endpoint',
    text: w.url, key: '\u21B5', hay: w.url,
  }))) });
  if (jobCache.length) groups.push({ label: 'JOBS', items: scoreSort(jobCache.map(j => ({
    type: 'job', tag: 'JOB', title: j.name, desc: (j.query || 'scheduled directive') + ' every ' + (Number(j.interval_minutes) || 0) + 'm // \u21B5 DELETES',
    id: j.id, text: j.name, key: '\u21B5', hay: j.name + ' ' + (j.query || ''),
  }))) });
  if (serviceCache.length) groups.push({ label: 'SERVICES', items: scoreSort(serviceCache.map(s => ({
    type: 'service', tag: s.status.toUpperCase(), title: s.name, desc: s.description || 'managed service',
    text: s.name, key: '\u21B5', hay: s.name + ' ' + s.status,
  }))) });
  if (agentCache.length) groups.push({ label: 'AGENTS', items: scoreSort(agentCache.map(a => ({
    type: 'agent', tag: a.name.toUpperCase(), title: a.name, desc: a.description || 'specialist agent',
    text: a.name, key: '\u21B5', hay: a.name + ' ' + (a.description || ''),
  }))) });
  if (workflowCache.length) groups.push({ label: 'WORKFLOWS', items: scoreSort(workflowCache.map(w => ({
    type: 'workflow', tag: 'WF', title: w.name, desc: w.description,
    text: w.name, key: '\u21B5', hay: w.name + ' ' + (w.description || ''),
  }))) });
  if (runItems.length && (slashed || prefixHit)) groups.push({ label: 'DIRECTIVE', items: runItems });

  palItems = [];
  palNodes = [];
  paletteList.replaceChildren();
  for (const g of groups) {
    if (!g.items.length) continue;
    const sec = document.createElement('div');
    sec.className = 'pal-group';
    sec.setAttribute('role', 'group');
    sec.setAttribute('aria-label', g.label);
    const hd = document.createElement('p');
    hd.className = 'pal-group-label';
    hd.setAttribute('aria-hidden', 'true');
    hd.textContent = g.label + ' // ' + String(g.items.length).padStart(2, '0');
    sec.append(hd);
    for (const it of g.items) {
      const idx = palItems.length;
      const node = document.createElement('button');
      node.type = 'button';
      node.className = 'pal-opt pal-' + it.type;
      node.id = 'pal-opt-' + idx;
      node.tabIndex = -1;
      node.dataset.idx = String(idx);
      node.setAttribute('role', 'option');
      node.setAttribute('aria-selected', 'false');
      if (it.mode) node.dataset.mode = it.mode;
      /* Pass 14: carry record ids through to the row so execPaletteItem can
         address the exact job instead of falling back to row 0. */
      if (it.id !== undefined && it.id !== null) node.dataset.id = String(it.id);
      const kind = document.createElement('span');
      kind.className = 'pal-kind';
      kind.textContent = it.tag;
      const body = document.createElement('span');
      body.className = 'pal-body';
      const title = document.createElement('b');
      title.className = 'pal-title';
      const currentPersona = it.type === 'persona' && it.mode === current;
      const titleText = it.title + (currentPersona ? ' // ACTIVE' : '');
      title.textContent = titleText;
      const desc = document.createElement('span');
      desc.className = 'pal-desc';
      desc.textContent = it.desc;
      /* Pass 13: match highlighting, applied as DOM nodes (never innerHTML). */
      if (q) {
        title.replaceChildren(palHighlight(titleText, raw));
        desc.replaceChildren(palHighlight(it.desc, raw));
      }
      body.append(title, desc);
      const key = document.createElement('kbd');
      key.className = 'pal-key';
      key.textContent = it.key;
      node.append(kind, body, key);
      sec.append(node);
      palItems.push(it);
      palNodes.push(node);
    }
    paletteList.append(sec);
  }
  if (!palItems.length) {
    const empty = document.createElement('p');
    empty.className = 'pal-empty';
    empty.setAttribute('role', 'presentation');
    empty.textContent = 'NO MATCHING DIRECTIVES';
    paletteList.append(empty);
  }
  /* Land on the strongest match, not merely the first group's survivor:
     typing "mem" should select /memory even though QUICK ACTIONS sits above. */
  palIdx = 0;
  if (q && palItems.length) {
    let best = 0, bestScore = -1;
    palItems.forEach((it, i) => {
      const s = Number(it._s) || 0;
      if (s > bestScore) { bestScore = s; best = i; }
    });
    palIdx = best;
  }
  paintPaletteSelection();
  if (paletteQuery) paletteQuery.textContent = q ? 'QUERY // ' + raw.toUpperCase().slice(0, 34) : 'FULL REGISTER';
  if (paletteMeta) paletteMeta.textContent = palItems.length
    ? palItems.length + ' SHOWN // ENTER'
    : 'NO MATCHES // ESC';
}

function movePalette(delta) {
  if (!palNodes.length) return;
  palIdx = (palIdx + delta + palNodes.length) % palNodes.length;
  paintPaletteSelection();
}

function execPaletteItem(item) {
  if (!item) return;
  setPalette(false);
  const input = document.getElementById('msg');
  if (item.type === 'action') {
    runPaletteAction(item.action);
  } else if (item.type === 'cmd') {
    if (item.args) {
      /* Pass 16: an argument-taking directive needs the command line. */
      if (voiceOnly) setVoiceOnly(false, { silent: true });
      if (input) { input.value = item.cmd + ' '; input.focus(); }
    } else {
      if (input) input.value = item.cmd;
      sendChat();
    }
  } else if (item.type === 'persona') {
    const btn = document.querySelector('.mode-btn[data-mode="' + item.mode + '"]');
    if (btn && !btn.classList.contains('active')) btn.click();
  } else if (item.type === 'recent' || item.type === 'run' || item.type === 'macro') {
    if (input) input.value = item.text;
    sendChat();
  } else if (item.type === 'tool') {
    const isDangerous = item.tag === 'DANGEROUS';
    if (isDangerous) {
      showToolConfirm(item);
    } else {
      if (input) input.value = item.text;
      sendChat();
    }
  } else if (item.type === 'session') {
    loadSession(item.text);
  } else if (item.type === 'model') {
    switch_model(item.text);
  } else if (item.type === 'plugin') {
    toggle_plugin(item.text);
  } else if (item.type === 'webhook') {
    if (input) input.value = item.text;
    sendChat();
  } else if (item.type === 'job') {
    /* Pass 14: item is the palette record (not a DOM node) and now carries
       the job id, so the right job is deleted instead of a TypeError. */
    const jid = Number(item.id || '0');
    if (Number.isInteger(jid) && jid > 0) delete_job(jid);
  } else if (item.type === 'agent') {
    openAgentDrawer(item.text);
  } else if (item.type === 'workflow') {
    openWorkflowDrawer(item.text);
  }
}

/* Pass 12: palette quick-action executor. The palette is already closed by
   execPaletteItem before this runs, so each action opens/focuses cleanly. */
function setCrt(on) {
  const enabled = !!on;
  document.body.classList.toggle('crt', enabled);
  const chip = document.getElementById('chipCrt');
  if (chip) chip.setAttribute('aria-pressed', String(enabled));
  savePrefs({ crt: enabled });
  return enabled;
}

/* Pass 18: cinema stage. Root-level letterbox frame, live slate, light shafts
   and the voice-reactive aperture; persisted like CRT. */
function setCinema(on) {
  const enabled = !!on;
  document.body.classList.toggle('cinema', enabled);
  const btn = document.getElementById('cineBtn');
  if (btn) btn.setAttribute('aria-pressed', String(enabled));
  savePrefs({ cinema: enabled });
  return enabled;
}

/* Pass 19: tactical HUD stage. Radial CPU/MEM/DISK load arcs, precision
   reticle and scanner sweep around the core; persisted like cinema. The
   layer is decorative (aria-hidden) and CSS-guarded for paused motion. */
let tacLoad = null;
function paintTacticalArcs(cpu, mem, disk) {
  const c = Math.max(0, Math.min(100, Number(cpu) || 0));
  const m = Math.max(0, Math.min(100, Number(mem) || 0));
  const k = Math.max(0, Math.min(100, Number(disk) || 0));
  tacLoad = { cpu: c, mem: m, disk: k };
  const paint = (arcId, txtId, pct) => {
    const txt = document.getElementById(txtId);
    if (txt) txt.textContent = Math.round(pct) + '%';
    const arc = document.getElementById(arcId);
    if (!arc) return;
    const r = Number(arc.getAttribute('r')) || 100;
    const len = 2 * Math.PI * r;
    const next = (len * pct / 100).toFixed(2) + ' ' + len.toFixed(2);
    if (arc.getAttribute('stroke-dasharray') !== next) arc.setAttribute('stroke-dasharray', next);
    const level = pct >= 90 ? 'hot' : pct >= 70 ? 'warn' : 'ok';
    if (arc.dataset.level !== level) arc.dataset.level = level;
  };
  paint('tacArcCpu', 'tacCpu', c);
  paint('tacArcMem', 'tacMem', m);
  paint('tacArcDisk', 'tacDisk', k);
}
function setTactical(on) {
  const enabled = !!on;
  document.body.classList.toggle('tactical', enabled);
  savePrefs({ tactical: enabled });
  if (enabled && tacLoad) paintTacticalArcs(tacLoad.cpu, tacLoad.mem, tacLoad.disk);
  return enabled;
}

/* Pass 20: stage scene + orb skin controls. Both write a body attribute,
   persist locally, and leave the Pass 8 orb geometry and washes untouched. */
function setScene(id, opts = {}) {
  const o = opts || {};
  const want = SCENE_BY_ID[id] ? id : 'bridge';
  stageScene = want;
  document.body.dataset.scene = want;
  const meta = document.getElementById('sceneMeta');
  if (meta) meta.textContent = SCENE_BY_ID[want].label;
  if (o.persist !== false) savePrefs({ scene: want });
  return want;
}
function cycleScene(step = 1) {
  const i = Math.max(0, SCENES.findIndex(s => s.id === stageScene));
  return setScene(SCENES[(i + step + SCENES.length) % SCENES.length].id);
}

function setSkin(id, opts = {}) {
  const o = opts || {};
  const want = SKIN_BY_ID[id] ? id : 'standard';
  skin = want;
  document.body.dataset.skin = want;
  if (o.persist !== false) savePrefs({ skin: want });
  if (!o.deferColor) {
    const base = (state && state.color) || '#5ff2ff';
    applyColor(base, !!o.immediate);
  }
  return want;
}
function cycleSkin(step = 1) {
  const i = Math.max(0, SKINS.findIndex(s => s.id === skin));
  return setSkin(SKINS[(i + step + SKINS.length) % SKINS.length].id);
}

/* Pass 20: memory constellation stage. Facts and pending reminders become
   linked nodes on a root-level decorative layer; the layer itself is
   aria-hidden, so the toggle announces through toast/notice instead. */
let memMapOn = false;
let memMapData = { facts: [], pending: [] };

function memMapHash(str) {
  let h = 2166136261;
  const s = String(str || '');
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return ((h >>> 0) % 10000) / 10000;
}

function paintMemMap() {
  const stage = document.getElementById('memMap');
  if (!stage) return;
  const nodesEl = stage.querySelector('.memmap-nodes');
  const linksEl = stage.querySelector('.memmap-links');
  const countEl = document.getElementById('memMapCount');
  if (!nodesEl || !linksEl) return;
  const facts = (memMapData.facts || [])
    .filter(f => Array.isArray(f) && !String(f[0]).startsWith('session:'))
    .slice(0, 12);
  const pending = (memMapData.pending || []).slice(0, 4);
  const entries = facts.map(f => ({ kind: 'fact', label: String(f[0] || ''), seed: 'f:' + f[0] }))
    .concat(pending.map((r, i) => ({ kind: 'reminder', label: String((r && r.text) || ''),
      seed: 'r:' + ((r && r.id) != null ? r.id : i) })))
    .filter(e => e.label);
  const vw = window.innerWidth || 1280;
  const vh = window.innerHeight || 720;
  let cx = 50, cy = 37;
  const orbEl = document.getElementById('orb');
  if (orbEl) {
    const r = orbEl.getBoundingClientRect();
    if (r.width && r.height) {
      cx = ((r.left + r.width / 2) / vw) * 100;
      cy = ((r.top + r.height / 2) / vh) * 100;
    }
  }
  const rxPx = Math.min(vw * 0.37, 520);
  const ryPx = Math.min(vh * 0.35, 360);
  /* Labels are hidden at <=700px (dot only); wider screens keep a label + dot
     chip inside the viewport (max label 120px + dot + padding ~= 143px). */
  const edgePad = vw <= 700 ? 14 : 82;
  const n = entries.length;
  const pts = entries.map((e, i) => {
    const jitter = (memMapHash(e.seed) - 0.5) * 0.42;
    const ang = -Math.PI / 2 + (i / Math.max(1, n)) * Math.PI * 2 + jitter;
    const spread = 0.82 + memMapHash(e.seed + ':r') * 0.3;
    let xPx = (cx / 100) * vw + Math.cos(ang) * rxPx * spread;
    let yPx = (cy / 100) * vh + Math.sin(ang) * ryPx * spread;
    const minY = Math.max(84, vh * 0.11);
    const maxY = vh - Math.max(72, vh * 0.1);
    xPx = Math.max(edgePad, Math.min(vw - edgePad, xPx));
    yPx = Math.max(minY, Math.min(maxY, yPx));
    return Object.assign({}, e, { x: (xPx / vw) * 100, y: (yPx / vh) * 100 });
  });
  nodesEl.replaceChildren();
  linksEl.replaceChildren();
  const NS = 'http://www.w3.org/2000/svg';
  if (n > 1) {
    const guide = document.createElementNS(NS, 'ellipse');
    guide.setAttribute('class', 'memmap-orbit');
    guide.setAttribute('cx', '50');
    guide.setAttribute('cy', cy.toFixed(2));
    guide.setAttribute('rx', ((rxPx / vw) * 100).toFixed(2));
    guide.setAttribute('ry', ((ryPx / vh) * 100).toFixed(2));
    linksEl.appendChild(guide);
  }
  pts.forEach((p, i) => {
    const q = pts[(i + 1) % n];
    if (n > 1) {
      const ln = document.createElementNS(NS, 'line');
      ln.setAttribute('class', 'memmap-link');
      ln.setAttribute('x1', p.x.toFixed(2));
      ln.setAttribute('y1', p.y.toFixed(2));
      ln.setAttribute('x2', q.x.toFixed(2));
      ln.setAttribute('y2', q.y.toFixed(2));
      linksEl.appendChild(ln);
    }
    const node = document.createElement('span');
    node.className = 'memmap-node';
    node.dataset.kind = p.kind;
    node.style.left = p.x.toFixed(2) + '%';
    node.style.top = p.y.toFixed(2) + '%';
    const b = document.createElement('b');
    b.textContent = p.label;
    node.appendChild(b);
    nodesEl.appendChild(node);
  });
  stage.dataset.empty = String(n === 0);
  if (countEl) countEl.textContent = String(n);
  const unitEl = document.getElementById('memMapUnit');
  if (unitEl) unitEl.textContent = n === 1 ? 'NODE' : 'NODES';
  placeMemMapTag();
}

/* Keep the node-count tag clear of the caption block: the caption's height
   changes with breakpoints and tagline length, so measure its bottom edge
   rather than relying on a fixed orb offset (the CSS fallback covers it if
   the caption is hidden or not laid out yet). */
function placeMemMapTag() {
  const stage = document.getElementById('memMap');
  if (!stage) return;
  const cap = document.querySelector('.orbit-caption');
  const cr = cap ? cap.getBoundingClientRect() : null;
  if (cr && cr.height > 0) stage.style.setProperty('--memtag-top', Math.round(cr.bottom + 10) + 'px');
  else stage.style.removeProperty('--memtag-top');
}

async function refreshMemMap(force) {
  if (!memMapOn && !force) return;
  const d = await fetchJson('/api/memory', {}, 6000).catch(() => null);
  if (!d) return;
  memMapData = { facts: d.facts || [], pending: d.pending || [] };
  paintMemMap();
}

function setConstellation(on, opts = {}) {
  const o = opts || {};
  memMapOn = !!on;
  document.body.classList.toggle('memmap-on', memMapOn);
  if (o.persist !== false) savePrefs({ memmap: memMapOn });
  if (memMapOn) {
    if (memCache && ((memCache.facts || []).length || (memCache.pending || []).length)) {
      memMapData = { facts: memCache.facts || [], pending: memCache.pending || [] };
      paintMemMap();
    }
    refreshMemMap(true);
  }
  return memMapOn;
}

function runPaletteAction(id) {
  if (!id) return;
  logEvent('ACTION ' + String(id).toUpperCase(), 'cmd');
  /* Pass 15: palette actions file a COMMANDS notification; copy delegates to
     execSlash, which files its own so the center never shows a duplicate. */
  if (id !== 'copy') recordNotification('ACTION ' + String(id).toUpperCase(), 'cmd');
  if (id === 'dashboard') { setDashboard(true); return; }
  if (id === 'memory') { setMemory(true); return; }
  if (id === 'tools') { setTools(true); return; }
  if (id === 'logs') { setLogs(true, logBtn); return; }
  if (id === 'notify') { setNotify(true); return; }
  if (id === 'diagnostics') { openDiagnostics(); return; }
  if (id === 'sentinel') { setSentinel(!sentinelOn); return; }
  if (id === 'overlay') { overlayMaster(true); return; }
  if (id === 'focus') { setFocus(!document.body.classList.contains('focus-mode')); return; }
  if (id === 'voice') { setVoiceOnly(!voiceOnly); return; }
  if (id === 'crt') {
    const on = setCrt(!document.body.classList.contains('crt'));
    logEvent(on ? 'CRT ON' : 'CRT OFF', 'sys');
    toast('sys', on ? 'CRT filter enabled' : 'CRT filter disabled');
    return;
  }
  if (id === 'cinema') {
    const on = setCinema(!document.body.classList.contains('cinema'));
    logEvent(on ? 'CINEMA ON' : 'CINEMA OFF', 'sys');
    toast('sys', on ? 'Cinema stage engaged' : 'Cinema stage released');
    return;
  }
  if (id === 'tactical') {
    const on = setTactical(!document.body.classList.contains('tactical'));
    logEvent(on ? 'TACTICAL ON' : 'TACTICAL OFF', 'sys');
    toast('sys', on ? 'Tactical HUD engaged' : 'Tactical HUD released');
    return;
  }
  if (id === 'scene') {
    const next = cycleScene(1);
    logEvent('SCENE ' + SCENE_BY_ID[next].label, 'sys');
    toast('sys', 'Scene: ' + SCENE_BY_ID[next].label);
    return;
  }
  if (id === 'skin') {
    const next = cycleSkin(1);
    logEvent('SKIN ' + SKIN_BY_ID[next].label, 'sys');
    toast('sys', 'Skin: ' + SKIN_BY_ID[next].label);
    return;
  }
  if (id === 'constellation') {
    const on = setConstellation(!memMapOn);
    logEvent(on ? 'CONSTELLATION ON' : 'CONSTELLATION OFF', 'sys');
    toast('sys', on ? 'Memory constellation engaged' : 'Memory constellation released');
    return;
  }
  if (id === 'copy') { execSlash('/copy'); return; }
  if (id === 'export') { exportTranscript(); return; }
  if (id === 'audit') { export_audit(); return; }
  if (id === 'motion') { const m = document.getElementById('motion'); if (m) m.click(); return; }
  if (id === 'mute') { const s = document.getElementById('sound'); if (s) s.click(); return; }
}

/* ---- Session load: restore a saved session snapshot ---- */
async function loadSession(name) {
  const d = await fetchJson('/api/session/load', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name }),
  }, 6000).catch(() => null);
  if (d && d.snapshot) {
    const s = d.snapshot;
    if (Array.isArray(s.recent)) {
      recentCmds = s.recent.map(String);
      renderRecent();
    }
    /* Restore facts and reminders in parallel and wait for the writes before
       reporting success; a snapshot with nothing to restore resolves at once. */
    const restores = [];
    if (Array.isArray(s.facts)) {
      /* Snapshots never replay session rows; older snapshots may still carry them. */
      s.facts.filter(f => Array.isArray(f) && !String(f[0]).startsWith('session:')).forEach(f => {
        restores.push(fetchJson('/api/remember', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ key: f[0], value: f[1] }),
        }, 6000).then(r => !!(r && !r.error && r.stored !== false)).catch(() => false));
      });
    }
    if (Array.isArray(s.reminders)) {
      s.reminders.forEach(r => {
        const text = r && r.text != null ? String(r.text) : '';
        const due = r && r.due_at != null ? String(r.due_at) : '';
        if (!text || !due) return;
        /* Direct reminder write keeps the original due time and dedupes. */
        restores.push(fetchJson('/api/reminders', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ text, due_at: due }),
        }, 6000).then(x => !!(x && !x.error && (x.added || x.duplicate))).catch(() => false));
      });
    }
    const settled = await Promise.allSettled(restores);
    const failed = settled.filter(r => r.status === 'rejected' || r.value === false).length;
    refreshReminders();
    refreshDashboard();
    if (memDrawer && memDrawer.classList.contains('open')) renderMemory();
    logEvent('SESSION LOADED: ' + name);
    setPalette(false);
    if (failed) notice('SESSION LOADED (PARTIAL): ' + name, 'Session restored with ' + failed + ' item(s) skipped.');
    else notice('SESSION LOADED: ' + name, 'Session restored.');
  } else notice('SESSION LOAD FAILED - not found.', 'Session not found.');
}

/* ---- Load sessions list for palette ---- */
async function loadSessions() {
  const d = await fetchJson('/api/sessions', {}, 5000).catch(() => ({ sessions: [] }));
  window.__sessionCache = d.sessions || [];
}

/* ---- V17: AI/Brain Integration Depth ----
   Model switching, embedding provider toggle, tool approval UI ----
*/
let modelCache = [];
let currentModel = '';

async function list_models() {
  const d = await fetchJson('/api/models', {}, 5000).catch(() => ({ models: [], current: '' }));
  modelCache = d.models || [];
  currentModel = d.current || '';
}

async function switch_model(model) {
  const d = await fetchJson('/api/models/switch', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ model }),
  }, 8000).catch(() => null);
  if (d && d.switched) {
    currentModel = model;
    loadModels();
    logEvent('MODEL SWITCHED: ' + model);
    notice('MODEL: ' + model, 'Switched to ' + model);
  } else notice('MODEL SWITCH FAILED', 'Could not switch to ' + model);
}

async function set_embed_provider(kind, model) {
  const d = await fetchJson('/api/embed/set', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ kind, model }),
  }, 8000).catch(() => null);
  if (d && d.switched) {
    logEvent('EMBED: ' + kind + '/' + (model || 'default'));
    notice('EMBED: ' + kind, 'Embedding provider switched to ' + kind);
  } else notice('EMBED SWITCH FAILED', 'Could not switch embedding provider');
}

/* ---- Option B: Plugin / Extension System ----
   Plugin registry, custom slash commands, webhook outputs ----
*/
let pluginCache = [];
let webhookCache = [];

async function list_plugins() {
  const d = await fetchJson('/api/plugins', {}, 5000).catch(() => ({ plugins: [] }));
  pluginCache = d.plugins || [];
}

async function toggle_plugin(name, action) {
  const d = await fetchJson('/api/plugins', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, name }),
  }, 6000).catch(() => null);
  if (d && d.disabled !== undefined) {
    list_plugins();
    logEvent('PLUGIN ' + action.toUpperCase() + ': ' + name);
    notice('PLUGIN ' + action.toUpperCase(), name + ' ' + (d.disabled ? 'disabled' : 'enabled'));
  } else notice('PLUGIN ' + action.toUpperCase() + ' FAILED', 'Could not ' + action + ' ' + name);
}

async function custom_command(action, name, text) {
  const d = await fetchJson('/api/commands/custom', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, name, text }),
  }, 6000).catch(() => null);
  if (d && (d.added !== undefined || d.deleted !== undefined)) {
    loadMacros();
    logEvent('MACRO ' + action.toUpperCase() + ': ' + name);
    notice('MACRO ' + action.toUpperCase(), name + ' ' + (d.added ? 'added' : 'deleted'));
  } else notice('MACRO ' + action.toUpperCase() + ' FAILED', 'Could not ' + action + ' ' + name);
}

async function load_webhooks() {
  const d = await fetchJson('/api/webhooks', {}, 5000).catch(() => ({ webhooks: [] }));
  webhookCache = d.webhooks || [];
}

async function configure_webhook(action, url) {
  const d = await fetchJson('/api/webhooks', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, url }),
  }, 6000).catch(() => null);
  if (d && (d.set !== undefined || d.cleared !== undefined)) {
    load_webhooks();
    logEvent('WEBHOOK ' + action.toUpperCase() + ': ' + url);
    notice('WEBHOOK ' + action.toUpperCase(), url);
  } else notice('WEBHOOK ' + action.toUpperCase() + ' FAILED', 'Could not ' + action + ' webhook');
}

/* ---- Option D: Observability / Ops ----
   Job scheduler, audit export ----
*/
let jobCache = [];
let jobsKnown = false;      // true after the first /api/jobs fetch lands

async function get_jobs() {
  const d = await fetchJson('/api/jobs', {}, 5000).catch(() => ({ jobs: [] }));
  jobCache = d.jobs || [];
  jobsKnown = true;
  paintHealthCounts();
}

async function delete_job(id) {
  if (!confirm('Delete job #' + id + '?')) return;
  const d = await fetchJson('/api/jobs/' + id, { method: 'DELETE' }, 6000).catch(() => null);
  if (d && d.deleted) {
    await get_jobs();
    refreshDashboard();
    logEvent('JOB DELETED: #' + id);
    notice('JOB DELETED', 'Job #' + id + ' removed.');
  } else notice('JOB DELETE FAILED', 'Could not delete job #' + id);
}

async function export_audit() {
  const d = await fetchJson('/api/audit/export', {}, 10000).catch(() => null);
  if (!d || !d.audit) { notice('AUDIT EXPORT FAILED', 'Could not export audit log.'); return; }
  const entries = d.audit;
  if (!entries.length) { notice('AUDIT EMPTY', 'No audit entries to export.'); return; }
  const lines = entries.map(e => e.ts + ' | ' + e.actor + ' | ' + e.action + ' | ' + e.target + ' | ' + e.detail);
  const blob = new Blob([lines.join('\n')], { type: 'text/plain' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'jarvis-ultron-audit-' + new Date().toISOString().slice(0, 10) + '.txt';
  document.body.append(a);
  a.click();
  /* Pass 15: this used to be document.body.remove(a), which detached the
     whole <body> and blanked the HUD right after an audit export. */
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
  logEvent('AUDIT EXPORTED: ' + entries.length + ' entries');
  notice('AUDIT EXPORTED', entries.length + ' entries downloaded.');
}

/* ---- Option D: Audit log access ----
*/
async function add_audit_entry(actor, action, target, detail) {
  const d = await fetchJson('/api/audit/add', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ actor, action, target, detail }),
  }, 6000).catch(() => null);
  if (d) logEvent('AUDIT: ' + action + ' ' + target);
}

async function get_audit_log() {
  const d = await fetchJson('/api/audit/log', {}, 10000).catch(() => ({ audit: [] }));
  return d.audit || [];
}

/* ---- Option A: AI/Brain - pending tool approval ----
*/
async function get_pending() {
  const d = await fetchJson('/api/pending', {}, 5000).catch(() => ({ pending: null }));
  return d.pending || null;
}

async function approve_pending() {
  const d = await fetchJson('/api/pending/approve', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
  }, 8000).catch(() => null);
  if (d && d.reply) {
    logEvent('TOOL APPROVED');
    notice('TOOL APPROVED', d.reply);
    return d.reply;
  }
  notice('APPROVE FAILED', 'No pending tool to approve.');
}

async function deny_pending() {
  const d = await fetchJson('/api/pending/deny', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
  }, 8000).catch(() => null);
  if (d && d.reply) {
    logEvent('TOOL DENIED');
    notice('TOOL DENIED', d.reply);
    return d.reply;
  }
  notice('DENY FAILED', 'No pending tool to deny.');
}


/* ---- Update setPalette to also load V17 caches ---- */
function haptic(pattern = 'light') {
  if (!navigator.vibrate) return;
  if (pattern === 'light') navigator.vibrate(10);
  else if (pattern === 'medium') navigator.vibrate([10, 30, 10]);
  else if (pattern === 'heavy') navigator.vibrate([20, 40, 20]);
  else if (Array.isArray(pattern)) navigator.vibrate(pattern);
}

/* ---- Load all V17 caches on palette open ----
   (called from setPalette) ----
*/
async function loadV17Caches() {
  await Promise.all([
    list_models(),
    list_plugins(),
    load_webhooks(),
    get_jobs(),
  ]);
}

/* ---- Tool confirmation modal: required for dangerous tools ---- */
const toolConfirmOverlay = document.createElement('div');
toolConfirmOverlay.id = 'toolConfirmOverlay';
toolConfirmOverlay.className = 'modal-overlay';
toolConfirmOverlay.hidden = true;
toolConfirmOverlay.innerHTML = `
  <div class="modal" role="dialog" aria-modal="true" aria-labelledby="toolConfirmTitle">
    <div class="modal-head">
      <h3 id="toolConfirmTitle">CONFIRM TOOL EXECUTION</h3>
      <button type="button" class="modal-close" id="toolConfirmClose">CLOSE</button>
    </div>
    <div class="modal-body">
      <p class="tool-confirm-name" id="toolConfirmName"></p>
      <p class="tool-confirm-desc" id="toolConfirmDesc"></p>
      <p class="tool-confirm-risk" id="toolConfirmRisk"></p>
    </div>
    <div class="modal-foot">
      <button type="button" class="modal-btn" id="toolConfirmCancel">CANCEL</button>
      <button type="button" class="modal-btn modal-btn-danger" id="toolConfirmExecute">EXECUTE</button>
    </div>
  </div>
`;
document.body.append(toolConfirmOverlay);

let pendingTool = null;

function showToolConfirm(item) {
  pendingTool = item;
  const nameEl = document.getElementById('toolConfirmName');
  const descEl = document.getElementById('toolConfirmDesc');
  const riskEl = document.getElementById('toolConfirmRisk');
  if (nameEl) nameEl.textContent = item.title;
  if (descEl) descEl.textContent = item.desc;
  if (riskEl) {
    riskEl.textContent = 'RISK: ' + item.tag.toUpperCase();
    riskEl.className = 'tool-confirm-risk risk-' + item.tag;
  }
  toolConfirmOverlay.hidden = false;
  document.getElementById('toolConfirmExecute').focus({ preventScroll: true });
}

function hideToolConfirm() {
  toolConfirmOverlay.hidden = true;
  pendingTool = null;
}

const toolConfirmClose = document.getElementById('toolConfirmClose');
toolConfirmClose && (toolConfirmClose.onclick = hideToolConfirm);
const toolConfirmCancel = document.getElementById('toolConfirmCancel');
toolConfirmCancel && (toolConfirmCancel.onclick = hideToolConfirm);
const toolConfirmExecute = document.getElementById('toolConfirmExecute');
toolConfirmExecute && (toolConfirmExecute.onclick = () => {
  hideToolConfirm();
  if (pendingTool) {
    const input = document.getElementById('msg');
    if (input) input.value = pendingTool.text;
    sendChat();
    pendingTool = null;
  }
});
toolConfirmOverlay && toolConfirmOverlay.addEventListener('click', e => {
  if (e.target === toolConfirmOverlay) hideToolConfirm();
});

function setPalette(open) {
  if (!paletteOverlay || !paletteInput) return;
  if (open) { setDiag(false); setMemory(false); setLegend(false); setTools(false); setLogs(false); setDashboard(false); rememberOpener(paletteBtn || msgInput); }
  const was = paletteOverlay.classList.contains('open');
  if (open) {
    refreshMacros();
    refreshTools();
    loadSessions();
    loadV17Caches();
    playPaletteOpen();
    paletteOverlay.hidden = false;
    paletteOverlay.classList.add('open');
    if (paletteBtn) paletteBtn.setAttribute('aria-expanded', 'true');
    if (standbyPalette) standbyPalette.setAttribute('aria-expanded', 'true');
    paletteInput.setAttribute('aria-expanded', 'true');
    paletteInput.value = '';
    renderPalette('');
    paletteInput.focus({ preventScroll: true });
  } else if (was) {
    playPaletteClose();
    paletteOverlay.classList.remove('open');
    paletteOverlay.classList.remove('open');
    paletteOverlay.hidden = true;
    if (paletteBtn) paletteBtn.setAttribute('aria-expanded', 'false');
    if (standbyPalette) standbyPalette.setAttribute('aria-expanded', 'false');
    paletteInput.setAttribute('aria-expanded', 'false');
    paletteInput.removeAttribute('aria-activedescendant');
    if (paletteOverlay.contains(document.activeElement)) returnFocus();
    else drawerOpener = null;
  }
}

paletteBtn && (paletteBtn.onclick = () => setPalette(!paletteOverlay.classList.contains('open')));
paletteClose && (paletteClose.onclick = () => setPalette(false));
paletteOverlay && paletteOverlay.addEventListener('click', e => {
  if (e.target === paletteOverlay) setPalette(false);
});
paletteOverlay && paletteOverlay.addEventListener('keydown', e => {
  if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); setPalette(false); return; }
  if (e.key === 'Tab') {
    e.preventDefault();
    if (document.activeElement === paletteInput) paletteClose && paletteClose.focus();
    else paletteInput && paletteInput.focus();
  }
});
paletteInput && paletteInput.addEventListener('input', () => {
  palIdx = 0;
  renderPalette(paletteInput.value);
});
paletteInput && paletteInput.addEventListener('keydown', e => {
  if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); setPalette(false); return; }
  if (e.key === 'ArrowDown') { e.preventDefault(); movePalette(1); return; }
  if (e.key === 'ArrowUp') { e.preventDefault(); movePalette(-1); return; }
  if (e.key === 'Enter' && !e.isComposing) {
    e.preventDefault();
    execPaletteItem(palItems[palIdx]);
  }
});
paletteList && paletteList.addEventListener('click', e => {
  const opt = e.target.closest('.pal-opt');
  if (!opt) return;
  const idx = Number(opt.dataset.idx);
  if (Number.isInteger(idx) && palItems[idx]) {
    haptic('light');
    execPaletteItem(palItems[idx]);
  }
});

/* ---- Quick-action chips: one-tap command surface ---- */
const chipStatus = document.getElementById('chipStatus');
const chipScan = document.getElementById('chipScan');
const chipClear = document.getElementById('chipClear');
const chipPersona = document.getElementById('chipPersona');
const chipMute = document.getElementById('chipMute');
const chipMotion = document.getElementById('chipMotion');
const chipCrt = document.getElementById('chipCrt');
const chipPalette = document.getElementById('chipPalette');

async function quickAction(name) {
  logEvent('CHIP ' + name.toUpperCase(), 'cmd');
  /* Pass 15: chips that do not funnel through execSlash file a COMMANDS
     notification of their own; the three delegated ones are covered there. */
  if (!['status', 'scan', 'clear'].includes(name)) recordNotification('CHIP ' + String(name).toUpperCase(), 'cmd');
  playToggle();
  if (name === 'status') {
    toast('sys', 'Fetching system status…');
    execSlash('/status');
    return;
  }
  if (name === 'scan') {
    toast('sys', 'Running system scan…');
    execSlash('/scan');
    return;
  }
  if (name === 'clear') {
    toast('sys', 'Clearing transcript');
    execSlash('/clear');
    return;
  }
  if (name === 'persona') {
    const modes = ['jarvis', 'friday', 'ultron'];
    const cur = document.querySelector('.mode-btn.active');
    const curMode = cur ? cur.dataset.mode : 'jarvis';
    const next = modes[(modes.indexOf(curMode) + 1) % modes.length];
    const btn = document.querySelector('.mode-btn[data-mode="' + next + '"]');
    if (btn && !btn.classList.contains('active')) btn.click();
    toast('sys', 'Persona switched to ' + next.toUpperCase());
    return;
  }
  if (name === 'mute') { const s = document.getElementById('sound'); if (s) { s.click(); toast('sys', 'Voice ' + (s.getAttribute('aria-pressed') === 'false' ? 'OFF' : 'ON')); } return; }
  if (name === 'motion') { const m = document.getElementById('motion'); if (m) { m.click(); toast('sys', 'Motion ' + (m.getAttribute('aria-pressed') === 'false' ? 'PAUSED' : 'ACTIVE')); } return; }
  if (name === 'crt') {
    const on = setCrt(!document.body.classList.contains('crt'));
    logEvent(on ? 'CRT ON' : 'CRT OFF', 'sys');
    toast('sys', on ? 'CRT filter enabled' : 'CRT filter disabled');
    return;
  }
  if (name === 'palette') {
    const wasOpen = paletteOverlay.classList.contains('open');
    setPalette(!wasOpen);
    const chip = document.getElementById('chipPalette');
    if (chip) chip.setAttribute('aria-pressed', String(!wasOpen));
    return;
  }
  if (name === 'audit') {
    toast('sys', 'Exporting audit log…');
    export_audit();
    return;
  }
}

chipStatus && (chipStatus.onclick = () => { haptic('light'); quickAction('status'); });
chipScan && (chipScan.onclick = () => { haptic('light'); quickAction('scan'); });
chipClear && (chipClear.onclick = () => { haptic('light'); quickAction('clear'); });
chipPersona && (chipPersona.onclick = () => { haptic('light'); quickAction('persona'); });
chipMute && (chipMute.onclick = () => { haptic('light'); quickAction('mute'); });
chipMotion && (chipMotion.onclick = () => { haptic('light'); quickAction('motion'); });
chipCrt && (chipCrt.onclick = () => { haptic('light'); quickAction('crt'); });
chipPalette && (chipPalette.onclick = () => { haptic('light'); quickAction('palette'); });
chipAudit && (chipAudit.onclick = () => { haptic('light'); quickAction('audit'); });

/* Clipboard with a legacy fallback for non-secure origins / denied permission. */
async function copyText(text) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch (e) { /* fall through to the execCommand path */ }
  try {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.append(ta);
    ta.select();
    const ok = document.execCommand('copy');
    ta.remove();
    return ok;
  } catch (e) { return false; }
}

async function memoryCount() {
  const d = await fetchJson('/api/memory', {}, 5000).catch(() => null);
  return d ? (d.facts || []).length : 0;
}

/* Recent directives: the last four things sent, one click to run again. */
function renderRecent() {
  if (!recentList) return;
  const wrap = recentList.closest('.recent-wrap');
  if (wrap) wrap.hidden = recentCmds.length === 0;
  /* Rebuilding the list must not drop keyboard focus onto <body>. */
  const active = document.activeElement;
  const keep = active && active.closest && active.closest('#recentList') ? active.textContent : '';
  recentList.replaceChildren();
  recentCmds.slice(-4).forEach(text => {
    const li = document.createElement('li');
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.textContent = text;
    btn.title = 'Run again: ' + text;
    btn.onclick = () => {
      const input = document.getElementById('msg');
      if (!input || chatBusy) return;
      input.value = text;
      sendChat();
    };
    li.append(btn);
    recentList.append(li);
  });
  if (keep) {
    const again = [...recentList.querySelectorAll('button')].find(b => b.textContent === keep);
    (again || recentList.querySelector('button') || { focus() {} }).focus();
  }
}
function pushRecent(text) {
  const t = String(text || '').trim();
  if (!t) return;
  recentCmds = recentCmds.filter(x => x !== t);
  recentCmds.push(t);
  if (recentCmds.length > 4) recentCmds.shift();
  renderRecent();
}

/* Keyboard: 1/2/3 switch persona, "/" jumps to the command line,
   M/F/T/V/? open the store, focus, tools, voice capture and the legend,
   H toggles the overlay channels, Esc closes overlays. */
const PERSONA_ORDER = ['jarvis', 'friday', 'ultron'];
function closeOverlays() {
  /* Detail drawers close first: their opener may live inside the dashboard,
     which must still be visible when focus is handed back. */
  closeServiceDrawer();
  closeAgentDrawer();
  closeWorkflowDrawer();
  setMemory(false);
  setLegend(false);
  setTools(false);
  setLogs(false);
  setPalette(false);
  setNotify(false);
  setDashboard(false);
  setDiag(false);
  /* Escape also aborts a live microphone turn instead of making the user hunt
     for the MIC button to stop a 120 s capture. */
  if (micBusy) listenOnce();
}
/* Ctrl/⌘+K toggles the command palette from anywhere, including inputs. */
document.addEventListener('keydown', e => {
  if (!(e.ctrlKey || e.metaKey) || e.altKey || e.repeat) return;
  if (e.key !== 'k' && e.key !== 'K') return;
  if (e.isComposing) return;
  e.preventDefault();
  setPalette(!paletteOverlay.classList.contains('open'));
});
document.addEventListener('keydown', e => {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === 'Escape') { closeOverlays(); return; }
  const t = e.target;
  if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return;
  /* An open drawer or legend owns its keys; only Escape exits it. */
  if (t && t.closest && t.closest('.mem-drawer,.keys-overlay')) return;
  /* Pass 12: the diagnostic matrix is modal — it swallows stage shortcuts. */
  if (diagOverlay && diagOverlay.classList.contains('open')) return;
  if (e.repeat) return;
  /* Pass 15: a user-bound key overrides a built-in shortcut of the same key.
     Pass 20: a single-letter bind owns the unshifted key only, so Shift+S
     and Shift+M stay available to the built-in stage shortcuts. */
  const bindKey = normalizeBindKey(e.key);
  const shiftReserved = e.shiftKey && (bindKey === 's' || bindKey === 'm');
  if (bindKey && customBinds[bindKey] && !shiftReserved) {
    e.preventDefault();
    if (runCustomBind(bindKey)) return;
  }
  const idx = ['1', '2', '3'].indexOf(e.key);
  if (idx >= 0) {
    const btn = document.querySelector('.mode-btn[data-mode="' + PERSONA_ORDER[idx] + '"]');
    if (btn && !btn.classList.contains('active')) btn.click();
  } else if (e.key === '/') {
    e.preventDefault();
    if (voiceOnly) setVoiceOnly(false);
    document.getElementById('msg').focus();
  } else if (e.key === 'c' || e.key === 'C') {
    /* Pass 16: C flips the stage between the voice dock and the command line. */
    e.preventDefault();
    setVoiceOnly(!voiceOnly);
  } else if (e.key === 'm' || e.key === 'M') {
    if (e.shiftKey) {
      /* Pass 20: Shift+M toggles the memory constellation stage. */
      const on = setConstellation(!memMapOn);
      logEvent(on ? 'CONSTELLATION ON' : 'CONSTELLATION OFF', 'sys');
      announce(on ? 'Memory constellation on' : 'Memory constellation off');
    } else {
      setMemory(!memDrawer.classList.contains('open'));
    }
  } else if (e.key === 's' || e.key === 'S') {
    /* Pass 20: S cycles the stage scene, Shift+S the orb skin. */
    if (e.shiftKey) {
      const next = cycleSkin(1);
      logEvent('SKIN ' + SKIN_BY_ID[next].label, 'sys');
      announce('Skin ' + SKIN_BY_ID[next].label);
    } else {
      const next = cycleScene(1);
      logEvent('SCENE ' + SCENE_BY_ID[next].label, 'sys');
      announce('Scene ' + SCENE_BY_ID[next].label);
    }
  } else if (e.key === 'f' || e.key === 'F') {
    setFocus(!document.body.classList.contains('focus-mode'));
  } else if (e.key === 'x' || e.key === 'X') {
    const on = setCinema(!document.body.classList.contains('cinema'));
    logEvent(on ? 'CINEMA ON' : 'CINEMA OFF', 'sys');
  } else if (e.key === 'g' || e.key === 'G') {
    /* Pass 19: G flips the tactical HUD stage. */
    const on = setTactical(!document.body.classList.contains('tactical'));
    logEvent(on ? 'TACTICAL ON' : 'TACTICAL OFF', 'sys');
  } else if (e.key === 't' || e.key === 'T') {
    setTools(!toolsDrawer.classList.contains('open'));
  } else if (e.key === 'l' || e.key === 'L') {
    setLogs(!logDrawer.classList.contains('open'));
  } else if (e.key === 'n' || e.key === 'N') {
    setNotify(!notifyDrawer.classList.contains('open'));
  } else if (e.key === 'v' || e.key === 'V') {
    e.preventDefault();
    const mic = document.getElementById('mic');
    if (mic) mic.click();
  } else if (e.key === 'd' || e.key === 'D') {
    toggleDiagnostics();
  } else if (e.key === 'h' || e.key === 'H') {
    overlayMaster(true);
  } else if (e.key === 'o' || e.key === 'O') {
    if (dashGrid) setDashboard(dashGrid.hasAttribute('hidden'));
  } else if (e.key === '?') {
    setLegend(!keysOverlay.classList.contains('open'));
  }
});

function resize() {
  if (logDrawer && logDrawer.classList.contains('open')) sizeLogDrawer();
  const size = canvas.clientWidth || 140;
  renderer.setSize(size, size, false);
  composer.setSize(size, size);
  camera.aspect = 1;
  camera.updateProjectionMatrix();
  composer.render();
  if (memMapOn) paintMemMap();
}
window.addEventListener('resize', resize);
if (window.ResizeObserver) new ResizeObserver(resize).observe(canvas);

let pxTarget = 0, pyTarget = 0, pxNow = 0, pyNow = 0;
window.addEventListener('pointermove', (e) => {
  /* Never move the hit targets under the user's cursor. */
  if (e.target.closest && (e.target.closest('main, aside, header, button, input') || e.target.closest('.mem-drawer'))) {
    holoX = 0; holoY = 0; pxTarget = 0; pyTarget = 0;
    return;
  }
  holoX = (0.5 - e.clientX / window.innerWidth) * 5;
  holoY = (e.clientY / window.innerHeight - 0.5) * 4;
  /* Depth parallax for the radar dial and star charts: -1..1 across the stage. */
  pxTarget = (e.clientX / window.innerWidth - 0.5) * 2;
  pyTarget = (e.clientY / window.innerHeight - 0.5) * 2;
});

motionQuery.addEventListener('change', (e) => {
  reduceMotion = e.matches;
  motionPaused = e.matches;
  syncMotionButton();
  document.body.classList.toggle('motion-allowed', !motionOff());
  if (motionOff() && bgMount) bgMount.setSpeed(0);
  if (!motionOff()) animate();
  else { pulsePhase = 0; pulse.scale.setScalar(1); pulseMat.opacity = 0; calmMeters(); composer.render(); }
});

/* VU meter: canvas 2D cannot resolve CSS custom properties, so the palette is
   written as concrete hexes (same values as --color-ultron/friday and the live
   accent). Canvas + context are cached and the idle clear only runs once. */
let vuCanvasEl = null;
let vuCtx = null;
let vuNeedsClear = false;
function paintVuMeter(active, data) {
  if (!vuCanvasEl || !vuCanvasEl.isConnected) {
    vuCanvasEl = document.getElementById('vuMeter');
    vuCtx = null;
  }
  if (!vuCanvasEl || !vuCanvasEl.getContext) return;
  if (!vuCtx) {
    try { vuCtx = vuCanvasEl.getContext('2d'); } catch (e) { vuCtx = null; }
  }
  if (!vuCtx) return;
  const w = vuCanvasEl.width;
  const h = vuCanvasEl.height;
  if (!active) {
    if (vuNeedsClear) { vuCtx.clearRect(0, 0, w, h); vuNeedsClear = false; }
    return;
  }
  vuCtx.clearRect(0, 0, w, h);
  const barCount = 16;
  const barW = w / barCount;
  const accent = color || '#5ff2ff';
  for (let i = 0; i < barCount; i++) {
    const v = data[Math.floor(i * data.length / barCount)] / 255;
    const barH = Math.max(2, v * h);
    const x = i * barW + 2;
    const y = h - barH;
    vuCtx.fillStyle = v > 0.7 ? '#ff453a' : v > 0.4 ? '#ffb545' : accent;
    vuCtx.fillRect(x, y, barW - 4, barH);
  }
  vuNeedsClear = true;
}

let animating = false;
let lastTilt = '';
let waveIdle = false;
function animate() {
  if (motionOff() || animating) return;
  animating = true;
  requestAnimationFrame(function frame() {
    if (motionOff()) { animating = false; return; }
    requestAnimationFrame(frame);
    if (holo) {
      const tilt = holoX.toFixed(2) + 'deg|' + holoY.toFixed(2) + 'deg';
      if (tilt !== lastTilt) {
        lastTilt = tilt;
        holo.style.setProperty('--tiltY', holoX.toFixed(2) + 'deg');
        holo.style.setProperty('--tiltX', holoY.toFixed(2) + 'deg');
      }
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
    /* Inclined light-trail orbits sweep around the nucleus in their own planes. */
    orbitA.rotation.z += ringSpin * fx.orbitSpeed;
    orbitB.rotation.z -= ringSpin * fx.orbitSpeed * 0.8;
    orbitC.rotation.z += ringSpin * fx.orbitSpeed * 0.55;
    /* Containment cage tumbles on its own axis; the telemetry band counter-spins. */
    cage.rotation.y += ringSpin * 1.6;
    cage.rotation.x = Math.sin(t * 0.33) * 0.34;
    teleRing.rotation.z -= ringSpin * 1.15;
    /* Outer bezel creeps against the instrument ring; brightness breathes slowly. */
    bezel.rotation.z -= ringSpin * fx.bezelSpeed;
    bezelMat.opacity = bezelBase + 0.06 * Math.sin(t * 0.8);
    /* Ripple ring expands out of the core while listening or speaking. */
    const pulsing = activity === 'listening' || activity === 'speaking';
    pulsePhase = pulsing ? (pulsePhase + 0.014) % 1 : 0;
    pulse.scale.setScalar(0.94 + pulsePhase * 0.54);
    pulseMat.opacity = pulsing ? 0.5 * (1 - pulsePhase) * (1 - pulsePhase) : 0;
    starsFar.rotation.z += 0.00022;
    starsNear.rotation.z -= 0.0004;
    starsNear.material.opacity = 0.32 + 0.08 * Math.sin(t * 0.9);
    if (activity === 'thinking') scan.rotation.z -= 0.07;
    /* Real frame-rate readout in the corner instrument strip (updates twice a second). */
    fpsFrames++;
    const now = performance.now();
    if (now - fpsLast >= 500) {
      const fpsNow = Math.round(fpsFrames * 1000 / (now - fpsLast));
      if (fpsEl) fpsEl.textContent = String(fpsNow);
      pushTrend('fps', fpsNow);
      fpsFrames = 0;
      fpsLast = now;
    }
    if (audioActive && analyser) {
      waveIdle = false;
      /* FFT bins, waveform bars and the VU canvas run at ~30Hz on every other
         frame; the smoothed energy still follows on every frame. */
      if ((audioFrame++ & 1) === 0) {
        analyser.getByteFrequencyData(freqData);
        /* Bass energy drives a restrained core pulse and halo flare. */
        let low = 0;
        const bins = Math.min(10, freqData.length);
        for (let i = 0; i < bins; i++) low += freqData[i];
        voiceTargetEnergy = Math.min(1, low / (bins * 255) * 1.15);
        waveBars.forEach((bar, i) => {
          const v = freqData[Math.floor(i * freqData.length / waveBars.length)] / 255;
          setMeterScale(bar, (0.4 + v * 5).toFixed(2));
        });
        /* VU meter canvas: draw voice level bars. */
        paintVuMeter(true, freqData);
      }
      voiceEnergy += (voiceTargetEnergy - voiceEnergy) * 0.18;
    } else {
      audioFrame = 0;
      voiceTargetEnergy = 0;
      voiceEnergy += (0 - voiceEnergy) * 0.1;
      if (!waveIdle) {
        waveIdle = true;
        waveBars.forEach(bar => setMeterScale(bar, '0.60'));
      }
      paintVuMeter(false);
    }
    cloudUniforms.uVoice.value = voiceEnergy;
    vuBars.forEach((bar, i) => {
      const lift = 0.12 + voiceEnergy * (0.55 + 0.32 * Math.sin(t * 3.2 + i * 0.85));
      setMeterScale(bar, Math.max(0.1, Math.min(1, lift)).toFixed(2));
    });
    haloMat.opacity = haloBase + voiceEnergy * 0.1 + 0.025 * Math.sin(t * 1.5);
    halo.scale.setScalar(2.75 + 0.12 * Math.sin(t * 1.2) + voiceEnergy * 0.16);
    ringMat.opacity = ringBase + voiceEnergy * 0.08;
    glintMat.opacity = glintBase + voiceEnergy * 0.34 + 0.04 * Math.sin(t * 1.1);
    glint.scale.set(2.35 + voiceEnergy * 0.3, 0.5 + voiceEnergy * 0.06, 1);
    spikeMat.opacity = glintBase * 0.5 + voiceEnergy * 0.3 + 0.03 * Math.sin(t * 1.1);
    spike.scale.set(1.5 + voiceEnergy * 0.22, 0.26 + voiceEnergy * 0.05, 1);
    beaconAMat.opacity = 0.62 + 0.24 * Math.sin(t * 2.3) + voiceEnergy * 0.25;
    beaconBMat.opacity = 0.52 + 0.22 * Math.sin(t * 2.7 + 1.4) + voiceEnergy * 0.22;
    beaconCMat.opacity = 0.44 + 0.2 * Math.sin(t * 3.1 + 2.2) + voiceEnergy * 0.2;
    cageMat.opacity = cageBase + voiceEnergy * 0.26 + 0.04 * Math.sin(t * 2.1);
    teleMat.opacity = teleBase + (activity === 'thinking' ? 0.26 : 0) + voiceEnergy * 0.14
      + 0.03 * Math.sin(t * 1.3);
    /* Smoothed pointer depth drives the radar and star-chart parallax. */
    pxNow += (pxTarget - pxNow) * 0.05;
    pyNow += (pyTarget - pyNow) * 0.05;
    const pxStr = pxNow.toFixed(3);
    if (pxStr !== lastPxStr) { lastPxStr = pxStr; rootStyle.setProperty('--px', pxStr); }
    const pyStr = pyNow.toFixed(3);
    if (pyStr !== lastPyStr) { lastPyStr = pyStr; rootStyle.setProperty('--py', pyStr); }
    /* Root-level voice energy drives the status-island signal meter. */
    const voiceStr = (0.34 + voiceEnergy * 0.66).toFixed(3);
    if (voiceStr !== lastVoiceStr) { lastVoiceStr = voiceStr; rootStyle.setProperty('--voice', voiceStr); }
    /* Pass 12: island meter bars ride the same activity/voice energy in real time. */
    if (siMeter && siBars.length) {
      if (!siMeter.classList.contains('si-live')) siMeter.classList.add('si-live');
      const speed = activity === 'idle' ? 1.5 : activity === 'thinking' ? 5.2 : 4.4;
      siBars.forEach((bar, i) => {
        const swing = 0.5 + 0.5 * Math.sin(t * speed + i * 1.07);
        let h;
        if (activity === 'speaking') h = (0.34 + voiceEnergy * 0.5) * (0.55 + 0.45 * swing) + voiceEnergy * 0.22;
        else if (activity === 'thinking') h = (0.44 + 0.2 * Math.sin(t * 4.6)) * (0.55 + 0.45 * swing);
        else if (activity === 'listening') h = (0.34 + 0.2 * Math.abs(Math.sin(t * 3.8)) + voiceEnergy * 0.2) * (0.55 + 0.45 * swing);
        else h = 0.22 + 0.3 * swing;
        setMeterScale(bar, Math.max(0.16, Math.min(1, h)).toFixed(2));
      });
    }
    /* The voice-core callout reports the same energy instead of a fixed number. */
    const outPct = Math.round((0.34 + voiceEnergy * 0.66) * 100);
    if (coOut && outPct !== lastOutPct) {
      lastOutPct = outPct;
      coOut.textContent = 'OUTPUT ' + outPct + '%';
    }
    /* The floor light pool breathes with voice energy. */
    if (stageFloor && voiceStr !== lastFloorVoiceStr) {
      lastFloorVoiceStr = voiceStr;
      stageFloor.style.setProperty('--voice', voiceStr);
    }
    composer.render();
  });
}

/* ---- Sound design: procedural UI audio via Web Audio API (no new deps) ----
   Sounds respect the MUTE/sound button and MOTION pause. AudioContext is
   created lazily on first user gesture (browsers require it). ---- */
let soundCtx = null;
let soundGain = null;
let soundEnabled = true;

/* Pass 15: interface preferences (mute, paused motion, CRT filter) persist
   locally so a reload keeps the operator's chosen setup. Only the field being
   changed is written, so an OS reduce-motion match never gets persisted. */
const PREFS_KEY = 'jarvis.prefs.v1';
function readPrefs() {
  try { return JSON.parse(localStorage.getItem(PREFS_KEY) || '{}') || {}; } catch (e) { return {}; }
}
function savePrefs(patch) {
  try {
    const next = Object.assign({}, readPrefs(), patch || {});
    localStorage.setItem(PREFS_KEY, JSON.stringify(next));
  } catch (e) { /* storage unavailable: session-only */ }
}
function applyPrefs() {
  const p = readPrefs() || {};
  /* Pass 16: voice-first is the default stage; an explicit false restores
     the command line on boot. */
  setVoiceOnly(p.voiceOnly !== false, { persist: false, silent: true });
  const muted = !!p.mute;
  speakEnabled = !muted;
  soundEnabled = !muted;
  const sb = document.getElementById('sound');
  if (sb) {
    sb.setAttribute('aria-pressed', String(!muted));
    sb.setAttribute('aria-label', muted ? 'MUTE - voice output off' : 'VOL - voice output on');
    sb.textContent = muted ? 'MUTE' : 'VOL';
  }
  /* Pass 15: keep the MUTE chip in step with the sound button on every boot
     (it used to have no aria-pressed until first clicked). */
  const mc = document.getElementById('chipMute');
  if (mc) mc.setAttribute('aria-pressed', String(!muted));
  if (p.motionPaused) motionPaused = true;
  document.body.classList.toggle('crt', !!p.crt);
  const cc = document.getElementById('chipCrt');
  if (cc) cc.setAttribute('aria-pressed', String(!!p.crt));
  /* Pass 18: cinema stage persists across reloads like CRT. */
  document.body.classList.toggle('cinema', !!p.cinema);
  const cb = document.getElementById('cineBtn');
  if (cb) cb.setAttribute('aria-pressed', String(!!p.cinema));
  /* Pass 19: tactical HUD stage persists across reloads too. */
  document.body.classList.toggle('tactical', !!p.tactical);
  /* Pass 20: stage scene, orb skin and memory constellation persist. */
  setScene(SCENE_BY_ID[p.scene] ? p.scene : 'bridge', { persist: false });
  setSkin(SKIN_BY_ID[p.skin] ? p.skin : 'standard', { persist: false, immediate: true });
  setConstellation(!!p.memmap, { persist: false });
}

function ensureAudio() {
  if (soundCtx) return soundCtx;
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return null;
  soundCtx = new Ctx();
  soundGain = soundCtx.createGain();
  soundGain.gain.value = 0.15;
  soundGain.connect(soundCtx.destination);
  return soundCtx;
}

function tone(freq, dur, type = 'sine', vol = 0.1, when = 0) {
  const ctx = ensureAudio();
  if (!ctx) return;
  const t = when ? ctx.currentTime + when : ctx.currentTime;
  const o = ctx.createOscillator();
  const g = ctx.createGain();
  o.type = type;
  o.frequency.setValueAtTime(freq, t);
  g.gain.setValueAtTime(vol, t);
  g.gain.exponentialRampToValueAtTime(0.001, t + dur);
  o.connect(g);
  g.connect(soundGain);
  o.start(t);
  o.stop(t + dur);
}

function playClick() {
  if (!soundEnabled || motionOff()) return;
  tone(800, 0.05, 'square', 0.08);
}

function playToggle() {
  if (!soundEnabled || motionOff()) return;
  tone(600, 0.06, 'square', 0.1);
  setTimeout(() => tone(900, 0.06, 'square', 0.1), 60);
}

function playPaletteOpen() {
  if (!soundEnabled || motionOff()) return;
  tone(400, 0.1, 'sine', 0.1);
  setTimeout(() => tone(600, 0.1, 'sine', 0.1), 80);
  setTimeout(() => tone(800, 0.15, 'sine', 0.15), 160);
}

function playPaletteClose() {
  if (!soundEnabled || motionOff()) return;
  tone(800, 0.1, 'sine', 0.1);
  setTimeout(() => tone(600, 0.1, 'sine', 0.1), 80);
  setTimeout(() => tone(400, 0.15, 'sine', 0.15), 160);
}

function playNotify() {
  if (!soundEnabled || motionOff()) return;
  tone(1000, 0.1, 'sine', 0.1);
  setTimeout(() => tone(1200, 0.1, 'sine', 0.1), 100);
}

function playError() {
  if (!soundEnabled || motionOff()) return;
  tone(150, 0.2, 'sawtooth', 0.15);
  setTimeout(() => tone(100, 0.3, 'sawtooth', 0.15), 220);
}

function playSuccess() {
  if (!soundEnabled || motionOff()) return;
  tone(500, 0.1, 'sine', 0.1);
  setTimeout(() => tone(700, 0.1, 'sine', 0.1), 80);
  setTimeout(() => tone(1000, 0.2, 'sine', 0.15), 160);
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

function uptimeText() {
  const up = Math.max(0, Math.floor((Date.now() - sessionStart) / 1000));
  const p = n => String(n).padStart(2, '0');
  const hh = Math.floor(up / 3600);
  return (hh ? p(hh) + ':' : '') + p(Math.floor(up / 60) % 60) + ':' + p(up % 60);
}

function updateClock() {
  const d = new Date();
  const p = n => String(n).padStart(2, '0');
  const stamp = p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds());
  if (clockEl) clockEl.textContent = stamp;
  if (cineTimeEl) cineTimeEl.textContent = stamp;
  if (clockDateEl) {
    clockDateEl.textContent = d.toLocaleDateString('en-US', { month: 'short', day: '2-digit' }).toUpperCase();
  }
  if (sUptime) sUptime.textContent = uptimeText();
  if (mUptime) mUptime.textContent = uptimeText();
}
updateClock();
setInterval(updateClock, 1000);
resize();
applyPrefs();
syncMotionButton();
if (motionOff()) calmMeters();
applyColor('#5ff2ff', true);
paintTitle();
animate();
boot();
restoreNotify();
loadKeybinds();
logEvent('HUD ONLINE');
/* The session opens idle; say so once so the rail is never empty at start. */
logEvent(ACTIVITY_TAG[activity] || activity.toUpperCase());
/* Boot events are the baseline, not unread work: no badge until something new
   actually happens after the interface is up. */
logUnread = 0;
paintLogBadge();
notice('COMMAND INTERFACE ONLINE - AWAITING INPUT', 'Command interface online. Awaiting input.');
refresh();
updateTelemetry();
refreshServices();
refreshDashboard();
refreshAgents();
refreshWorkflows();
refreshWorkflowHistory();
refreshBrain();
refreshTools();
refreshReminders();
refreshPendingTools();

/* Coordinated polling: one timer drives every lane. Each lane keeps its own
   cadence, skips a tick while its previous run is still in flight, and never
   blocks the others (no chained awaits between endpoints). */
const pollLanes = [
  { every: 2200, last: 0, busy: false, run: refresh },
  { every: 5000, last: 0, busy: false, run: refreshDashboard },
  { every: 5000, last: 0, busy: false, run: refreshAgents },
  { every: 5000, last: 0, busy: false, run: refreshWorkflows },
  { every: 5000, last: 0, busy: false, run: refreshWorkflowHistory },
  { every: 6000, last: 0, busy: false, run: updateTelemetry },
  { every: 6000, last: 0, busy: false, run: refreshReminders },
  { every: 6000, last: 0, busy: false, run: refreshPendingTools },
  { every: 10000, last: 0, busy: false, run: refreshServices },
  { every: 15000, last: 0, busy: false, run: refreshBrain },
  { every: 30000, last: 0, busy: false, run: refreshTools },
  { every: 12000, last: 0, busy: false, run: refreshMemMap },
];
const pollStart = performance.now();
pollLanes.forEach(lane => { lane.last = pollStart; });
setInterval(() => {
  const now = performance.now();
  pollLanes.forEach(lane => {
    if (lane.busy || now - lane.last < lane.every) return;
    lane.last = now;
    lane.busy = true;
    Promise.resolve().then(lane.run).catch(() => {}).finally(() => { lane.busy = false; });
  });
}, 1000);

/* ---- Auto-save session: periodic snapshot of facts, reminders, recent cmds ---- */
/* Pass 15: shared snapshot builder so /session save and the periodic autosave
   capture the exact same shape. Snapshot excludes session:* rows: the snapshot
   is itself stored as one, so capturing it would nest snapshots forever. */
async function buildSessionSnapshot() {
  const mem = await fetchJson('/api/memory', {}, 5000).catch(() => null);
  const facts = (mem?.facts || []).filter(f => !String(f[0]).startsWith('session:'));
  const reminders = (await fetchJson('/api/reminders', {}, 5000).catch(() => null))?.pending || [];
  return {
    facts,
    reminders,
    recent: recentCmds.slice(),
    timestamp: Date.now(),
  };
}
async function autoSaveSession() {
  const snapshot = await buildSessionSnapshot();
  await fetchJson('/api/session/save', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name: 'autosave', snapshot }),
  }, 6000).catch(() => {});
}
setInterval(autoSaveSession, 300000);

/* ---- PWA: Service Worker registration ----
   Provides offline command queue and asset caching ----
   Manifest: /static/manifest.json, ServiceWorker: /sw.js (served at scope /) ----
*/
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/sw.js', { scope: '/', updateViaCache: 'none' })
    .then((reg) => {
      console.log('[SW] Registered:', reg.scope);
      navigator.serviceWorker.addEventListener('message', (e) => {
        if (e.data && e.data.type === 'QUEUE_FLUSHED') {
          logEvent('OFFLINE QUEUE FLUSHED: ' + e.data.count + ' commands');
        }
      });
    })
    .catch((err) => {
      console.log('[SW] Registration failed:', err);
    });
}

/* Queue a command for offline execution */
function queueCommand(text) {
  if (!navigator.serviceWorker || !navigator.serviceWorker.controller) return;
  navigator.serviceWorker.controller.postMessage({
    type: 'QUEUE_COMMAND',
    text,
    timestamp: Date.now(),
    url: '/api/chat',
  });
}

/* Override sendChat to queue only when the browser is genuinely offline and
   the service worker is in control. First visits (no controller yet) and
   online sessions always reach /api/chat through the real sender. */
const _sendChatOrig = sendChat;
sendChat = function() {
  if (navigator.onLine === false && navigator.serviceWorker && navigator.serviceWorker.controller) {
    const input = document.getElementById('msg');
    const text = input.value.trim();
    if (text) {
      queueCommand(text);
      input.value = '';
      line(text, 'YOU', 'you');
      logEvent('QUEUED (OFFLINE): ' + text);
      notice('QUEUED OFFLINE', 'Command queued for when connection returns.');
    }
    return;
  }
  return _sendChatOrig.call(this);
};
/* ---- Overlay control: the HUD boots clean and secondary chrome is revealed
   on demand. Each channel is a body class (ov-telemetry, ov-persona, ov-ops,
   ov-shell) toggled by the dock, the H key or /overlay. The live mask is never
   persisted -- every load starts clean -- but the last non-empty mask is kept
   so the master switch restores what the user last had open. ---- */
const OVERLAY_KEY = 'jarvis.overlay.v1';
const OVERLAY_CHANNELS = ['telemetry', 'persona', 'ops', 'shell'];
const OVERLAY_ALL = (1 << OVERLAY_CHANNELS.length) - 1;
let overlayMask = 0;
let overlayLast = 0;
let overlayInTimer = null;
try {
  const stored = parseInt(localStorage.getItem(OVERLAY_KEY), 10);
  if (stored > 0 && stored <= OVERLAY_ALL) overlayLast = stored;
} catch (e) { /* storage unavailable: memory-only */ }

function overlayLabel(mask) {
  const on = OVERLAY_CHANNELS.filter((_, i) => mask & (1 << i));
  return on.length ? on.join(' + ').toUpperCase() : 'OFF';
}

function applyOverlay(mask, speak) {
  const prev = overlayMask;
  overlayMask = (mask | 0) & OVERLAY_ALL;
  if (overlayMask) overlayLast = overlayMask;
  try { localStorage.setItem(OVERLAY_KEY, String(overlayLast)); } catch (e) {}
  const body = document.body;
  const incoming = [];
  let leaving = false;
  OVERLAY_CHANNELS.forEach((name, i) => {
    const bit = 1 << i;
    const on = !!(overlayMask & bit);
    body.classList.toggle('ov-' + name, on);
    body.classList.remove('ov-in-' + name);
    if (on && !(prev & bit)) incoming.push('ov-in-' + name);
    if (!on && (prev & bit)) leaving = true;
  });
  body.classList.toggle('ov-bar', overlayMask !== 0);
  const any = overlayMask !== 0;
  const btn = document.getElementById('hudToggleBtn');
  const bar = document.getElementById('ovChannels');
  if (btn) {
    btn.setAttribute('aria-pressed', String(any));
    btn.setAttribute('aria-label', any ? 'HUD — hide overlays' : 'HUD — show overlays');
    btn.title = any ? 'Hide overlays (H)' : 'Show overlays (H)';
  }
  if (bar) bar.hidden = !any;
  document.querySelectorAll('.ov-chan').forEach(b => {
    const bit = 1 << OVERLAY_CHANNELS.indexOf(b.dataset.ov);
    b.setAttribute('aria-pressed', String(!!(overlayMask & bit)));
  });
  clearTimeout(overlayInTimer);
  if (incoming.length) {
    void body.offsetWidth; /* restart the entrance from its first frame */
    incoming.forEach(c => body.classList.add(c));
    overlayInTimer = setTimeout(() => {
      OVERLAY_CHANNELS.forEach(name => body.classList.remove('ov-in-' + name));
    }, 900);
  }
  /* A hidden control must not keep keyboard focus: hand it to the master switch. */
  const ae = document.activeElement;
  if (leaving && ae && ae !== body && btn) {
    const cs = getComputedStyle(ae);
    if (cs.visibility === 'hidden' || cs.display === 'none') btn.focus({ preventScroll: true });
  }
  if (speak) {
    if (any) {
      const names = overlayLabel(overlayMask);
      /* All four channels reads as one short line, so phones don't truncate it. */
      const shown = overlayMask === OVERLAY_ALL ? 'ALL CHANNELS' : names;
      notice('OVERLAYS ON - ' + shown, 'Overlays on: ' + names.toLowerCase() + '.');
    } else {
      notice('OVERLAYS OFF', 'Overlays off.');
    }
  }
}

function overlayMaster(speak) {
  applyOverlay(overlayMask ? 0 : (overlayLast || OVERLAY_ALL), speak);
}

function overlayChannel(name) {
  const i = OVERLAY_CHANNELS.indexOf(String(name || '').toLowerCase());
  if (i < 0) return false;
  applyOverlay(overlayMask ^ (1 << i), true);
  return true;
}

(function initOverlayDock() {
  const btn = document.getElementById('hudToggleBtn');
  const bar = document.getElementById('ovChannels');
  if (!btn || !bar) return;
  btn.addEventListener('click', () => overlayMaster(true));
  bar.addEventListener('click', e => {
    const b = e.target && e.target.closest ? e.target.closest('.ov-chan') : null;
    if (b) overlayChannel(b.dataset.ov);
  });
  applyOverlay(0, false);
})();

/* =====================================================================
   Pass 12: Diagnostic Matrix, Sentinel threat watch and stage shockwave
   ===================================================================== */

/* ---- Stage transmit / receive shockwave --------------------------------
   A root-level ring behind the orb layer. TX (directive sent) expands
   outward; RX (reply received) implodes toward the core. Paused motion
   never arms the class, and CSS drops the rings outright when paused. */
let shockTimer = null;
function pulseShock(kind) {
  const el = document.getElementById('txShock');
  if (!el || motionOff()) return;
  const cls = kind === 'rx' ? 'rx-pulse' : 'tx-pulse';
  document.body.classList.remove('tx-pulse', 'rx-pulse');
  void el.offsetWidth;            /* restart the keyframes from frame zero */
  document.body.classList.add(cls);
  clearTimeout(shockTimer);
  shockTimer = setTimeout(() => { document.body.classList.remove('tx-pulse', 'rx-pulse'); }, 980);
}

/* ---- Diagnostic Matrix -------------------------------------------------
   Eleven channels, probed one at a time so each result paints as it lands.
   PASS = channel answered inside its contract, WARN = reachable but degraded,
   FAIL = no answer / malformed payload. */
const diagOverlay = document.getElementById('diagOverlay');
const diagList = document.getElementById('diagList');
const diagVerdict = document.getElementById('diagVerdict');
const diagProgress = document.getElementById('diagProgress');
const diagStamp = document.getElementById('diagStamp');
const diagRunBtn = document.getElementById('diagRun');
const diagExportBtn = document.getElementById('diagExport');
const diagCloseBtn = document.getElementById('diagClose');
let diagRunning = false;
let diagResults = [];

const DIAG_CHANNELS = [
  { id: 'state', label: 'CORE STATE', path: '/api/state', judge: d => (d && d.display)
      ? { level: 'pass', detail: String(d.display).toUpperCase() + ' // ' + String(d.activity || 'idle').toUpperCase() }
      : { level: 'fail', detail: 'MALFORMED PAYLOAD' } },
  { id: 'telemetry', label: 'TELEMETRY', path: '/api/telemetry', judge: d => {
      if (!d || typeof d.memory_percent !== 'number') return { level: 'fail', detail: 'MALFORMED PAYLOAD' };
      const mem = Number(d.memory_percent);
      const detail = (d.cpu_cores || '--') + ' CORES // MEM ' + mem + '% // DISK '
        + Math.round(Number(d.disk_used_gb) || 0) + '/' + Math.round(Number(d.disk_total_gb) || 0) + ' GB';
      return { level: mem >= 90 ? 'warn' : 'pass', detail };
    } },
  { id: 'brain', label: 'BRAIN HEALTH', path: '/api/brain/health', judge: d => {
      if (!d || !d.backend) return { level: 'fail', detail: 'MALFORMED PAYLOAD' };
      const models = Array.isArray(d.models) ? d.models.length : 0;
      const detail = String(d.backend).toUpperCase() + ' // ' + (d.online ? 'ONLINE' : 'OFFLINE')
        + ' // ' + models + ' MODEL' + (models === 1 ? '' : 'S');
      return { level: d.online ? 'pass' : 'warn', detail };
    } },
  { id: 'tools', label: 'TOOL REGISTRY', path: '/api/tools', method: 'POST', body: {}, judge: d => {
      if (!d || !Array.isArray(d.tools)) return { level: 'fail', detail: 'MALFORMED PAYLOAD' };
      const danger = d.tools.filter(x => x && x.risk === 'dangerous').length;
      return { level: 'pass', detail: d.tools.length + ' TOOLS // ' + danger + ' DANGEROUS' };
    } },
  { id: 'memory', label: 'MEMORY STORE', path: '/api/memory', judge: d => {
      if (!d || !Array.isArray(d.facts)) return { level: 'fail', detail: 'MALFORMED PAYLOAD' };
      return { level: 'pass', detail: d.facts.length + ' FACTS // ' + (Array.isArray(d.pending) ? d.pending.length : 0) + ' PENDING' };
    } },
  { id: 'services', label: 'SERVICES', path: '/api/services', judge: d => {
      if (!d || !Array.isArray(d.services)) return { level: 'fail', detail: 'MALFORMED PAYLOAD' };
      const n = d.services.length;
      if (!n) return { level: 'pass', detail: 'NONE REGISTERED' };
      const offline = d.services.filter(x => x && x.status !== 'online').length;
      return { level: offline ? 'warn' : 'pass', detail: (n - offline) + '/' + n + ' ONLINE' + (offline ? ' // ' + offline + ' OFFLINE' : '') };
    } },
  { id: 'agents', label: 'AGENT ROSTER', path: '/api/agents', judge: d => {
      if (!d || !Array.isArray(d.agents)) return { level: 'fail', detail: 'MALFORMED PAYLOAD' };
      return { level: 'pass', detail: d.agents.length + ' SPECIALISTS' };
    } },
  { id: 'workflows', label: 'WORKFLOWS', path: '/api/workflows', judge: d => {
      if (!d || !Array.isArray(d.workflows)) return { level: 'fail', detail: 'MALFORMED PAYLOAD' };
      return { level: 'pass', detail: d.workflows.length + ' DEFINED' };
    } },
  { id: 'models', label: 'MODEL CATALOG', path: '/api/models', judge: d => {
      if (!d || !Array.isArray(d.models)) return { level: 'fail', detail: 'MALFORMED PAYLOAD' };
      if (!d.models.length) return { level: 'warn', detail: 'NO MODELS AVAILABLE' };
      return { level: 'pass', detail: d.models.length + ' AVAILABLE // ACTIVE ' + String(d.current || '--') };
    } },
  { id: 'plugins', label: 'PLUGINS', path: '/api/plugins', judge: d => {
      if (!d || !Array.isArray(d.plugins)) return { level: 'fail', detail: 'MALFORMED PAYLOAD' };
      const on = d.plugins.filter(x => x && x.enabled).length;
      return { level: 'pass', detail: on + '/' + d.plugins.length + ' ENABLED' };
    } },
  { id: 'audit', label: 'AUDIT LOG', path: '/api/audit/log', judge: d => {
      if (!d || !Array.isArray(d.audit)) return { level: 'fail', detail: 'MALFORMED PAYLOAD' };
      return { level: 'pass', detail: d.audit.length + ' ENTRIES' };
    } },
];

function diagRowNode(i, ch) {
  const li = document.createElement('li');
  li.className = 'diag-row';
  li.dataset.state = 'pending';
  li.dataset.id = ch.id;
  const fill = (cls, text) => { const s = document.createElement('span'); s.className = cls; s.textContent = text; return s; };
  li.append(fill('diag-idx', String(i + 1).padStart(2, '0')), fill('diag-name', ch.label),
    fill('diag-detail', 'QUEUED // ' + ch.path), fill('diag-lat', '--'), fill('diag-tag', 'WAIT'));
  return li;
}

function setDiag(open) {
  if (!diagOverlay) return;
  if (open) {
    closeOverlays();          /* one overlay at a time; also closes the palette */
    rememberOpener(paletteBtn || msgInput);
  }
  const was = diagOverlay.classList.contains('open');
  diagOverlay.hidden = !open;
  diagOverlay.classList.toggle('open', open);
  document.body.classList.toggle('diag-open', open);
  if (open) {
    if (!diagList.children.length) diagList.replaceChildren(...DIAG_CHANNELS.map((ch, i) => diagRowNode(i, ch)));
    if (diagProgress) diagProgress.textContent = 'CHANNELS ' + String(diagResults.length).padStart(2, '0') + ' / ' + String(DIAG_CHANNELS.length).padStart(2, '0');
    focusPanel('diagClose');
  } else if (was) {
    if (diagOverlay.contains(document.activeElement)) returnFocus();
    else drawerOpener = null;
  }
}

function updateDiagExport() {
  if (!diagExportBtn) return;
  diagExportBtn.classList.toggle('is-ready', diagResults.length > 0);
  diagExportBtn.title = diagResults.length ? 'Download the last self-test report' : 'Run the self-test first';
}

async function runDiagnostics() {
  if (!diagList || diagRunning) return null;
  diagRunning = true;
  diagResults = [];
  diagList.replaceChildren(...DIAG_CHANNELS.map((ch, i) => diagRowNode(i, ch)));
  if (diagVerdict) { diagVerdict.textContent = 'RUNNING'; diagVerdict.dataset.state = 'run'; }
  if (diagProgress) diagProgress.textContent = 'CHANNELS 00 / ' + String(DIAG_CHANNELS.length).padStart(2, '0');
  if (diagRunBtn) { diagRunBtn.textContent = 'RUNNING…'; diagRunBtn.classList.add('is-busy'); }
  logEvent('DIAG START', 'cmd');
  const t0 = performance.now();
  for (let i = 0; i < DIAG_CHANNELS.length; i++) {
    const ch = DIAG_CHANNELS[i];
    const row = diagList.children[i];
    if (row) row.dataset.state = 'run';
    const started = performance.now();
    let res;
    try {
      const opts = ch.method === 'POST'
        ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(ch.body || {}) }
        : {};
      const data = await fetchJson(ch.path, opts, 5000);
      const verdict = ch.judge(data);
      res = { id: ch.id, label: ch.label, path: ch.path, state: verdict.level, detail: verdict.detail, ms: Math.round(performance.now() - started) };
    } catch (e) {
      const ms = Math.round(performance.now() - started);
      const msg = String((e && e.message) || '');
      const detail = (e && e.name === 'AbortError') ? 'TIMEOUT // NO RESPONSE'
        : /^HTTP \d+$/.test(msg) ? msg + (e.detail ? ' // ' + String(e.detail).toUpperCase().slice(0, 40) : '')
        : 'UNREACHABLE';
      res = { id: ch.id, label: ch.label, path: ch.path, state: 'fail', detail, ms };
    }
    diagResults.push(res);
    if (row) {
      row.dataset.state = res.state;
      const detail = row.querySelector('.diag-detail');
      const lat = row.querySelector('.diag-lat');
      const tag = row.querySelector('.diag-tag');
      if (detail) detail.textContent = res.detail + ' // ' + res.path;
      if (lat) lat.textContent = res.ms + 'ms';
      if (tag) tag.textContent = res.state.toUpperCase();
    }
    if (diagProgress) diagProgress.textContent = 'CHANNELS ' + String(i + 1).padStart(2, '0') + ' / ' + String(DIAG_CHANNELS.length).padStart(2, '0');
  }
  const total = Math.round(performance.now() - t0);
  const pass = diagResults.filter(r => r.state === 'pass').length;
  const warn = diagResults.filter(r => r.state === 'warn').length;
  const fail = diagResults.filter(r => r.state === 'fail').length;
  const stamp = new Date().toLocaleTimeString('en-US', { hour12: false });
  const grade = fail ? 'fail' : warn ? 'warn' : 'pass';
  const verdict = fail ? 'FAULT // ' + fail + ' FAIL // ' + pass + ' PASS'
    : warn ? 'DEGRADED // ' + warn + ' WARN // ' + pass + ' PASS'
    : 'NOMINAL // ' + pass + ' PASS';
  if (diagVerdict) { diagVerdict.textContent = verdict; diagVerdict.dataset.state = grade; }
  if (diagStamp) diagStamp.textContent = 'LAST RUN ' + stamp + ' // ' + total + 'ms';
  if (diagRunBtn) { diagRunBtn.textContent = 'RUN SELF-TEST'; diagRunBtn.classList.remove('is-busy'); }
  diagRunning = false;
  updateDiagExport();
  logEvent('DIAG ' + (fail ? 'FAULT ' + fail : warn ? 'DEGRADED ' + warn : 'NOMINAL'), fail ? 'alert' : 'cmd');
  notice('DIAGNOSTIC MATRIX // ' + verdict, 'Diagnostic matrix complete. '
    + (fail ? fail + ' channels failed.' : warn ? warn + ' warnings.' : 'All channels passed.'));
  return { verdict, pass, warn, fail, total, results: diagResults.slice() };
}

function openDiagnostics() {
  if (!diagOverlay) return;
  if (!diagOverlay.classList.contains('open')) setDiag(true);
  if (!diagRunning) runDiagnostics();
}

function toggleDiagnostics() {
  if (diagOverlay && diagOverlay.classList.contains('open')) setDiag(false);
  else openDiagnostics();
}

function exportDiagReport() {
  if (!diagResults.length) {
    notice('NOTHING TO EXPORT - run the self-test first.', 'Nothing to export. Run the self-test first.');
    return;
  }
  const pass = diagResults.filter(r => r.state === 'pass').length;
  const warn = diagResults.filter(r => r.state === 'warn').length;
  const fail = diagResults.filter(r => r.state === 'fail').length;
  const head = ['# JARVIS // ULTRON - DIAGNOSTIC MATRIX REPORT', '# generated ' + new Date().toISOString(),
    '# verdict ' + (fail ? 'FAULT' : warn ? 'DEGRADED' : 'NOMINAL') + ' // ' + pass + ' pass, ' + warn + ' warn, ' + fail + ' fail', ''];
  const rows = diagResults.map((r, i) => String(i + 1).padStart(2, '0') + '  ' + r.label.padEnd(16, ' ')
    + ' [' + r.state.toUpperCase() + ']  ' + String(r.ms + 'ms').padStart(6, ' ') + '  ' + r.path + '\n    ' + r.detail);
  const blob = new Blob([head.concat(rows).join('\n') + '\n'], { type: 'text/plain' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  const stamp = new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-');
  a.href = url;
  a.download = 'jarvis-diagnostics-' + stamp + '.txt';
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
  logEvent('DIAG REPORT EXPORTED');
  notice('DIAGNOSTIC REPORT EXPORTED', 'Diagnostic report exported.');
}

diagCloseBtn && (diagCloseBtn.onclick = () => setDiag(false));
diagRunBtn && (diagRunBtn.onclick = () => { if (!diagRunning) runDiagnostics(); });
diagExportBtn && (diagExportBtn.onclick = exportDiagReport);
diagOverlay && diagOverlay.addEventListener('click', e => {
  if (e.target === diagOverlay) setDiag(false);
});
diagOverlay && diagOverlay.addEventListener('keydown', e => {
  if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); setDiag(false); return; }
  if (e.key === 'Tab') {
    const focusables = [...diagOverlay.querySelectorAll('button:not([disabled]), [href], [tabindex]:not([tabindex="-1"])')];
    if (!focusables.length) return;
    const first = focusables[0], last = focusables[focusables.length - 1];
    const inside = diagOverlay.contains(document.activeElement);
    if (e.shiftKey && (!inside || document.activeElement === first)) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && (!inside || document.activeElement === last)) { e.preventDefault(); first.focus(); }
  }
});

/* ---- Sentinel: edge-triggered threat watch -----------------------------
   The first sample becomes the baseline (never alerts on load); only real
   state transitions fire. Alerts go to the notification centre with a
   cooldown so a flapping channel cannot spam the operator. */
const SENTINEL_COOLDOWN = 30000;
let sentinelOn = true;
let sentinelBaseline = null;
let sentinelAlerts = 0;
let sentinelFeed = [];
let sentinelLastCheck = 0;
let sentinelLastAlertAt = 0;
let sentinelLastEvent = '';

function sentinelSnap() {
  const h = (dashboardCache && dashboardCache.health) || null;
  const svc = {};
  let haveSvc = false;
  for (const s of (serviceCache || [])) {
    if (s && s.name && s.status) { svc[s.name] = String(s.status); haveSvc = true; }
  }
  return {
    link: linkUp ? 'up' : 'down',
    services: haveSvc ? svc : null,
    memHigh: h && typeof h.memory_percent === 'number' ? h.memory_percent >= 90 : null,
  };
}

function sentinelWatchedCount(snap) {
  const s = snap || sentinelBaseline;
  if (!s) return 0;
  let n = 1;                                   /* the backend link */
  if (s.services) n += Object.keys(s.services).length;
  if (s.memHigh !== null) n += 1;              /* memory pressure threshold */
  return n;
}

function sentinelDiff(prev, cur) {
  const events = [];
  if (prev.link !== cur.link) {
    events.push(cur.link === 'down' ? { level: 'alert', text: 'LINK LOST' } : { level: 'ok', text: 'LINK RESTORED' });
  }
  if (prev.services && cur.services) {
    for (const name of Object.keys(cur.services)) {
      if (!(name in prev.services)) continue;
      const a = prev.services[name], b = cur.services[name];
      if (a === b) continue;
      const label = String(name).toUpperCase();
      if (b === 'online') events.push({ level: 'ok', text: label + ' ONLINE' });
      else events.push({ level: 'alert', text: label + ' ' + (b === 'offline' ? 'OFFLINE' : b.toUpperCase()) });
    }
  }
  if (prev.memHigh !== null && cur.memHigh !== null && prev.memHigh !== cur.memHigh) {
    events.push(cur.memHigh ? { level: 'alert', text: 'MEMORY PRESSURE' } : { level: 'ok', text: 'MEMORY PRESSURE CLEARED' });
  }
  return events;
}

function sentinelPushFeed(text, kind) {
  sentinelFeed.unshift({ text: String(text), kind: kind || 'ok', ts: Date.now() });
  if (sentinelFeed.length > 8) sentinelFeed.length = 8;
}

function sentinelEmit(events) {
  const now = Date.now();
  for (const ev of events) {
    sentinelLastEvent = ev.text;
    if (ev.level === 'alert') {
      if (now - sentinelLastAlertAt < SENTINEL_COOLDOWN) {
        /* Inside the cooldown: keep the evidence in the feed, hold the toast. */
        sentinelPushFeed(ev.text + ' (HELD)', 'held');
        continue;
      }
      sentinelLastAlertAt = now;
      sentinelAlerts++;
      sentinelPushFeed(ev.text, 'alert');
      notify('SENTINEL // ' + ev.text, 'alert');
      logEvent('SENTINEL ' + ev.text, 'alert');
    } else {
      sentinelPushFeed(ev.text, 'ok');
      logEvent('SENTINEL ' + ev.text, 'sys');
    }
  }
  paintSentinel();
}

function sentinelCheck() {
  sentinelLastCheck = Date.now();
  if (!sentinelOn) { paintSentinel(); return; }
  const cur = sentinelSnap();
  if (!sentinelBaseline) {
    /* First sample of a session (or after re-arming) is the baseline only. */
    sentinelBaseline = cur;
    paintSentinel();
    return;
  }
  const prev = sentinelBaseline;
  const events = sentinelDiff(prev, cur);
  sentinelBaseline = {
    link: cur.link,
    services: cur.services || prev.services,
    memHigh: cur.memHigh === null ? prev.memHigh : cur.memHigh,
  };
  if (events.length) sentinelEmit(events);
  else paintSentinel();
}

function paintSentinel() {
  const dot = document.getElementById('sentDot');
  const state = document.getElementById('sentState');
  const sub = document.getElementById('sentSub');
  const watched = document.getElementById('sentWatched');
  const alerts = document.getElementById('sentAlerts');
  const last = document.getElementById('sentLast');
  const feed = document.getElementById('sentFeed');
  const p = n => String(n).padStart(2, '0');
  const hhmmss = ms => { const d = new Date(ms); return p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds()); };
  if (state) state.textContent = sentinelOn ? 'ARMED' : 'STANDBY';
  if (dot) {
    dot.classList.toggle('armed', sentinelOn);
    dot.classList.toggle('standby', !sentinelOn);
    dot.classList.toggle('alert', sentinelOn && !!sentinelLastAlertAt && Date.now() - sentinelLastAlertAt < 15000);
  }
  if (sub) {
    const text = !sentinelOn ? 'WATCH PAUSED'
      : !sentinelBaseline ? 'AWAITING BASELINE'
      : sentinelLastEvent ? 'LAST // ' + sentinelLastEvent
      : 'BASELINE LOCKED // NO CHANGE';
    sub.textContent = text;
    sub.title = text;
  }
  if (watched) watched.textContent = String(sentinelWatchedCount(null));
  if (alerts) alerts.textContent = String(sentinelAlerts);
  if (last) last.textContent = sentinelLastCheck ? hhmmss(sentinelLastCheck) : '--:--:--';
  if (feed) {
    feed.replaceChildren();
    if (!sentinelFeed.length) {
      const li = document.createElement('li');
      li.className = 'sent-empty';
      li.textContent = 'NO THREAT EVENTS';
      feed.append(li);
    } else {
      sentinelFeed.forEach(ev => {
        const li = document.createElement('li');
        li.className = 'sent-item k-' + ev.kind;
        const b = document.createElement('b');
        b.textContent = hhmmss(ev.ts);
        const sp = document.createElement('span');
        sp.textContent = ev.text + (ev.kind === 'held' ? ' // COOLDOWN' : '');
        li.append(b, sp);
        feed.append(li);
      });
    }
  }
}

function setSentinel(on) {
  const next = !!on;
  if (next === sentinelOn) {
    notice('SENTINEL ' + (next ? 'ALREADY ARMED' : 'ALREADY IN STANDBY'), 'Sentinel ' + (next ? 'already armed.' : 'already in standby.'));
    paintSentinel();
    return;
  }
  sentinelOn = next;
  sentinelBaseline = null;
  sentinelLastEvent = '';
  if (sentinelOn) {
    sentinelCheck();             /* lock a fresh baseline before watching */
    logEvent('SENTINEL ARMED', 'sys');
    notice('SENTINEL ARMED - BASELINE LOCKED', 'Sentinel armed. Baseline locked.');
  } else {
    logEvent('SENTINEL STANDBY', 'sys');
    notice('SENTINEL STANDBY - WATCH PAUSED', 'Sentinel standby. Watch paused.');
  }
  paintSentinel();
}

/* Initial paint runs here (after every Pass 12 binding exists); the first
   network samples arrive asynchronously and lock the baseline without an alert. */
updateDiagExport();
paintSentinel();
refreshBrain();
window.openDiagnostics = openDiagnostics;
window.toggleDiagnostics = toggleDiagnostics;
window.runDiagnostics = runDiagnostics;
window.setDiag = setDiag;
window.setSentinel = setSentinel;
window.sentinelCheck = sentinelCheck;
window.pulseShock = pulseShock;
window.refreshBrain = refreshBrain;
window.setDashboard = setDashboard;
