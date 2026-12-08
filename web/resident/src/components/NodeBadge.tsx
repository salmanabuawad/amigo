// The AI server (AMIGO node) answering now, as a small label in the corner of the resident chat: "AI PC" or "RunPod".
// Taken from the web server's X-Amigo-Node header on every answer (src/api.ts lastNode) and on a light health check
// every 30 seconds, so it changes when the site falls back to the other node. Not on /switch (its bar shows it) and
// never in the way: it cannot be tapped (the kiosk's hidden corner hold still works through it).
import { useEffect, useState } from 'react';
import { lastNode } from '../api';
import { SWITCH_PAGE } from './SwitchBar';

const NAME: Record<string, string> = { pc: 'AI PC', pod: 'RunPod' };

export function NodeBadge() {
  const [node, setNode] = useState(lastNode.get());
  useEffect(() => lastNode.on(setNode), []);
  useEffect(() => {
    let alive = true;
    const poll = async () => {
      try {
        const r = await fetch('/api/health', { cache: 'no-store' });
        if (alive && r.ok) lastNode.set(r.headers.get('X-Amigo-Node'));
      } catch { /* offline: keep the last one */ }
    };
    void poll();
    const t = setInterval(poll, 30000);
    return () => { alive = false; clearInterval(t); };
  }, []);
  if (SWITCH_PAGE || !node) return null;
  return (
    <div className={`node-badge node-${node}`} dir="ltr" aria-label={`AI server: ${NAME[node] || node}`}>
      <i aria-hidden="true" />AI: {NAME[node] || node}
    </div>
  );
}
