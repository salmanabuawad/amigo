// AmigoKnowledgeGraph — Amigo's avatar on the voice screen: a map of the municipal knowledge (organizations, their
// services, the official sources) showing how an answer is found. Real events only:
//   idle / waiting  the calm graph, the centre breathing
//   listening       the centre follows the resident's microphone level
//   searching       question sent: the centre pulses, nothing lit yet
//   lit             the `sources` event: the organizations and services those sources belong to light up, light travels
//                   AMIGO → organization → service → source, and the source titles appear (under-review ones marked)
//   speaking        the light pulses with Amigo's real voice (output analyser, or the server envelope on Apple)
//   after           the path stays lit until the next question; a card shows the organization and its contact
//   none            no verified knowledge: nothing is lit
// Data: /api/public/knowledge-graph only (no external requests). Layout: d3-force, seeded (the same on every visit).
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import type { AmigoState } from '../../i18n';
import type { KnowledgeGraph } from '../../api';
import type { GraphRun } from '../../engine';
import { onLevel } from '../../engine';
import { output } from '../../audio/analysis';
import { layoutGraph } from '../../graph/layout';
import { contactOf, GENERIC } from '../../graph/mapSource';
import { AnimatedConnection, type Pt } from './AnimatedConnection';
import { buildPath, ConversationPath } from './ConversationPath';
import { DepartmentNode } from './DepartmentNode';
import { IntelligenceNode } from './IntelligenceNode';
import { KnowledgeSourceNode } from './KnowledgeSourceNode';
import { ServiceNode } from './ServiceNode';

const TXT: Record<string, { map: string; review: string; contact: string; source: string }> = {
  he: { map: 'מפת הידע של אמיגו', review: 'בבדיקה', contact: 'יצירת קשר', source: 'מקור' },
  en: { map: 'Amigo’s knowledge map', review: 'under review', contact: 'Contact', source: 'Source' },
  fr: { map: 'La carte des connaissances d’Amigo', review: 'en cours de vérification', contact: 'Contact', source: 'Source' },
  es: { map: 'El mapa de conocimiento de Amigo', review: 'en revisión', contact: 'Contacto', source: 'Fuente' },
  ru: { map: 'Карта знаний Амиго', review: 'на проверке', contact: 'Контакты', source: 'Источник' },
  am: { map: 'የአሚጎ የእውቀት ካርታ', review: 'በግምገማ ላይ', contact: 'አድራሻ', source: 'ምንጭ' },
};
const isRing = (d: { id: string; kind?: string }) => (d.kind ? d.kind === 'fair' : /^\d+$/.test(d.id));
const cut = (s: string, n: number) => (s.length > n ? s.slice(0, n - 1).trimEnd() + '…' : s);

export interface AmigoKnowledgeGraphProps {
  graph: KnowledgeGraph | null;
  run: GraphRun;
  state: AmigoState;
  recording: boolean;
  lang: string;
  dir: 'rtl' | 'ltr';
  className?: string;
}

export function AmigoKnowledgeGraph({ graph, run, state, recording, lang, dir, className = '' }: AmigoKnowledgeGraphProps) {
  const box = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  useLayoutEffect(() => {
    const el = box.current; if (!el) return;
    const ro = new ResizeObserver(() => setSize({ w: el.clientWidth, h: el.clientHeight }));
    ro.observe(el); setSize({ w: el.clientWidth, h: el.clientHeight });
    return () => ro.disconnect();
  }, []);

  // the real audio: Amigo's voice (--amp) and the resident's microphone (--mic), eased, written as CSS variables
  useEffect(() => {
    const el = box.current; if (!el) return;
    let mic = 0, micAt = 0, amp = 0, m = 0, raf = 0, last = performance.now(), lastA = -1, lastM = -1;
    const off = onLevel((l) => { mic = Math.min(1, l * 9); micAt = performance.now(); });
    const tick = (now: number) => {
      raf = requestAnimationFrame(tick);
      const dt = Math.min(0.1, (now - last) / 1000); last = now;
      const f = output.features();
      const tA = f.level, tM = now - micAt < 300 ? mic : 0;
      amp += (tA - amp) * (1 - Math.exp(-dt / (tA > amp ? 0.05 : 0.25)));
      m += (tM - m) * (1 - Math.exp(-dt / (tM > m ? 0.06 : 0.3)));
      if (Math.abs(amp - lastA) > 0.01) { el.style.setProperty('--amp', amp.toFixed(3)); lastA = amp; }
      if (Math.abs(m - lastM) > 0.01) { el.style.setProperty('--mic', m.toFixed(3)); lastM = m; }
      (window as unknown as { __amigoGraph?: unknown }).__amigoGraph = { amp, mic: m, level: f.level, source: f.source };
    };
    raf = requestAnimationFrame(tick);
    return () => { cancelAnimationFrame(raf); off(); };
  }, []);

  const layout = useMemo(() => (graph ? layoutGraph(graph) : null), [graph]);
  const mobile = size.w < 560;
  const t = TXT[lang] || TXT.en;
  const lit = run.phase === 'lit' && !!graph;
  const path = useMemo(() => (graph && lit ? buildPath(graph, run.sources, mobile ? 3 : 6) : null), [graph, lit, run.sources, mobile]);

  const phase = state === 'listening' || recording ? 'listening' : run.phase === 'searching' ? 'searching'
    : state === 'speaking' ? 'speaking' : lit ? 'lit' : 'idle';

  if (!graph || !layout || !size.w) {
    return <div className={`akg ${className}`} data-phase={phase} role="img" aria-label={t.map}><div ref={box} className="akg-area" /></div>;
  }
  const { w, h } = size;
  const cx = w / 2, cy = h / 2;
  // desktop: room at the sides for the source cards beyond the services; phone: sources are dots, titles listed below
  const cw = mobile ? 0 : Math.min(190, Math.max(120, w * 0.2)), ch = 46;
  const mx = mobile ? 74 : Math.max(cw + 22, 150), my = mobile ? 34 : 46;   // titles sit outside the ring
  const rx = w / 2 - mx, ry = h / 2 - my;
  const at = (nx: number, ny: number): Pt => ({ x: cx + nx * rx, y: cy + ny * ry });
  const pos = (id: string): Pt | null => { const p = layout.nodes.get(id); return p ? at(p.x, p.y) : null; };
  const rC = Math.max(30, Math.min(w, h) * (mobile ? 0.13 : 0.105));   // room for "AMIGO NETANYA"
  const rD = mobile ? 16 : 24, rS = mobile ? 9 : 12;
  const label = (labels: Record<string, string | undefined> | undefined, short?: Record<string, string | undefined>) =>
    (short?.[lang] || labels?.[lang] || short?.he || labels?.he || '') as string;

  // the lit services and the sources at the end of their branches
  const sourcePos = new Map<string, Pt>();
  const cards: { key: string; x: number; y: number; w: number; h: number; title: string; review: boolean }[] = [];
  if (path) {
    const groups = new Map<string, typeof path.sources>();
    for (const s of path.sources) { const k = s.service || s.department; groups.set(k, [...(groups.get(k) || []), s]); }
    for (const [k, list] of groups) {
      const p = layout.nodes.get(k) || layout.nodes.get(k.split(':')[0]);
      const base = p ? p.angle : 0;
      list.forEach((s, i) => {
        const a = base + (i - (list.length - 1) / 2) * (mobile ? 0.34 : 0.22);
        if (mobile) {   // a dot at the end of the branch
          const pt = at(Math.cos(a) * 1.06, Math.sin(a) * 1.06);
          sourcePos.set(s.key, { x: Math.max(6, Math.min(w - 6, pt.x)), y: Math.max(6, Math.min(h - 6, pt.y)) });
          cards.push({ key: s.key, x: 0, y: 0, w: 0, h: 0, title: s.title, review: s.underReview });
          return;
        }
        const pt = at(Math.cos(a) * 1.08, Math.sin(a) * 1.08);
        const right = Math.cos(a) >= 0;
        let x = right ? pt.x : pt.x - cw, y = pt.y - ch / 2;
        x = Math.max(2, Math.min(w - cw - 2, x)); y = Math.max(2, Math.min(h - ch - 2, y));
        sourcePos.set(s.key, { x: right ? x : x + cw, y: y + ch / 2 });
        cards.push({ key: s.key, x, y, w: cw, h: ch, title: cut(s.title, 90), review: s.underReview });
      });
    }
  }
  // the answer's organization and its contact (from the knowledge record; never a booth number)
  let card: { org: string; contact: string } | null = null;
  if (path && run.verified) {
    for (const s of path.sources) {
      const c = contactOf(graph, s.source);
      const d = graph.departments.find((x) => x.id === s.department);
      if (c && d && d.id !== GENERIC) { card = { org: label(d.labels), contact: c }; break; }
    }
  }
  const activeD = path?.departments || new Set<string>();
  const activeS = path?.services || new Set<string>();
  // department labels without overlaps: each faces the centre; when it would collide with a label already placed it
  // flips to the other side, then shortens, and as a last resort is left out (the full name stays in the node's title)
  const deptLabels = new Map<string, { text: string; below: boolean; lx?: number; ly?: number; anchor?: 'start' | 'end' | 'middle' }>();
  const svcLabels = new Map<string, { text: string; anchor: 'start' | 'end' | 'middle'; above: boolean }>();
  {
    const fs = mobile ? 10 : 12, charW = fs * 0.62, placed: { x0: number; x1: number; y0: number; y1: number }[] = [];
    if (!mobile) for (const c of cards) placed.push({ x0: c.x - 2, x1: c.x + c.w + 2, y0: c.y - 2, y1: c.y + c.h + 2 });   // the source cards are placed first
    const box = (p: Pt, text: string, below: boolean) => {
      const wd = text.length * charW, y = below ? p.y + rD + 13 : p.y - rD - 7;
      return { x0: p.x - wd / 2 - 3, x1: p.x + wd / 2 + 3, y0: y - fs, y1: y + 3 };
    };
    const hits = (b: { x0: number; x1: number; y0: number; y1: number }) =>
      placed.some((o) => b.x0 < o.x1 && o.x0 < b.x1 && b.y0 < o.y1 && o.y0 < b.y1);
    const order = [...graph.departments].sort((a, b) => Number(activeD.has(b.id)) - Number(activeD.has(a.id)));   // lit ones first
    for (const d of order) {
      const p = pos(d.id); if (!p) continue;
      const on = activeD.has(d.id);
      if (!isRing(d) && !on) continue;   // every division on the ring always has its title
      const full = label(d.labels, d.short), first = p.y < cy - 4;
      let done = false;
      if (isRing(d)) {   // outside the ring, pointing away from AMIGO
        const ang = Math.atan2(p.y - cy, p.x - cx), c = Math.cos(ang), sn = Math.sin(ang), off = rD + 8;
        // SVG text-anchor follows the text direction: in Hebrew "start" is the right edge
        const rtl = dir === 'rtl', toRight = rtl ? 'end' : 'start', toLeft = rtl ? 'start' : 'end';
        const anchor: 'start' | 'end' | 'middle' = Math.abs(c) < 0.08 ? 'middle' : c > 0 ? toRight : toLeft;
        const lx = p.x + c * off, ly = p.y + sn * off + (anchor === 'middle' ? sn * 8 : 0);
        deptLabels.set(d.id, { text: cut(full, mobile ? 13 : 24), below: first, lx, ly, anchor });
        continue;
      }
      if (!done) { const text = cut(full, mobile ? 10 : 16); placed.push(box(p, text, first)); deptLabels.set(d.id, { text, below: first }); }
    }
    // service labels next, the same way (kept inside the drawing; left out when there is no free room)
    for (const sid of activeS) {
      const sv = graph.services.find((x) => x.id === sid), p = pos(sid);
      if (!sv || !p) continue;
      const dx = p.x - cx, dy = p.y - cy, side = Math.abs(dx) / Math.hypot(dx, dy || 1);
      const sideAnchor: 'start' | 'end' = dx >= 0 ? 'start' : 'end';
      const cands: ('start' | 'end' | 'middle')[] = mobile || side < 0.45 ? ['middle', sideAnchor] : [sideAnchor, 'middle'];
      for (const text of [cut(label(sv.labels), mobile ? 14 : 24), cut(label(sv.labels), mobile ? 9 : 14)]) {
        const wd = text.length * fs * 0.6;
        let ok = false;
        for (const anchor of cands) {
          const above = dy < 0;
          const x0 = anchor === 'start' ? p.x + rS + 4 : anchor === 'end' ? p.x - rS - 4 - wd : p.x - wd / 2;
          const yc = anchor === 'middle' ? (above ? p.y - rS - 6 - fs / 2 : p.y + rS + 12 - fs / 2) : p.y;
          const b = { x0: x0 - 2, x1: x0 + wd + 2, y0: yc - fs / 2 - 1, y1: yc + fs / 2 + 1 };
          if (b.x0 < 0 || b.x1 > w || b.y0 < 0 || b.y1 > h || hits(b)) continue;
          placed.push(b); svcLabels.set(sid, { text, anchor, above }); ok = true; break;
        }
        if (ok) break;
      }
    }
  }
  const center = { x: cx, y: cy };

  return (
    <div ref={box} className={`akg ${className}${mobile ? ' mobile' : ''}`} data-phase={phase} data-lit={String(lit)} role="img"
      aria-label={t.map + (path ? ': ' + [...activeD].map((d) => label(graph.departments.find((x) => x.id === d)?.labels)).join(', ') : '')}>
      <div ref={box} className="akg-area">
      <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} aria-hidden="true">
        <defs>
          <radialGradient id="akgBg" cx="50%" cy="50%" r="50%"><stop offset="0%" stopColor="#e9f3ff" /><stop offset="70%" stopColor="#f4f9ff" stopOpacity="0.7" /><stop offset="100%" stopColor="#ffffff" stopOpacity="0" /></radialGradient>
          <radialGradient id="akgCore" cx="40%" cy="35%" r="70%"><stop offset="0%" stopColor="#2a5fb8" /><stop offset="100%" stopColor="#0d2a5c" /></radialGradient>
        </defs>
        <ellipse cx={cx} cy={cy} rx={rx + mx * 0.8} ry={ry + my * 0.8} fill="url(#akgBg)" />
        {/* quiet structure: AMIGO → every organization; shared services between lit organizations */}
        <g className="akg-rest">
          {graph.departments.filter((d) => isRing(d) || activeD.has(d.id)).map((d) => { const p = pos(d.id); return p ? <AnimatedConnection key={d.id} a={center} b={p} active={false} /> : null; })}
          {graph.links.filter((l) => activeS.has(l.source) && activeS.has(l.target)).map((l) => {
            const a = pos(l.source), b = pos(l.target);
            return a && b ? <AnimatedConnection key={`${l.source}-${l.target}`} a={a} b={b} active={false} kind="shared" /> : null;
          })}
        </g>
        {path ? <ConversationPath center={center} path={path} pos={pos} sourcePos={sourcePos} /> : null}
        {[...activeS].map((sid) => {
          const s = graph.services.find((x) => x.id === sid); const p = pos(sid);
          if (!s || !p) return null;
          const lb = svcLabels.get(sid);
          return <ServiceNode key={sid} x={p.x} y={p.y} r={rS} icon={s.icon} label={lb?.text || ''}
            showLabel={!!lb} anchor={lb?.anchor || 'middle'} above={!!lb?.above} />;
        })}
        {graph.departments.map((d) => {
          const p = pos(d.id); if (!p) return null;
          const on = activeD.has(d.id);
          if (!isRing(d) && !on) return null;   // the municipality / generic-source nodes appear only when used
          const lb = deptLabels.get(d.id);
          return <DepartmentNode key={d.id} x={p.x} y={p.y} r={rD} icon={d.icon} title={label(d.labels)}
            label={lb?.text || ''} on={on} dim={lit && !on} showLabel={!!lb} labelBelow={lb?.below ?? false} lx={lb?.lx} ly={lb?.ly} anchor={lb?.anchor} />;
        })}
        <IntelligenceNode x={cx} y={cy} r={rC} label="AMIGO" sub="NETANYA" />
        {mobile ? cards.map((c) => { const p = sourcePos.get(c.key); return p ? <circle key={c.key} className={`akg-source-dot${c.review ? ' review' : ''}`} cx={p.x} cy={p.y} r={5} /> : null; })
          : cards.map((c) => <KnowledgeSourceNode key={c.key} x={c.x} y={c.y} w={c.w} h={c.h} title={c.title} underReview={c.review} reviewLabel={t.review} dir={dir} />)}
      </svg>
      </div>
      {mobile && cards.length ? (
        <ul className="akg-sources" aria-label={t.source}>
          {cards.map((c) => <li key={c.key} className={c.review ? 'review' : undefined} dir="auto">{cut(c.title, 46)}{c.review ? <em> · {t.review}</em> : null}</li>)}
        </ul>
      ) : null}
      {card ? (
        <div className="akg-card" dir={dir}>
          <strong dir="auto">{card.org}</strong>
          <span dir="auto"><b>{t.contact}:</b> {card.contact}</span>
        </div>
      ) : null}
    </div>
  );
}
