// Amigo's picture, by the avatar mode the admin portal sets (/api/public/avatar):
//   orb (default) — the ElevenLabs UI Orb on the talking screen (WebGL; the illustrated robot elsewhere or without WebGL)
//   illustrated   — the robot (Mascot)
//   video         — one muted looping clip per state, with the mouth-shape sheet drawn over the face while speaking
import { Component, Suspense, lazy, useEffect, useRef, type ReactNode } from 'react';
import type { AmigoState } from '../i18n';
import type { AvatarConfig } from '../api';
import { onLevel } from '../engine';
import { Mascot } from './Mascot';
import type { InputLevel } from './Orb';

const Orb = lazy(() => import('./Orb').then((m) => ({ default: m.Orb })));   // three.js loads only for the orb

const ORB_STATE: Partial<Record<AmigoState, 'listening' | 'thinking' | 'talking'>> = { listening: 'listening', thinking: 'thinking', speaking: 'talking' };
const ORB_COLORS: [string, string] = ['#0F3A66', '#6FA8DC'];

const hasWebGL2 = (() => {
  let ok: boolean | null = null;
  return () => {
    if (ok == null) {
      try { const c = document.createElement('canvas'); const gl = c.getContext('webgl2'); ok = !!gl; gl?.getExtension('WEBGL_lose_context')?.loseContext(); } catch { ok = false; }
    }
    return ok;
  };
})();

class Fallback extends Component<{ fallback: ReactNode; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(e: unknown) { console.warn('orb unavailable, showing the illustrated Amigo', e); }
  render() { return this.state.failed ? this.props.fallback : this.props.children; }
}

function AmigoOrb({ cls, state }: { cls: string; state: AmigoState }) {
  const level = useRef<InputLevel>({ level: -1, at: 0 });
  useEffect(() => onLevel((l) => { level.current = { level: l, at: performance.now() }; }), []);
  const mascot = <Mascot cls={cls} state={state} />;
  return (
    <Fallback fallback={mascot}>
      <Suspense fallback={<div className={`amigo-orb ${cls}`} aria-hidden="true" />}>
        <Orb className={`amigo-orb ${cls}`} colors={ORB_COLORS} agentState={ORB_STATE[state] ?? null} inputLevelRef={level} />
      </Suspense>
    </Fallback>
  );
}

const clipFor = (cfg: AvatarConfig, state: AmigoState) => {
  const c = cfg.clips || {};
  return state === 'speaking' ? 'talking' : (state === 'listening' || state === 'thinking') && c[state] ? state : 'idle';
};

function VideoAvatar({ cls, state, cfg }: { cls: string; state: AmigoState; cfg: AvatarConfig }) {
  const box = useRef<HTMLDivElement>(null);
  const want = clipFor(cfg, state);
  useEffect(() => {
    for (const v of box.current?.querySelectorAll('video') || []) {
      if (v.dataset.clip === want) { const p = v.play(); if (p && p.catch) p.catch(() => {}); } else v.pause();
    }
  }, [want]);
  const vis = cfg.visemes;
  const [bx, by, bw, bh] = vis?.box || [0, 0, 1, 1];
  return (
    <div ref={box} className={`amigo-video ${cls}`} data-state={state} role="img" aria-label="AMIGO"
      style={{ ['--av-aspect' as string]: String(cfg.aspect || 1) }}>
      {Object.entries(cfg.clips || {}).map(([clip, url]) => (
        <video key={clip} data-clip={clip} src={url} className={clip === want ? 'on' : undefined} aria-hidden="true"
          preload={clip === 'idle' || clip === 'talking' ? 'auto' : 'metadata'} muted loop playsInline
          onLoadedData={(e) => { const v = e.currentTarget; if (v.classList.contains('on')) { const p = v.play(); if (p && p.catch) p.catch(() => {}); } }} />
      ))}
      {vis && cls === 'avatar-big' ? (
        <canvas className="lips" width={vis.tile_w} height={vis.tile_h}
          style={{ left: `${bx * 100}%`, top: `${by * 100}%`, width: `${bw * 100}%`, height: `${bh * 100}%` }} />
      ) : null}
    </div>
  );
}

export function Avatar({ cls, state, cfg }: { cls: string; state: AmigoState; cfg: AvatarConfig }) {
  if (cfg.mode === 'video' && cfg.clips?.idle) return <VideoAvatar cls={cls} state={state} cfg={cfg} />;
  if (cfg.mode === 'orb' && cls === 'avatar-big' && hasWebGL2()) return <AmigoOrb cls={cls} state={state} />;
  return <Mascot cls={cls} state={state} />;
}
