// A service of an organization (a category it has knowledge records for), shown when its branch lights up.
import { GraphIcon } from './GraphIcon';

export function ServiceNode({ x, y, r, icon, label, showLabel, anchor, above = false }:
  { x: number; y: number; r: number; icon: string; label: string; showLabel: boolean; anchor: 'start' | 'end' | 'middle'; above?: boolean }) {
  const dx = anchor === 'start' ? r + 5 : anchor === 'end' ? -(r + 5) : 0;
  return (
    <g className="akg-service">
      <circle className="body" cx={x} cy={y} r={r} />
      <g className="icon"><GraphIcon name={icon} x={x} y={y} size={r * 1.15} /></g>
      {showLabel ? <text className="label" x={x + dx} y={anchor === 'middle' ? (above ? y - r - 6 : y + r + 12) : y} dy={anchor === 'middle' ? 0 : '0.35em'} textAnchor={anchor}>{label}</text> : null}
    </g>
  );
}
