// Bead engine: 47,800 beads (one per ~1,000 events) that morph from scene to scene.
import * as THREE from 'three';

THREE.ColorManagement.enabled = false;

export const N = 47800;
export const REC_SHARE = 0.483; // share of listens that came from recommendations

export const COL = {
  bg: [0x01, 0x16, 0x27], org: [0x2e, 0xc4, 0xb6], rec: [0xff, 0x33, 0x66], // Ink Black, Light Sea Green, Hot Fuchsia
  chalk: [0xf6, 0xf7, 0xf8], focus: [0x20, 0xa4, 0xf3],                    // Bright Snow, Blue Bell
  steel: [0x8f, 0xac, 0xc2], mute: [0x35, 0x54, 0x6c], dim: [0x10, 0x32, 0x4a], // snow mixed into ink
};
for (const k in COL) COL[k] = COL[k].map((v) => v / 255);

// Seeded random so that every run of the talk looks the same.
let seed = 1405;
const rnd = () => {
  seed = (seed + 0x6d2b79f5) | 0;
  let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
const mk = () => Float32Array.from({ length: N }, rnd);
export const R1 = mk(), R2 = mk(), R3 = mk(), R4 = mk();
export const isRec = new Uint8Array(N);
export const orgIdx = [], recIdx = [];
{
  const order = Array.from({ length: N }, (_, i) => i);
  for (let i = N - 1; i > 0; i--) { const j = (rnd() * (i + 1)) | 0; [order[i], order[j]] = [order[j], order[i]]; }
  const nRec = Math.round(N * REC_SHARE);
  order.forEach((i, k) => { if (k < nRec) { isRec[i] = 1; recIdx.push(i); } else orgIdx.push(i); });
}

export const clamp = (x, a = 0, b = 1) => (x < a ? a : x > b ? b : x);
export const smooth = (x) => { x = clamp(x); return x * x * (3 - 2 * x); };
const ease = (x) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2);

const FOV = 28; // vertical field of view of the 1920x1080 stage
const TAN = Math.tan((FOV / 2) * Math.PI / 180);

export class Engine {
  constructor(canvas) {
    this.r = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
    this.r.outputColorSpace = THREE.LinearSRGBColorSpace;
    this.bg = new THREE.Color(...COL.bg);
    this.r.setClearColor(this.bg, 1);
    this.scene = new THREE.Scene();
    this.cam = new THREE.PerspectiveCamera(FOV, 1, 0.1, 200);

    this.P = new Float32Array(N * 3); this.C = new Float32Array(N * 3); this.S = new Float32Array(N); // shown
    this.P0 = new Float32Array(N * 3); this.C0 = new Float32Array(N * 3); this.S0 = new Float32Array(N); // from
    this.P1 = new Float32Array(N * 3); this.C1 = new Float32Array(N * 3); this.S1 = new Float32Array(N); // to
    for (let i = 0; i < N; i++) {
      const a = R1[i] * 6.283, r = 14 + R2[i] * 16;
      this.P.set([Math.cos(a) * r, (R3[i] - 0.5) * 20, Math.sin(a) * r], i * 3);
      this.C.set(COL.bg, i * 3);
    }
    const g = (this.geo = new THREE.BufferGeometry());
    const attr = (a, n) => { const b = new THREE.BufferAttribute(a, n); b.setUsage(THREE.DynamicDrawUsage); return b; };
    g.setAttribute('position', attr(this.P, 3));
    g.setAttribute('aC', attr(this.C, 3));
    g.setAttribute('aS', attr(this.S, 1));
    this.mat = new THREE.ShaderMaterial({
      uniforms: {
        uPx: { value: 1 }, uBg: { value: this.bg }, uFog: { value: new THREE.Vector2(20, 60) },
        uFade: { value: new THREE.Vector3(9, 10, 0) }, // ndc x start, ndc x end, strength (keeps text readable)
        uM: { value: new THREE.Vector3(9, 9, 0) }, uW: { value: new THREE.Vector3(9, 9, 9) }, uAsp: { value: 1 }, // mouse and click wave (ndc)
      },
      vertexShader: `
        attribute vec3 aC; attribute float aS; uniform float uPx; uniform vec2 uFog; uniform vec3 uFade; uniform vec3 uM; uniform vec3 uW; uniform float uAsp;
        varying vec3 vC; varying float vPx; varying float vF;
        void main(){
          vec4 mv = modelViewMatrix * vec4(position, 1.0);
          gl_Position = projectionMatrix * mv;
          float px = aS * uPx / -mv.z;
          vPx = px; gl_PointSize = max(px, 1.4);
          if (aS < 0.001) { gl_PointSize = 0.0; gl_Position = vec4(2.0, 2.0, 2.0, 1.0); }
          vec2 n = gl_Position.xy / gl_Position.w, asp = vec2(uAsp, 1.0), d = (n - uM.xy) * asp, w = (n - uW.xy) * asp;
          float lw = length(w), ring = exp(-pow((lw - uW.z * 1.3) * 8.0, 2.0)) * exp(-uW.z * 1.8);
          n += (normalize(d + 1e-5) * uM.z * 0.11 * exp(-dot(d, d) * 45.0) + normalize(w + 1e-5) * ring * 0.09) / asp;
          gl_Position.xy = n * gl_Position.w;
          float f = smoothstep(uFog.x, uFog.y, -mv.z);
          float x = gl_Position.x / gl_Position.w;
          vF = max(f, uFade.z * smoothstep(uFade.x, uFade.y, x));
          vC = aC + (1.0 - aC) * ring * 0.55;
        }`,
      fragmentShader: `
        uniform vec3 uBg; varying vec3 vC; varying float vPx; varying float vF;
        void main(){
          vec2 p = gl_PointCoord * 2.0 - 1.0; float r2 = dot(p, p);
          float a = 1.0 - smoothstep(1.0 - 2.4 / max(vPx, 2.4), 1.0, r2);
          if (a < 0.02) discard;
          vec3 n = vec3(p.x, -p.y, sqrt(max(0.0, 1.0 - r2)));
          float d = max(0.0, dot(n, normalize(vec3(-0.45, 0.7, 0.62))));
          float sh = mix(0.92, 0.36 + 0.78 * d, smoothstep(2.0, 5.0, vPx));
          vec3 c = vC * sh + vec3(0.35) * pow(d, 24.0) * smoothstep(6.0, 16.0, vPx);
          gl_FragColor = vec4(mix(c, uBg, vF), a);
        }`,
      alphaToCoverage: true,
    });
    this.points = new THREE.Points(g, this.mat);
    this.points.frustumCulled = false;
    this.scene.add(this.points);

    this.pos = new THREE.Vector3(0, 6, 26); this.tgt = new THREE.Vector3(); this.off = [0, 0];
    this.pos0 = this.pos.clone(); this.tgt0 = this.tgt.clone(); this.off0 = [0, 0];
    this.fade = [9, 10, 0]; this.fade0 = [9, 10, 0]; this.fog = [20, 60]; this.fog0 = [20, 60];
    this.t = 0; this.k = 1; this.dur = 1.8; this.cur = null; this.old = null;
    this.yaw = 0; this.pitch = 0; this.yawT = 0; this.pitchT = 0;
    this.calm = false; this.m = { x: 0, y: 0, on: false }; this.par = [0, 0]; this.wave = 9;
    this.v = new THREE.Vector3();
    this.resize();
  }

  resize() {
    this.W = innerWidth; this.H = innerHeight;
    this.s = Math.min(this.W / 1920, this.H / 1080);
    this.dpr = Math.min(devicePixelRatio || 1, 2560 / this.W > 1 ? 2560 / this.W : 1);
    this.r.setPixelRatio(this.dpr);
    this.r.setSize(this.W, this.H, false);
    const t = TAN * this.H / (1080 * this.s);
    this.cam.fov = 2 * Math.atan(t) * 180 / Math.PI;
    this.cam.aspect = this.W / this.H;
    this.mat.uniforms.uAsp.value = this.W / this.H;
    this.mat.uniforms.uPx.value = (this.H * this.dpr) / (2 * t);
  }

  /** Start a morph towards `sc` (a new scene, or the same scene in a new step). */
  to(sc, { dur = 1.8, sameScene = false } = {}) {
    this.P0.set(this.P); this.C0.set(this.C); this.S0.set(this.S);
    this.pos0.copy(this.pos); this.tgt0.copy(this.tgt); this.off0 = [...this.off];
    this.fade0 = [...this.fade]; this.fog0 = [...this.fog];
    if (!sameScene) {
      if (this.old?.group) this.old.group.visible = false;
      this.old = this.cur; this.cur = sc;
      if (sc.group) { this.scene.add(sc.group); sc.group.visible = true; }
      if (this.old?.group && this.old !== sc) this.old.group.visible = false;
      this.yawT = this.pitchT = 0;
    }
    this.k = 0; this.dur = dur; this.t0 = this.t;
  }

  /** Send a ring through the beads from a window pixel. */
  ripple(x, y) { this.wave = 0; this.mat.uniforms.uW.value.set((x / this.W) * 2 - 1, 1 - (y / this.H) * 2, 0); }

  finish() { this.k = 1; this.yaw = this.yawT; this.pitch = this.pitchT; }

  frame(dt) {
    const sc = this.cur; if (!sc) return;
    this.t += this.calm ? dt * 0.12 : dt;
    this.local = (this.local || 0) + dt;
    if (this.k < 1) this.k = Math.min(1, this.k + dt / this.dur);
    sc.fill(this.P1, this.C1, this.S1, this.t, this);
    const { P, C, S, P0, C0, S0, P1, C1, S1, k } = this;
    if (k >= 1) { P.set(P1); C.set(C1); S.set(S1); } else {
      for (let i = 0; i < N; i++) {
        const q = ease(clamp(k * 1.55 - R4[i] * 0.55)), j = i * 3, lift = Math.sin(q * 3.14159) * (0.25 + R2[i] * 0.9);
        P[j] = P0[j] + (P1[j] - P0[j]) * q;
        P[j + 1] = P0[j + 1] + (P1[j + 1] - P0[j + 1]) * q + lift;
        P[j + 2] = P0[j + 2] + (P1[j + 2] - P0[j + 2]) * q + lift * (R3[i] - 0.5) * 2.4;
        C[j] = C0[j] + (C1[j] - C0[j]) * q; C[j + 1] = C0[j + 1] + (C1[j + 1] - C0[j + 1]) * q; C[j + 2] = C0[j + 2] + (C1[j + 2] - C0[j + 2]) * q;
        S[i] = S0[i] + (S1[i] - S0[i]) * q;
      }
    }
    for (const a of ['position', 'aC', 'aS']) this.geo.attributes[a].needsUpdate = true;

    // camera
    const q = ease(k), c = sc.cam, mix = (a, b) => a + (b - a) * q;
    this.pos.lerpVectors(this.pos0, this.v.set(...c.pos), q);
    this.tgt.lerpVectors(this.tgt0, this.v.set(...c.tgt), q);
    this.off = [mix(this.off0[0], c.off[0]), mix(this.off0[1], c.off[1])];
    const f = c.fade || [9, 10, 0], g = c.fog || [30, 70];
    this.fade = f.map((x, i) => (i < 2 && f[2] === 0 ? this.fade0[i] : mix(this.fade0[i], x)));
    this.fog = g.map((x, i) => mix(this.fog0[i], x));
    this.mat.uniforms.uFade.value.set(...this.fade);
    this.mat.uniforms.uFog.value.set(...this.fog);
    this.yaw += (this.yawT - this.yaw) * Math.min(1, dt * 6);
    this.pitch += (this.pitchT - this.pitch) * Math.min(1, dt * 6);
    const u = this.mat.uniforms, m = this.m, live = m.on && !this.calm, e = Math.min(1, dt * 9);
    u.uM.value.x += (m.x - u.uM.value.x) * e * 1.6; u.uM.value.y += (m.y - u.uM.value.y) * e * 1.6; u.uM.value.z += ((live ? sc.push ?? 1 : 0) - u.uM.value.z) * e;
    this.wave = Math.min(9, this.wave + dt); u.uW.value.z = this.wave;
    this.par[0] += ((live ? m.x : 0) - this.par[0]) * e * 0.3; this.par[1] += ((live ? m.y : 0) - this.par[1]) * e * 0.3; // slight parallax
    const rel = this.pos.clone().sub(this.tgt), sp = new THREE.Spherical().setFromVector3(rel);
    sp.theta += this.yaw + this.par[0] * 0.05; sp.phi = clamp(sp.phi + this.pitch + this.par[1] * 0.03, 0.15, 1.75);
    this.cam.position.setFromSpherical(sp).add(this.tgt);
    this.cam.lookAt(this.tgt);
    this.cam.setViewOffset(this.W, this.H, -this.off[0] * this.s, -this.off[1] * this.s, this.W, this.H);
    this.cam.updateMatrixWorld();
    if (sc.update) sc.update(this.t, dt, this);
    this.r.render(this.scene, this.cam);
  }

  /** World point -> stage pixel (1920x1080 space). */
  project(x, y, z) {
    this.v.set(x, y, z).project(this.cam);
    return [960 + (this.v.x * this.W) / 2 / this.s, 540 - (this.v.y * this.H) / 2 / this.s];
  }
}

/** Fill a box with beads on a jitter-free lattice. Returns a function k -> [x,y,z] in the unit box order. */
export function lattice(count, w, h, d, step) {
  const nx = Math.max(1, Math.round(w / step)), nz = Math.max(1, Math.round(d / step));
  const ny = Math.max(1, Math.floor(count / (nx * nz)));
  return { nx, ny, nz, at(k, out) {
    k %= nx * ny * nz; const layer = (k / (nx * nz)) | 0, r = k - layer * nx * nz, ix = r % nx, iz = (r / nx) | 0;
    out[0] = ((ix + 0.5) / nx - 0.5) * w; out[1] = ((layer + 0.5) / ny) * h; out[2] = ((iz + 0.5) / nz - 0.5) * d;
  } };
}

/** Sample points from something drawn on a 2D canvas; returns [x,y] pairs in units of the drawing height. */
export function sample(draw, count, w = 600, h = 300) {
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  const g = c.getContext('2d', { willReadFrequently: true });
  g.fillStyle = g.strokeStyle = '#fff'; g.lineCap = g.lineJoin = 'round'; draw(g, w, h);
  const d = g.getImageData(0, 0, w, h).data, hit = [];
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (d[(y * w + x) * 4 + 3] > 128) hit.push(x, y);
  const m = hit.length / 2, out = new Float32Array(count * 2);
  for (let i = 0; i < count && m; i++) {
    const j = Math.floor(((i + R1[i % N]) / count) * m) % m;
    out[i * 2] = (hit[j * 2] + R2[(i * 7) % N] - w / 2) / h; out[i * 2 + 1] = (h / 2 - hit[j * 2 + 1] - R3[(i * 5) % N]) / h;
  }
  return out;
}

export { THREE };
