// What Amigo is saying, as numbers the sphere can move with. The sound that actually plays — the answer's sentences
// (Player's one HTMLAudioElement) and the mayor's welcome (its own element) — is routed through the Web Audio API:
//
//     <audio> → MediaElementAudioSourceNode → AnalyserNode → GainNode (mute) → speakers
//
// Each element gets its source node once (the browser allows only one per element, for the element's whole life).
// The route is made only while the AudioContext is running (after a tap): an element routed into a suspended context
// would play silently. Where routing is not possible — Apple devices (iOS/Safari route media through Web Audio
// unreliably, the previous chat.js workarounds rely on plain playback), no Web Audio, a context that is still
// suspended — the loudness envelope the server sends with every sentence (`env`, one hex digit per 1/fps second) is
// read at the element's currentTime instead. Either way `features()` returns the same shape.
import { isApple } from './platform';

export interface AudioFeatures {
  /** 0..1 loudness (dB-mapped RMS) */
  level: number;
  /** raw RMS of the samples (digital full scale) */
  rms: number;
  /** peak absolute sample */
  amp: number;
  /** 0..1 band energies: low ≈ 60–300 Hz, mid ≈ 300–2000 Hz, high ≈ 2–6 kHz */
  low: number; mid: number; high: number;
  /** 0..1 speech rhythm: positive loudness/spectral flux (syllable onsets) */
  onset: number;
  /** true after ~250 ms below the silence floor (or when nothing plays) */
  silent: boolean;
  source: 'analyser' | 'envelope' | 'none';
}

export interface EnvelopeTrack { env: string; fps: number }
type EnvelopeOf = () => EnvelopeTrack | null;

const ZERO: AudioFeatures = { level: 0, rms: 0, amp: 0, low: 0, mid: 0, high: 0, onset: 0, silent: true, source: 'none' };
const clamp01 = (x: number) => (x < 0 ? 0 : x > 1 ? 1 : x);
const dbLevel = (rms: number) => clamp01((20 * Math.log10(rms + 1e-6) + 52) / 40);   // -52 dBFS → 0, -12 dBFS → 1

type AC = typeof AudioContext;
const ACtor: AC | undefined = window.AudioContext || (window as unknown as { webkitAudioContext?: AC }).webkitAudioContext;

class OutputAnalysis {
  private ctx: AudioContext | null = null;
  private analyser: AnalyserNode | null = null;
  private gain: GainNode | null = null;
  private routed = new WeakSet<HTMLMediaElement>();
  private elements: { el: HTMLMediaElement; envOf: EnvelopeOf }[] = [];
  private time: Float32Array | null = null;
  private freq: Uint8Array | null = null;
  private prevFreq: Float32Array | null = null;
  private last: AudioFeatures = ZERO;
  private lastAt = 0;
  private quietSince = 0;
  private slowRms = 0;
  private prevEnv = 0;
  private muted = false;
  /** the resident's volume (0..1) for everything Amigo plays — the mayor's welcome and the answers */
  private volume = (() => { try { const v = Number(localStorage.getItem('amigo.volume')); return v > 0 && v <= 1 ? v : 1; } catch { return 1; } })();
  private volumeListeners = new Set<(v: number) => void>();
  /** routing disabled by platform (Apple) or by ?audioroute=0 (diagnostics) */
  readonly canRoute = !!ACtor && !isApple && new URLSearchParams(location.search).get('audioroute') !== '0';
  /** Apple devices ignore a media element's volume (iOS: read-only). Once the resident lowers the volume there, the
   *  sound is routed through Web Audio after all — its gain is the only volume control iOS allows. */
  private appleVolumeRoute = false;
  private get routing() { return this.canRoute || (this.appleVolumeRoute && !!ACtor); }

  /** call during a tap: creates/resumes the context, then routes the registered elements */
  unlock() {
    if (isApple && this.volume < 1) this.appleVolumeRoute = true;   // a volume chosen earlier on this device
    if (!this.routing) return;
    try {
      if (!this.ctx) {
        this.ctx = new ACtor!();
        this.analyser = this.ctx.createAnalyser();
        this.analyser.fftSize = 1024; this.analyser.smoothingTimeConstant = 0.2;
        this.gain = this.ctx.createGain(); this.gain.gain.value = this.muted ? 0 : this.volume;
        this.analyser.connect(this.gain); this.gain.connect(this.ctx.destination);
        this.time = new Float32Array(this.analyser.fftSize);
        this.freq = new Uint8Array(this.analyser.frequencyBinCount);
        this.prevFreq = new Float32Array(this.analyser.frequencyBinCount);
        this.ctx.addEventListener('statechange', () => this.routeAll());
      }
      if (this.ctx.state !== 'running') void this.ctx.resume().then(() => this.routeAll()).catch(() => {});
      this.routeAll();
    } catch { /* stays on the envelope */ }
  }
  /** an element whose sound should move the sphere; envOf gives the server envelope for the fallback */
  register(el: HTMLMediaElement, envOf: EnvelopeOf) {
    if (!this.elements.some((e) => e.el === el)) this.elements.push({ el, envOf });
    el.volume = this.routed.has(el) ? 1 : this.volume;
    el.addEventListener('play', () => { if (this.ctx && this.ctx.state !== 'running') void this.ctx.resume().catch(() => {}); this.route(el); });
    this.route(el);
  }
  /** the element is no longer used (its source node, if any, stays with it) */
  unregister(el: HTMLMediaElement) { this.elements = this.elements.filter((e) => e.el !== el); }
  private routeAll() { for (const { el } of this.elements) this.route(el); }
  private route(el: HTMLMediaElement) {
    if (!this.ctx || !this.analyser || this.routed.has(el) || this.ctx.state !== 'running') return;
    try {
      this.ctx.createMediaElementSource(el).connect(this.analyser);
      this.routed.add(el);
      el.muted = false;                       // the gain node mutes routed sound (so the analyser still hears it)
      el.volume = 1;                          // … and sets its volume (applied once, after the analyser)
    } catch { /* already has a source, or not allowed: envelope fallback */ }
  }
  isRouted(el: HTMLMediaElement) { return this.routed.has(el); }
  get contextState() { return this.ctx?.state || 'none'; }

  getVolume() { return this.volume; }
  /** the volume buttons / slider on the screen: every playing and future sound follows at once */
  setVolume(v: number) {
    this.volume = Math.min(1, Math.max(0.05, v));
    // iPhone / iPad: route through the gain node from now on (this runs inside the tap, so the context may start)
    if (isApple && !this.appleVolumeRoute && this.volume < 1) { this.appleVolumeRoute = true; this.unlock(); }
    if (this.gain && this.ctx) this.gain.gain.setTargetAtTime(this.muted ? 0 : this.volume, this.ctx.currentTime, 0.03);
    for (const { el } of this.elements) if (!this.routed.has(el)) el.volume = this.volume;
    try { localStorage.setItem('amigo.volume', String(this.volume)); } catch { /* private mode: this visit only */ }
    this.volumeListeners.forEach((f) => f(this.volume));
  }
  onVolume(f: (v: number) => void) { this.volumeListeners.add(f); return () => { this.volumeListeners.delete(f); }; }

  setMuted(m: boolean) {
    this.muted = m;
    if (this.gain && this.ctx) this.gain.gain.setTargetAtTime(m ? 0 : this.volume, this.ctx.currentTime, 0.03);
    for (const { el } of this.elements) el.muted = m && !this.routed.has(el);
  }

  private playing() { return this.elements.find(({ el }) => !el.paused && !el.ended && el.currentTime > 0) || null; }

  /** current features; cached for 8 ms so the render loop and the barge-in watcher can both ask */
  features(): AudioFeatures {
    const now = performance.now();
    if (now - this.lastAt < 8) return this.last;
    this.lastAt = now;
    const p = this.playing();
    let f: AudioFeatures;
    if (!p) f = ZERO;
    else if (this.routed.has(p.el) && this.analyser && this.ctx?.state === 'running') f = this.fromAnalyser();
    else f = this.fromEnvelope(p.el, p.envOf());
    // silence: below the floor for 250 ms
    if (f.rms < 0.006) { this.quietSince = this.quietSince || now; } else this.quietSince = 0;
    f.silent = !p || (this.quietSince > 0 && now - this.quietSince > 250);
    this.last = f;
    return f;
  }

  private fromAnalyser(): AudioFeatures {
    const an = this.analyser!, t = this.time!, fr = this.freq!, pf = this.prevFreq!;
    an.getFloatTimeDomainData(t);
    an.getByteFrequencyData(fr);
    let s = 0, pk = 0;
    for (let i = 0; i < t.length; i++) { const v = t[i]; s += v * v; const a = v < 0 ? -v : v; if (a > pk) pk = a; }
    const rms = Math.sqrt(s / t.length);
    const hz = this.ctx!.sampleRate / an.fftSize;
    const band = (lo: number, hi: number) => {
      const a = Math.max(1, Math.floor(lo / hz)), b = Math.min(fr.length - 1, Math.ceil(hi / hz));
      let sum = 0; for (let i = a; i <= b; i++) sum += fr[i]; return sum / ((b - a + 1) * 255);
    };
    // spectral flux over the speech range (positive changes only) → syllable onsets
    let flux = 0; const top = Math.min(fr.length, Math.ceil(4000 / hz));
    for (let i = 1; i < top; i++) { const m = fr[i] / 255; const d = m - pf[i]; if (d > 0) flux += d; pf[i] = m; }
    flux /= top;
    this.slowRms = this.slowRms * 0.92 + rms * 0.08;
    const rise = Math.max(0, rms - this.slowRms * 1.15) / (this.slowRms + 0.02);
    return {
      level: dbLevel(rms), rms, amp: pk,
      // byte spectrum is dB-scaled (minDecibels..maxDecibels → 0..255): a band's mean is mapped from its typical speech range
      low: clamp01((band(60, 300) - 0.3) / 0.5), mid: clamp01((band(300, 2000) - 0.28) / 0.5), high: clamp01((band(2000, 6000) - 0.18) / 0.45),
      onset: clamp01(flux * 9 + rise * 0.6), silent: false, source: 'analyser',
    };
  }

  private fromEnvelope(el: HTMLMediaElement, tr: EnvelopeTrack | null): AudioFeatures {
    if (!tr?.env) return { ...ZERO, source: 'envelope' };
    const i = Math.floor((el.currentTime + 0.04) * (tr.fps || 25));
    const lvl = i < tr.env.length ? parseInt(tr.env[i], 16) / 15 : 0;
    const d = lvl - this.prevEnv; this.prevEnv = lvl;
    const rms = lvl * 0.2;
    // no spectrum here: bands are shaped from the loudness and its change (consonants ≈ quick rises)
    return { level: lvl, rms, amp: lvl * 0.6, low: lvl * 0.9, mid: lvl * 0.75, high: clamp01(Math.abs(d) * 2.2), onset: clamp01(d * 3), silent: false, source: 'envelope' };
  }
}

export const output = new OutputAnalysis();
