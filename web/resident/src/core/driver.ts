// AmigoIntelligenceCore's state machine and motion model, shared by the WebGL core and the Canvas 2D fallback.
//
// Each state has a target set of parameters; every frame the current values ease toward it (≈0.6 s), so state changes
// never jump or flash, and all phases are integrated (phase += speed·dt). Live audio comes on top: Amigo's real output
// (Web Audio analyser on the playing element, or the server envelope on Apple — audio/analysis.ts) and the resident's
// microphone level. Followers rise fast and fall in ~0.25 s, so motion settles naturally when the sound stops.
// prefers-reduced-motion: motion runs at a quarter speed and the beam does not pulse.
import { output, type AudioFeatures } from '../audio/analysis';

export type CoreState = 'idle' | 'waiting' | 'listening' | 'searching' | 'thinking' | 'speaking' | 'error';

/** where the core gets its sound from (defaults: the app's output analysis and microphone level) */
export interface CoreAudio {
  output: () => AudioFeatures;
  /** subscribe to microphone levels (RMS 0..~0.2); returns an unsubscribe */
  onMic: (fn: (rms: number) => void) => () => void;
}
// no microphone any more: the mic level never moves
export const liveAudio: CoreAudio = { output: () => output.features(), onMic: () => () => {} };

export interface Params {
  breath: number; breathRate: number; globeRot: number; inner: number; stream: number; beam: number; beamPulse: number;
  ringSpeed: number; arcGlow: number; waveAmp: number; waveSpeed: number; cyanBias: number; core: number; pulse: number;
  ripple: number; alert: number; voice: number; mic: number; pedestal: number; dots: number;
}
const BASE: Params = {
  breath: 0.02, breathRate: 0.18, globeRot: 0.12, inner: 0.25, stream: 0, beam: 0.45, beamPulse: 0.3, ringSpeed: 0.05,
  arcGlow: 0.55, waveAmp: 0.95, waveSpeed: 0.35, cyanBias: 0.5, core: 0.5, pulse: 0, ripple: 0, alert: 0, voice: 0.6, mic: 0,
  pedestal: 0.55, dots: 0.8,
};
const TARGETS: Record<CoreState, Partial<Params>> = {
  idle: {},
  waiting: { pulse: 1, waveAmp: 0.75, beam: 0.4, core: 0.45 },
  listening: { mic: 1, cyanBias: 0.85, waveAmp: 0.85, waveSpeed: 0.55, beam: 0.5, arcGlow: 0.7, pedestal: 0.7, ripple: 1, breath: 0.01 },
  searching: { stream: 1, globeRot: 0.3, inner: 0.9, beam: 0.75, beamPulse: 0.8, ringSpeed: 0.18, core: 0.85, waveAmp: 0.4, waveSpeed: 0.6, dots: 0.95 },
  thinking: { globeRot: 0.45, inner: 1.6, beam: 1, beamPulse: 1, ringSpeed: 0.55, arcGlow: 0.9, core: 0.8, waveAmp: 0.8, waveSpeed: 0.9, stream: 0.25, dots: 1 },
  speaking: { voice: 1, waveAmp: 0.8, waveSpeed: 0.7, beam: 0.6, core: 0.6, arcGlow: 0.7, cyanBias: 0.45, pedestal: 0.7 },
  error: { alert: 1, globeRot: 0.06, inner: 0.15, beam: 0.25, beamPulse: 0, waveAmp: 0.3, waveSpeed: 0.2, ringSpeed: 0.02, voice: 0.6 },
};
const target = (s: CoreState): Params => ({ ...BASE, ...TARGETS[s] });

const follower = (attack: number, release: number) => {
  let v = 0;
  return (x: number, dt: number) => { const tau = x > v ? attack : release; v += (x - v) * (1 - Math.exp(-dt / tau)); return v; };
};

export interface Frame {
  p: Params;
  time: number; rot: number; innerRot: number; wavePhase: number; ringPhase: number; beamPhase: number; ripplePhase: number;
  /** derived, ready to draw */
  waveAmp: number; waveFreq: number; breathe: number; pulse: number; core: number; beam: number; arcGlow: number; pedestal: number;
  /** audio after the followers (0..1) */
  aLevel: number; aLow: number; aMid: number; aHigh: number; aOnset: number; mic: number;
}

export class CoreDriver {
  state: CoreState = 'idle';
  readonly reduced = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
  private cur: Params = target('idle');
  private fL = follower(0.04, 0.24); private fLow = follower(0.05, 0.26); private fMid = follower(0.04, 0.22);
  private fHigh = follower(0.03, 0.18); private fOn = follower(0.02, 0.2); private fMic = follower(0.06, 0.3);
  private micRaw = 0; private micAt = 0; private unsub: () => void;
  features: AudioFeatures;
  frame: Frame = {
    p: this.cur, time: 0, rot: 0, innerRot: 0, wavePhase: 0, ringPhase: 0, beamPhase: 0, ripplePhase: 0, waveAmp: 0, waveFreq: 1,
    breathe: 0, pulse: 0, core: 0, beam: 0, arcGlow: 0, pedestal: 0, aLevel: 0, aLow: 0, aMid: 0, aHigh: 0, aOnset: 0, mic: 0,
  };
  stats = { fps: 0, frameMs: 0, quality: '', renderer: 'none' as 'webgl' | 'canvas2d' | 'none' };

  constructor(private audio: CoreAudio = liveAudio) {
    this.features = audio.output();
    this.unsub = audio.onMic((l) => { this.micRaw = l; this.micAt = performance.now(); });
  }
  dispose() { this.unsub(); }

  step(dtIn: number): Frame {
    const dt = Math.min(0.1, Math.max(0.001, dtIn));
    const tg = target(this.state), c = this.cur, k = 1 - Math.exp(-dt / 0.6);
    for (const key of Object.keys(tg) as (keyof Params)[]) c[key] += (tg[key] - c[key]) * k;
    const f = this.features = this.audio.output();
    const fr = this.frame;
    fr.aLevel = this.fL(f.level, dt); fr.aLow = this.fLow(f.low, dt); fr.aMid = this.fMid(f.mid, dt);
    fr.aHigh = this.fHigh(f.high, dt); fr.aOnset = this.fOn(f.onset, dt);
    fr.mic = this.fMic(performance.now() - this.micAt < 300 ? Math.min(1, this.micRaw * 9) : 0, dt);
    const m = this.reduced ? 0.25 : 1;
    const g = c.voice, mg = c.mic;
    fr.time += dt * m;
    fr.rot += (c.globeRot + fr.aLevel * g * 0.1) * dt * m;
    fr.innerRot += c.inner * dt * m;
    fr.wavePhase += (c.waveSpeed + fr.aOnset * g * 1.2 + fr.mic * mg * 0.8) * dt * 2.2 * m;
    fr.ringPhase += c.ringSpeed * dt * m;
    fr.beamPhase += (0.4 + c.beamPulse * 1.4) * dt * m;
    fr.ripplePhase += (0.35 + fr.mic * mg * 0.5) * dt * m;
    const pulse = c.pulse * (0.5 + 0.5 * Math.sin(fr.time * Math.PI * (this.reduced ? 2 : 0.5)));   // waiting: gentle blue pulse
    fr.breathe = Math.sin(fr.time * Math.PI * 2 * c.breathRate) * c.breath;
    fr.pulse = pulse;
    // the waves are the voice: output audio while speaking (and during the mayor's welcome), the mic while listening
    fr.waveAmp = c.waveAmp * (0.75 + 0.25 * Math.sin(fr.time * 0.9)) * (m < 1 ? 0.7 : 1) + (fr.aLow * 0.7 + fr.aLevel * 0.5) * g + fr.mic * mg * 1.1;
    fr.waveFreq = 1 + fr.aMid * g * 0.35 + fr.aHigh * g * 0.25;
    fr.core = c.core + pulse * 0.25 + fr.aLevel * g * 0.5 + fr.mic * mg * 0.3;
    fr.beam = c.beam * (this.reduced ? 0.6 : 1) + fr.aLevel * g * 0.25;
    fr.arcGlow = c.arcGlow + pulse * 0.3 + fr.mic * mg * 0.4 + fr.aLevel * g * 0.3;
    fr.pedestal = c.pedestal + pulse * 0.3 + fr.aOnset * g * 0.4 + fr.mic * mg * 0.5;
    fr.p = c;
    return fr;
  }
}
