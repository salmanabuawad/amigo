// AmigoIntelligenceCore — Amigo as a living intelligence of light, energy and sound (no face, no figure).
// A dark navy disc on the light page with a dotted "neural" globe, ribbon waves that move with the real audio, a
// vertical light beam, holographic arcs and a glowing pedestal; the "AI" label sits in the centre.
//
//   <AmigoIntelligenceCore state="listening" size="min(62vw, 270px)" />
//
// state  — idle · waiting · listening · searching · thinking · speaking · error (eased, never abrupt)
// audio  — where the sound comes from (default: the app's output analyser + microphone level, see core/driver.ts)
// size   — the disc's diameter (any CSS length); the beam, arcs and pedestal reach beyond it without taking layout space
//
// WebGL (three.js, lazy chunk) with adaptive quality; phones and Safari start at a lighter level; Canvas 2D without
// WebGL (and while the chunk loads); prefers-reduced-motion slows everything down and stops the beam pulsing.
import { Component, Suspense, lazy, useEffect, useMemo, useState, type CSSProperties, type ReactNode } from 'react';
import { CORE_LABEL, LAYOUT } from '../core/config';
import { CoreDriver, liveAudio, type CoreAudio, type CoreState } from '../core/driver';
import { Core2D } from '../core/Core2D';
import { isApple } from '../audio/platform';

const CoreGL = lazy(() => import('../core/CoreGL'));

const webgl2 = (() => {
  let ok: boolean | null = null;
  return () => {
    if (ok == null) {
      if (new URLSearchParams(location.search).get('core') === '2d') return (ok = false);
      try { const c = document.createElement('canvas'); const gl = c.getContext('webgl2'); ok = !!gl; gl?.getExtension('WEBGL_lose_context')?.loseContext(); } catch { ok = false; }
    }
    return ok;
  };
})();
const lite = isApple || (typeof matchMedia === 'function' && matchMedia('(pointer: coarse), (max-width: 600px)').matches);

class Guard extends Component<{ onFail: () => void; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(e: unknown) { console.warn('WebGL core unavailable, using the 2D core', e); this.props.onFail(); }
  render() { return this.state.failed ? null : this.props.children; }
}

// the canvas box around the disc, from the layout (disc radius 1 = half the component's width)
const L = LAYOUT.canvas;
const canvasBox: CSSProperties = {
  // cqw: percentages of the component's width (the box is taller than wide), so the disc stays round
  left: `${(L.left + 1) * 50}cqw`, top: `${(1 - L.top) * 50}cqw`, width: `${(L.right - L.left) * 50}cqw`, height: `${(L.top - L.bottom) * 50}cqw`,
};

export interface AmigoIntelligenceCoreProps {
  state: CoreState;
  size?: string;
  audio?: CoreAudio;
  className?: string;
  label?: string;
}

export function AmigoIntelligenceCore({ state, size, audio = liveAudio, className = '', label = 'AMIGO' }: AmigoIntelligenceCoreProps) {
  const driver = useMemo(() => new CoreDriver(audio), [audio]);
  useEffect(() => () => driver.dispose(), [driver]);
  useEffect(() => { driver.state = state; }, [driver, state]);
  const [gl, setGl] = useState(webgl2);
  const [ready, setReady] = useState(false);
  useEffect(() => {   // ?debug: window.__amigoCore — state, audio, motion, frame rate
    if (!new URLSearchParams(location.search).has('debug')) return;
    Object.defineProperty(window, '__amigoCore', { configurable: true, get: () => {
      const f = driver.frame;
      return { state: driver.state, stats: { ...driver.stats }, reduced: driver.reduced, features: { ...driver.features },
        motion: { aLevel: f.aLevel, aLow: f.aLow, aMid: f.aMid, aHigh: f.aHigh, aOnset: f.aOnset, mic: f.mic, waveAmp: f.waveAmp, core: f.core, beam: f.beam, stream: f.p.stream, pulse: f.pulse } };
    } });
  }, [driver]);
  return (
    <div className={`ai-core ${className}`} data-state={state} data-renderer={gl && ready ? 'webgl' : 'canvas2d'} role="img" aria-label={label}
      style={size ? { width: size } : undefined}>
      <div className="ai-core-canvas" style={canvasBox}>
        {!(gl && ready) ? <Core2D driver={driver} /> : null}
        {gl ? (
          <Guard onFail={() => { setGl(false); setReady(false); }}>
            <Suspense fallback={null}>
              <div className={`ai-core-gl${ready ? ' ready' : ''}`}>
                <CoreGL driver={driver} lite={lite} onReady={() => setReady(true)} onLost={() => { setGl(false); setReady(false); }} />
              </div>
            </Suspense>
          </Guard>
        ) : null}
      </div>
      <span className="ai-core-label" aria-hidden="true">{CORE_LABEL}</span>
    </div>
  );
}
