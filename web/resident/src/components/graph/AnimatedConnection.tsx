// An edge of the graph: a quiet line at rest; when active, cyan and violet light travels along it (CSS dash animation,
// its width and brightness follow Amigo's real voice through --amp). Reduced motion: a plain highlighted line.
export interface Pt { x: number; y: number }

export function edgePath(a: Pt, b: Pt, bend = 0.12) {
  const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2, dx = b.x - a.x, dy = b.y - a.y;
  return `M${a.x.toFixed(1)} ${a.y.toFixed(1)} Q${(mx - dy * bend).toFixed(1)} ${(my + dx * bend).toFixed(1)} ${b.x.toFixed(1)} ${b.y.toFixed(1)}`;
}

export function AnimatedConnection({ a, b, active, kind = 'tree', delay = 0 }: { a: Pt; b: Pt; active: boolean; kind?: 'tree' | 'shared' | 'source'; delay?: number }) {
  const d = edgePath(a, b, kind === 'shared' ? 0.25 : 0.08);
  return (
    <g className={`akg-edge ${kind}${active ? ' on' : ''}`}>
      <path className="base" d={d} />
      {active ? (
        <>
          <path className="glow" d={d} />
          <path className="beam cyan" d={d} style={{ animationDelay: `${delay}s` }} />
          <path className="beam violet" d={d} style={{ animationDelay: `${delay + 0.6}s` }} />
        </>
      ) : null}
    </g>
  );
}
