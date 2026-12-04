// The conversation screen, in the layout of the original voice screen (VoiceScreen): Amigo's picture (the
// rights-providers map; the wave pill when the registry has no providers), the state line with the level wave, the
// caption area (the resident's question, muted, then the answer in full with its official sources), the note, the extra
// area (follow-up questions, the rights domains, the topics) and — where the big talk button was — the question box
// with its send button; the language flags along the bottom. Earlier turns of the conversation scroll above it.
// Answers are plain text (never HTML).
import { useState, type FormEvent, type KeyboardEvent } from 'react';
import { T, type AmigoState, type Strings } from '../i18n';
import type { Source } from '../api';
import { ask, askCategory, langPick, newChatClick, useUi, type Message } from '../engine';
import { Avatar } from './Avatar';
import { Icon } from './Icon';
import { LangIcons } from './LangIcons';
import { Wave } from './Wave';
import { RightsProviderMap } from './graph/RightsProviderMap';

/** only web addresses become links (never javascript: or data:) */
const safeUrl = (u?: string) => (u && /^https?:\/\//i.test(u) ? u : '');

function Sources({ list, tt }: { list: Source[]; tt: Strings }) {
  const shown = list.filter((s) => s.title || s.url);
  if (!shown.length) return null;
  return (
    <details className="sources">
      <summary>{tt.sources} ({shown.length})</summary>
      <ol>
        {shown.map((s, i) => {
          const href = safeUrl(s.url);
          const meta = [s.authority, s.effective_date, s.under_review ? tt.underReview : ''].filter(Boolean).join(' · ');
          return (
            <li key={i}>
              {href ? <a href={href} target="_blank" rel="noopener noreferrer" dir="auto">{s.title || href}</a> : <span dir="auto">{s.title || s.url}</span>}
              {meta ? <div className="src-meta" dir="auto">{meta}</div> : null}
              {s.excerpt ? <div className="src-excerpt" dir="auto">{s.excerpt}</div> : null}
            </li>
          );
        })}
      </ol>
    </details>
  );
}

interface Turn { q: string; a: Message | null }
function turnsOf(messages: Message[]): Turn[] {
  const out: Turn[] = [];
  for (const m of messages) {
    if (m.role === 'user') out.push({ q: m.content, a: null });
    else if (out.length && !out[out.length - 1].a) out[out.length - 1].a = m;
    else out.push({ q: '', a: m });
  }
  return out;
}

/** the answer where the caption was: full text, its sources beneath */
function Answer({ m, tt, cls }: { m: Message; tt: Strings; cls: string }) {
  return (
    <div className={cls} dir="auto">
      {m.content ? <span className={m.pending ? 'cursor' : undefined}>{m.content}</span> : null}
      {!m.pending && m.sources?.length ? <Sources list={m.sources} tt={tt} /> : null}
    </div>
  );
}

export function ChatScreen() {
  const s = useUi();
  const tt = T[s.lang];
  const [text, setText] = useState('');
  const turns = turnsOf(s.messages);
  const cur = turns.length ? turns[turns.length - 1] : null;
  const earlier = turns.slice(0, -1);
  const pending = !!cur?.a?.pending;
  const phase: 'idle' | 'searching' | 'answering' = pending ? (cur?.a?.content ? 'answering' : 'searching') : (s.busy ? 'searching' : 'idle');
  const amigo: AmigoState = phase === 'searching' ? 'thinking' : phase === 'answering' ? 'speaking' : 'welcoming';
  const status = phase === 'searching' ? tt.searching : phase === 'answering' ? tt.answering : tt.idle;
  // the topics from /api/public/config (always offered, as main did without a microphone)
  const topics = (s.config.categories || []).filter((c) => c.enabled !== false).map((c) => ({
    id: c.id,
    label: c.labels?.[s.lang] || c.labels?.en || c.labels?.he || c.id,
    prompt: c.prompts?.[s.lang] || c.prompts?.en || c.prompts?.he || c.labels?.[s.lang] || c.id,
  }));
  // a general question ("what rights do I have?"): the rights domains, to explore one by one
  const domains = s.rightsRun.kind === 'general' && s.rightsRun.lit && s.rights ? s.rights.domains : [];
  const followups = cur?.a && !cur.a.pending ? cur.a.followups || [] : [];
  // the map needs the registry's providers; without them (an empty registry) the wave pill stands in, compact
  const hasMap = !!s.rights && s.rights.providers.length > 0;

  const submit = () => {
    const q = text.trim();
    if (!q || s.busy) return;
    setText('');
    void ask(q);
  };
  const onSubmit = (e: FormEvent<HTMLFormElement>) => { e.preventDefault(); submit(); };
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit(); }
  };

  return (
    <>
      {earlier.length ? (
        <div className="turns" role="log">
          {earlier.map((t, i) => (
            <div key={i} className="turn">
              {t.q ? <p className="caption muted" dir="auto">{t.q}</p> : null}
              {t.a ? <Answer m={t.a} tt={tt} cls="caption answer past" /> : null}
            </div>
          ))}
        </div>
      ) : null}
      <section className="stage">
        {hasMap
          ? <RightsProviderMap className="avatar-big" rights={s.rights} run={s.rightsRun} graph={s.graph} busy={s.busy} lang={s.lang} dir={tt.dir} />
          : <Avatar cls="avatar-big compact" state={amigo} cfg={s.avatar} />}
        <div className="stage-state">
          <Wave state={amigo} />
          <span className="amigo-status" aria-live="polite">{status}</span>
        </div>
        {cur ? (
          <>
            {cur.q ? <p className="caption muted" id="caption" dir="auto">{cur.q}</p> : null}
            {cur.a && (cur.a.content || !cur.a.pending) ? <Answer m={cur.a} tt={tt} cls="caption answer" /> : null}
          </>
        ) : (
          <div className="caption answer" dir="auto">{tt.intro}</div>
        )}
        <div className="vnote" id="vnote" aria-live="polite">{cur ? '' : tt.anyLang}</div>
        <div className="voice-extra" id="voice-extra">
          {followups.length ? (
            <div className="followups">
              {followups.map((f) => <button key={f} type="button" className="fu" dir="auto" onClick={() => void ask(f)}>{f}</button>)}
            </div>
          ) : null}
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
        <form className="talk-row ask-row" onSubmit={onSubmit}>
          <button type="button" className="replay" hidden={!s.messages.length || s.busy}
            aria-label={tt.newChat} title={tt.newChat} onClick={newChatClick}><Icon name="plus" size={22} /></button>
          <textarea id="question" rows={1} dir="auto" value={text} placeholder={tt.placeholder} aria-label={tt.placeholder}
            onChange={(e) => setText(e.target.value)} onKeyDown={onKey} />
          <button type="submit" className={`talk-btn send-btn${s.busy ? ' speaking' : ''}`} aria-label={tt.send} title={tt.send}
            disabled={s.busy || !text.trim()}>
            <Icon name="send" size={30} /><span className="ring" />
          </button>
        </form>
      </section>
      <LangIcons cls="voice-langbar" lang={s.lang} onPick={langPick} />
    </>
  );
}
