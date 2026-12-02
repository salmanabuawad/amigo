// The sphere without WebGL: a light Canvas 2D drawing driven by the same state machine and audio (sphere/driver.ts).
// Also shown for the first moments while the three.js chunk loads, so the screen is never empty.
import { useEffect, useRef } from 'react';
import { driver } from './driver';

type RGB = [number, number, number];
const mix = (a: RGB, b: RGB, t: number): RGB => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
function grade(c: RGB, alert: number, desat: number): RGB {
  const l = c[0] * 0.299 + c[1] * 0.587 + c[2] * 0.114;
  const k = l * 1.7 + 0.04;
  let o = mix(c, [1 * k, 0.64 * k, 0.24 * k], alert * 0.55);
  o = mix(o, [l * 0.8, l * 0.88, l], desat);
  return o;
}
const rgba = (c: RGB, a: number) => `rgba(${Math.round(Math.min(1, c[0]) * 255)},${Math.round(Math.min(1, c[1]) * 255)},${Math.round(Math.min(1, c[2]) * 255)},${Math.max(0, Math.min(1, a)).toFixed(3)})`;

const N_PART = 140;
const seeds = Array.from({ length: N_PART }, () => ({
  r: 1.1 + Math.pow(Math.random(), 1.7) * 0.6, a: Math.random() * Math.PI * 2, tilt: Math.random() * Math.PI,
  s: (0.4 + Math.random()) * (Math.random() < 0.5 ? -1 : 1), z: Math.random(), tw: Math.random() * 40,
}));
const blobs = [0, 1, 2, 3, 4].map((i) => ({ r: 0.25 + i * 0.1, a: i * 1.26, s: 0.6 + i * 0.15, size: 0.55 - i * 0.05, c: i % 2 }));

export function Sphere2D({ active = true }: { active?: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    if (!active) return;
    const cv = ref.current!; const ctx = cv.getContext('2d');
    if (!ctx) return;
    let raf = 0, last = performance.now(), acc = 0, n = 0;
    driver.stats.renderer = 'canvas2d'; driver.stats.quality = '2d';
    const draw = (now: number) => {
      raf = requestAnimationFrame(draw);
      const dt = (now - last) / 1000; last = now;
      acc += dt; n++; if (acc > 1.5) { driver.stats.fps = +(n / acc).toFixed(1); driver.stats.frameMs = +((acc / n) * 1000).toFixed(1); acc = 0; n = 0; }
      const dpr = Math.min(window.devicePixelRatio || 1, 1);   // a light fallback: no supersampling
      const w = Math.round(cv.clientWidth * dpr), h = Math.round(cv.clientHeight * dpr);
      if (!w || !h) return;
      if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
      const f = driver.step(dt), v = f.v;
      const A = grade(v.colA, v.alert, v.desat), B = grade(v.colB, v.alert, v.desat), C = grade(v.colC, v.alert, v.desat);
      const cx = w / 2, cy = h / 2, R = h * 0.29 * v.scale;
      ctx.clearRect(0, 0, w, h);
      ctx.globalCompositeOperation = 'lighter';
      // halo
      let g = ctx.createRadialGradient(cx, cy, R * 0.8, cx, cy, R * 1.6);   // ends inside the canvas: no visible box
      g.addColorStop(0, rgba(mix(B, C, 0.35), 0.35 * v.glow)); g.addColorStop(1, rgba(B, 0));
      ctx.fillStyle = g; ctx.fillRect(cx - R * 1.6, cy - R * 1.6, R * 3.2, R * 3.2);
      // listening pulses
      const mic = f.mic * v.micGain;
      if (mic > 0.02) for (let k = 0; k < 3; k++) {
        const ph = (f.time * 0.55 + k / 3) % 1;
        ctx.strokeStyle = rgba(B, mic * (1 - ph) * 0.6); ctx.lineWidth = R * 0.02;
        ctx.beginPath(); ctx.arc(cx, cy, R * (1.05 + ph * 0.55), 0, Math.PI * 2); ctx.stroke();
      }
      ctx.globalCompositeOperation = 'source-over';
      // body: a gently deformed outline
      ctx.beginPath();
      for (let i = 0; i <= 72; i++) {
        const t = (i / 72) * Math.PI * 2;
        const d = 1 + v.deform * 0.04 * (Math.sin(t * 3 + f.time * 1.3) + 0.6 * Math.sin(t * 5 - f.time * 1.7) + 0.4 * Math.sin(t * 2 + f.time * 0.9)) + f.aOnset * v.voice * 0.02 * Math.sin(t * 7 - f.time * 5);
        const x = cx + Math.cos(t) * R * d, y = cy + Math.sin(t) * R * d;
        if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y);
      }
      ctx.closePath();
      g = ctx.createRadialGradient(cx - R * 0.3, cy - R * 0.35, R * 0.1, cx, cy, R * 1.05);
      g.addColorStop(0, rgba(mix(A, B, 0.35), 0.95)); g.addColorStop(0.7, rgba(A, 0.92)); g.addColorStop(1, rgba(mix(A, [0, 0, 0], 0.4), 0.95));
      ctx.fillStyle = g; ctx.fill();
      ctx.save(); ctx.clip();
      ctx.globalCompositeOperation = 'lighter';
      for (const b of blobs) {   // energy inside
        const a = b.a + f.swirlPhase * b.s * 1.4;
        const x = cx + Math.cos(a) * R * b.r, y = cy + Math.sin(a * 1.3) * R * b.r * 0.8;
        const gb = ctx.createRadialGradient(x, y, 0, x, y, R * b.size);
        gb.addColorStop(0, rgba(b.c ? C : B, 0.22 * v.energy)); gb.addColorStop(1, rgba(B, 0));
        ctx.fillStyle = gb; ctx.fillRect(cx - R, cy - R, R * 2, R * 2);
      }
      // rim (fresnel-like)
      g = ctx.createRadialGradient(cx, cy, R * 0.72, cx, cy, R * 1.02);
      g.addColorStop(0, rgba(B, 0)); g.addColorStop(1, rgba(mix(B, C, 0.4), 0.35 + v.glow * 0.4 + mic * 0.3));
      ctx.fillStyle = g; ctx.fillRect(cx - R * 1.1, cy - R * 1.1, R * 2.2, R * 2.2);
      ctx.restore();
      // highlight
      ctx.globalCompositeOperation = 'lighter';
      g = ctx.createRadialGradient(cx - R * 0.38, cy - R * 0.45, 0, cx - R * 0.38, cy - R * 0.45, R * 0.35);
      g.addColorStop(0, 'rgba(220,245,255,0.35)'); g.addColorStop(1, 'rgba(220,245,255,0)');
      ctx.fillStyle = g; ctx.fillRect(cx - R, cy - R, R * 2, R * 2);
      // rings
      [[1.3, 0.28, 1], [1.48, 0.2, -0.7]].forEach(([rr, sq, sp], i) => {
        ctx.save(); ctx.translate(cx, cy); ctx.rotate(-0.18 + i * 0.35); ctx.scale(1, sq);
        ctx.strokeStyle = rgba(mix(B, C, i * 0.5), 0.12 * v.ringGlow * 2); ctx.lineWidth = Math.max(1, R * 0.008) / sq;
        ctx.beginPath(); ctx.arc(0, 0, R * rr, 0, Math.PI * 2); ctx.stroke();
        const head = f.ringPhase * sp * Math.PI * 2;
        ctx.strokeStyle = rgba(mix(B, C, i * 0.5), 0.6 * v.ringGlow); ctx.lineWidth = Math.max(1.5, R * 0.014) / sq;
        ctx.beginPath(); ctx.arc(0, 0, R * rr, head, head + 0.7); ctx.stroke();
        ctx.restore();
      });
      // particles
      const count = Math.round(N_PART * Math.min(1, 0.4 + v.particles * 0.7));
      for (let i = 0; i < count; i++) {
        const p = seeds[i]; const a = p.a + f.flowPhase * p.s;
        const x = Math.cos(a) * p.r, yy = Math.sin(a) * p.r * Math.cos(p.tilt), z = Math.sin(a) * Math.sin(p.tilt);
        const behind = z < 0 && Math.hypot(x, yy) < 1.02 ? 0.3 : 1;
        const tw = 0.55 + 0.45 * Math.sin(f.time * 1.6 + p.tw);
        const al = tw * behind * Math.min(1, v.particles) * 0.8 * Math.max(0, 1 - (p.r - 1.2) / 0.55);
        ctx.fillStyle = rgba(p.z > 0.72 ? [0.85, 0.97, 1] : B, al);
        const s = (1 + p.z * 1.6) * dpr * (1 + f.aHigh * v.voice * 0.8);
        ctx.fillRect(cx + x * R - s / 2, cy + yy * R - s / 2, s, s);
      }
      ctx.globalCompositeOperation = 'source-over';
    };
    raf = requestAnimationFrame(draw);
    const vis = () => { cancelAnimationFrame(raf); if (!document.hidden) { last = performance.now(); raf = requestAnimationFrame(draw); } };
    document.addEventListener('visibilitychange', vis);
    return () => { cancelAnimationFrame(raf); document.removeEventListener('visibilitychange', vis); };
  }, [active]);
  return <canvas ref={ref} className="sphere-2d" aria-hidden="true" />;
}
