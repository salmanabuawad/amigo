// An organization: a navy node with a line icon and its short name (in the resident's language).
import { GraphIcon } from './GraphIcon';

export function DepartmentNode({ x, y, r, icon, label, title, on, dim, showLabel, labelBelow }:
  { x: number; y: number; r: number; icon: string; label: string; title: string; on: boolean; dim: boolean; showLabel: boolean; labelBelow: boolean }) {
  return (
    <g className={`akg-dept${on ? ' on' : ''}${dim ? ' dim' : ''}`}>
      <title>{title}</title>
      <circle className="ring" cx={x} cy={y} r={r + 5} />
      <circle className="body" cx={x} cy={y} r={r} />
      <g className="icon"><GraphIcon name={icon} x={x} y={y} size={r * 1.1} /></g>
      {showLabel ? (
        <text className="label" x={x} y={labelBelow ? y + r + 13 : y - r - 7} textAnchor="middle">{label}</text>
      ) : null}
    </g>
  );
}
