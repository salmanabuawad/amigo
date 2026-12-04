// AMIGO at the centre: breathing at rest, growing with the resident's voice (--mic), pulsing rings while it searches,
// glowing with its own voice (--amp).
export function IntelligenceNode({ x, y, r, label, sub }: { x: number; y: number; r: number; label: string; sub?: string }) {
  return (
    <g className="akg-center" aria-hidden="true">
      <circle className="pulse p1" cx={x} cy={y} r={r} />
      <circle className="pulse p2" cx={x} cy={y} r={r} />
      <circle className="halo" cx={x} cy={y} r={r * 1.55} />
      <g className="core">
        <circle cx={x} cy={y} r={r} fill="url(#akgCore)" />
        <circle className="ring" cx={x} cy={y} r={r * 0.82} />
        <text x={x} y={sub ? y - r * 0.08 : y} dy="0.35em" textAnchor="middle" style={{ fontSize: Math.max(9, r * (sub ? 0.34 : 0.42)) }}>{label}</text>
        {sub ? <text className="sub" x={x} y={y + r * 0.32} dy="0.35em" textAnchor="middle" style={{ fontSize: Math.max(7, r * 0.2), letterSpacing: '.14em', opacity: 0.85 }}>{sub}</text> : null}
      </g>
    </g>
  );
}
