// Optional sound, off by default: a small generative synth whose spectrum also drives the equalisers.
const SCALE = [0, 3, 5, 7, 10, 12, 15, 17, 19, 22];
export const audio = {
  on: false, quiet: false, ctx: null, bands: new Float32Array(32), n: 0,
  init() {
    const c = (this.ctx = new AudioContext()), g = (this.out = c.createGain()), d = c.createDelay(1), f = c.createGain(), an = (this.an = c.createAnalyser());
    g.gain.value = 0; d.delayTime.value = 0.36; f.gain.value = 0.34; an.fftSize = 128; an.smoothingTimeConstant = 0.82;
    g.connect(d); d.connect(f); f.connect(d); f.connect(an); g.connect(an); an.connect(c.destination); this.raw = new Uint8Array(an.frequencyBinCount);
  },
  toggle() {
    if (!this.ctx) this.init();
    this.on = !this.on; this.ctx.resume(); this.out.gain.linearRampToValueAtTime(this.on ? 0.5 : 0, this.ctx.currentTime + 0.25);
    clearInterval(this.iv); if (this.on) this.iv = setInterval(() => this.beat(), 240);
    return this.on;
  },
  /** k = step on a pentatonic scale */
  play(k, vol = 0.16, len = 0.7, type = 'triangle') {
    if (!this.on) return;
    const c = this.ctx, o = c.createOscillator(), g = c.createGain(), t = c.currentTime;
    o.type = type; o.frequency.value = 196 * 2 ** (SCALE[((k % 10) + 10) % 10] / 12);
    if (type === 'sine') o.frequency.value /= 4;
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(vol, t + 0.012); g.gain.exponentialRampToValueAtTime(0.0008, t + len);
    o.connect(g); g.connect(this.out); o.start(t); o.stop(t + len + 0.05);
  },
  beat() {
    const n = this.n++; if (this.quiet) return;
    if (n % 8 === 0) this.play([0, 3, 1, 4][(n / 8) % 4 | 0], 0.4, 1.7, 'sine');
    if ([1, 0, 1, 1, 0, 1, 0, 1][n % 8]) this.play((n * 3 + ((n / 16) | 0) * 2) % 10, 0.12);
  },
  update() {
    if (!this.an) return;
    if (this.on) this.an.getByteFrequencyData(this.raw);
    for (let i = 0; i < 32; i++) this.bands[i] = this.on ? this.raw[i] / 255 : this.bands[i] * 0.94;
  },
};
