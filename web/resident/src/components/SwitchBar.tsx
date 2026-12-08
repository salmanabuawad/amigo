// amigo.kortexd.com/switch: the real resident chat with this bar on top, to choose which AMIGO node (AI server)
// answers this browser. Shown only on /switch; residents at / never see it. The web server routes on the cookie
// amigo_node (pc | pod; none = the primary with automatic fallback, deploy/server/amigo.kortexd.com.conf), reports the
// node that answered in X-Amigo-Node (src/api.ts lastNode) and gives each node's health at /switch/status/<node>.
import { useEffect, useState } from 'react';
import { lastNode } from '../api';

type Choice = 'auto' | 'pc' | 'pod';
const NAME: Record<string, string> = { pc: 'AI PC', pod: 'RunPod' };

export const SWITCH_PAGE = typeof location !== 'undefined' && location.pathname.replace(/\/+$/, '') === '/switch';

function current(): Choice {
  const m = /(?:^|;\s*)amigo_node=(pc|pod)(?:;|$)/.exec(document.cookie);
  return m ? (m[1] as Choice) : 'auto';
}

function setCookie(c: Choice) {
  document.cookie = c === 'auto'
    ? 'amigo_node=; Path=/; Max-Age=0; Secure; SameSite=Lax'
    : `amigo_node=${c}; Path=/; Max-Age=43200; Secure; SameSite=Lax`;
}

async function online(n: string): Promise<boolean> {
  try { return (await fetch(`/switch/status/${n}`, { cache: 'no-store' })).ok; } catch { return false; }
}

async function answering(): Promise<string> {
  try { const r = await fetch('/api/health', { cache: 'no-store' }); return r.ok ? r.headers.get('X-Amigo-Node') || '' : ''; }
  catch { return ''; }
}

export function SwitchBar() {
  const [choice, setChoice] = useState<Choice>(current);
  const [up, setUp] = useState<Record<string, boolean | undefined>>({});
  const [node, setNode] = useState('');
  useEffect(() => lastNode.on(setNode), []);
  useEffect(() => {
    let alive = true;
    const poll = async () => {
      const [pc, pod, now] = await Promise.all([online('pc'), online('pod'), answering()]);
      if (!alive) return;
      setUp({ pc, pod });
      lastNode.set(now);
    };
    void poll();
    const t = setInterval(poll, 15000);
    return () => { alive = false; clearInterval(t); };
  }, [choice]);
  const pick = (c: Choice) => { setCookie(c); setChoice(c); };
  const dot = (n: string) => (up[n] === undefined ? '' : up[n] ? ' up' : ' down');
  return (
    <div className="switch-bar" dir="ltr" role="group" aria-label="AI server">
      <span className="switch-title">AI server</span>
      <div className="switch-seg">
        <button type="button" aria-pressed={choice === 'auto'} onClick={() => pick('auto')}>Auto</button>
        {(['pc', 'pod'] as const).map((n) => (
          <button key={n} type="button" aria-pressed={choice === n} onClick={() => pick(n)}
            title={up[n] === false ? `${NAME[n]} is offline` : NAME[n]}>
            <i className={`switch-dot${dot(n)}`} aria-hidden="true" />{NAME[n]}
          </button>
        ))}
      </div>
      <span className="switch-now">answering: <b>{node ? NAME[node] || node : '—'}</b></span>
    </div>
  );
}
