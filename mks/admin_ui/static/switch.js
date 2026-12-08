// amigo.kortexd.com/switch: which AMIGO node (AI server) answers this browser. The web server routes on the cookie
// amigo_node (pc | pod; none = the primary with automatic fallback) and reports the node that answered in the
// X-Amigo-Node header (deploy/server/amigo.kortexd.com.conf). /switch/status/<node> asks one node directly.
'use strict';
const NAME = { pc: 'AI PC', pod: 'RunPod' };

function choice() {
  const m = /(?:^|;\s*)amigo_node=(pc|pod)(?:;|$)/.exec(document.cookie);
  return m ? m[1] : 'auto';
}

function choose(c) {
  document.cookie = c === 'auto'
    ? 'amigo_node=; Path=/; Max-Age=0; Secure; SameSite=Lax'
    : `amigo_node=${c}; Path=/; Max-Age=43200; Secure; SameSite=Lax`;
  show();
}

async function answering() {
  try {
    const r = await fetch('/api/health', { cache: 'no-store' });
    const n = r.headers.get('X-Amigo-Node');
    return r.ok && n ? NAME[n] || n : 'no server is answering';
  } catch { return 'no server is answering'; }
}

async function nodeStatus(n) {
  const t0 = performance.now();
  try {
    const r = await fetch(`/switch/status/${n}`, { cache: 'no-store' });
    const ms = Math.round(performance.now() - t0);
    return r.ok ? { ok: true, text: `online · ${ms} ms` } : { ok: false, text: 'offline' };
  } catch { return { ok: false, text: 'offline' }; }
}

async function show() {
  const c = choice();
  document.querySelectorAll('[data-node]').forEach((b) => b.setAttribute('aria-checked', String(b.dataset.node === c)));
  document.getElementById('now').textContent = '…';
  document.getElementById('now').textContent = await answering();
  for (const n of ['pc', 'pod']) {
    const el = document.getElementById(`st-${n}`);
    const s = await nodeStatus(n);
    el.textContent = s.text;
    el.className = s.ok ? 'ok' : 'off';
  }
}

document.querySelectorAll('[data-node]').forEach((b) => b.addEventListener('click', () => choose(b.dataset.node)));
show();
setInterval(show, 15000);
