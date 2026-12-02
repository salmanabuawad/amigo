// Amigo's mouth follows each spoken answer, from the loudness track (`env`, one hex digit per frame) the server returns
// with every sentence: the illustrated robot's mouth opens (--mouth on svg.amigo), or in video mode a mouth-shape tile
// from the viseme sheet is drawn over the face (canvas.lips inside .amigo-video.avatar-big). Ported from static/chat.js;
// it writes to those elements directly (25 times a second) instead of going through React state.
import type { AvatarConfig } from '../api';

export interface SpeechItem { env: string; fps: number }

export function createLips(getCfg: () => AvatarConfig) {
  let raf = 0, el: HTMLAudioElement | null = null, item: SpeechItem | null = null, sheet: HTMLImageElement | null = null;
  let lastLvl = -1, smooth = 0;
  const load = () => {
    const v = getCfg().visemes;
    if (!v || sheet) return sheet;
    sheet = new Image(); sheet.decoding = 'async'; sheet.src = v.url;
    return sheet;
  };
  const boxes = () => document.querySelectorAll<HTMLElement>('.amigo-video');
  function draw(lvl: number) {
    const v = getCfg().visemes, img = sheet;
    if (!v || !img || !img.complete || !img.naturalWidth) return false;
    const tile = Math.max(0, Math.min(v.levels - 1, lvl));
    const sx = (tile % v.cols) * v.tile_w, sy = Math.floor(tile / v.cols) * v.tile_h;
    for (const b of boxes()) {
      if (!b.classList.contains('avatar-big')) continue;          // the face area is placed exactly only in the full view
      const c = b.querySelector<HTMLCanvasElement>('canvas.lips');
      if (!c) continue;
      c.getContext('2d')?.drawImage(img, sx, sy, v.tile_w, v.tile_h, 0, 0, v.tile_w, v.tile_h);
      b.dataset.lips = 'on';
    }
    return true;
  }
  function svgMouth(level: number) {       // the illustrated robot: its mouth opens with the voice
    for (const m of document.querySelectorAll<SVGElement>('svg.amigo')) { m.dataset.lips = 'on'; m.style.setProperty('--mouth', level.toFixed(3)); }
  }
  function tick() {               // a 40 ms timer (25 a second, the loudness track's rate); keeps running where
    if (!el || !item || el.paused) return;   // animation frames are paused (background panes, low-power modes)
    const env = item.env, i = Math.floor((el.currentTime + 0.04) * item.fps);   // a frame ahead: the eye sees the mouth late
    const raw = i < env.length ? parseInt(env[i], 16) / 15 : 0;
    smooth = raw > smooth ? smooth * 0.35 + raw * 0.65 : smooth * 0.55 + raw * 0.45;   // open fast, close a bit slower
    const cfg = getCfg();
    if (cfg.mode !== 'video') { svgMouth(smooth); return; }
    const lvl = Math.round(smooth * ((cfg.visemes?.levels || 16) - 1));
    if (lvl !== lastLvl) { if (draw(lvl)) lastLvl = lvl; }
  }
  return {
    start(audioEl: HTMLAudioElement, it: SpeechItem) {
      const cfg = getCfg();
      if (!it?.env || (cfg.mode === 'video' && !cfg.visemes)) return;
      if (cfg.mode === 'video') load();
      el = audioEl; item = it; smooth = 0; lastLvl = -1;
      clearInterval(raf); raf = window.setInterval(tick, 40);
    },
    stop() {
      clearInterval(raf); raf = 0; el = null; item = null; lastLvl = -1;
      for (const b of boxes()) delete b.dataset.lips;
      for (const m of document.querySelectorAll<SVGElement>('svg.amigo')) { delete m.dataset.lips; m.style.removeProperty('--mouth'); }
    },
    preload: load,
  };
}
export type Lips = ReturnType<typeof createLips>;
