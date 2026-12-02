// The AMIGO Netanya kiosk: one screen with the intelligent sphere in the centre.
//   attract (IDLE)  → Start, a language button, or visitor detection → VISITOR_DETECTED → the mayor's welcome
//   (WELCOMING) → the conversation language → the conversation (LISTENING / PROCESSING / SPEAKING …) → End → IDLE.
// The engine (engine.ts) owns the flow; this file renders it and maps the engine's state to the sphere's state.
import { useEffect, useRef } from 'react';
import { LANG_ORDER, T, TK, TW, type Lang } from '../i18n';
import {
  askCategory, canListen, canSpeak, endSession, noteActivity, onLevel, replayClick, setMuted, startConversation, startVisit,
  talkClick, toggleContrast, toggleLarge, useUi, voiceLangPick, type UiState,
} from '../engine';
import { Sphere } from '../sphere/Sphere';
import type { SphereState } from '../sphere/driver';
import { Icon, type IconName } from './Icon';
import { KioskWelcome } from './KioskWelcome';

/** engine state → sphere state */
export function sphereStateOf(s: UiState): SphereState {
  if (!s.online) return 'offline';
  switch (s.screen) {
    case 'attract': return s.visitor ? 'visitor' : 'idle';
    case 'welcome': return 'welcoming';
    case 'langs': case 'welcome-langs': return 'completed';
    case 'voice':
      if (s.amigo === 'speaking') return 'speaking';
      if (s.error) return 'error';
      if (s.amigo === 'listening') return 'listening';
      if (s.amigo === 'thinking') return 'processing';
      if (s.amigo === 'completed' || s.amigo === 'clarify') return 'completed';
      return 'idle';
    default: return 'idle';
  }
}

function Header({ s }: { s: UiState }) {
  const tk = TK[s.lang], w = TW[s.lang];
  const btn = (icon: IconName, label: string, pressed: boolean, on: () => void) => (
    <button type="button" className="k-acc" aria-pressed={pressed} aria-label={label} title={label} onClick={on}>
      <Icon name={icon} size={26} /><span>{label}</span>
    </button>
  );
  return (
    <header className="k-head">
      <div className="k-brand" dir="ltr">
        <span className="k-mark" aria-hidden="true" />
        <span className="k-word"><b>AMIGO</b><i aria-hidden="true" /><span>NETANYA</span></span>
      </div>
      <p className="k-tag">{tk.welcomeTo}</p>
      <div className="k-accs" role="group" aria-label={tk.a11y}>
        {btn('textSize', tk.textSize, s.large, toggleLarge)}
        {btn('contrast', tk.contrast, s.contrast, toggleContrast)}
        {btn(s.muted ? 'mute' : 'speaker', s.muted ? w.unmute : w.mute, s.muted, () => setMuted(!s.muted))}
      </div>
    </header>
  );
}

function LangButtons({ lang, onPick, big }: { lang: Lang; onPick: (c: Lang) => void; big?: boolean }) {
  return (
    <div className={`k-langs${big ? ' big' : ''}`} role="group" aria-label={T[lang].language}>
      {LANG_ORDER.map((c) => (
        <button key={c} type="button" className="k-lang" lang={c} dir={T[c].dir} aria-pressed={c === lang} onClick={() => onPick(c)}>
          {c === lang ? <Icon name="check" size={big ? 26 : 20} /> : null}
          <span className="n">{T[c].name}</span>
          {big ? <span className="h">{TW[c].hello}</span> : null}
        </button>
      ))}
    </div>
  );
}

function Attract({ s }: { s: UiState }) {
  const tk = TK[s.lang];
  if (s.visitor) {
    return (
      <div className="k-panel k-attract visitor" aria-live="polite">
        <h1 className="k-hello">{TW[s.lang].hello}</h1>
        <p className="k-intro">{tk.hello}</p>
      </div>
    );
  }
  return (
    <div className="k-panel k-attract">
      <h1 className="k-hello">{tk.hello}</h1>
      <p className="k-intro">{tk.intro}</p>
      <p className="k-hellos" aria-hidden="true">{LANG_ORDER.map((c) => <span key={c} lang={c} dir={T[c].dir}>{TW[c].hello}</span>)}</p>
      <button type="button" className="k-start" onClick={() => startVisit('tap')}>
        <Icon name="mic" size={34} /><span>{tk.start}</span>
      </button>
      <p className="k-hint">{tk.startHint}</p>
      <LangButtons lang={s.lang} onPick={(c) => startVisit('tap', c)} big />
    </div>
  );
}

function LangStep({ s }: { s: UiState }) {
  return (
    <div className="k-panel k-langstep">
      <h1 className="k-q">{TK[s.lang].chooseTalk}</h1>
      <p className="k-hellos" aria-hidden="true">{LANG_ORDER.filter((c) => c !== s.lang).map((c) => <span key={c} lang={c} dir={T[c].dir}>{TK[c].chooseTalk}</span>)}</p>
      <LangButtons lang={s.lang} onPick={startConversation} big />
    </div>
  );
}

/** the microphone level next to "Listening" (set directly, ≈16 times a second, without a React render) */
function Meter() {
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => onLevel((l) => ref.current?.style.setProperty('--lvl', Math.min(1, l * 9).toFixed(3))), []);
  return <span ref={ref} className="k-meter" aria-hidden="true"><i /><i /><i /><i /><i /></span>;
}

const STATUS: Record<SphereState, IconName> = {
  idle: 'mic', visitor: 'check', welcoming: 'speaker', listening: 'mic', processing: 'dots', speaking: 'speaker',
  completed: 'check', error: 'alert', offline: 'cloudOff',
};

function Conversation({ s, st }: { s: UiState; st: SphereState }) {
  const tt = T[s.lang], tk = TK[s.lang];
  const listenOk = canListen();
  const subs = useRef<HTMLDivElement>(null);
  useEffect(() => {   // keep the sentence being spoken in view
    const box = subs.current, cur = box?.querySelector<HTMLElement>('.cur');
    if (box && cur) box.scrollTo({ top: Math.max(0, cur.offsetTop - box.clientHeight / 3), behavior: 'smooth' });
    else if (box) box.scrollTop = box.scrollHeight;
  }, [s.chunkIdx, s.chunks.length, s.heard]);
  const statusText = st === 'listening' ? tk.listeningNow : st === 'processing' ? tk.thinking : st === 'speaking' ? tk.speaking
    : st === 'error' ? (s.error || tk.errorT) : st === 'offline' ? tk.offline
    : s.amigo === 'clarify' ? tt.states.clarify : st === 'completed' ? tk.ready : (listenOk ? tt.tapToTalk : tk.ready);
  const rec = s.recording, speaking = s.speaking;
  const talkLabel = rec ? tt.micStop : speaking ? tt.stopSpeaking : st === 'error' ? tk.tryAgain : tt.tapToTalk;
  const topics = listenOk ? [] : (s.config.categories || []).filter((c) => c.enabled !== false).map((c) => ({
    id: c.id,
    label: c.labels?.[s.lang] || c.labels?.en || c.labels?.he || c.id,
    prompt: c.prompts?.[s.lang] || c.prompts?.en || c.prompts?.he || c.labels?.[s.lang] || c.id,
  }));
  return (
    <div className="k-panel k-conv">
      <div className={`k-status k-st-${st}`} role="status" aria-live="polite">
        <span className="ico"><Icon name={STATUS[st]} size={30} /></span><span className="txt">{statusText}</span>
        {st === 'listening' ? <Meter /> : null}
      </div>
      <div className="k-subs" ref={subs} aria-label={tk.subtitles}>
        {s.heard ? (
          <div className="k-sub you"><span className="who">{tk.you}</span><p dir="auto">{s.heard}</p></div>
        ) : !s.chunks.length ? <p className="k-sub-hint">{tt.anyLang}</p> : null}
        {s.chunks.length ? (
          <div className="k-sub amigo"><span className="who">{tk.amigo}</span>
            <p dir="auto">{s.chunks.map((c, i) => (
              <span key={i} className={i === s.chunkIdx ? 'cur' : i < s.chunkIdx ? 'past' : 'next'}
                aria-current={i === s.chunkIdx ? 'true' : undefined}>{c} </span>
            ))}</p>
          </div>
        ) : null}
        {topics.length ? (
          <div className="k-topics">{topics.map((c) => <button key={c.id} type="button" className="k-topic" dir="auto" onClick={() => askCategory(c.prompt, c.label)}>{c.label}</button>)}</div>
        ) : null}
      </div>
      <div className="k-ctl">
        <button type="button" className="k-sec" hidden={!s.lastAnswer || rec || speaking || s.busy} aria-label={tt.replay} onClick={replayClick}>
          <Icon name="replay" size={28} /><span>{tt.replay}</span>
        </button>
        <button type="button" className={`k-talk${rec ? ' on' : ''}${speaking && !rec ? ' speaking' : ''}`} disabled={!listenOk}
          aria-label={talkLabel} onClick={talkClick}>
          <Icon name={rec || speaking ? 'stopSq' : 'mic'} size={44} />
        </button>
        <button type="button" className="k-end" aria-label={tk.end} onClick={endSession}>
          <Icon name="close" size={28} /><span>{tk.end}</span>
        </button>
      </div>
      <p className="k-talk-label" aria-hidden="true">{talkLabel}</p>
      {canSpeak() ? null : <p className="k-note">{tt.noVoice}</p>}
      <LangButtons lang={s.lang} onPick={voiceLangPick} />
      <p className="k-privacy">{tk.cleared}</p>
    </div>
  );
}

export function Kiosk() {
  const s = useUi();
  const st = sphereStateOf(s);
  const tk = TK[s.lang];
  useEffect(() => {
    const on = () => noteActivity();
    addEventListener('pointerdown', on, true); addEventListener('keydown', on, true);
    return () => { removeEventListener('pointerdown', on, true); removeEventListener('keydown', on, true); };
  }, []);
  const sphereLabel = `AMIGO — ${st === 'offline' ? tk.offlineShort : st === 'listening' ? tk.listeningNow : st === 'processing' ? tk.thinking : st === 'speaking' ? tk.speaking : tk.ready}`;
  return (
    <div className={`kiosk k-screen-${s.screen}`} data-state={st}>
      <div className="k-bg" aria-hidden="true" />
      <Header s={s} />
      {!s.online ? <div className="k-offline" role="alert"><Icon name="cloudOff" size={28} /><span>{tk.offline}</span></div> : null}
      <main className="k-main" id="view" tabIndex={-1}>
        <div className="k-stage"><Sphere state={st} label={sphereLabel} /></div>
        {s.screen === 'attract' ? <Attract s={s} />
          : s.screen === 'welcome' && s.welcomeMsg ? <KioskWelcome key={s.welcomeKey} msg={s.welcomeMsg} />
          : s.screen === 'langs' || s.screen === 'welcome-langs' ? <LangStep s={s} />
          : s.screen === 'voice' ? <Conversation s={s} st={st} />
          : null}
      </main>
      {s.idleWarn > 0 && s.screen !== 'attract' ? (
        <div className="k-idle" role="alertdialog" aria-modal="true" aria-labelledby="k-idle-t">
          <div className="k-idle-box">
            <p id="k-idle-t">{tk.idleWarn.replace('{n}', String(s.idleWarn))}</p>
            <div className="k-idle-row">
              <button type="button" className="k-start" onClick={noteActivity}>{tk.stillHere}</button>
              <button type="button" className="k-end" onClick={endSession}><Icon name="close" size={26} /><span>{tk.end}</span></button>
            </div>
          </div>
        </div>
      ) : null}
      {s.toast ? <div key={s.toast.id} className="toast" role="status">{s.toast.text}</div> : null}
    </div>
  );
}
