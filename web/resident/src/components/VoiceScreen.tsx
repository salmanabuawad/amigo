// The voice conversation: header, Amigo, state line with level wave, one-line caption, note, the extra area, the big
// talk button with replay, and the language flags. There is no text input.
import { T } from '../i18n';
import { askCategory, backToWelcome, canListen, canSpeak, replayClick, talkClick, useUi, voiceLangPick } from '../engine';
import { Avatar } from './Avatar';
import { Icon } from './Icon';
import { LangIcons } from './LangIcons';
import { VolumeControl } from './VolumeControl';
import { Wave } from './Wave';

const BACK: Record<string, string> = { he: 'חזרה לברכת ראש העיר', en: "Back to the mayor's welcome", fr: 'Retour au message du maire',
  es: 'Volver al saludo del alcalde', ru: 'Назад к приветствию мэра', am: 'ወደ ከንቲባው መልእክት ይመለሱ' };

export function VoiceScreen() {
  const s = useUi();
  const tt = T[s.lang];
  const listenOk = canListen();
  const rec = s.recording, speaking = s.speaking;
  const talkLabel = rec ? tt.micStop : speaking ? tt.stopSpeaking : tt.tapToTalk;
  // without a microphone, the topics can still be asked (chat.js showed them on its home page)
  const topics = listenOk ? [] : (s.config.categories || []).filter((c) => c.enabled !== false).map((c) => ({
    id: c.id,
    label: c.labels?.[s.lang] || c.labels?.en || c.labels?.he || c.id,
    prompt: c.prompts?.[s.lang] || c.prompts?.en || c.prompts?.he || c.labels?.[s.lang] || c.id,
  }));
  // a general question ("what rights do I have?"): the 15 rights domains, to explore one by one (by voice or a tap)
  const domains = s.rightsRun.kind === 'general' && s.rightsRun.lit && s.rights ? s.rights.domains : [];
  return (
    <>
      {/* no top bar (owner's request): the chart starts at the top; the language shows on the flags below */}
      <section className="stage">
        {s.welcome?.enabled ? (
          <button type="button" className="back-btn" aria-label={BACK[s.lang] || BACK.en} title={BACK[s.lang] || BACK.en}
            onClick={backToWelcome}><Icon name="back" size={26} /></button>
        ) : null}
        <Avatar cls="avatar-big" state={s.amigo} cfg={s.avatar} />
        <div className="stage-state">
          <Wave state={s.amigo} />
          <span className="amigo-status" aria-live="polite">{tt.states[s.amigo] || ''}</span>
        </div>
        <p className={s.caption.muted ? 'caption muted' : 'caption'} id="caption" dir="auto" aria-live="polite">{s.caption.text}</p>
        <div className="vnote" id="vnote" aria-live="polite">{s.note}</div>
        <div className="voice-extra" id="voice-extra">
          {domains.length ? (
            <div className="followups domains" role="list">
              {domains.map((d) => (
                <button key={d.id} type="button" role="listitem" className="fu" dir="auto" onClick={() => askCategory(d.label, d.label)}>{d.label}</button>
              ))}
            </div>
          ) : null}
          {topics.length ? (
            <div className="followups">
              {topics.map((c) => (
                <button key={c.id} type="button" className="fu" dir="auto" onClick={() => askCategory(c.prompt, c.label)}>{c.label}</button>
              ))}
            </div>
          ) : null}
        </div>
        <div className="talk-row">
          <span className="spacer" />
          <button type="button" id="talk" className={`talk-btn${rec ? ' on' : ''}${speaking && !rec ? ' speaking' : ''}`}
            disabled={!listenOk} aria-label={talkLabel} onClick={talkClick}>
            <Icon name={rec || speaking ? 'stopSq' : 'mic'} size={38} /><span className="ring" />
          </button>
          <button type="button" className="replay" id="replay" hidden={!s.lastAnswer || rec || speaking || s.busy}
            aria-label={tt.replay} title={tt.replay} onClick={replayClick}><Icon name="replay" size={22} /></button>
        </div>
        <VolumeControl lang={s.lang} className="vol-voice" />
        {canSpeak() ? null : <p className="note center">{tt.noVoice}</p>}
      </section>
      <LangIcons cls="voice-langbar" lang={s.lang} onPick={voiceLangPick} />
    </>
  );
}
