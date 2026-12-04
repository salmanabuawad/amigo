// The text conversation: the rights-providers map, the thread (the questions, the answers quoted from official sources
// with those sources, follow-up questions), the topics on a new conversation, and — under the scrolling view — the
// question box with the language flags. Answers are plain text (never HTML).
import { useState, type FormEvent, type KeyboardEvent } from 'react';
import { T, type Strings } from '../i18n';
import type { Source } from '../api';
import { ask, askCategory, langPick, newChatClick, useUi, type Message } from '../engine';
import { Icon } from './Icon';
import { LangIcons } from './LangIcons';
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

function Bubble({ m, tt, last }: { m: Message; tt: Strings; last: boolean }) {
  if (m.role === 'user') {
    return <div className="msg me"><div className="bub" dir="auto">{m.content}</div></div>;
  }
  const followups = last && !m.pending ? m.followups || [] : [];
  return (
    <div className="msg bot">
      <div className="col">
        <div className="bub answer" dir="auto">
          {m.content ? <span className={m.pending ? 'cursor' : undefined}>{m.content}</span>
            : m.pending ? <span className="searching"><span className="typing" aria-hidden="true"><span /><span /><span /></span>{tt.searching}</span>
            : null}
          {!m.pending && m.sources?.length ? <Sources list={m.sources} tt={tt} /> : null}
        </div>
        {followups.length ? (
          <div className="followups">
            {followups.map((f) => <button key={f} type="button" className="fu" dir="auto" onClick={() => void ask(f)}>{f}</button>)}
          </div>
        ) : null}
      </div>
    </div>
  );
}

export function ChatScreen() {
  const s = useUi();
  const tt = T[s.lang];
  // a new conversation offers the topics from /api/public/config
  const topics = s.messages.length ? [] : (s.config.categories || []).filter((c) => c.enabled !== false).map((c) => ({
    id: c.id,
    label: c.labels?.[s.lang] || c.labels?.en || c.labels?.he || c.id,
    prompt: c.prompts?.[s.lang] || c.prompts?.en || c.prompts?.he || c.labels?.[s.lang] || c.id,
  }));
  // a general question ("what rights do I have?"): the rights domains, to explore one by one
  const domains = !s.busy && s.rightsRun.kind === 'general' && s.rightsRun.lit && s.rights ? s.rights.domains : [];
  const lastIdx = s.messages.length - 1;
  return (
    <section className="chat">
      <div className="chat-map">
        <RightsProviderMap rights={s.rights} run={s.rightsRun} graph={s.graph} busy={s.busy} lang={s.lang} dir={tt.dir} />
      </div>
      <div className="thread" role="log">
        <div className="msg bot">
          <div className="col">
            <div className="bub intro" dir="auto">{tt.intro}</div>
            <p className="note">{tt.anyLang}</p>
          </div>
        </div>
        {topics.length ? (
          <div className="followups topics">
            {topics.map((c) => <button key={c.id} type="button" className="fu" dir="auto" onClick={() => askCategory(c.prompt, c.label)}>{c.label}</button>)}
          </div>
        ) : null}
        {s.messages.map((m, i) => <Bubble key={i} m={m} tt={tt} last={i === lastIdx} />)}
        {domains.length ? (
          <div className="followups domains" role="list">
            {domains.map((d) => (
              <button key={d.id} type="button" role="listitem" className="fu" dir="auto" onClick={() => askCategory(d.label, d.label)}>{d.label}</button>
            ))}
          </div>
        ) : null}
      </div>
    </section>
  );
}

/** the question box (Enter sends, Shift+Enter starts a new line), a new-conversation button, and the language flags */
export function Composer() {
  const s = useUi();
  const tt = T[s.lang];
  const [text, setText] = useState('');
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
    <footer className="chat-footer">
      <form className="composer" onSubmit={onSubmit}>
        <div className="row">
          <button type="button" className="hbtn" aria-label={tt.newChat} title={tt.newChat}
            disabled={s.busy || !s.messages.length} onClick={newChatClick}><Icon name="plus" /></button>
          <textarea id="question" rows={1} dir="auto" value={text} placeholder={tt.placeholder} aria-label={tt.placeholder}
            onChange={(e) => setText(e.target.value)} onKeyDown={onKey} />
          <button type="submit" className="send" aria-label={tt.send} title={tt.send} disabled={s.busy || !text.trim()}>
            <Icon name="send" size={24} />
          </button>
        </div>
      </form>
      <LangIcons cls="chat-langbar" lang={s.lang} onPick={langPick} />
    </footer>
  );
}
