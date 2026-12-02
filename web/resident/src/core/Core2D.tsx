// AmigoIntelligenceCore without WebGL: a lighter Canvas 2D drawing of the same composition (disc, arcs, dotted globe,
// ribbon waves, beam, pedestal, core), driven by the same CoreDriver. Also shown while the WebGL chunk loads.
import { useEffect, useRef } from 'react';
import { COLORS, LAYOUT, WAVES } from './config';
import type { CoreDriver } from './driver';

type RGB = [number, number, number];
const hex = (h: string): RGB => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
const C = Object.fromEntries(Object.entries(COLORS).map(([k, v]) => [k, hex(v)])) as Record<keyof typeof COLORS, RGB>;
const mixc = (a: RGB, b: RGB, t: number): RGB => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
const N_DOTS = 420;
const fib = Array.from({ length: N_DOTS }, (_, i) => {
  const y = 1 - (i + 0.5) * 2 / N_DOTS, r = Math.sqrt(1 - y * y), a = Math.PI * (3 - Math.sqrt(5)) * i;
  return { x: Math.cos(a) * r, y, z: Math.sin(a) * r, n: Math.random() < 0.05, s: Math.random() * 40 };
});
const streams = Array.from({ length: 70 }, () => ({ a: Math.random() * Math.PI * 2, s: Math.random() }));

export function Core2D({ driver, active = true }: { driver: CoreDriver; active?: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    if (!active) return;
    const cv = ref.current!, ctx = cv.getContext('2d');
    if (!ctx) return;
    let raf = 0, last = performance.now(), acc = 0, n = 0;
    driver.stats.renderer = 'canvas2d'; driver.stats.quality = '2d';
    const L = LAYOUT.canvas;
    const draw = (now: number) => {
      raf = requestAnimationFrame(draw);
      const dt = (now - last) / 1000; last = now;
      acc += dt; n++; if (acc > 1.5) { driver.stats.fps = +(n / acc).toFixed(1); driver.stats.frameMs = +(acc / n * 1000).toFixed(1); acc = 0; n = 0; }
      const dpr = Math.min(window.devicePixelRatio || 1, 1.25);
      const w = Math.round(cv.clientWidth * dpr), h = Math.round(cv.clientHeight * dpr);
      if (!w || !h) return;
      if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
      const f = driver.step(dt), p = f.p;
      const tint = (c: RGB): RGB => { const l = (c[0] * 0.3 + c[1] * 0.59 + c[2] * 0.11) / 255; return mixc(c, mixc([0, 0, 0], C.amber, l * 1.6 + 0.03), p.alert * 0.55); };
      const col = (c: RGB, a: number) => { const t = tint(c); return `rgba(${t[0] | 0},${t[1] | 0},${t[2] | 0},${Math.max(0, Math.min(1, a)).toFixed(3)})`; };
      const u = w / (L.right - L.left);                         // pixels per disc radius
      const X = (x: number) => (x - L.left) * u, Y = (y: number) => (L.top - y) * u;
      const cx = X(0), cy = Y(0);
      ctx.clearRect(0, 0, w, h);
      // halo + disc + rings
      let g = ctx.createRadialGradient(cx, cy, u * 0.9, cx, cy, u * 1.45);
      g.addColorStop(0, col(C.halo, 0.32 + f.pulse * 0.12)); g.addColorStop(1, col(C.halo, 0));
      ctx.fillStyle = g; ctx.beginPath(); ctx.arc(cx, cy, u * 1.45, 0, 7); ctx.fill();
      g = ctx.createRadialGradient(cx, cy, 0, cx, cy, u);
      g.addColorStop(0, col(C.discInner, 1)); g.addColorStop(1, col(C.discOuter, 1));
      ctx.fillStyle = g; ctx.beginPath(); ctx.arc(cx, cy, u, 0, 7); ctx.fill();
      ctx.lineWidth = Math.max(1, u * 0.004);
      for (let r = 0.525; r < 1; r += 0.105) { ctx.strokeStyle = col(C.discRing, 0.25 * (r - 0.4)); ctx.beginPath(); ctx.arc(cx, cy, u * r, 0, 7); ctx.stroke(); }
      const rim = ctx.createRadialGradient(cx, cy, u * 0.85, cx, cy, u);
      rim.addColorStop(0, col(C.cyan, 0)); rim.addColorStop(1, col(mixc(C.cyan, C.violet, 0.5), 0.45 + f.pulse * 0.3));
      ctx.fillStyle = rim; ctx.beginPath(); ctx.arc(cx, cy, u, 0, 7); ctx.fill();
      const ripple = f.mic * p.mic;
      if (ripple > 0.02) for (let i = 0; i < 3; i++) {
        const ph = (f.ripplePhase + i / 3) % 1;
        ctx.strokeStyle = col(C.cyan, ripple * (1 - ph) * 0.7); ctx.beginPath(); ctx.arc(cx, cy, u * (0.6 + ph * 0.42), 0, 7); ctx.stroke();
      }
      // arcs
      LAYOUT.arcs.forEach((R, i) => {
        const start = (f.ringPhase * (i === 1 ? -1 : 1) * (1 + i * 0.4) + i * 0.37) * Math.PI * 2;
        ctx.strokeStyle = col(mixc(C.cyan, C.violet, i * 0.5), f.arcGlow * (0.9 - i * 0.18)); ctx.lineWidth = Math.max(1.2, u * 0.006);
        ctx.beginPath(); ctx.arc(cx, cy, u * R, -start, -start + 2.3); ctx.stroke();
      });
      // pedestal
      const py = Y(LAYOUT.pedestal.y), pr = LAYOUT.pedestal.r * u, sq = LAYOUT.pedestal.squash;
      ctx.fillStyle = col(C.pedestal, 1);
      ctx.beginPath(); ctx.ellipse(cx, py + u * 0.06, pr, pr * sq, 0, 0, 7); ctx.fill(); ctx.fillRect(cx - pr, py, pr * 2, u * 0.06);
      ctx.fillStyle = col(mixc(C.pedestal, C.discInner, 0.6), 1); ctx.beginPath(); ctx.ellipse(cx, py, pr, pr * sq, 0, 0, 7); ctx.fill();
      for (let i = 0; i < 4; i++) { const R = (0.17 + i * 0.155) * u; ctx.strokeStyle = col(C.cyan, f.pedestal * (0.9 - i * 0.12)); ctx.beginPath(); ctx.ellipse(cx, py, R, R * sq, 0, 0, 7); ctx.stroke(); }
      ctx.strokeStyle = col(C.violet, f.pedestal); ctx.beginPath(); ctx.ellipse(cx, py, pr - u * 0.03, (pr - u * 0.03) * sq, 0, 0, 7); ctx.stroke();
      // globe dots
      const gx = X(LAYOUT.globe.x), gy = Y(LAYOUT.globe.y), gr = LAYOUT.globe.r * u * (1 + f.breathe + f.aLow * p.voice * 0.03);
      const cr = Math.cos(f.rot), sr = Math.sin(f.rot), ct = Math.cos(0.32), st = Math.sin(0.32);
      for (const d of fib) {
        const x1 = d.x * cr + d.z * sr, z1 = -d.x * sr + d.z * cr;
        const y2 = d.y * ct - z1 * st, z2 = d.y * st + z1 * ct;
        const fr = z2 * 0.5 + 0.5;
        const s = (d.n ? 2.6 : 1.3) * (0.6 + 0.7 * fr) * dpr * Math.max(1, u / 115);
        ctx.fillStyle = col(d.n ? C.ice : mixc(C.blue, C.cyan, fr), (0.15 + 0.85 * fr) * p.dots * (0.75 + 0.25 * Math.sin(f.time * 2 + d.s)));
        ctx.fillRect(gx + x1 * gr - s / 2, gy - y2 * gr - s / 2, s, s);
      }
      if (p.stream > 0.02) for (const s0 of streams) {   // searching: particles flowing into the core
        const s = (s0.s + f.time * 0.42) % 1, r = (1.65 - 1.62 * s) * LAYOUT.globe.r * u;
        ctx.fillStyle = col(mixc(C.cyan, C.ice, s), p.stream * Math.sin(Math.PI * s));
        ctx.fillRect(gx + Math.cos(s0.a + s * 1.8) * r - 1.5, gy + Math.sin(s0.a + s * 1.8) * r - 1.5, 3, 3);
      }
      // waves
      ctx.globalCompositeOperation = 'lighter';
      ctx.lineWidth = Math.max(1, dpr);
      WAVES.forEach((wv) => {
        for (let j = 0; j < 4; j++) {
          const fj = j / 3 - 0.5;
          const grad = ctx.createLinearGradient(X(-1.1), 0, X(1.1), 0);
          grad.addColorStop(0, col(C.cyan, 0)); grad.addColorStop(0.2, col(C.cyan, 0.7 * (1 - Math.abs(fj))));
          grad.addColorStop(0.8, col(mixc(C.violet, C.magenta, 0.45), 0.7 * (1 - Math.abs(fj)))); grad.addColorStop(1, col(C.violet, 0));
          ctx.strokeStyle = grad; ctx.beginPath();
          for (let x = -1.1; x <= 1.1; x += 0.02) {
            const env = 1 - Math.min(1, Math.max(0, (Math.abs(x) - 0.5) / 0.62));
            const y = LAYOUT.globe.y + wv.amp * f.waveAmp * env * Math.sin(wv.k * f.waveFreq * x + wv.speed * f.wavePhase + wv.phase + fj * 0.8) + fj * 0.028 * env;
            if (x === -1.1) ctx.moveTo(X(x), Y(y)); else ctx.lineTo(X(x), Y(y));
          }
          ctx.stroke();
        }
      });
      // beam + core
      g = ctx.createLinearGradient(0, 0, 0, py);
      g.addColorStop(0, col(C.ice, 0)); g.addColorStop(0.2, col(C.ice, 0.8 * f.beam)); g.addColorStop(1, col(C.cyan, 0.9 * f.beam));
      ctx.fillStyle = g; ctx.fillRect(cx - Math.max(1.5, u * 0.008), 0, Math.max(3, u * 0.016), py);
      g = ctx.createRadialGradient(gx, gy, 0, gx, gy, u * 0.3);
      g.addColorStop(0, col(C.ice, 0.85 * f.core)); g.addColorStop(1, col(C.cyan, 0));
      ctx.fillStyle = g; ctx.fillRect(gx - u * 0.3, gy - u * 0.3, u * 0.6, u * 0.6);
      ctx.globalCompositeOperation = 'source-over';
    };
    raf = requestAnimationFrame(draw);
    const vis = () => { cancelAnimationFrame(raf); if (!document.hidden) { last = performance.now(); raf = requestAnimationFrame(draw); } };
    document.addEventListener('visibilitychange', vis);
    return () => { cancelAnimationFrame(raf); document.removeEventListener('visibilitychange', vis); };
  }, [active, driver]);
  return <canvas ref={ref} className="core-2d" aria-hidden="true" />;
}
