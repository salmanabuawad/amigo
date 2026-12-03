// An organization: a navy node with a line icon and its short name (in the resident's language).
import { GraphIcon } from './GraphIcon';

export function DepartmentNode({ x, y, r, icon, label, title, on, dim, showLabel, labelBelow, lx, ly, anchor }:
  { x: number; y: number; r: number; icon: string; label: string; title: string; on: boolean; dim: boolean; showLabel: boolean; labelBelow: boolean;
    /** optional explicit title position (outside the ring) and anchor */ lx?: number; ly?: number; anchor?: 'start' | 'end' | 'middle' }) {
  return (
    <g className={`akg-dept${on ? ' on' : ''}${dim ? ' dim' : ''}`}>
      <title>{title}</title>
      <circle className="ring" cx={x} cy={y} r={r + 5} />
      <circle className="body" cx={x} cy={y} r={r} />
      <g className="icon"><GraphIcon name={icon} x={x} y={y} size={r * 1.1} /></g>
      {showLabel ? (
        lx !== undefined && ly !== undefined
          ? <text className="label" x={lx} y={ly} dy="0.35em" textAnchor={anchor || 'middle'}>{label}</text>
          : <text className="label" x={x} y={labelBelow ? y + r + 13 : y - r - 7} textAnchor="middle">{label}</text>
      ) : null}
    </g>
  );
}
