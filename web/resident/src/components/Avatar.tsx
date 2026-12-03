// Amigo's picture: on the voice screen the municipal knowledge graph (components/graph); elsewhere AmigoWavePill (the glowing wave in a pill; AmigoIntelligenceCore is kept, unused), whatever /api/public/avatar says (the orb, the illustrated robot and the
// video avatar are no longer shown). The engine's state picks the core's state; "searching" (question sent, sources not
// back yet) and "fault" (a failed request or recording) come from two small engine flags.
import type { AmigoState } from '../i18n';
import type { AvatarConfig } from '../api';
import { useUi } from '../engine';
import { AmigoWavePill } from './AmigoWavePill';
import { RightsProviderMap } from './graph/RightsProviderMap';
import { T } from '../i18n';
import type { CoreState } from '../core/driver';

// ?debug&corestate=<state> shows one state (screenshots and tuning only)
const params = new URLSearchParams(location.search);
const FORCE = params.has('debug') ? (params.get('corestate') as CoreState | null) : null;

export function Avatar({ cls, state }: { cls: string; state: AmigoState; cfg?: AvatarConfig }) {
  const s = useUi();
  let st: CoreState;
  if (s.fault && !s.recording) st = 'error';
  else if (state === 'listening') st = 'listening';
  else if (state === 'thinking') st = s.searching ? 'searching' : 'thinking';
  else if (state === 'speaking') st = 'speaking';
  else if (state === 'completed') st = 'idle';
  else st = cls === 'avatar-big' ? 'waiting' : 'idle';   // ready on the voice screen, mic not active
  if (FORCE) st = FORCE;
  // the voice screen: the rights-providers map (which body provides what the resident asks about); elsewhere the wave pill as before
  if (cls === 'avatar-big') {
    return <RightsProviderMap className={cls} rights={s.rights} run={s.rightsRun} graph={s.graph} state={state} recording={s.recording} busy={s.busy} lang={s.lang} dir={T[s.lang].dir} />;
  }
  return <AmigoWavePill className={cls} state={st} />;
}
