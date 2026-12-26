// Bead sculptures: headphones, neural network, database, chip, mixer, record, notes.
// Every icon fits roughly in [-1, 1] and is a list of [x, y, z, colour slot, size].
import { sample, R3 } from './engine.js';

const TAU = Math.PI * 2;
const builder = () => { const a = []; const f = (x, y, z, c = 0, s = 1) => { a.push(x, y, z, c, s); }; f.a = a; return f; };
const done = (b, flow = []) => ({ m: b.a.length / 5, n: b.a.length / 5 + flow.length, a: Float32Array.from(b.a), flow: Float32Array.from(flow.flat()) });
const span = (a, b, step) => { const n = Math.max(1, Math.round(Math.abs(b - a) / step)); return Array.from({ length: n + 1 }, (_, i) => a + ((b - a) * i) / n); };
const circle = (r, step, fn) => { const n = Math.max(1, Math.round((TAU * r) / step)); for (let i = 0; i < n; i++) fn(Math.cos((i / n) * TAU) * r, Math.sin((i / n) * TAU) * r, i / n); };
const ball = (b, x, y, z, r, n, c, s = 1) => { for (let q = 0; q < n; q++) { const v = 1 - (2 * (q + 0.5)) / n, w = Math.sqrt(1 - v * v), a = q * 2.39996; b(x + Math.cos(a) * w * r, y + v * r, z + Math.sin(a) * w * r, c, s); } };

export function headphones(st) {
  const b = builder(), arc = (R, tube, a0, a1, c) => { for (const a of span(a0, a1, st / R)) circle(tube, st, (u, v) => b(Math.cos(a) * (R + u), 0.12 + Math.sin(a) * (R + u), v, c)); };
  arc(1, 0.055, 0.02, Math.PI - 0.02, 0); arc(1.03, 0.12, 0.95, Math.PI - 0.95, 0);
  for (const s of [-1, 1]) {
    for (const x of span(0.9, 1.14, st)) circle(0.44, st, (u, v) => b(s * x, -0.16 + u, v, 1));
    for (const r of span(st, 0.42, st)) circle(r, st, (u, v) => b(s * (1.14 + 0.06 * (1 - r / 0.44)), -0.16 + u, v, r > 0.2 && r < 0.3 ? 0 : 1));
    circle(0.33, st, (u, v, f) => circle(0.1, st, (p, q) => { const k = 1 + p / 0.33; b(s * (0.83 + q), -0.16 + u * k, v * k, 2); }));
  }
  return done(b);
}

export function network(st, layers = [3, 5, 5, 2], per = 14) {
  const b = builder(), flow = [], L = layers.map((n, l) => Array.from({ length: n }, (_, k) => [(l / (layers.length - 1) - 0.5) * 2.3, (k - (n - 1) / 2) * 0.46, 0]));
  L.forEach((col, l) => col.forEach(([x, y, z]) => ball(b, x, y, z, 0.15, Math.round(0.35 / (st * st)), l === 0 ? 1 : l === L.length - 1 ? 2 : 0)));
  for (let l = 0; l < L.length - 1; l++) for (const p of L[l]) for (const q of L[l + 1]) for (let k = 0; k < per; k++) flow.push([...p, ...q, k / per]);
  return done(b, flow);
}

export function database(st, levels = 3) {
  const b = builder(), h = 0.46, gap = 0.13, y0 = -(levels * h + (levels - 1) * gap) / 2;
  for (let l = 0; l < levels; l++) {
    const y = y0 + l * (h + gap);
    for (const v of span(0, h, st)) circle(0.82, st, (x, z, f) => b(x, y + v, z, v > h * 0.35 && v < h * 0.65 && f > 0.12 && f < 0.2 ? 2 : l === levels - 1 ? 1 : 0));
    for (const r of span(st, 0.8, st)) circle(r, st, (x, z) => b(x, y + h, z, l === levels - 1 ? 1 : 0));
  }
  return done(b);
}

export function chip(st) {
  const b = builder(), H = 0.68;
  for (const x of span(-H, H, st)) for (const y of span(-H, H, st)) {
    const core = Math.abs(x) < 0.42 && Math.abs(y) < 0.42, cut = Math.abs(x) < st * 0.9 || Math.abs(y) < st * 0.9;
    b(x, y, core && !cut ? 0.2 : 0.1, core && !cut ? 1 : 0);
    if (Math.abs(x) > H - st / 2 || Math.abs(y) > H - st / 2) { b(x, y, 0, 0); b(x, y, -0.1, 0); }
  }
  for (let k = 0; k < 6; k++) { const o = (k - 2.5) * 0.22; for (const v of span(H + st, H + 0.32, st)) for (const s of [-1, 1]) for (const w of [-st / 2, st / 2]) { b(o + w, s * v, 0, 2); b(s * v, o + w, 0, 2); } }
  return done(b);
}

export function mixer(st) {
  const b = builder(), ch = [0.5, -0.35, 0.15, -0.6];
  ch.forEach((y, k) => {
    const x = (k - 1.5) * 0.58;
    for (const v of span(-0.95, 0.95, st)) { b(x - st / 2, v, 0, 2); b(x + st / 2, v, 0, 2); }
    for (let q = 0; q < 9; q++) for (const u of span(0.13, 0.2, st)) b(x + u, -0.92 + q * 0.23, 0, 0);
    for (const u of span(-0.2, 0.2, st)) for (const v of span(-0.13, 0.13, st)) for (const z of span(0, 0.22, st)) if (z > 0.2 || Math.abs(u) > 0.19 || Math.abs(v) > 0.12) b(x + u, y + v, z, Math.abs(v) < st / 2 ? 0 : 1);
  });
  return done(b);
}

export function record(st) {
  const b = builder();
  for (const r of span(0.08, 1, st)) circle(r, st * 0.92, (x, y, f) => { if (r < 0.32) b(x, y, 0, 1); else if (((r / st) | 0) % 5) b(x, y, 0, (f + r * 0.1) % 0.5 < 0.08 ? 2 : 0); });
  return done(b);
}

export function notes(n) {
  const b = builder(), p = sample((g, w, h) => {
    const x = w / 2, y = h / 2; g.lineWidth = 18; g.lineCap = 'butt';
    for (const [dx, dy] of [[-52, 78], [62, 58]]) { g.save(); g.translate(x + dx, y + dy); g.rotate(-0.4); g.beginPath(); g.ellipse(0, 0, 40, 29, 0, 0, TAU); g.fill(); g.restore(); }
    g.beginPath(); g.moveTo(x - 22, y + 74); g.lineTo(x - 22, y - 92); g.moveTo(x + 92, y + 54); g.lineTo(x + 92, y - 112); g.stroke();
    g.beginPath(); g.moveTo(x - 31, y - 92); g.lineTo(x + 101, y - 118); g.lineTo(x + 101, y - 74); g.lineTo(x - 31, y - 48); g.fill();
  }, n);
  for (let i = 0; i < n; i++) b(p[i * 2] * 2, p[i * 2 + 1] * 2, (R3[i] - 0.5) * 0.26, 0);
  return done(b);
}

/** A flat drawing (text, tick, arrow) turned into a slab of beads. */
export function slab(draw, n, scale, depth = 0.7) {
  const b = builder(), p = sample(draw, n);
  for (let i = 0; i < n; i++) b(p[i * 2] * scale, p[i * 2 + 1] * scale, (R3[i] - 0.5) * depth, 0);
  return done(b);
}

/** Write icon `ic` into beads i0 .. i0+n. cols = colour per slot, last one is used for moving signals. */
export function place(P, C, S, i0, n, ic, { at, scale = 1, ry = 0, rx = 0, cols, size = 0.05, bg, mul = 1, t = 0, spin = 0 }) {
  const cy = Math.cos(ry), sy = Math.sin(ry), cx = Math.cos(rx), sx = Math.sin(rx), cz = Math.cos(spin), sz = Math.sin(spin), a = ic.a, f = ic.flow;
  for (let k = 0; k < n; k++) {
    const i = i0 + k, j = i * 3; let x, y, z, c, s = size;
    if (k < ic.m) { const q = k * 5; x = a[q]; y = a[q + 1]; z = a[q + 2]; c = cols[a[q + 3]]; s *= a[q + 4]; }
    else if (k < ic.n) { const q = (k - ic.m) * 7, u = (f[q + 6] + t * 0.22) % 1; x = f[q] + (f[q + 3] - f[q]) * u; y = f[q + 1] + (f[q + 4] - f[q + 1]) * u; z = f[q + 2] + (f[q + 5] - f[q + 2]) * u; c = cols[3]; s *= 0.8; }
    else { P[j] = at[0]; P[j + 1] = at[1]; P[j + 2] = at[2]; S[i] = 0; continue; }
    if (spin) { const X = x * cz - y * sz; y = x * sz + y * cz; x = X; }
    const X = x * cy + z * sy, Z = z * cy - x * sy, Y = y * cx - Z * sx, W = y * sx + Z * cx;
    P[j] = at[0] + X * scale; P[j + 1] = at[1] + Y * scale; P[j + 2] = at[2] + W * scale; S[i] = s;
    C[j] = bg[0] + (c[0] - bg[0]) * mul; C[j + 1] = bg[1] + (c[1] - bg[1]) * mul; C[j + 2] = bg[2] + (c[2] - bg[2]) * mul;
  }
}
