// Amigo's picture on the welcome screens: AmigoWavePill (the glowing wave in a pill), whatever the avatar config says
// (the orb, the illustrated robot and the video avatar are no longer shown). The engine's state picks the pill's state.
// (The voice screen's branch — the rights-providers map as the big avatar — and the microphone / fault / searching
// flags went with the voice screen; the chat screen draws the map itself.)
import type { AmigoState } from '../i18n';
import type { AvatarConfig } from '../api';
import { AmigoWavePill } from './AmigoWavePill';
import type { CoreState } from '../core/driver';

// ?debug&corestate=<state> shows one state (screenshots and tuning only)
const params = new URLSearchParams(location.search);
const FORCE = params.has('debug') ? (params.get('corestate') as CoreState | null) : null;

export function Avatar({ cls, state }: { cls: string; state: AmigoState; cfg?: AvatarConfig }) {
  let st: CoreState;
  if (state === 'listening') st = 'listening';
  else if (state === 'thinking') st = 'thinking';
  else if (state === 'speaking') st = 'speaking';
  else if (state === 'completed') st = 'idle';
  else st = cls === 'avatar-big' ? 'waiting' : 'idle';
  if (FORCE) st = FORCE;
  return <AmigoWavePill className={cls} state={st} />;
}
