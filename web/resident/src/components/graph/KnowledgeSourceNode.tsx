// A source the answer actually came from: its title on a small card at the end of the lit branch. Sources still under
// review are marked.
export function KnowledgeSourceNode({ x, y, w, h, title, underReview, reviewLabel, dir }:
  { x: number; y: number; w: number; h: number; title: string; underReview: boolean; reviewLabel: string; dir: 'rtl' | 'ltr' }) {
  return (
    <foreignObject className="akg-source-fo" x={x} y={y} width={w} height={h}>
      <div className={`akg-source${underReview ? ' review' : ''}`} dir="auto" title={title}>
        <span className="t" dir="auto">{title}</span>
        {underReview ? <span className="rv" dir={dir}>{reviewLabel}</span> : null}
      </div>
    </foreignObject>
  );
}
