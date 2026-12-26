import { Engine, clamp } from './engine.js';
import { MAIN, APPENDIX, SECTIONS } from './slides.js';
import * as S from './scenes.js';
import { D } from './data.js';
import { audio } from './audio.js';

const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const ALL = [...MAIN, ...APPENDIX], NM = MAIN.length;
const stage = $('#stage'), labelsBox = $('#labels'), slidesBox = $('#slides');
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
const fa = (n) => String(n).replace(/\d/g, (d) => '۰۱۲۳۴۵۶۷۸۹'[d]);

// ---------------------------------------------------------------- build slides
ALL.forEach((s, i) => {
  const el = document.createElement('section');
  el.className = `slide ${s.cls || ''}`; el.innerHTML = s.html; el.inert = true;
  el.setAttribute('aria-label', s.title); el.dataset.i = i;
  slidesBox.append(el); s.el = el;
});

let engine = null;
try { engine = new Engine($('#gl')); } catch (e) { document.documentElement.classList.add('no-gl'); console.warn('WebGL is not available', e); }

// ---------------------------------------------------------------- navigation
let cur = -1, step = 0, labels = [];
const label = (i) => (i < NM ? fa(i + 1) : `پ${fa(i - NM + 1)}`);

function setLabels(sc) {
  labelsBox.replaceChildren(); labels = [];
  for (const L of sc.labels || []) {
    const el = document.createElement('div'); el.className = `lb ${L.cls || ''}`; el.style.opacity = 0;
    const inner = document.createElement('div'); el.append(inner);
    if (typeof L.html === 'string') inner.innerHTML = L.html;
    labelsBox.append(el); labels.push({ ...L, el, inner });
  }
}

function applyStep(s, first) {
  $$('[data-on]', s.el).forEach((e) => e.classList.toggle('on', step >= +e.dataset.on));
  if (s.scene === S.effects) s.scene.step = step;
  if (s.scene === S.questions) s.scene.rev.fill(step);
  if (s.scene === S.rerank) setLam([0, 3, 4, 5][step], first);
  else if (!first) engine?.to(s.scene, { dur: reduced ? 0.01 : 1.3, sameScene: true });
}

function go(i, st = 0) {
  i = clamp(i, 0, ALL.length - 1);
  const s = ALL[i], changed = i !== cur;
  st = clamp(st, 0, s.steps || 0);
  if (!changed && st === step) return;
  step = st;
  if (changed) {
    ALL[cur]?.scene.pick?.(-1e4, -1e4, engine); hideTip(); audio.quiet = s.scene === S.matrix;
    const same = cur >= 0 && ALL[cur].scene === s.scene;
    if (cur >= 0) { ALL[cur].el.classList.remove('on'); ALL[cur].el.inert = true; }
    cur = i; s.el.inert = false; s.el.classList.add('on');
    applyStep(s, true); s.scene.enter?.(); showStation();
    if (!same) { setLabels(s.scene); engine?.to(s.scene, { dur: reduced ? 0.01 : 2 }); }
    document.body.dataset.kind = i === 0 || i === NM - 1 ? 'cover' : i >= NM ? 'app' : 'main';
  } else applyStep(s, false);
  history.replaceState(null, '', `#${i < NM ? i + 1 : 'a' + (i - NM + 1)}${step ? '.' + step : ''}`);
  chrome(); presenter.sync();
}
const next = () => { const s = ALL[cur]; if (step < (s.steps || 0)) go(cur, step + 1); else if (cur !== NM - 1 && cur !== ALL.length - 1) go(cur + 1); };
const prev = () => { if (step > 0) go(cur, step - 1); else if (cur === NM) go(NM - 1); else if (cur > 0) go(cur - 1, ALL[cur - 1].steps || 0); };

// ---------------------------------------------------------------- transport bar (a music-player scrubber)
const bar = $('#bar');
const wave = (i) => Array.from({ length: 11 }, (_, k) => { const n = i * 11 + k; return `<i style="--h:${(0.2 + 0.8 * Math.abs(Math.sin(n * 0.71) * Math.sin(n * 0.23 + 1.1))).toFixed(2)};--d:${((n * 0.37) % 1).toFixed(2)}s"></i>`; }).join('');
SECTIONS.forEach(([name, from], k) => {
  const to = SECTIONS[k + 1]?.[1] ?? NM, seg = document.createElement('div');
  seg.className = 'seg'; seg.style.flexGrow = to - from;
  seg.innerHTML = `<div class="ticks">${Array.from({ length: to - from }, (_, j) => `<button data-go="${from + j}" aria-label="اسلاید ${fa(from + j + 1)}: ${MAIN[from + j].title}" data-tip="${fa(from + j + 1)}. ${MAIN[from + j].title}">${wave(from + j)}</button>`).join('')}</div><span>${name}</span>`;
  bar.append(seg);
});
function chrome() {
  const m = Math.min(cur, NM); // in the appendix the whole talk is behind us
  $$('[data-go]', bar).forEach((b) => { const i = +b.dataset.go; b.classList.toggle('past', i < m); b.classList.toggle('now', i === m); if (i === cur) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current'); });
  $('[data-act=prev]').disabled = cur === 0 && step === 0; $('[data-act=next]').disabled = (cur === NM - 1 || cur === ALL.length - 1) && step >= (ALL[cur].steps || 0);
  $('#count').textContent = cur < NM ? `${fa(cur + 1)} از ${fa(NM)}` : `پشتیبان ${fa(cur - NM + 1)} از ${fa(APPENDIX.length)}`;
}

// ---------------------------------------------------------------- index overlay
const idx = $('#index');
const item = (s, i) => `<li><button data-go="${i}"><span>${label(i)}</span>${s.title}</button></li>`;
$('#ix-main').innerHTML = MAIN.map((s, i) => item(s, i)).join('');
$('#ix-app').innerHTML = APPENDIX.map((s, i) => item(s, i + NM)).join('');
const toggleIndex = (on = idx.hidden) => { idx.hidden = !on; if (on) ($(`[data-go="${cur}"]`, idx) || $('button', idx)).focus(); };

// ---------------------------------------------------------------- slide 3: latent space
const bars = $$('[data-bar]'), vals = $$('[data-val]');
S.latent.onscore = () => S.latent.tracks.forEach((_, k) => { const v = S.latent.score(k); bars[k].style.transform = `scaleX(${clamp(v)})`; vals[k].textContent = v.toFixed(2); });
S.latent.onscore();
$('[data-angle]').addEventListener('input', (e) => { S.latent.goal = +e.target.value; });
S.latent.onangle = (a) => { $('[data-angle]').value = a; };

// ---------------------------------------------------------------- slide 5: stations, slide 6: one answer at a time
function showStation() { $$('[data-st]').forEach((b) => { const on = S.loop.foc === +b.dataset.st; b.classList.toggle('off', S.loop.foc >= 0 && !on); b.setAttribute('aria-pressed', on); }); }
S.loop.onstation = (k) => { S.loop.foc = S.loop.foc === k ? -1 : k; showStation(); audio.play([4, 7, 2, 5][k], 0.22); };
S.questions.onreveal = (g) => {
  const q = S.questions, el = ALL[cur].el; q.rev[g] = 1 - q.rev[g]; $$('.res', el)[g].classList.toggle('on', !!q.rev[g]); audio.play(g * 2 + 3, 0.22);
  if (q.rev.every((v) => v)) step = 1; else step = 0;
  chrome(); presenter.sync(); engine?.to(q, { dur: reduced ? 0.01 : 1.1, sameScene: true });
};

// ---------------------------------------------------------------- slide 4: NDCG
function showNdcg() {
  const h = [...S.ndcg.hits].sort((a, b) => a - b), w = h.map((r) => S.ndcg.W[r]), dcg = w[0] + w[1];
  $('[data-dcg]').textContent = `${w[0].toFixed(2)} + ${w[1].toFixed(2)} = ${dcg.toFixed(2)}`;
  $('[data-ndcg]').textContent = (dcg / (S.ndcg.W[0] + S.ndcg.W[1])).toFixed(2);
  $$('[data-slot]').forEach((b) => b.classList.toggle('hit', h.includes(+b.dataset.slot)));
}
function moveHit(r) {
  const h = S.ndcg.hits; if (h.includes(r)) return;
  h[Math.abs(h[0] - r) <= Math.abs(h[1] - r) ? 0 : 1] = r;
  showNdcg(); engine?.to(S.ndcg, { dur: 0.7, sameScene: true });
}

S.ndcg.onhit = moveHit;

// ---------------------------------------------------------------- slide 10: re-ranking
const CH = { popLift: { min: -0.7, max: 1.9, f: (v) => v.toFixed(2).replace('-', '−') }, ndcg: { min: 0, max: 0.016, f: (v) => v.toFixed(4) } };
for (const [k, c] of Object.entries(CH)) {
  const X = (i) => 44 + i * 62, Y = (v) => 40 + (1 - (v - c.min) / (c.max - c.min)) * 170;
  $(`[data-chart=${k}]`).innerHTML = `<svg viewBox="0 0 400 262" dir="ltr" role="img" aria-label="${k}: ${D.lam.map((l, i) => `λ=${l}: ${c.f(D[k][i])}`).join(', ')}">
    <line x1="24" x2="376" y1="${Y(0)}" y2="${Y(0)}" class="ax"/><polyline points="${D[k].map((v, i) => `${X(i)},${Y(v)}`).join(' ')}"/>
    ${D[k].map((v, i) => `<g class="pt" data-lam="${i}"><rect x="${X(i) - 30}" y="0" width="60" height="262"/><circle cx="${X(i)}" cy="${Y(v)}" r="6"/><text x="${X(i)}" y="${Y(v) - 17}" class="v">${c.f(v)}</text><text x="${X(i)}" y="254" class="x">${D.lam[i]}</text></g>`).join('')}</svg>`;
}
function setLam(i, first) {
  S.rerank.li = i;
  $$('[data-lam]').forEach((e) => { e.classList.toggle('on', +e.dataset.lam === i); if (e.tagName === 'BUTTON') e.setAttribute('aria-pressed', +e.dataset.lam === i); });
  $('[data-pl]').textContent = D.popLift[i].toFixed(2).replace('-', '−');
  $('[data-hd]').textContent = `${Math.round(D.head[i] * 100)}%`;
  const c = Math.round((D.cov[i] / D.cov[0] - 1) * 100); $('[data-cv]').textContent = `${c ? '+' : ''}${c}%`;
  $('[data-verdict]').textContent = ['مدل دست‌نخورده: پیشنهادها ۲٫۶۶ برابر محبوب‌تر از تاریخچه‌ی کاربر.', 'اثر کوچک، دقت تقریباً ثابت.', 'سوگیری کمتر، دقت تقریباً ثابت.',
    'سوگیری یک‌سوم کمتر، پوشش بیشتر، بدون افت معنادار دقت.', 'سوگیری دو سوم کمتر، دقت هنوز نیفتاده.', 'زیاده‌روی: پیشنهادها از سلیقه‌ی کاربر هم گمنام‌ترند و دقت می‌افتد.'][i];
  if (!first) engine?.to(S.rerank, { dur: reduced ? 0.01 : 1.4, sameScene: true });
}

// ---------------------------------------------------------------- presenter window
const presenter = {
  w: null, t0: null,
  open() {
    if (this.w && !this.w.closed) { this.w.focus(); return; }
    this.w = open('', 'yambda-presenter', 'width=980,height=720');
    if (!this.w) { alert('مرورگر پنجره‌ی ارائه‌دهنده را بست. اجازه‌ی pop-up بدهید و دوباره S را بزنید.'); return; }
    const css = $('style').textContent, d = this.w.document;
    d.open(); d.write(`<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8"><title>نمای ارائه‌دهنده</title><style>${css}</style></head><body class="pv">
      <header><b id="who"></b><span id="n"></span><button id="rst">شروع دوباره‌ی زمان</button><time id="clk" dir="ltr">0:00</time></header>
      <h1 id="t"></h1><p id="notes"></p><p id="tip"></p><footer><button id="pr">قبلی</button><button id="nx">بعدی</button><span id="up"></span></footer></body></html>`); d.close();
    d.getElementById('nx').onclick = next; d.getElementById('pr').onclick = prev; d.getElementById('rst').onclick = () => { this.t0 = Date.now(); this.tick(); };
    d.addEventListener('keydown', onKey);
    this.t0 ||= Date.now(); clearInterval(this.iv); this.iv = setInterval(() => this.tick(), 500); this.sync(); this.tick();
  },
  tick() {
    if (!this.w || this.w.closed) { clearInterval(this.iv); return; }
    const s = Math.floor((Date.now() - this.t0) / 1000), c = this.w.document.getElementById('clk');
    c.textContent = `${(s / 60) | 0}:${String(s % 60).padStart(2, '0')}`; c.className = s > 600 ? 'over' : s > 300 ? 'half' : '';
  },
  sync() {
    if (!this.w || this.w.closed) return;
    const s = ALL[cur], g = (i) => this.w.document.getElementById(i), nx = cur !== NM - 1 && ALL[cur + 1];
    g('who').textContent = s.who; g('n').textContent = `اسلاید ${label(cur)}${s.steps ? `، مرحله‌ی ${fa(step + 1)} از ${fa(s.steps + 1)}` : ''}`;
    g('t').textContent = s.title; g('notes').textContent = s.notes; g('tip').textContent = s.tip || '';
    g('up').textContent = step < (s.steps || 0) ? 'بعدی: مرحله‌ی بعد همین اسلاید' : nx ? `بعدی: ${nx.title}` : 'پایان';
  },
};

// ---------------------------------------------------------------- input
const full = () => (document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen?.());
const tool = (n) => $(`#nav [data-act=${n}]`);
const sound = () => { tool('sound').setAttribute('aria-pressed', audio.toggle()); };
const calm = () => { if (!engine) return; engine.calm = !engine.calm; tool('calm').setAttribute('aria-pressed', engine.calm); };
document.addEventListener('fullscreenchange', () => tool('full').setAttribute('aria-pressed', !!document.fullscreenElement));
let typed = '';
function onKey(e) {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  const range = e.target?.matches?.('input[type=range]'), btn = e.target?.closest?.('button'), k = e.key, c = e.code;
  if (range && k.startsWith('Arrow')) return;
  if (btn && (k === ' ' || (k === 'Enter' && !typed))) return;
  if (!idx.hidden && k !== 'Escape' && c !== 'KeyG') return;
  if (/^[0-9]$/.test(k)) { typed = (typed + k).slice(-2); setTimeout(() => (typed = ''), 1500); return; }
  if (k === 'Enter' && typed) { go(Math.min(+typed, NM) - 1); typed = ''; e.preventDefault(); return; }
  if (['ArrowRight', 'ArrowDown', 'PageDown', ' ', 'Enter'].includes(k)) next();
  else if (['ArrowLeft', 'ArrowUp', 'PageUp', 'Backspace'].includes(k)) prev();
  else if (k === 'Home') go(0); else if (k === 'End') go(NM - 1);
  else if (k === 'Escape') { if (idx.hidden) return; toggleIndex(false); }
  else if (c === 'KeyG') toggleIndex(); else if (c === 'KeyS') presenter.open(); else if (c === 'KeyF') full();
  else if (c === 'KeyR') S.race.enter(); else if (c === 'KeyM') calm(); else if (c === 'KeyA') sound();
  else return;
  e.preventDefault();
}
addEventListener('keydown', onKey);
document.addEventListener('click', (e) => {
  const t = e.target.closest('[data-go],[data-slot],[data-lam],[data-replay],[data-act],[data-st]'); if (!t) return;
  const d = t.dataset;
  if (d.go !== undefined) { toggleIndex(false); go(+d.go); } else if (d.slot) moveHit(+d.slot); else if (d.lam) setLam(+d.lam); else if (d.st) S.loop.onstation(+d.st);
  else if (d.replay !== undefined) S.race.enter();
  else ({ index: () => toggleIndex(), close: () => toggleIndex(false), notes: () => presenter.open(), full, next, prev, sound, calm })[d.act]();
  if (!e.detail) return; t.blur?.(); // mouse clicks must not steal the space bar from navigation
});
const gl = $('#gl'), tipEl = $('#hint');
const toStage = (e) => { const s = Math.min(innerWidth / 1920, innerHeight / 1080); return [960 + (e.clientX - innerWidth / 2) / s, 540 + (e.clientY - innerHeight / 2) / s]; };
function hideTip() { tipEl.hidden = true; gl.style.cursor = ''; }
function showTip(html, x, y) { // window pixels
  tipEl.innerHTML = html; tipEl.hidden = false; const w = tipEl.offsetWidth, h = tipEl.offsetHeight;
  tipEl.style.transform = `translate(${clamp(x - w / 2, 8, innerWidth - w - 8)}px, ${y - h - 22 < 4 ? y + 26 : y - h - 22}px)`;
}
function hover(e) {
  const sc = ALL[cur]?.scene, html = sc?.pick?.(...toStage(e), engine);
  if (html) { showTip(html, e.clientX, e.clientY); gl.style.cursor = sc.click || sc.grab ? 'pointer' : 'default'; } else hideTip();
}
let drag = null;
if (engine) {
  gl.addEventListener('pointerdown', (e) => {
    const sc = ALL[cur].scene, p = toStage(e); gl.setPointerCapture(e.pointerId);
    drag = { x: e.clientX, y: e.clientY, yaw: engine.yawT, pitch: engine.pitchT, far: false, own: !!sc.grab?.(...p, engine) };
  });
  gl.addEventListener('pointermove', (e) => {
    engine.m.x = (e.clientX / innerWidth) * 2 - 1; engine.m.y = 1 - (e.clientY / innerHeight) * 2; engine.m.on = true;
    if (!drag) { hover(e); return; }
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y; if (Math.hypot(dx, dy) > 6) drag.far = true;
    if (drag.own) { hideTip(); ALL[cur].scene.dragTo(...toStage(e), engine); } else if (drag.far) { hideTip(); engine.yawT = drag.yaw - dx * 0.004; engine.pitchT = clamp(drag.pitch - dy * 0.003, -0.7, 0.7); }
  });
  gl.addEventListener('pointerup', (e) => {
    const d = drag; drag = null; if (!d || d.far || d.own) return;
    hover(e); ALL[cur].scene.click?.(); hover(e); engine.ripple(e.clientX, e.clientY); audio.play(Math.floor((e.clientX / innerWidth) * 10), 0.14);
  });
  gl.addEventListener('pointercancel', () => (drag = null));
  gl.addEventListener('pointerleave', () => { engine.m.on = false; ALL[cur]?.scene.pick?.(-1e4, -1e4, engine); hideTip(); });
}
// names of the control buttons, shown above them
const nav = $('#nav');
const navTip = (e) => { const b = e.target.closest('[data-tip]'); if (!b) return; const r = b.getBoundingClientRect(); showTip(b.dataset.tip, r.left + r.width / 2, r.top + 8); };
nav.addEventListener('pointerover', navTip); nav.addEventListener('focusin', (e) => { if (e.target.matches(':focus-visible')) navTip(e); });
nav.addEventListener('pointerout', hideTip); nav.addEventListener('focusout', hideTip);

// ---------------------------------------------------------------- frame loop
function resize() { const s = Math.min(innerWidth / 1920, innerHeight / 1080); stage.style.transform = `translate(-50%, -50%) scale(${s})`; engine?.resize(); }
addEventListener('resize', resize); resize();
function drawLabels() {
  const a = clamp((engine.k - 0.6) / 0.3);
  for (const L of labels) {
    const [x, y] = engine.project(...(typeof L.at === 'function' ? L.at() : L.at));
    L.el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
    const o = L.when && !L.when() ? 0 : L.shown ? 1 : a; if (a >= 1) L.shown = true; L.el.style.opacity = o;
    if (typeof L.html === 'function') { const h = L.html(); if (h !== L.last) { L.inner.innerHTML = h; L.last = h; } }
  }
}
let last = 0;
function frame(now) { const dt = Math.min(0.05, (now - last) / 1000); last = now; audio.update(); if (engine && cur >= 0) { engine.frame(dt); drawLabels(); } requestAnimationFrame(frame); }

function fromHash() { const m = /^#(a?)(\d+)(?:\.(\d+))?$/.exec(location.hash); return m ? [(m[1] ? NM : 0) + +m[2] - 1, +(m[3] || 0)] : [0, 0]; }
addEventListener('hashchange', () => go(...fromHash()));
if (reduced) calm();
document.fonts.load('800 40px Vazirmatn', '؟%0').finally(() => document.fonts.ready.then(() => {
  showNdcg(); go(...fromHash()); showNdcg(); requestAnimationFrame((t) => { last = t; frame(t); });
}));
const obs = new MutationObserver(() => { if (ALL[cur]?.scene === S.ndcg) showNdcg(); }); obs.observe(labelsBox, { childList: true });

window.__deck = { go, next, prev, total: ALL.length, main: NM, settle(sec = 0) { if (engine) { engine.finish(); for (let i = 0; i < sec * 20; i++) engine.frame(0.05); engine.finish(); engine.frame(0.016); drawLabels(); } } };
