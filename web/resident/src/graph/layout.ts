// The graph's stable layout: d3-force with a fixed random source and a fixed number of ticks, so the drawing is the
// same on every visit. Radial: AMIGO in the centre, organizations on an inner ring, their services on an outer ring
// near them. Positions are normalized (−1…1) and stretched to the drawing area's ellipse when drawn.
import { forceCollide, forceLink, forceManyBody, forceRadial, forceSimulation, type SimulationNodeDatum } from 'd3-force';
import type { KnowledgeGraph } from '../api';

export interface P { x: number; y: number; angle: number }
export interface Layout { center: P; nodes: Map<string, P> }

interface N extends SimulationNodeDatum { id: string; kind: 'center' | 'dept' | 'service'; dept?: string }

/** a small deterministic LCG (the same numbers on every device) */
function lcg(seed: number) { let s = seed >>> 0; return () => ((s = (1664525 * s + 1013904223) >>> 0) / 4294967296); }

const R_DEPT = 500, R_SERVICE = 680, NORM = 700;   // organizations at ~0.71 of the area, services at ~0.97
const cache = new Map<string, Layout>();

export function layoutGraph(g: KnowledgeGraph): Layout {
  const key = 'v2|' + g.departments.map((d) => d.id).join(',') + '|' + g.services.map((s) => s.id).join(',');
  const hit = cache.get(key);
  if (hit) return hit;
  // related organizations side by side (the city's own departments together, the national ones around them)
  const ORDER = ['05', 'nt', '06', '13', '12', '01', '08', '09', '10', '07', '03', '02', '04', '11', 'src'];
  const rank = (id: string) => { const i = ORDER.indexOf(id); return i < 0 ? ORDER.length : i; };
  const deps = [...g.departments].sort((a, b) => rank(a.id) - rank(b.id) || a.id.localeCompare(b.id));
  // the 13 fair divisions are the ring; other nodes (the municipality, generic official sources) sit on a small inner
  // ring and are drawn only when an answer uses them, so the resting drawing is exactly the 13 divisions around AMIGO
  const isFair = (d: { id: string; kind?: string }) => (d.kind ? d.kind === 'fair' : /^\d+$/.test(d.id));
  const ring = deps.filter(isFair), inner = deps.filter((d) => !isFair(d));
  const nodes: N[] = [{ id: 'amigo', kind: 'center', x: 0, y: 0, fx: 0, fy: 0 }];
  const angleOf = new Map<string, number>();
  ring.forEach((d, i) => {
    const a = -Math.PI / 2 + (i / ring.length) * Math.PI * 2;
    angleOf.set(d.id, a);
    // organizations: fixed, evenly spaced on the ring (a calm, regular drawing); services settle around them
    nodes.push({ id: d.id, kind: 'dept', x: Math.cos(a) * R_DEPT, y: Math.sin(a) * R_DEPT, fx: Math.cos(a) * R_DEPT, fy: Math.sin(a) * R_DEPT });
  });
  inner.forEach((d, i) => {
    // between the ring and the centre, next to the most related division (the municipality beside its departments)
    const near = d.id === 'nt' ? angleOf.get('05') : undefined;
    const a = near !== undefined ? near + Math.PI / ring.length : Math.PI / 2 + i * 0.9;
    angleOf.set(d.id, a);
    const r = R_DEPT * 0.55;
    nodes.push({ id: d.id, kind: 'dept', x: Math.cos(a) * r, y: Math.sin(a) * r, fx: Math.cos(a) * r, fy: Math.sin(a) * r });
  });
  const per = new Map<string, number>();
  for (const s of g.services) {
    const k = per.get(s.department) || 0; per.set(s.department, k + 1);
    const a = (angleOf.get(s.department) ?? 0) + (k % 2 ? 1 : -1) * Math.ceil(k / 2) * 0.09;
    nodes.push({ id: s.id, kind: 'service', dept: s.department, x: Math.cos(a) * R_SERVICE, y: Math.sin(a) * R_SERVICE });
  }
  const links = g.services.map((s) => ({ source: s.department, target: s.id }));
  const sim = forceSimulation<N>(nodes)
    .randomSource(lcg(20261209))
    .force('radial', forceRadial<N>((n) => (n.kind === 'dept' ? R_DEPT : n.kind === 'service' ? R_SERVICE : 0)).strength((n) => (n.kind === 'center' ? 0 : 0.9)))
    .force('link', forceLink<N, { source: string; target: string }>(links).id((n) => n.id).distance(R_SERVICE - R_DEPT).strength(0.35))
    .force('charge', forceManyBody<N>().strength((n) => (n.kind === 'dept' ? -260 : -40)))
    .force('collide', forceCollide<N>((n) => (n.kind === 'dept' ? 120 : n.kind === 'service' ? 44 : 150)))
    .stop();
  for (let i = 0; i < 320; i++) sim.tick();
  const out: Layout = { center: { x: 0, y: 0, angle: 0 }, nodes: new Map() };
  for (const n of nodes) {
    if (n.kind === 'center') continue;
    const x = (n.x || 0) / NORM, y = (n.y || 0) / NORM;
    out.nodes.set(n.id, { x, y, angle: Math.atan2(y, x) });
  }
  cache.set(key, out);
  return out;
}
