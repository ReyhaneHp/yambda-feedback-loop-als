// One 3D scene per slide. fill() says where each bead should be, its colour and its size.
// Optional hooks: pick(x, y, engine) -> tooltip html, click(), grab()/dragTo(), enter(), update().
import { THREE, N, COL, R1, R2, R3, R4, isRec, orgIdx, recIdx, lattice, smooth, clamp } from './engine.js';
import { headphones, network, database, chip, mixer, record as disc, notes, slab, place } from './icons.js';
import { audio } from './audio.js';
import { D } from './data.js';

const TAU = Math.PI * 2;
const { org, rec, chalk, focus, steel, mute, dim, bg } = COL;
const kOf = new Int32Array(N); // position of bead i inside its own colour group
orgIdx.forEach((i, k) => (kOf[i] = k)); recIdx.forEach((i, k) => (kOf[i] = k));
const fa = (n) => String(n).replace(/\d/g, (d) => '۰۱۲۳۴۵۶۷۸۹'[d]);

const put = (P, i, x, y, z) => { const j = i * 3; P[j] = x; P[j + 1] = y; P[j + 2] = z; };
const tint = (C, i, c, m = 1) => { // m < 1 fades towards the background
  const j = i * 3; C[j] = bg[0] + (c[0] - bg[0]) * m; C[j + 1] = bg[1] + (c[1] - bg[1]) * m; C[j + 2] = bg[2] + (c[2] - bg[2]) * m;
};
const blend = (C, i, a, b, q) => { const j = i * 3; for (let n = 0; n < 3; n++) C[j + n] = a[n] + (b[n] - a[n]) * q; };
const hex = (c) => new THREE.Color(...c);
const line = (pts, c, opacity = 1) => new THREE.Line(
  new THREE.BufferGeometry().setFromPoints(pts.map((p) => new THREE.Vector3(...p))),
  new THREE.LineBasicMaterial({ color: hex(c), transparent: opacity < 1, opacity }));
const bar = (w, h, d, c, opacity = 1) => new THREE.Mesh(new THREE.BoxGeometry(w, h, d),
  new THREE.MeshBasicMaterial({ color: hex(c), transparent: opacity < 1, opacity }));
const group = (...o) => { const g = new THREE.Group(); o.forEach((x) => g.add(x)); return g; };
/** Level of band b in 0..1: a slow pseudo-music, or the real spectrum when the sound is on. */
const level = (b, t) => {
  const s = clamp(0.42 + 0.26 * Math.sin(b * 0.55 + t * 1.7) + 0.2 * Math.sin(b * 1.31 - t * 2.3) + 0.14 * Math.sin(b * 2.9 + t * 3.1), 0.04, 1);
  return clamp(s * 0.8 + audio.bands[Math.abs(b | 0) % 24] * 0.75, 0.04, 1.25);
};
const near = (e, p, x, y, r) => { const [a, b] = e.project(...p); return Math.hypot(a - x, b - y) < r; };
const tmp = [0, 0, 0];

// ------------------------------------------------------------------ 1. a listening planet: neural net + headphones + sound waves
const HP = headphones(0.026), SPH = 15000, NODES = 150, HS = 2.95;
const nodeP = Array.from({ length: NODES }, (_, q) => { const y = 1 - (2 * (q + 0.5)) / NODES, r = Math.sqrt(1 - y * y), a = q * 2.39996; return [Math.cos(a) * r * 2.42, y * 2.42, Math.sin(a) * r * 2.42]; });
const netSeg = []; for (let a = 0; a < NODES; a++) for (let b = a + 1; b < NODES; b++) if (Math.hypot(...nodeP[a].map((v, n) => v - nodeP[b][n])) < 0.78) netSeg.push(...nodeP[a], ...nodeP[b]);
const netLines = new THREE.LineSegments(new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(netSeg, 3)), new THREE.LineBasicMaterial({ color: hex(focus), transparent: true, opacity: 0 }));
const planet = new THREE.Group(); planet.add(netLines);
export const cover = {
  push: 0.55,
  cam: { pos: [0, 4.4, 19.6], tgt: [0, 0, 0], off: [-480, -10], fog: [19, 33], fade: [0.0, 0.2, 0.95] }, group: planet,
  fill(P, C, S, t) {
    const sw = Math.sin(t * 0.4) * 0.28, ry = t * 0.22, cy = Math.cos(ry), sy = Math.sin(ry), beat = level(2, t);
    place(P, C, S, 0, HP.n, HP, { at: [0, 0.1, 0], scale: HS, ry: sw, cols: [chalk, focus, rec], size: 0.078, bg });
    for (let i = HP.n; i < N; i++) {
      const k = i - HP.n;
      if (k < NODES * 26) { // neurons
        const [x, y, z] = nodeP[k % NODES], q = (k / NODES) | 0, v = 1 - (2 * (q + 0.5)) / 26, r = Math.sqrt(1 - v * v) * 0.075, a = q * 2.39996;
        put(P, i, x * cy + z * sy + Math.cos(a) * r, y + v * 0.075, z * cy - x * sy + Math.sin(a) * r); tint(C, i, chalk); S[i] = 0.05; continue;
      }
      const m = k - NODES * 26;
      if (m < SPH) { // data on the surface: chosen by people, or pushed by the system
        const y = 1 - (2 * (m + 0.5)) / SPH, r = Math.sqrt(1 - y * y), a = m * 2.39996, x = Math.cos(a) * r, z = Math.sin(a) * r;
        const f = Math.sin(x * 3.1 + y * 2) + Math.sin(z * 3.7 - y * 2.6 + t * 0.3), R = 2.05 + 0.1 * Math.sin(y * 9 - t * 2) * beat + (f > 0 ? 0.05 : 0);
        put(P, i, (x * cy + z * sy) * R, y * R, (z * cy - x * sy) * R); tint(C, i, f > 0 ? rec : org, 0.95); S[i] = 0.05; continue;
      }
      const g = Math.floor(Math.sqrt(R1[i]) * 46), r = 2.2 + g * 0.21, a = R2[i] * TAU; // waves leaving the speaker
      const w = Math.sin(r * 1.9 - t * 2.6) * Math.exp(-(r - 2) * 0.12);
      put(P, i, Math.cos(a) * r, -3.35 + 0.34 * w * (0.4 + beat), Math.sin(a) * r); blend(C, i, dim, focus, smooth(w * 0.7 + 0.25)); S[i] = 0.05;
    }
  },
  update(t, dt, e) { planet.rotation.y = t * 0.22; netLines.material.opacity = 0.55 * smooth((e.k - 0.75) * 4); },
};

// ------------------------------------------------------------------ 2. the matrix as a step sequencer
const M = [[3, 0, 0, 1, 0, 0, 0, 5, 0, 0], [0, 0, 2, 0, 0, 0, 1, 0, 0, 4], [0, 4, 0, 0, 0, 6, 0, 0, 2, 0], [1, 0, 0, -1, 7, 0, 0, 0, 0, 0],
  [0, 0, 5, 0, 0, 0, 3, 0, 1, 0], [0, 2, 0, 0, 0, 0, 0, 6, 0, 0], [4, 0, 0, 2, 0, 0, 0, 0, 0, 3]];
const cells = []; M.forEach((r, z) => r.forEach((v, x) => cells.push({ x: x - 4.5, z: z - 3, v, c: x, r: z })));
const UH = 0.27, GUESS = 4, slabs = cells.flatMap((c) => Array.from({ length: c.v < 0 ? GUESS : c.v }, (_, n) => ({ ...c, n })));
const PER = 288, NS = slabs.length * PER;
const qbox = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(0.86, 1.2, 0.86)), new THREE.LineBasicMaterial({ color: hex(rec) }));
const head2 = bar(0.05, 0.05, 7.2, focus), qc = cells.find((c) => c.v < 0);
export const matrix = {
  push: 0.1,
  cam: { pos: [-5.6, 14.4, 20.2], tgt: [0, 0.3, 0], off: [-425, 60], fog: [26, 62], fade: [0.16, 0.34, 0.95] },
  group: group(qbox, head2), solved: 0, sq: 0, ph: 0, hov: null, kick: new Float32Array(70),
  enter() { this.solved = 0; this.sq = 0; },
  fill(P, C, S, t) {
    for (let i = 0; i < N; i++) {
      if (i < NS) {
        const s = slabs[(i / PER) | 0], k = i % PER, ly = (k / 144) | 0, q = k % 144, g = s.v < 0, j = this.kick[s.r * 10 + s.c];
        put(P, i, s.x + ((q % 12) - 5.5) * 0.069, 0.07 + (s.n * UH + ly * 0.12) * (g ? this.sq : 1) * (1 + j * 0.28), s.z + (((q / 12) | 0) - 5.5) * 0.069);
        if (g) blend(C, i, bg, rec, this.sq); else { blend(C, i, org, chalk, clamp((s.v - 1) / 6)); if (j > 0.02) { const n = i * 3; for (let m = 0; m < 3; m++) C[n + m] += (focus[m] - C[n + m]) * j; } }
        S[i] = g ? 0.085 * this.sq : 0.085;
      } else if (i < NS + 5600) { // empty pads, drawn as outlines
        const k = i - NS, c = cells[k % 70], e = (R1[i] * 4) | 0, u = (R2[i] - 0.5) * 0.86, h = this.hov === c;
        const [x, z] = e === 0 ? [u, -0.43] : e === 1 ? [u, 0.43] : e === 2 ? [-0.43, u] : [0.43, u];
        put(P, i, c.x + x, 0.02, c.z + z); tint(C, i, h ? chalk : c.v < 0 ? rec : mute); S[i] = h ? 0.06 : 0.038;
      } else { // the rest of the 10K x 934K table: almost all empty
        const cx = Math.round((R1[i] - 0.5) * 72), cz = -4 - Math.floor(R2[i] * 46), full = R3[i] < 0.05;
        put(P, i, cx + 0.5 + (full ? (R4[i] - 0.5) * 0.4 : 0), full ? R4[i] * 0.9 : 0.05 * Math.sin(cx * 0.5 + t * 0.8), cz);
        tint(C, i, full ? org : mute, full ? 0.9 : 0.9); S[i] = full ? 0.12 : 0.085;
      }
    }
  },
  update(t, dt) {
    const f = (t * 1.5) % 11 - 0.5, c = Math.floor(f + 0.5); head2.position.set(f - 4.5, 0.06, 0); head2.visible = f < 9.6;
    if (c !== this.ph) { this.ph = c; cells.forEach((q) => { if (q.c === c && (q.v > 0 || (q.v < 0 && this.solved))) { this.kick[q.r * 10 + q.c] = 1; audio.play(9 - q.r - (q.v > 4 ? 1 : 0), 0.13); } }); }
    for (let i = 0; i < 70; i++) this.kick[i] *= Math.exp(-dt * 4);
    this.sq += (this.solved - this.sq) * Math.min(1, dt * 5);
    qbox.scale.y = 1 + 0.12 * Math.sin(t * 2.2); qbox.position.set(qc.x, 0.6 * qbox.scale.y, qc.z); qbox.visible = this.sq < 0.6;
  },
  pick(x, y, e) {
    let best = null, bd = 52; for (const c of cells) { const q = c.v < 0, [a, b] = e.project(c.x, q ? 0.9 : c.v * UH * 0.6, c.z), d = Math.hypot(a - x, b - y) * (q ? 0.6 : 1); if (d < bd) { bd = d; best = c; } }
    this.hov = best; if (!best || (best.v < 0 && this.solved)) return null;
    return `کاربر ${fa(best.r + 1)}، آهنگ ${fa(best.c + 1)}: ${best.v > 0 ? `${fa(best.v)} بار پخش` : best.v < 0 ? (this.solved ? 'حدس مدل' : 'کلیک کنید تا مدل حدس بزند') : 'هنوز نشنیده'}`;
  },
  click() { const c = this.hov; if (!c) return; if (c.v < 0) this.solved = 1 - this.solved; this.kick[c.r * 10 + c.c] = 1; audio.play(9 - c.r, 0.2); },
  labels: [
    ...cells.filter((c) => c.v > 0).map((c) => ({ at: () => [c.x, c.v * UH * (1 + 0.28 * matrix.kick[c.r * 10 + c.c]) + 0.42, c.z], html: `<b>${c.v}</b>`, cls: 'num' })),
    { at: () => [qc.x - (matrix.solved ? 0.35 : 0), matrix.solved ? 2.15 : 1.7, qc.z], html: () => (matrix.solved ? '<b class="ok">پیشنهاد</b>' : '؟'), cls: 'ask' },
    { at: [1.9, 0, 4.7], html: 'هر ستون یک آهنگ', cls: 'axis' }, { at: [-2.4, 0, 4.7], html: 'هر سطر یک کاربر', cls: 'axis' },
  ],
};

// ------------------------------------------------------------------ 3. latent space: tracks are records, the listener is a vector
const REC3 = disc(0.045);
export const latent = {
  push: 0.45,
  ang: 22, goal: 22,
  tracks: [['A', 0.95, 0.24], ['B', 0.74, 0.44], ['C', 0.12, 0.92], ['D', 0.3, 0.68]],
  cam: { pos: [-6.5, 3.2, 19.5], tgt: [0, 0, 0], off: [-420, 20], fog: [21, 40], fade: [0.14, 0.36, 0.94] },
  O: [-4.1, -3.5], L: 7.4, R: 0.6,
  xy(e, a) { return [this.O[0] + e * this.L, this.O[1] + a * this.L]; },
  score(k) { const th = (this.ang * Math.PI) / 180, T = this.tracks[k]; return Math.cos(th) * T[1] + Math.sin(th) * T[2]; },
  fill(P, C, S, t) {
    const th = (this.ang * Math.PI) / 180, ux = Math.cos(th), uy = Math.sin(th), per = REC3.n;
    this.tracks.forEach((T, k) => {
      const [x, y] = this.xy(T[1], T[2]), q = smooth((this.score(k) - 0.55) / 0.35), c = org.map((v, n) => v + (rec[n] - v) * q);
      place(P, C, S, k * per, per, REC3, { at: [x, y, 0.4], scale: 0.46 + 0.2 * q, ry: -0.3, spin: -t * (0.6 + 2.4 * q), cols: [c, chalk, chalk], size: 0.036 + 0.014 * q, bg });
    });
    for (let i = per * 4; i < N; i++) {
      const a = R1[i] * 1.5708, r = Math.pow(R2[i], 0.62) * 1.08, e = Math.cos(a) * r, b = Math.sin(a) * r;
      const [x, y] = this.xy(e, b), q = smooth(((ux * e + uy * b) / Math.max(r, 0.05) - 0.955) / 0.045) * clamp(r);
      let z = (R3[i] - 0.5) * 6 * (0.35 + r) + 0.05 * Math.sin(t + i);
      if (z > -0.3) for (const T of this.tracks) { const dx = x - this.O[0] - T[1] * this.L + z * 0.3, dy = y - this.O[1] - T[2] * this.L + z * 0.15; if (dx * dx + dy * dy < 0.75) { z = -0.4 - z; break; } } // keep the view of each record clear
      put(P, i, x, y, z); blend(C, i, dim, focus, q * 0.9); S[i] = 0.034 + 0.03 * R4[i] + 0.02 * q;
    }
  },
  init() {
    const [x, y] = this.O, L = this.L * 1.06;
    this.arrow = group(bar(1, 0.085, 0.085, chalk), new THREE.Mesh(new THREE.ConeGeometry(0.22, 0.6, 24), new THREE.MeshBasicMaterial({ color: hex(chalk) })));
    this.arrow.children[1].rotation.z = -Math.PI / 2; this.arrow.position.set(x, y, 0);
    const X = bar(L, 0.03, 0.03, mute), Y = bar(0.03, L, 0.03, mute); X.position.set(x + L / 2, y, 0); Y.position.set(x, y + L / 2, 0);
    this.arrow.children.forEach((m, n) => { m.material.depthTest = false; m.renderOrder = 5 + n; }); this.group = group(X, Y, this.arrow);
  },
  update(t, dt) {
    this.ang += (this.goal - this.ang) * Math.min(1, dt * 8);
    const L = this.L * this.R, [b, c] = this.arrow.children;
    b.scale.x = L; b.position.x = L / 2; c.position.x = L; this.arrow.rotation.z = (this.ang * Math.PI) / 180;
    this.onscore?.();
  },
  tip() { const a = (this.ang * Math.PI) / 180; return [...this.xy(Math.cos(a) * this.R, Math.sin(a) * this.R), 0]; },
  pick(x, y, e) {
    if (near(e, this.tip(), x, y, 70)) return 'سر بردار را بکشید';
    const k = this.tracks.findIndex((T) => near(e, [...this.xy(T[1], T[2]), 0.4], x, y, 62));
    return k < 0 ? null : `آهنگ ${this.tracks[k][0]}: امتیاز ${this.score(k).toFixed(2)}`;
  },
  grab(x, y, e) { return near(e, this.tip(), x, y, 90); },
  dragTo(x, y, e) { const [a, b] = e.project(...this.O, 0); this.goal = clamp((Math.atan2(b - y, x - a) * 180) / Math.PI, 4, 86); this.onangle?.(this.goal); },
};
latent.labels = [
  ...latent.tracks.map((T) => ({ at: () => { const [x, y] = latent.xy(T[1], T[2]); return [x, y + 0.92, 0.4]; }, html: T[0], cls: 'pt' })),
  { at: () => { const a = (latent.ang * Math.PI) / 180, r = 0.34; const [x, y] = latent.xy(Math.cos(a) * r + 0.07 * Math.sin(a), Math.sin(a) * r - 0.07 * Math.cos(a)); return [x, y, 0]; }, html: 'کاربر', cls: 'tag' },
  { at: () => [latent.O[0] + 7.4, latent.O[1] - 0.45, 0], html: 'انرژی', cls: 'axis' }, { at: () => [latent.O[0], latent.O[1] + 8.2, 0], html: 'آکوستیک', cls: 'axis' },
];

// ------------------------------------------------------------------ 4. NDCG as ten level meters
const W = Array.from({ length: 10 }, (_, r) => 1 / Math.log2(r + 2)), WS = W.reduce((a, b) => a + b), NOTE = notes(900), NN = N - 1800;
const nx = (r) => 6.3 - r * 1.4;
const ndcgStart = []; { let k = 0; for (const w of W) { ndcgStart.push(k); k += Math.floor((w / WS) * NN); } ndcgStart.push(NN); }
export const ndcg = {
  hits: [0, 3], W, hov: -1, push: 0.4,
  cam: { pos: [0, 4.2, 21], tgt: [0, 0.6, 0], off: [0, -108], fog: [30, 60] },
  fill(P, C, S, t) {
    for (let r = 0; r < 10; r++) {
      const a = ndcgStart[r], n = ndcgStart[r + 1] - a, h = W[r] * 3.65, on = this.hits.includes(r), L = lattice(n, 1.0, h, 1.0, 0.0735), hv = this.hov === r;
      for (let k = 0; k < n; k++) {
        L.at(k, tmp); const i = a + k, seg = tmp[1] / 0.243, fr = seg - Math.floor(seg); // LED segments
        put(P, i, nx(r) + tmp[0], -1.9 + (Math.floor(seg) + 0.12 + fr * 0.72) * 0.243, tmp[2]);
        const lit = on ? 0.82 + 0.18 * Math.sin(t * 5 - tmp[1] * 4) : hv ? 1 : 0.8; tint(C, i, on ? focus : hv ? steel : mute, lit); S[i] = 0.075;
      }
    }
    this.hits.forEach((r, k) => place(P, C, S, NN + k * 900, 900, NOTE, { at: [nx(r), -1.35 + 0.06 * Math.sin(t * 3 + k), 0.85], scale: 0.42, ry: Math.sin(t + k) * 0.4, cols: [chalk], size: 0.05, bg }));
  },
  pick(x, y, e) {
    this.hov = -1; for (let r = 0; r < 10; r++) { const [a, b] = e.project(nx(r), -1.9, 0.5), top = e.project(nx(r), -1.9 + W[r] * 3.65, 0)[1]; if (Math.abs(a - x) < 58 && y < b + 10 && y > top - 30) this.hov = r; }
    return this.hov < 0 ? null : this.hits.includes(this.hov) ? `رتبه‌ی ${fa(this.hov + 1)}: آهنگ درست این‌جاست` : `رتبه‌ی ${fa(this.hov + 1)}: کلیک کنید تا آهنگ درست بیاید این‌جا`;
  },
  click() { if (this.hov >= 0) { this.onhit?.(this.hov); audio.play(9 - this.hov, 0.2); } },
  labels: W.flatMap((w, r) => [
    { at: [nx(r), -1.9 + w * 3.65 + 0.55, 0], html: `<b>${w.toFixed(2)}</b>`, cls: 'num big' },
    { at: [nx(r), -2.62, 0.5], html: `<button class="slot" data-slot="${r}" aria-label="رتبه ${r + 1}">${r + 1}</button>`, cls: 'btn' },
  ]),
};

// ------------------------------------------------------------------ 5. feedback loop through four machines
const LR = 3.3, IC5 = [network(0.075), headphones(0.055), database(0.066), chip(0.062)], ICN = 4200, L0 = ICN * 4;
const loopAt = (f, out) => { const a = Math.PI / 2 + -f * TAU; out[0] = Math.cos(a) * LR; out[2] = -Math.sin(a) * LR; out[3] = a; };
const ST = [[0, 0.75, -LR], [LR, 0.35, 0], [0, 0.55, LR], [-LR, 0.35, 0]];
const ICC = [[chalk, focus, rec, focus], [chalk, focus, rec], [steel, chalk, focus], [steel, focus, chalk]];
export const loop = {
  push: 0.35,
  foc: -1, fs: [1, 1, 1, 1], cam: { pos: [0, 11.2, 17], tgt: [0, 0, 0], off: [-425, 0], fog: [24, 44], fade: [0.0, 0.2, 0.95] },
  enter() { this.foc = -1; },
  fill(P, C, S, t) {
    const o = [0, 0, 0, 0];
    IC5.forEach((ic, k) => {
      const f = this.fs[k]; place(P, C, S, k * ICN, ICN, ic, { at: ST[k], scale: [0.95, 1, 0.82, 1][k] * (0.78 + 0.22 * f), ry: Math.sin(t * 0.7 + k * 1.6) * 0.45, rx: 0.42, cols: ICC[k], size: 0.062, bg, mul: clamp(0.25 + 0.75 * f), t: t * 2 });
    });
    for (let i = L0; i < N; i++) {
      let f, size = 0.058, fly = 0; const twist = R2[i] * TAU + t * 0.7, tube = 0.46 * Math.sqrt(R3[i]);
      if (isRec[i]) f = (R1[i] + t * 0.045) % 1;
      else {
        const s = (R1[i] + t * 0.034) % 1;
        if (s < 0.3) { f = 0.25; fly = 1 - s / 0.3; size *= smooth(s * 14); } else { f = 0.25 + (s - 0.3) / 0.7; if (s > 0.95) size *= (1 - s) * 20; }
      }
      loopAt(f, o);
      const rr = LR + Math.cos(twist) * tube, a = o[3]; let x = Math.cos(a) * rr, y = Math.sin(twist) * tube - 0.35, z = -Math.sin(a) * rr;
      if (fly) { const e = fly * fly * (0.4 + 0.6 * fly); x += e * 6.5 * (0.6 + R4[i]); y += e * (R2[i] - 0.4) * 7; z += e * (R3[i] - 0.35) * 11; } // free choices arriving from outside
      put(P, i, x, y, z); S[i] = size;
      const g = f % 1; // colour = what the system can still tell about the listen
      if (f < 0.5) blend(C, i, isRec[i] ? rec : org, chalk, smooth((f - 0.46) / 0.05));
      else if (f < 1) blend(C, i, chalk, rec, smooth((f - 0.97) / 0.05));
      else blend(C, i, chalk, rec, smooth(0.6 + g * 8));
    }
  },
  update(t, dt) { for (let k = 0; k < 4; k++) this.fs[k] += ((this.foc < 0 ? 1 : this.foc === k ? 1.9 : 0.25) - this.fs[k]) * Math.min(1, dt * 6); },
  pick(x, y, e) { this.hov = ST.findIndex((p) => near(e, p, x, y, 100)); return this.hov < 0 ? null : ['مدل، یک شبکه از سلیقه‌ها', 'کاربر، گوش می‌دهد', 'لاگ، پایگاه داده‌ی پخش‌ها', 'آموزش مدل بعدی'][this.hov]; },
  click() { if (this.hov >= 0) this.onstation?.(this.hov); },
  labels: [['۱', 'پیشنهاد', [0, 2.35, -LR]], ['۲', 'شنیدن', [1.35, 0, 0]], ['۳', 'ثبت در لاگ', [0, -1.1, LR + 1.1]], ['۴', 'آموزش', [-1.35, 0, 0]]].map(([n, h, at]) => ({ at, html: `<i>${n}</i>${h}`, cls: 'station' })),
};

// ------------------------------------------------------------------ 6. data, model, fix -> three answers
const third = Math.floor(N / 3), GX = [5.55, 0, -5.55];
const txt = (s, size = 200) => (g, w, h) => { g.font = `800 ${size}px Vazirmatn`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.direction = 'ltr'; g.fillText(s, w / 2, h / 2 + size * 0.06); };
const stroke = (fn) => (g, w, h) => { g.lineWidth = 34; g.beginPath(); fn(g, w / 2, h / 2); g.stroke(); };
const approx = stroke((g, x, y) => { for (const o of [-38, 38]) { g.moveTo(x - 88, y + o + 12); g.bezierCurveTo(x - 40, y + o - 48, x + 40, y + o + 48, x + 88, y + o - 12); } });
const up = stroke((g, x, y) => { g.moveTo(x, y + 100); g.lineTo(x, y - 92); g.moveTo(x - 76, y - 18); g.lineTo(x, y - 96); g.lineTo(x + 76, y - 18); });
const tick = stroke((g, x, y) => { g.moveTo(x - 92, y + 4); g.lineTo(x - 26, y + 72); g.lineTo(x + 96, y - 78); });
let q0, q1;
export const questions = {
  push: 0.15,
  rev: [0, 0, 0], hov: -1, cam: { pos: [0, 0.6, 20], tgt: [0, 0, 0], off: [0, 0], fog: [30, 60] },
  fill(P, C, S, t) {
    q0 ||= [database(0.043), network(0.038, [3, 5, 5, 2], 26), mixer(0.045)]; q1 ||= [approx, up, tick].map((d) => slab(d, third, 3.1));
    const c0 = [[steel, chalk, focus], [chalk, focus, rec, focus], [steel, focus, mute]], c1 = [chalk, rec, org];
    for (let g = 0; g < 3; g++) {
      const r = this.rev[g], h = this.hov === g ? 1.1 : 1, ry = Math.sin(t * 0.7 + g * 1.1) * (r ? 0.22 : 0.45);
      place(P, C, S, g * third, third, r ? q1[g] : q0[g], { at: [GX[g], 1.95 + 0.06 * Math.sin(t * 1.3 + g), 0], scale: (r ? 1 : [1.25, 1.35, 1.3][g]) * h, ry, rx: r ? 0 : g ? 0.08 : 0.3, cols: r ? [c1[g]] : c0[g], size: 0.056, bg, t });
    }
    for (let i = third * 3; i < N; i++) S[i] = 0;
  },
  pick(x, y) { const g = x > 1260 ? 0 : x > 660 ? 1 : 2; this.hov = y > 180 && y < 520 ? g : -1; return this.hov < 0 ? null : this.rev[g] ? ['ترکیبی', 'سوگیری بیشتر', 'تأیید شد'][g] : ['ممیزی داده', 'ممیزی مدل', 'کاهش سوگیری'][g] + '؛ کلیک کنید تا جواب را ببینید'; },
  click() { if (this.hov >= 0) this.onreveal?.(this.hov); },
};

// ------------------------------------------------------------------ 12. three numbers on a music staff
const STAFF = 6500, FLY = 8, nPer = 420, NM3 = Math.floor((N - STAFF - FLY * nPer) / 3), FN = notes(nPer); let m0;
export const messages = {
  push: 0.3,
  hov: -1, cam: { pos: [0, 0.6, 20], tgt: [0, 0, 0], off: [0, 0], fog: [26, 46] },
  fill(P, C, S, t) {
    m0 ||= [txt('87%', 178), txt('+0.30', 158), txt('−34%', 158)].map((d) => slab(d, NM3, 3, 0.3));
    const c = [chalk, rec, org], wave = (x) => 1.55 + 0.5 * Math.sin(x * 0.38 - t * 0.5);
    for (let g = 0; g < 3; g++) place(P, C, S, g * NM3, NM3, m0[g], { at: [GX[g], 1.55, 0.4], scale: this.hov === g ? 1.12 : 1, ry: Math.sin(t * 0.7 + g * 1.1) * 0.16, cols: [c[g]], size: 0.048, bg });
    let i = NM3 * 3;
    for (let k = 0; k < STAFF; k++, i++) { const l = k % 5, x = ((k / STAFF) - 0.5) * 25; put(P, i, x, wave(x) + (l - 2) * 0.42, -2.6); tint(C, i, mute, 0.85); S[i] = 0.05; }
    for (let f = 0; f < FLY; f++, i += nPer) { const x = (((f / FLY) * 26 + t * 0.55) % 26) - 13; place(P, C, S, i, nPer, FN, { at: [x, wave(x) + ((f * 3) % 5 - 1.6) * 0.42, -2.4], scale: 0.62, cols: [focus], size: 0.06, bg, mul: 0.45 }); }
    for (; i < N; i++) S[i] = 0;
  },
  pick(x, y) { this.hov = y > 180 && y < 560 ? (x > 1260 ? 0 : x > 660 ? 1 : 2) : -1; return null; },
};

// ------------------------------------------------------------------ 7. dataset: a waveform, every bead is ~1,000 events
const WC = 200, cO = Math.round(WC * 0.517), cR = WC - cO, WX = 9.3 / WC, WG = 0.4, pO = Math.ceil(orgIdx.length / cO), pR = Math.ceil(recIdx.length / cR);
const wT = 9.3 + WG, xR = -wT / 2, xO = xR + cR * WX + WG;
const amp0 = Float32Array.from({ length: WC }, (_, c) => 0.28 + 1.5 * Math.abs(Math.sin(c * 0.17) * Math.sin(c * 0.61 + 1) * 0.7 + Math.sin(c * 1.7) * 0.22 + Math.sin(c * 0.043) * 0.32));
export const dataset = {
  push: 0.4,
  hov: -1, lit: [1, 1], cam: { pos: [-6.5, 4.2, 20.5], tgt: [0, 0, 0], off: [-400, -50], fog: [26, 46] },
  fill(P, C, S, t) {
    for (let i = 0; i < N; i++) {
      const r = isRec[i], k = kOf[i], per = r ? pR : pO, c = (k / per) | 0, q = k % per, ci = r ? c : c + cR;
      const A = amp0[ci] * (0.72 + 0.4 * level(ci * 0.35, t)), R = A * Math.sqrt((q + 0.5) / per), a = q * 2.39996 + ci * 0.21 + t * 0.35;
      put(P, i, (r ? xR : xO) + (c + 0.5) * WX, Math.sin(a) * R, Math.cos(a) * R * 0.8);
      tint(C, i, r ? rec : org, (0.62 + 0.38 * R / Math.max(A, 0.01)) * this.lit[r]); S[i] = 0.06;
    }
  },
  update(t, dt) { for (const r of [0, 1]) this.lit[r] += ((this.hov < 0 || this.hov === r ? 1 : 0.22) - this.lit[r]) * Math.min(1, dt * 7); },
  pick(x, y, e) {
    const a = e.project(xR, 0, 0)[0], m = e.project(xO - WG / 2, 0, 0)[0], b = e.project(wT / 2, 0, 0)[0], yy = e.project(xO, 0, 0)[1];
    this.hov = Math.abs(y - yy) > 230 || x < a || x > b ? -1 : x < m ? 1 : 0;
    return this.hov < 0 ? null : this.hov ? 'آهنگ را پلتفرم پیشنهاد داده' : 'آهنگ را خود کاربر پیدا کرده';
  },
  labels: [
    { at: [xO + (cO * WX) / 2, -2.2, 0], html: '<b class="hj">51.7%</b><span>انتخاب خود کاربر <bdi>organic</bdi></span>', cls: 'share org' },
    { at: [xR + (cR * WX) / 2, -2.2, 0], html: '<b class="hj">48.3%</b><span>پیشنهاد پلتفرم <bdi>rec</bdi></span>', cls: 'share rec' },
  ],
};

// ------------------------------------------------------------------ 8. scenarios: databases, height = share of training pairs
const SX = [6.55, 3.28, 0, -3.28, -6.55], VOL = [1, 1, D.orgPairs, D.orgPairs, 1], VS = VOL.reduce((a, b) => a + b), FH = 4.05, LAY = 240;
const scStart = []; { let k = 0; for (const v of VOL) { scStart.push(k); k += Math.floor((v / VS) * N); } scStart.push(N); }
export const scenarios = {
  push: 0.2,
  w: 0.5, ws: 0.5, hov: -1, cam: { pos: [0, 5.6, 20.6], tgt: [0, 0, 0], off: [0, -28], fog: [30, 60] },
  enter() { this.hov = -1; },
  fill(P, C, S, t) {
    for (let c = 0; c < 5; c++) {
      const a = scStart[c], n = scStart[c + 1] - a, h = VOL[c] * FH, nl = Math.floor(n / LAY), m = this.hov < 0 || this.hov === c ? 1 : 0.35;
      for (let k = 0; k < n; k++) {
        const i = a + k, l = Math.min(nl - 1, (k / LAY) | 0), q = k % LAY, y0 = ((l + 0.5) / nl) * h, pl = Math.floor(y0 / 0.405 + 1e-6), fr = y0 / 0.405 - pl;
        const R = 0.9 * Math.sqrt((q + 0.5) / LAY), an = q * 2.39996 + t * 0.12; let x = Math.cos(an) * R, z = Math.sin(an) * R, y = (pl + 0.06 + fr * 0.74) * 0.405, s = 0.092;
        const isR = c === 3 ? R1[i] > D.orgPairs : c !== 2 && y0 / h > D.orgPairs;
        if (c === 1 && isR) s *= this.ws;
        if (c === 4) x += Math.sin(t * 0.9 + pl * 1.7) * 0.22; // the finished list, re-ordered
        put(P, i, SX[c] + x, -1.6 + y, z); tint(C, i, isR ? rec : org, m); S[i] = k >= nl * LAY ? 0 : s;
      }
    }
  },
  update(t, dt) { this.ws += (this.w - this.ws) * Math.min(1, dt * 8); },
  pick(x, y, e) {
    this.hov = y > 210 && y < 735 ? SX.findIndex((X) => Math.abs(e.project(X, 0, 0)[0] - x) < 140) : -1;
    return this.hov < 0 ? null : ['۸٫۹۶ میلیون جفت کاربر و آهنگ', 'همان جفت‌ها، با وزن کمتر برای rec', '۳٫۵۲ میلیون جفت، فقط organic', '۳٫۵۲ میلیون جفت، انتخاب تصادفی', 'همان مدل Full، فهرست بازچیده'][this.hov];
  },
};

// ------------------------------------------------------------------ 9. RQ2 as level meters: one LED row = 0.01 PopLift
const EH = 16, EB = -2.6, EX = [3.3, 0, -3.3], ROW = 25 * 14;
const E = [{ lo: 0, v: 0.3, ci: [0.25, 0.35], c: chalk }, { lo: 0, v: 0.2, ci: [0.18, 0.23], c: steel }, { lo: 0.2, v: 0.1, ci: [0.25, 0.35], c: focus }];
const effStart = [0, ROW * 60, ROW * 100, ROW * 120];
const whisk = E.map((e, b) => {
  const y0 = EB + e.ci[0] * EH, y1 = EB + e.ci[1] * EH, g = group(bar(0.045, y1 - y0, 0.045, chalk), bar(0.5, 0.045, 0.045, chalk), bar(0.5, 0.045, 0.045, chalk));
  g.children[0].position.y = (y0 + y1) / 2; g.children[1].position.y = y0; g.children[2].position.y = y1; g.position.set(EX[b] + 1.32, 0, 0.5); return g;
});
const base = bar(11, 0.03, 0.03, mute); base.position.set(0, EB - 0.02, 0.8);
const con = [line([[EX[0] + 1, EB + 0.3 * EH, 0.55], [EX[2] - 1, EB + 0.3 * EH, 0.55]], chalk, 0.4), line([[EX[1] + 1, EB + 0.2 * EH, 0.55], [EX[2] - 1, EB + 0.2 * EH, 0.55]], chalk, 0.4)];
export const effects = {
  step: 0, hov: -1, push: 0.4, cam: { pos: [-2.6, 2.6, 20.4], tgt: [0, 0, 0], off: [-410, -26], fog: [30, 60], fade: [0.2, 0.42, 0.9] },
  group: group(base, ...whisk, ...con),
  fill(P, C, S, t) {
    const dust = (i) => { put(P, i, (R1[i] - 0.5) * 13, EB - 0.1 + 0.12 * Math.sin(R1[i] * 30 + t * 1.4), (R2[i] - 0.5) * 7); tint(C, i, mute, 0.7); S[i] = 0.045; };
    for (let b = 0; b < 3; b++) {
      const e = E[b], top = e.lo + e.v;
      for (let i = effStart[b]; i < effStart[b + 1]; i++) {
        if (b > this.step) { dust(i); continue; }
        const k = i - effStart[b], l = (k / ROW) | 0, r = k % ROW, seg = l >> 1, y = e.lo + seg * 0.01;
        put(P, i, EX[b] + ((r % 25) - 12) * 0.0786, EB + y * EH + 0.035 + (l & 1) * 0.062, (((r / 25) | 0) - 6.5) * 0.0786);
        const pk = 0.8 + 0.2 * smooth(1 - Math.abs(((t * 0.22) % 0.42) - y) * 14); tint(C, i, e.c, this.hov < 0 || this.hov === b ? pk : 0.35); S[i] = 0.076;
      }
    }
    for (let i = effStart[3]; i < N; i++) dust(i);
  },
  update() { whisk.forEach((w, b) => (w.visible = b <= this.step)); con[0].visible = this.step > 1; con[1].visible = this.step > 1; },
  pick(x, y, e) {
    this.hov = E.findIndex((q, b) => { if (b > this.step) return false; const [a, lo] = e.project(EX[b], EB + q.lo * EH, 0.5), hi = e.project(EX[b], EB + (q.lo + q.v) * EH, 0.5)[1]; return Math.abs(a - x) < 118 && y < lo + 8 && y > hi - 12; });
    return this.hov < 0 ? null : ['<bdi dir="ltr">Organic − Full</bdi>', '<bdi dir="ltr">full_sub − Full</bdi>', '<bdi dir="ltr">Organic − full_sub</bdi>'][this.hov] + `: ${E[this.hov].v * 100} ردیف، هر ردیف <bdi dir="ltr">0.01</bdi>`.replace(/\d+(?= ردیف)/, (d) => fa(Math.round(d)));
  },
  labels: E.map((e, b) => ({ at: [EX[b], EB - 0.55, 0.8], html: ['اثر کل', 'اثر حجم', 'اثر نوع داده'][b], cls: 'axis', when: () => effects.step >= b })),
};

// ------------------------------------------------------------------ 10. re-ranking over a popularity spectrum
const BN = 52, pop = (u) => 3.9 / Math.pow(1 + u * 30, 0.95), RX = (u) => -4.1 + u * 8.2, HEAD = 0.19, RB = -2.3;
const headLine = line([[RX(HEAD), RB, 1.7], [RX(HEAD), RB + 4.6, 1.7]], chalk, 0.35);
export const rerank = {
  li: 0, hov: -1, push: 0.5, cam: { pos: [-1.6, 3.2, 20.5], tgt: [0, 0, 0], off: [-452, 0], fog: [28, 60], fade: [9, 10, 0] },
  group: group(headLine),
  fill(P, C, S, t) {
    const head = Math.round(D.head[this.li] * 100), cols = 23;
    for (let i = 0; i < N; i++) {
      if (i < 100) { // 100 big beads = 100 % of the top-10 positions
        let x, y;
        if (i < head) { x = RX(0) + 0.16 + (i % 5) * 0.3; y = (i / 5) | 0; } else { const k = i - head; x = RX(HEAD) + 0.2 + ((k * 7) % cols) * 0.285; y = (k / cols) | 0; }
        const h = this.hov < 0 || this.hov === (i < head ? 0 : 1); put(P, i, x, RB + 0.16 + y * 0.3 + 0.03 * Math.sin(t * 2 + i), 1.5); tint(C, i, i < head ? chalk : focus, h ? 1 : 0.35); S[i] = 0.285; continue;
      }
      const b = Math.floor((R4[i] < 0.5 ? R1[i] : R1[i] ** 2.4) * BN), u = b / BN, h = pop(u) * (0.86 + 0.2 * level(b * 0.6, t)), lv = Math.floor((R2[i] * h) / 0.11) * 0.11;
      put(P, i, RX(u) + 0.03 + ((R3[i] * 2) | 0) * 0.05, RB + 0.05 + lv, (((R3[i] * 97) % 1) * 14 | 0) * 0.13 - 1); blend(C, i, dim, steel, 0.3 + 0.4 * lv / 3.6); S[i] = 0.055;
    }
  },
  pick(x, y, e) {
    const l = e.project(RX(0), RB, 1.5), m = e.project(RX(HEAD), RB, 1.5)[0], r = e.project(RX(1), RB, 1.5)[0];
    this.hov = y > l[1] + 20 || y < l[1] - 480 || x < l[0] || x > r ? -1 : x < m ? 0 : 1; const h = Math.round(D.head[this.li] * 100);
    return this.hov < 0 ? null : this.hov ? `${fa(100 - h)} جایگاه از هر ۱۰۰ به بقیه‌ی کاتالوگ می‌رسد` : `${fa(h)} جایگاه از هر ۱۰۰ به آهنگ‌های خیلی محبوب می‌رسد`;
  },
  labels: [
    { at: [RX(HEAD / 2) + 0.05, RB - 0.62, 1.5], html: () => `سر<b>${Math.round(D.head[rerank.li] * 100)}</b>`, cls: 'zone hd' },
    { at: [RX(0.6), RB - 0.62, 1.5], html: () => `بقیه‌ی کاتالوگ<b>${100 - Math.round(D.head[rerank.li] * 100)}</b>`, cls: 'zone' },
  ],
};

// ------------------------------------------------------------------ 11. Spark race, 10x real time
const CH11 = chip(0.055), CN = CH11.n, NL = N - CN, TS = 8.7 / 61.92, T1 = 16.77, T2 = 61.92, RL = -4.35, n1 = Math.floor((NL * T1) / (T1 + T2)), CP = [2.75, 1.75, 0];
export const race = {
  push: 0.35,
  tau: 0, cam: { pos: [-3.2, 3, 20], tgt: [0, 0, 0], off: [-420, 10], fog: [30, 60], fade: [0.16, 0.34, 0.95] },
  enter() { this.tau = -9; },
  fill(P, C, S, t) {
    const run = this.tau < 62 ? 1 : 0;
    place(P, C, S, NL, CN, CH11, { at: CP, scale: 1.05 + run * 0.03 * Math.sin(t * 9), ry: Math.sin(t * 0.6) * 0.35, rx: 0.12, cols: [steel, focus, chalk], size: 0.056, bg });
    for (let i = 0; i < NL; i++) {
      const ours = i < n1, n = ours ? n1 : NL - n1, k = ours ? i : i - n1, T = ours ? T1 : T2, p = ((k + R1[i]) / n) * T;
      const ln = i % 4, y = (ours ? 1.55 : -1.75) + (ln - 1.5) * 0.44, q = smooth((this.tau - p) / 5), a = R2[i] * TAU, r = 0.17 * Math.sqrt(R3[i]), wob = 1 + (1 - q) * 5 * R4[i];
      const pulse = 0.7 + 0.3 * smooth(Math.sin(p * (ours ? 1.1 : 0.55) - t * 4 + ln * 1.6)); // packets running through the four cores
      put(P, i, RL + p * TS * q, y + Math.sin(a) * r * wob, Math.cos(a) * r * wob * 2); tint(C, i, ours ? focus : mute, ours ? pulse : pulse + 0.15); S[i] = q > 0 ? 0.062 * smooth(q * 3) : 0;
    }
  },
  update(t, dt) { if (this.tau < 75) this.tau += dt * 10; },
  pick(x, y, e) { this.hov = near(e, CP, x, y, 105); return this.hov ? 'کلیک کنید تا مسابقه دوباره اجرا شود' : null; },
  click() { if (this.hov) this.enter(); },
  labels: [
    { at: [RL, 2.95, 0], html: 'روش ما: <bdi>mapInPandas + NumPy</bdi>', cls: 'lane' },
    { at: [RL, -0.35, 0], html: 'تابع داخلی: <bdi>recommendForUserSubset</bdi>', cls: 'lane' },
    { at: () => [RL + clamp(race.tau, 0, T1) * TS + 0.25, 1.55, 0], html: () => `${clamp(race.tau, 0, 16.8).toFixed(1)}<small> s</small>`, cls: 'clock' },
    { at: () => [RL + clamp(race.tau, 0, T2) * TS + 0.25, -1.75, 0], html: () => `${clamp(race.tau, 0, 61.9).toFixed(1)}<small> s</small>`, cls: 'clock' },
    { at: [CP[0], 0.32, 0], html: 'چهار هسته، <bdi dir="ltr">local[4]</bdi>', cls: 'axis' },
  ],
};

// ------------------------------------------------------------------ 13. equaliser that follows the mouse (and the sound)
export const equaliser = {
  push: 0.4, mx: null, bump: 0, cam: { pos: [0, 1.6, 20], tgt: [0, 0, 0], off: [0, 0], fog: [22, 34] },
  fill(P, C, S, t) {
    const B = 84;
    for (let i = 0; i < N; i++) {
      const b = (R1[i] * B) | 0, row = (R4[i] * 4) | 0, x = (b - B / 2 + 0.5) * 0.232, d = x - this.mx;
      const h = 0.25 + level(b * 0.7 + row * 2.1, t * 0.8) * (2.2 - row * 0.2) + this.bump * 1.7 * Math.exp(-d * d * 0.7), n = Math.max(2, Math.round(h / 0.098)), lv = (R2[i] * n) | 0;
      put(P, i, x + ((R3[i] * 2) | 0) * 0.075 - 0.04, -3.95 + lv * 0.098, -row * 1.5);
      if (lv >= n - 1) tint(C, i, chalk, 1 - row * 0.2); else tint(C, i, lv > 14 ? rec : lv > 7 ? focus : org, 1 - row * 0.2); S[i] = 0.08;
    }
  },
  update(t, dt) { this.bump += ((this.want || 0) - this.bump) * Math.min(1, dt * 5); },
  pick(x, y) { this.mx = (x - 960) / 108; this.want = y > 420 ? 1 : 0; return null; },
};

// ------------------------------------------------------------------ appendix: a quiet floor
export const floor = {
  cam: { pos: [0, 3.2, 20], tgt: [0, 0.6, 0], off: [0, 0], fog: [16, 30] },
  fill(P, C, S, t) {
    for (let i = 0; i < N; i++) {
      const c = i % 240, r = (i / 240) | 0, x = (c - 120) * 0.17, z = 5 - r * 0.17, w = Math.sin(x * 0.45 + t * 0.5) * Math.cos(z * 0.4 - t * 0.3);
      put(P, i, x, -5 + 0.28 * w, z); blend(C, i, dim, focus, smooth(w) * 0.8); S[i] = 0.055;
    }
  },
};
latent.init();
if (Math.max(...IC5.map((c) => c.n)) > ICN) console.warn('loop icons need more beads', IC5.map((c) => c.n));
