// RightsProviderMap — the voice screen's picture: AMIGO NETANYA in the centre and, around it, the major rights providers
// of the registry (AMIGO_RIGHTS_PROVIDERS.json): every top-level government or public body, and the Netanya
// municipality as one node. A question lights the way AMIGO → provider → entitlement:
//   * the providers the question is about light up, the others dim;
//   * a municipal department (e.g. Arnona) or a body under another one (e.g. Customs under the Tax Authority) branches
//     out of its parent's node, so the 22 providers are never all drawn at once;
//   * under each lit provider, the entitlement quoted from the registry;
//   * the light follows Amigo's real voice (--amp) and the resident's microphone (--mic).
// Routing is not eligibility, and nothing here is verified yet: the card under the drawing says so.
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import type { AmigoState } from '../../i18n';
import type { RightsView, RpProvider, RpRouted } from '../../api';
import type { GraphRun, RightsRun } from '../../engine';
import { onLevel } from '../../engine';
import { output } from '../../audio/analysis';
import { AnimatedConnection, type Pt } from './AnimatedConnection';
import { DepartmentNode } from './DepartmentNode';
import { GraphIcon } from './GraphIcon';
import { IntelligenceNode } from './IntelligenceNode';

const TXT: Record<string, { map: string; note: string; pending: string }> = {
  he: { map: 'מפת נותני הזכויות', note: 'הכוונה לגוף המתאים בלבד — לא קביעת זכאות אישית', pending: 'פרטי הגופים טרם אומתו' },
  en: { map: 'Rights providers map', note: 'Guidance to the right body only — not a personal eligibility decision', pending: 'Provider details not yet verified' },
  fr: { map: 'Carte des organismes', note: 'Orientation vers le bon organisme uniquement — pas une décision d’éligibilité', pending: 'Informations non encore vérifiées' },
  es: { map: 'Mapa de organismos', note: 'Solo orientación hacia el organismo adecuado — no es una decisión de elegibilidad', pending: 'Datos aún no verificados' },
  ru: { map: 'Карта организаций', note: 'Только направление в нужную организацию — не решение о праве на льготу', pending: 'Данные ещё не проверены' },
  am: { map: 'የመብት ሰጪዎች ካርታ', note: 'ወደ ትክክለኛው አካል መምራት ብቻ — የግል ብቁነት ውሳኔ አይደለም', pending: 'የአካላቱ መረጃ ገና አልተረጋገጠም' },
};
const ICON: Record<string, string> = {
  aliyah: 'plane', housing: 'home', btl: 'shield', tax: 'coins', customs: 'basket', health: 'stethoscope', education: 'graduation',
  labor: 'briefcase', students: 'graduation', idf: 'idcard', legal_aid: 'doc', transport: 'bus', employment: 'briefcase',
  health_funds: 'heart', national_service: 'users', netanya_aliyah: 'plane', netanya_arnona: 'coins', netanya_education: 'graduation',
  netanya_welfare: 'hands', netanya_ulpan: 'book', netanya_culture: 'users', netanya_seniors: 'clock',
};
const MUNI = 'g:';
const TXT_ASSIST: Record<string, string> = { he: 'מסייע', en: 'assists', fr: 'accompagne', es: 'apoya', ru: 'помогает', am: 'ይረዳል' };   // a group shown as one node (the municipality)
const cut = (s: string, n: number) => (s.length > n ? s.slice(0, n - 1).trimEnd() + '…' : s);

interface Ring { id: string; label: string; icon: string }
interface Leaf { key: string; ring: string; provider: RpProvider; child: boolean; entitlement: string; assists: boolean }

export function ringOf(v: RightsView, p: RpProvider): string {
  if (p.group !== 'public') return MUNI + p.group;
  const ids = new Set(v.providers.map((x) => x.id));
  let cur = p;
  for (let i = 0; i < 5 && cur.parent_id && ids.has(cur.parent_id); i++) cur = v.providers.find((x) => x.id === cur.parent_id)!;
  return cur.id;
}

export function ringNodes(v: RightsView): Ring[] {
  const out: Ring[] = [];
  for (const g of v.groups) if (g.id !== 'public') out.push({ id: MUNI + g.id, label: g.label, icon: 'building' });
  const ids = new Set(v.providers.map((x) => x.id));
  for (const p of v.providers) {
    if (p.group === 'public' && !(p.parent_id && ids.has(p.parent_id))) out.push({ id: p.id, label: p.label, icon: ICON[p.id] || 'building' });
  }
  return out;
}

/** the routed providers (server: the question bank's organizations, or the domain's links) with their entitlements;
 *  a group id ("g:netanya") is the municipality as a whole */
export function leavesOf(v: RightsView, routed: RpRouted[]): Leaf[] {
  const leaves: Leaf[] = [];
  for (const r of routed) {
    if (r.provider.startsWith(MUNI)) {
      const g = v.groups.find((x) => MUNI + x.id === r.provider);
      if (!g) continue;
      const p: RpProvider = { id: r.provider, group: g.id, parent_id: null, label: g.label, summary: '', verification_status: 'pending', official_source_url: null, verified_at: null };
      leaves.push({ key: r.provider, ring: r.provider, provider: p, child: false, entitlement: r.entitlements.join(' · '), assists: r.role === 'assists' });
      continue;
    }
    const p = v.providers.find((x) => x.id === r.provider);
    if (!p) continue;      // a supporting body or a disabled provider: not drawn
    const ring = ringOf(v, p);
    leaves.push({ key: p.id, ring, provider: p, child: ring !== p.id, entitlement: r.entitlements.join(' · '), assists: r.role === 'assists' });
  }
  return leaves;
}

export interface RightsProviderMapProps {
  rights: RightsView | null; run: RightsRun; graph: GraphRun; state: AmigoState; recording: boolean; busy?: boolean;
  lang: string; dir: 'rtl' | 'ltr'; className?: string;
}

export function RightsProviderMap({ rights, run, graph, state, recording, busy = false, lang, className = '' }: RightsProviderMapProps) {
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
    const el = box.current?.parentElement; if (!el) return;
    let mic = 0, micAt = 0, amp = 0, m = 0, raf = 0, last = performance.now(), lastA = -1, lastM = -1;
    const off = onLevel((l) => { mic = Math.min(1, l * 9); micAt = performance.now(); });
    const tick = (now: number) => {
      raf = requestAnimationFrame(tick);
      const dt = Math.min(0.1, (now - last) / 1000); last = now;
      const tA = output.features().level, tM = now - micAt < 300 ? mic : 0;
      amp += (tA - amp) * (1 - Math.exp(-dt / (tA > amp ? 0.05 : 0.25)));
      m += (tM - m) * (1 - Math.exp(-dt / (tM > m ? 0.06 : 0.3)));
      if (Math.abs(amp - lastA) > 0.01) { el.style.setProperty('--amp', amp.toFixed(3)); lastA = amp; }
      if (Math.abs(m - lastM) > 0.01) { el.style.setProperty('--mic', m.toFixed(3)); lastM = m; }
    };
    raf = requestAnimationFrame(tick);
    return () => { cancelAnimationFrame(raf); off(); };
  }, []);

  const t = TXT[lang] || TXT.en;
  const ring = useMemo(() => (rights ? ringNodes(rights) : []), [rights]);
  const leaves = useMemo(() => (rights && run.kind === 'domains' && run.lit ? leavesOf(rights, run.providers) : []), [rights, run]);
  const lit = leaves.length > 0;
  const phase = state === 'listening' || recording ? 'listening' : graph.phase === 'searching' && !run.lit ? 'searching'
    : state === 'speaking' ? 'speaking' : lit ? 'lit' : 'idle';
  const mobile = size.w < 560;
  // thinking (transcribing, searching, waiting for the answer): the providers light up one after another, round the
  // circle, until the answer's providers are known — those keep the colour
  const scanning = !lit && !recording && (busy || state === 'thinking' || graph.phase === 'searching');

  if (!rights || !size.w) {
    return <div className={`akg rpm ${className}`} data-phase={phase} role="img" aria-label={t.map}><div ref={box} className="akg-area" /></div>;
  }
  const { w, h } = size, cx = w / 2, cy = h / 2;
  const mx = mobile ? 24 : 150, my = mobile ? 14 : 44;
  const rx = w / 2 - mx, ry = h / 2 - my;
  // phone: a smaller ring so a lit provider's entitlement fits inside the screen
  const R_RING = mobile ? 0.56 : 0.7, R_LEAF = mobile ? 0.76 : 1.0;
  const angle = new Map<string, number>();
  // the municipality (first) at the top of the circle, then clockwise
  ring.forEach((r, i) => angle.set(r.id, -Math.PI / 2 + (i / ring.length) * Math.PI * 2));
  const at = (a: number, r: number): Pt => ({ x: cx + Math.cos(a) * r * rx, y: cy + Math.sin(a) * r * ry });
  const rC = Math.max(30, Math.min(w, h) * (mobile ? 0.13 : 0.105));
  const rD = mobile ? 15 : 22, rL = mobile ? 11 : 15;
  const activeRing = new Set(leaves.map((l) => l.ring));
  // leaves beside their ring node, spread when several share one
  const byRing = new Map<string, Leaf[]>();
  const drawn = leaves.filter((l) => l.child || l.entitlement);   // a ring provider without an entitlement: only its node lights
  for (const l of drawn) byRing.set(l.ring, [...(byRing.get(l.ring) || []), l]);
  const leafPos = new Map<string, { p: Pt; a: number }>();
  for (const [rid, list] of byRing) {
    const base = angle.get(rid) ?? 0, step = mobile ? 0.36 : 0.26;
    list.forEach((l, i) => { const a = base + (i - (list.length - 1) / 2) * step; leafPos.set(l.key, { p: at(a, R_LEAF), a }); });
  }
  const center = { x: cx, y: cy };
  const labelMax = mobile ? 14 : 24;

  return (
    <div className={`akg rpm ${className}${mobile ? ' mobile' : ''}`} data-phase={phase} data-lit={String(lit)} data-scan={String(scanning)}
      style={{ ['--n' as string]: ring.length }} role="img"
      aria-label={t.map + (lit ? ': ' + leaves.map((l) => `${l.provider.label} – ${l.entitlement}`).join('; ') : '')}>
      <div ref={box} className="akg-area">
        <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} aria-hidden="true">
          <defs>
            <radialGradient id="akgBg" cx="50%" cy="50%" r="50%"><stop offset="0%" stopColor="#e9f3ff" /><stop offset="70%" stopColor="#f4f9ff" stopOpacity="0.7" /><stop offset="100%" stopColor="#ffffff" stopOpacity="0" /></radialGradient>
            <radialGradient id="akgCore" cx="40%" cy="35%" r="70%"><stop offset="0%" stopColor="#2a5fb8" /><stop offset="100%" stopColor="#0d2a5c" /></radialGradient>
          </defs>
          <ellipse cx={cx} cy={cy} rx={rx + mx * 0.8} ry={ry + my * 0.8} fill="url(#akgBg)" />
          <g className="akg-rest">
            {ring.map((r) => <AnimatedConnection key={r.id} a={center} b={at(angle.get(r.id)!, R_RING)} active={false} />)}
          </g>
          <g className="akg-path">
            {[...activeRing].map((rid) => <AnimatedConnection key={`c-${rid}`} a={center} b={at(angle.get(rid)!, R_RING)} active />)}
            {drawn.map((l) => { const lp = leafPos.get(l.key)!; return <AnimatedConnection key={`l-${l.key}`} a={at(angle.get(l.ring)!, R_RING)} b={lp.p} active delay={0.3} kind="source" />; })}
          </g>
          {ring.map((r, i) => {
            const a = angle.get(r.id)!, p = at(a, R_RING), on = activeRing.has(r.id);
            const c = Math.cos(a), sn = Math.sin(a), off = rD + 8;
            const anchor: 'start' | 'end' | 'middle' = Math.abs(c) < 0.15 ? 'middle' : c > 0 ? 'start' : 'end';
            // a lit node's title moves inside (towards AMIGO) so the entitlement can sit outside
            const k = on ? -1 : 1;
            const lx = p.x + k * c * off, ly = p.y + k * sn * off + (anchor === 'middle' ? k * sn * 8 : 0);
            const flip = on ? (anchor === 'start' ? 'end' : anchor === 'end' ? 'start' : 'middle') : anchor;
            return (
              <g key={r.id} className="rpm-scan" style={{ ['--i' as string]: i }}>
                <DepartmentNode x={p.x} y={p.y} r={rD} icon={r.icon} title={r.label} label={cut(r.label, mobile ? 13 : 22)}
                  on={on} dim={lit && !on} showLabel={!mobile || !lit || on} labelBelow={false} lx={lx} ly={ly} anchor={flip} />
              </g>
            );
          })}
          {drawn.map((l) => {
            const { p, a } = leafPos.get(l.key)!;
            const c = Math.cos(a), sn = Math.sin(a);
            // beside the node (never above or below it: the drawing is wider than it is tall)
            // the label stays inside the drawing: the side with room (preferred: away from AMIGO), shortened to fit
            const fs = mobile ? 10 : 12, cw = fs * 0.58;
            const roomR = w - (p.x + rL + 6) - 2, roomL = p.x - rL - 6 - 2;
            const want = Math.max((l.child ? l.provider.label.length : 0), (l.entitlement || '').length) * cw;
            let anchor: 'start' | 'end' = c >= -0.05 ? 'start' : 'end';
            if ((anchor === 'start' ? roomR : roomL) < want && (anchor === 'start' ? roomL : roomR) > (anchor === 'start' ? roomR : roomL)) {
              anchor = anchor === 'start' ? 'end' : 'start';
            }
            const fit = Math.max(6, Math.floor((anchor === 'start' ? roomR : roomL) / cw));
            const dx = anchor === 'start' ? rL + 6 : -(rL + 6);
            const y0 = p.y - (l.child ? 7 : 0) + (Math.abs(c) < 0.3 ? sn * 4 : 0);
            return (
              <g key={l.key} className={`rpm-leaf${l.child ? ' child' : ''}${l.assists ? ' assists' : ''}`}>
                <title>{`${l.provider.label} — ${l.entitlement}`}</title>
                <circle className="body" cx={p.x} cy={p.y} r={rL} />
                <g className="icon"><GraphIcon name={l.child ? ICON[l.provider.id] || 'building' : 'spark'} x={p.x} y={p.y} size={rL * 1.15} /></g>
                <text className="label" x={p.x + dx} y={y0} dy="0.35em" textAnchor={anchor} direction="ltr">
                  {l.child ? <tspan className="org" x={p.x + dx}>{cut(l.provider.label, Math.min(labelMax, fit))}</tspan> : null}
                  <tspan className="ent" x={p.x + dx} dy={l.child ? '1.25em' : 0}>{cut(l.entitlement || TXT_ASSIST[lang] || TXT_ASSIST.en, Math.min(labelMax + 6, fit))}</tspan>
                </text>
              </g>
            );
          })}
          <IntelligenceNode x={cx} y={cy} r={rC} label="AMIGO" sub="NETANYA" />
        </svg>
      </div>
    </div>
  );
}
