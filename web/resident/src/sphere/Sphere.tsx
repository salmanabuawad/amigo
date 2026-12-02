// The sphere on the kiosk: WebGL 2 when available (lazy three.js chunk), the Canvas 2D sphere while it loads and
// whenever WebGL is missing, fails or loses its context. ?sphere=2d forces the 2D sphere (testing).
import { Component, Suspense, lazy, useEffect, useState, type ReactNode } from 'react';
import { driver, type SphereState } from './driver';
import { Sphere2D } from './Sphere2D';

const Sphere3D = lazy(() => import('./Sphere3D'));

const webgl2 = (() => {
  let ok: boolean | null = null;
  return () => {
    if (ok == null) {
      if (new URLSearchParams(location.search).get('sphere') === '2d') return (ok = false);
      try { const c = document.createElement('canvas'); const gl = c.getContext('webgl2'); ok = !!gl; gl?.getExtension('WEBGL_lose_context')?.loseContext(); } catch { ok = false; }
    }
    return ok;
  };
})();

class Guard extends Component<{ onFail: () => void; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(e: unknown) { console.warn('WebGL sphere unavailable, using the 2D sphere', e); this.props.onFail(); }
  render() { return this.state.failed ? null : this.props.children; }
}

export function Sphere({ state, label }: { state: SphereState; label: string }) {
  const [gl, setGl] = useState(webgl2);
  const [ready, setReady] = useState(false);
  useEffect(() => { driver.setState(state); }, [state]);
  return (
    <div className="sphere" data-state={state} data-renderer={gl && ready ? 'webgl' : 'canvas2d'} role="img" aria-label={label}>
      {!(gl && ready) ? <Sphere2D /> : null}
      {gl ? (
        <Guard onFail={() => { setGl(false); setReady(false); }}>
          <Suspense fallback={null}>
            <div className={`sphere-gl-wrap${ready ? ' ready' : ''}`}>
              <Sphere3D onReady={() => setReady(true)} onLost={() => { setGl(false); setReady(false); }} />
            </div>
          </Suspense>
        </Guard>
      ) : null}
    </div>
  );
}
