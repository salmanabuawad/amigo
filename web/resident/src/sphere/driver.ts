// The sphere's state machine and motion model, shared by the WebGL sphere and the Canvas 2D fallback.
//
// Each visual state has a target set of parameters; every frame the current parameters move toward the target with an
// exponential ease (time constant ≈ 0.7 s), so a state change never jumps or flashes. Rotation phases are integrated
// (phase += speed · dt), so speeding up or slowing down is continuous too. On top of that, live audio adds motion:
// Amigo's voice (output analyser or server envelope, see audio/analysis.ts) while WELCOMING / SPEAKING, the resident's
// microphone level while LISTENING. Audio goes through attack/release followers (fast rise, ~0.25 s fall), so when the
// sound stops the motion decays naturally to rest.
import { output, type AudioFeatures } from '../audio/analysis';
import { onLevel } from '../engine';

export type SphereState = 'idle' | 'visitor' | 'welcoming' | 'listening' | 'processing' | 'speaking' | 'completed' | 'error' | 'offline';

type RGB = [number, number, number];
export interface Visual {
  scale: number; breath: number; breathRate: number; deform: number; energy: number; swirl: number; flow: number;
  particles: number; glow: number; ringSpeed: number; ringGlow: number; alert: number; desat: number; voice: number; micGain: number;
  colA: RGB; colB: RGB; colC: RGB;
}
const hex = (h: string): RGB => [parseInt(h.slice(1, 3), 16) / 255, parseInt(h.slice(3, 5), 16) / 255, parseInt(h.slice(5, 7), 16) / 255];
// deep blue, cyan/turquoise, violet
const DEEP = hex('#0b2f6b'), CYAN = hex('#27d3f0'), TURQ = hex('#2ee6c8'), VIOLET = hex('#7a5cff'), ICE = hex('#8fe9ff');

const BASE: Visual = {
  scale: 1, breath: 0.022, breathRate: 0.2, deform: 0.22, energy: 0.5, swirl: 0.07, flow: 0.25, particles: 0.45, glow: 0.38,
  ringSpeed: 0.05, ringGlow: 0.35, alert: 0, desat: 0, voice: 0, micGain: 0, colA: DEEP, colB: CYAN, colC: VIOLET,
};
const TARGETS: Record<SphereState, Partial<Visual>> = {
  idle: {},
  visitor: { scale: 1.1, glow: 0.95, energy: 0.85, particles: 0.85, ringGlow: 0.8, flow: 0.55, ringSpeed: 0.16, deform: 0.3, colB: ICE },
  welcoming: { scale: 1.05, glow: 0.6, energy: 0.7, particles: 0.6, ringGlow: 0.55, flow: 0.35, ringSpeed: 0.09, voice: 0.85, colB: TURQ },
  listening: { scale: 1.02, glow: 0.5, energy: 0.6, particles: 0.55, ringGlow: 0.5, ringSpeed: 0.1, micGain: 1, colB: ICE, breath: 0.012 },
  processing: { scale: 1.0, glow: 0.55, energy: 0.9, swirl: 0.85, flow: 1.25, particles: 0.85, ringSpeed: 0.45, ringGlow: 0.65, deform: 0.3, colC: hex('#8f6bff') },
  speaking: { scale: 1.04, glow: 0.55, energy: 0.75, particles: 0.6, ringGlow: 0.5, flow: 0.4, ringSpeed: 0.1, voice: 1, deform: 0.26, colB: TURQ },
  completed: { scale: 1.01, glow: 0.45, energy: 0.55, particles: 0.5, ringGlow: 0.42 },
  error: { glow: 0.45, energy: 0.4, swirl: 0.04, flow: 0.15, alert: 1, particles: 0.35, ringSpeed: 0.03, deform: 0.16 },
  offline: { scale: 0.97, glow: 0.18, energy: 0.22, swirl: 0.03, flow: 0.08, particles: 0.18, ringSpeed: 0.015, ringGlow: 0.15, desat: 0.8, deform: 0.12, breathRate: 0.12 },
};
const target = (s: SphereState): Visual => ({ ...BASE, ...TARGETS[s] });
const clone = (v: Visual): Visual => ({ ...v, colA: [...v.colA] as RGB, colB: [...v.colB] as RGB, colC: [...v.colC] as RGB });

const follower = (attack: number, release: number) => {
  let v = 0;
  return (x: number, dt: number) => { const tau = x > v ? attack : release; v += (x - v) * (1 - Math.exp(-dt / tau)); return v; };
};

export interface Frame {
  /** smoothed visual parameters, with audio added */
  v: Visual;
  /** integrated phases (radians / units) */
  time: number; swirlPhase: number; flowPhase: number; ringPhase: number; breathPhase: number;
  /** audio after the followers */
  aLevel: number; aLow: number; aMid: number; aHigh: number; aOnset: number; mic: number;
}

class Driver {
  state: SphereState = 'idle';
  private cur: Visual = clone(target('idle'));
  private reduced = matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
  private fLevel = follower(0.04, 0.22); private fLow = follower(0.05, 0.25); private fMid = follower(0.04, 0.2);
  private fHigh = follower(0.03, 0.16); private fOnset = follower(0.02, 0.18); private fMic = follower(0.06, 0.3);
  private micRaw = 0; private micAt = 0;
  features: AudioFeatures = output.features();
  frame: Frame = { v: this.cur, time: 0, swirlPhase: 0, flowPhase: 0, ringPhase: 0, breathPhase: 0, aLevel: 0, aLow: 0, aMid: 0, aHigh: 0, aOnset: 0, mic: 0 };
  stats = { fps: 0, frameMs: 0, quality: 'high', renderer: 'none' as 'webgl' | 'canvas2d' | 'none' };

  constructor() {
    onLevel((l) => { this.micRaw = l; this.micAt = performance.now(); });
  }
  setState(s: SphereState) { this.state = s; }

  step(dtIn: number): Frame {
    const dt = Math.min(0.1, Math.max(0.001, dtIn));
    const tg = target(this.state);
    const k = 1 - Math.exp(-dt / 0.7);
    const c = this.cur;
    for (const key of Object.keys(tg) as (keyof Visual)[]) {
      const tv = tg[key], cv = c[key];
      if (Array.isArray(tv)) { const a = cv as RGB; for (let i = 0; i < 3; i++) a[i] += (tv[i] - a[i]) * k; }
      else (c[key] as number) = (cv as number) + ((tv as number) - (cv as number)) * k;
    }
    const f = this.features = output.features();
    const fr = this.frame;
    fr.aLevel = this.fLevel(f.level, dt); fr.aLow = this.fLow(f.low, dt); fr.aMid = this.fMid(f.mid, dt);
    fr.aHigh = this.fHigh(f.high, dt); fr.aOnset = this.fOnset(f.onset, dt);
    const micNow = performance.now() - this.micAt < 300 ? Math.min(1, this.micRaw * 9) : 0;   // stale readings → 0
    fr.mic = this.fMic(micNow, dt);
    const m = this.reduced ? 0.35 : 1;
    fr.time += dt * m;
    fr.swirlPhase += c.swirl * dt * 2.2 * m;
    fr.flowPhase += c.flow * dt * m;
    fr.ringPhase += (c.ringSpeed + fr.aOnset * c.voice * 0.35) * dt * 2 * m;
    fr.breathPhase += c.breathRate * dt * Math.PI * 2 * m;
    // audio on top of the state (voice / mic gains are themselves eased, so they fade in and out with the state)
    const g = c.voice * m, mg = c.micGain * m;
    const v = fr.v = { ...c };
    v.deform = c.deform + (fr.aLow * 0.22 + fr.aMid * 0.1 + fr.aOnset * 0.08) * g + fr.mic * 0.12 * mg;
    v.glow = c.glow + fr.aLevel * 0.4 * g + fr.mic * 0.35 * mg;
    v.energy = c.energy + fr.aLevel * 0.3 * g + fr.mic * 0.18 * mg;
    v.particles = c.particles + fr.aHigh * 0.7 * g + fr.mic * 0.3 * mg;
    v.ringGlow = c.ringGlow + fr.aLevel * 0.45 * g + fr.mic * 0.4 * mg;
    v.scale = c.scale + (fr.aLevel * 0.03 + fr.aOnset * 0.02) * g + fr.mic * 0.03 * mg + Math.sin(fr.breathPhase) * c.breath;
    return fr;
  }
}

export const driver = new Driver();

// ?debug=1: window.__amigoSphere — the state, the eased parameters, the audio features and the frame rate
if (new URLSearchParams(location.search).has('debug')) {
  Object.defineProperty(window, '__amigoSphere', {
    configurable: true,
    get: () => ({
      state: driver.state, stats: { ...driver.stats }, features: { ...driver.features },
      motion: { aLevel: driver.frame.aLevel, aLow: driver.frame.aLow, aMid: driver.frame.aMid, aHigh: driver.frame.aHigh, aOnset: driver.frame.aOnset, mic: driver.frame.mic,
        deform: driver.frame.v.deform, glow: driver.frame.v.glow, scale: driver.frame.v.scale, particles: driver.frame.v.particles, voiceGain: driver.frame.v.voice, micGain: driver.frame.v.micGain },
      ctx: output.contextState,
    }),
  });
}
