// AmigoWavePill — Amigo's avatar: a glowing sine wave inside a glassy pill, on a soft circle with a faint dot grid.
// Minimal and calm (inspired by the "AI thinking wave" style; drawn here from scratch, no external asset).
//
// The wave IS the voice: it uses the same state machine and real-audio features as the earlier core (core/driver.ts):
//   waiting/idle — slow gentle wave · listening — the microphone level · searching — a light runs along the wave ·
//   thinking — faster, layered shimmer · speaking — the actual answer audio (Apple: the server loudness envelope) ·
//   error — amber. prefers-reduced-motion slows it down (the driver handles that).
import { useEffect, useMemo, useRef } from 'react';
import { CoreDriver, type CoreState } from '../core/driver';

const C = {
  teal: [32, 201, 190], cyan: [56, 189, 248], blue: [59, 130, 246], violet: [139, 92, 246], amber: [255, 174, 60],
  pillFill: 'rgba(255,255,255,0.82)', pillEdge: [110, 195, 230], dot: 'rgba(70,120,170,0.38)',
};
const mix = (a: number[], b: number[], t: number) => a.map((v, i) => Math.round(v + (b[i] - v) * t));
const rgba = (c: number[], a: number) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;

export function AmigoWavePill({ state, className = '' }: { state: CoreState; className?: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const driver = useMemo(() => new CoreDriver(), []);
  useEffect(() => { driver.state = state; }, [driver, state]);
  useEffect(() => {
    const cv = ref.current!; const ctx = cv.getContext('2d')!;
    let raf = 0, last = performance.now(), visible = true;
    const onVis = () => { visible = document.visibilityState === 'visible'; if (visible) { last = performance.now(); loop(last); } };
    document.addEventListener('visibilitychange', onVis);
    function size() {
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      const w = Math.round(cv.clientWidth * dpr), h = Math.round(cv.clientHeight * dpr);
      if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
      return dpr;
    }
    function loop(now: number) {
      if (!visible) return;
      const dt = (now - last) / 1000; last = now;
      const f = driver.step(dt), p = f.p;
      const dpr = size(), W = cv.width, H = cv.height, cx = W / 2, cy = H / 2, R = Math.min(W, H) / 2 - 2 * dpr;
      ctx.clearRect(0, 0, W, H);
      const alert = Math.min(1, p.alert);
      const glowCol = mix(C.cyan, C.amber, alert);

      // the soft circle with a faint dot grid
      ctx.save();
      ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2);
      const bg = ctx.createRadialGradient(cx, cy, R * 0.1, cx, cy, R);
      bg.addColorStop(0, rgba(mix([236, 246, 253], [255, 246, 232], alert), 1)); bg.addColorStop(1, rgba(mix([206, 228, 246], [255, 232, 205], alert), 1));
      ctx.fillStyle = bg; ctx.fill();
      ctx.lineWidth = 2.5 * dpr; ctx.strokeStyle = rgba(glowCol, 0.35 + f.pulse * 0.2 + f.arcGlow * 0.1); ctx.stroke();
      ctx.clip();
      const step = R / 6;
      ctx.fillStyle = C.dot;
      for (let y = cy - R; y <= cy + R; y += step) for (let x = cx - R; x <= cx + R; x += step) {
        ctx.beginPath(); ctx.arc(x, y, 2 * dpr, 0, Math.PI * 2); ctx.fill();
      }
      ctx.restore();

      // the pill
      const pw = R * 1.5, ph = R * 0.7, px = cx - pw / 2, py = cy - ph / 2, pr = ph / 2;
      const pill = () => { ctx.beginPath(); ctx.roundRect(px, py, pw, ph, pr); };
      ctx.save();
      ctx.shadowColor = rgba(glowCol, 0.25 + f.pulse * 0.2 + f.mic * 0.3 + f.aLevel * 0.3); ctx.shadowBlur = 24 * dpr;
      pill(); ctx.fillStyle = C.pillFill; ctx.fill();
      ctx.restore();
      ctx.save();
      pill(); ctx.lineWidth = 2 * dpr; ctx.strokeStyle = rgba(mix(C.pillEdge, C.amber, alert), 0.55 + f.arcGlow * 0.2); ctx.stroke();
      pill(); ctx.clip();
      const sheen = ctx.createLinearGradient(0, py, 0, py + ph);
      sheen.addColorStop(0, 'rgba(255,255,255,0.65)'); sheen.addColorStop(0.5, 'rgba(255,255,255,0)'); sheen.addColorStop(1, rgba(glowCol, 0.08));
      ctx.fillStyle = sheen; ctx.fillRect(px, py, pw, ph);

      // the waves: amplitude = voice / mic / state, fading towards the pill's ends
      const amp = Math.min(0.42, 0.1 + f.waveAmp * 0.22) * ph;
      const k = (Math.PI * 2 * (1.6 + 0.4 * f.waveFreq)) / pw;
      const layers = [
        { a: 1, ph: 0, w: 3.2, col: mix(mix(C.teal, C.cyan, 0.4), C.amber, alert), o: 1 },
        { a: 0.62, ph: 1.9, w: 2, col: mix(mix(C.cyan, C.blue, 0.4), C.amber, alert), o: 0.7 },
        { a: 0.4, ph: 3.6, w: 1.6, col: mix(mix(C.blue, C.violet, 0.5), C.amber, alert), o: 0.5 * (0.4 + p.inner * 0.4) },
      ];
      const x0 = px + pr * 0.35, x1 = px + pw - pr * 0.35;
      for (const L of layers) {
        ctx.beginPath();
        for (let x = x0; x <= x1; x += 2 * dpr) {
          const u = (x - x0) / (x1 - x0), env = Math.sin(Math.PI * u) ** 1.4;
          const y = cy + Math.sin(k * (x - cx) + f.wavePhase * 2.4 + L.ph) * amp * L.a * env;
          if (x === x0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        }
        ctx.lineWidth = L.w * dpr; ctx.lineCap = 'round'; ctx.strokeStyle = rgba(L.col, L.o);
        ctx.shadowColor = rgba(L.col, 0.9); ctx.shadowBlur = (10 + f.aLevel * 14 + f.mic * 10) * dpr;
        ctx.stroke();
      }
      // searching: a light running along the main wave
      if (p.stream > 0.05) {
        const u = (f.time * 0.45) % 1, x = x0 + (x1 - x0) * u, env = Math.sin(Math.PI * u) ** 1.4;
        const y = cy + Math.sin(k * (x - cx) + f.wavePhase * 2.4) * amp * env;
        const g = ctx.createRadialGradient(x, y, 0, x, y, 14 * dpr);
        g.addColorStop(0, rgba([255, 255, 255], 0.95 * p.stream)); g.addColorStop(1, rgba(C.cyan, 0));
        ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, 14 * dpr, 0, Math.PI * 2); ctx.fill();
      }
      ctx.restore();
      driver.stats.renderer = 'canvas2d';
      raf = requestAnimationFrame(loop);
    }
    raf = requestAnimationFrame(loop);
    return () => { cancelAnimationFrame(raf); document.removeEventListener('visibilitychange', onVis); driver.dispose(); };
  }, [driver]);
  return (
    <div className={`ai-pill ${className}`} data-state={state} role="img" aria-label="AMIGO">
      <canvas ref={ref} />
    </div>
  );
}
