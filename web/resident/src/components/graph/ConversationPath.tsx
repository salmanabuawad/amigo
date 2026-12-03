// The path of one answer through the graph: AMIGO → organization → service → the sources actually retrieved. Several
// organizations can light at once. Built only from the `sources` event of the real answer (mapped by mapSource).
import type { KnowledgeGraph, Source } from '../../api';
import { mapSource, normTitle, GENERIC } from '../../graph/mapSource';
import { AnimatedConnection, type Pt } from './AnimatedConnection';

export interface PathSource { key: string; title: string; underReview: boolean; department: string; service: string | null; source: Source }
export interface ConversationPathData { departments: Set<string>; services: Set<string>; sources: PathSource[] }

export function buildPath(g: KnowledgeGraph, sources: Source[], max: number): ConversationPathData {
  const out: ConversationPathData = { departments: new Set(), services: new Set(), sources: [] };
  const seen = new Set<string>();
  for (const s of sources) {
    const key = s.document_id != null ? `d${s.document_id}` : normTitle(s.title) || String(s.url || '');
    if (!key || seen.has(key)) continue;
    seen.add(key);
    const m = mapSource(g, s);
    out.departments.add(m.department);
    if (m.service) out.services.add(m.service);
    if (out.sources.length < max) out.sources.push({ key, title: normTitle(s.title) || String(s.url || ''), underReview: !!s.under_review, department: m.department, service: m.service, source: s });
  }
  if (out.departments.size > 1) out.departments.delete(GENERIC);   // a generic source only shows when nothing else does
  return out;
}

/** the lit edges of the path (drawn above the quiet graph) */
export function ConversationPath({ center, path, pos, sourcePos }: {
  center: Pt; path: ConversationPathData; pos: (id: string) => Pt | null; sourcePos: Map<string, Pt>;
}) {
  const edges: { k: string; a: Pt; b: Pt; kind: 'tree' | 'source'; delay: number }[] = [];
  for (const d of path.departments) { const p = pos(d); if (p) edges.push({ k: `c-${d}`, a: center, b: p, kind: 'tree', delay: 0 }); }
  for (const s of path.services) {
    const a = pos(s.split(':')[0]), b = pos(s);
    if (a && b) edges.push({ k: `s-${s}`, a, b, kind: 'tree', delay: 0.3 });
  }
  for (const src of path.sources) {
    const a = (src.service && pos(src.service)) || pos(src.department), b = sourcePos.get(src.key);
    if (a && b) edges.push({ k: `x-${src.key}`, a, b, kind: 'source', delay: 0.6 });
  }
  return <g className="akg-path">{edges.map((e) => <AnimatedConnection key={e.k} a={e.a} b={e.b} active kind={e.kind} delay={e.delay} />)}</g>;
}
