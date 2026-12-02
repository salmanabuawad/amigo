// Audio playback: one queue, never two sounds (ported from static/chat.js). Each item is a promise of a spoken
// sentence ({url, env, fps} from /api/public/voice/speak, or a plain URL such as the waiting phrase); the caption follows
// the audio phrase by phrase. Without a voice for the language, the sentence is shown as timed captions only.
// The element is registered with the output analysis (audio/analysis.ts): its sound drives the sphere, and the
// sentence's server loudness envelope is the fallback where the element cannot be routed through Web Audio.
import { diag, isApple, SILENCE } from './platform';
import { phrasesOf } from './speech';
import { output } from './analysis';

export type Spoken = { url: string; env: string; fps: number } | string | null;
interface Item { p: Promise<Spoken>; g: number; text: string; id: number; env?: string; fps?: number; phrases?: string[] }

export interface PlayerHooks {
  caption: (text: string) => void;
  /** a sentence started playing (or is being captioned without a voice); id = the id given to enqueue (-1: none) */
  speaking: (id: number) => void;
  idle: () => void;
  /** the browser refused to play without a recent tap */
  blocked: () => void;
}

export class Player {
  readonly el: HTMLAudioElement;
  private queue: Item[] = [];
  private playing = false;
  gen = 0;
  current: Item | null = null;
  blocked = false;
  unlocked = false;

  constructor(public hooks: PlayerHooks) {
    this.el = new Audio(); this.el.preload = 'auto'; this.el.setAttribute('playsinline', ''); this.el.volume = 1;
    try { const s = (navigator as Navigator & { audioSession?: { type: string } }).audioSession; if (s) s.type = 'playback'; } catch { /* Safari 17+: loudspeaker */ }
    this.el.addEventListener('ended', () => { void this.next(); });
    this.el.addEventListener('timeupdate', () => {   // the caption line follows the audio phrase by phrase
      const it = this.current; const d = this.el.duration;
      if (!it || !it.phrases?.length || !d || !isFinite(d)) return;
      this.hooks.caption(it.phrases[Math.min(it.phrases.length - 1, Math.floor((this.el.currentTime / d) * it.phrases.length))]);
    });
    this.el.addEventListener('error', () => { if (this.el.getAttribute('src')) { diag('media-error', this.el.error && this.el.error.code); void this.next(); } });
    output.register(this.el, () => (this.current?.env ? { env: this.current.env, fps: this.current.fps || 25 } : null));
  }
  enqueue(loader: () => Promise<Spoken>, text = '', id = -1) {
    const g = this.gen; const p = loader().catch(() => null); this.queue.push({ p, g, text, id });
    if (!this.playing) void this.next();
  }
  async next(): Promise<void> {
    const item = this.queue.shift();
    if (!item) { this.playing = false; this.current = null; this.hooks.idle(); return; }
    this.playing = true;
    const got = await item.p;
    if (item.g !== this.gen) return;
    const url = got && typeof got === 'object' ? got.url : got;
    item.env = got && typeof got === 'object' ? got.env : ''; item.fps = (got && typeof got === 'object' && got.fps) || 25;
    this.current = item; item.phrases = phrasesOf(item.text);
    if (!url) {                                   // no voice for this language: show the sentence as captions only
      if (item.text) { this.hooks.speaking(item.id); await this.captionsOnly(item.phrases, item.g); }
      if (item.g === this.gen) void this.next();
      return;
    }
    this.el.src = url;
    this.hooks.caption(item.phrases[0] || '');
    try {
      await this.el.play(); this.blocked = false; this.hooks.speaking(item.id); diag('play', 'ok');
    } catch (e) {
      const err = e as DOMException | undefined;
      diag('play-fail', `${err && err.name}: ${err && err.message}`);
      if (err && err.name === 'NotAllowedError') {   // blocked by the browser's autoplay rule: ask for one tap
        this.blocked = true; this.queue.unshift({ p: Promise.resolve(got), g: this.gen, text: item.text, id: item.id }); this.playing = false;
        this.hooks.blocked(); return;
      }
      if (err && err.name === 'AbortError') return;   // stop() during the start: the queue is already reset
      void this.next();
    }
  }
  private async captionsOnly(phrases: string[], gen: number) {
    for (const ph of phrases) {
      if (this.gen !== gen) return;
      this.hooks.caption(ph);
      await new Promise((r) => setTimeout(r, Math.max(900, ph.length * 75)));
    }
  }
  resume() { this.blocked = false; this.unlocked = false; if (!this.playing) void this.next(); }
  stop() {
    this.gen++; this.queue = []; this.current = null;
    this.el.pause(); this.el.removeAttribute('src'); this.el.load(); this.playing = false;
  }
  get busy() { return this.playing || this.queue.length > 0; }
  /** iPhone (Safari and Chrome): sound may only start after a tap — play a real silent clip during the tap.
   *  The same tap starts (or resumes) the Web Audio context that the sphere's analyser listens on. */
  unlock() {
    output.unlock();
    if (this.unlocked || this.playing) return;
    this.el.src = isApple ? '/static/silence.mp3' : SILENCE;
    const p = this.el.play();
    if (p && p.then) p.then(() => { this.unlocked = true; diag('unlock', 'ok'); }).catch((e) => { this.unlocked = false; diag('unlock-fail', e && e.name); });
    else this.unlocked = true;
  }
}
