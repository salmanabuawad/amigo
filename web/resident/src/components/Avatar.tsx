// Amigo's picture: the AMIGO intelligent sphere, whatever /api/public/avatar says (the orb, the illustrated robot and
// the video avatar are no longer shown). WebGL sphere (three.js, lazy-loaded) or the Canvas 2D sphere without WebGL,
// on its own dark navy disc so the glass look works on the light pages. It moves with the engine's state and with the
// real audio (audio/analysis.ts) and microphone level (sphere/driver.ts).
import type { AmigoState } from '../i18n';
import type { AvatarConfig } from '../api';
import { Sphere } from '../sphere/Sphere';
import type { SphereState } from '../sphere/driver';

const STATE: Record<AmigoState, SphereState> = {
  welcoming: 'idle', listening: 'listening', thinking: 'processing', speaking: 'speaking', completed: 'completed', clarify: 'completed',
};

export function Avatar({ cls, state }: { cls: string; state: AmigoState; cfg?: AvatarConfig }) {
  // outside the voice screen (the welcome without a photo) "welcoming" is the mayor's message: react to his voice
  const st: SphereState = state === 'welcoming' && cls !== 'avatar-big' ? 'welcoming' : STATE[state] || 'idle';
  return (
    <div className={`amigo-sphere ${cls}`} data-state={state}>
      <Sphere state={st} label="AMIGO" />
    </div>
  );
}
