// Simple line icons for the knowledge graph (24×24, stroke only; no pictures of people).
const P: Record<string, string> = {
  plane: 'M3 11l18-8-7 18-2-8-9-2z',
  stethoscope: 'M6 3v6a4 4 0 0 0 8 0V3M10 13v3a4 4 0 0 0 8 0v-2M18 12a2 2 0 1 0 0-4 2 2 0 0 0 0 4',
  briefcase: 'M3 8h18v11H3zM9 8V5h6v3M3 13h18',
  graduation: 'M2 9l10-5 10 5-10 5-10-5zM6 11v5c3 2 9 2 12 0v-5',
  building: 'M4 21V5l8-3v19M12 9h8v12M7 8h2M7 12h2M7 16h2M15 13h2M15 17h2M2 21h20',
  hands: 'M3 13l4-4 5 3 5-3 4 4M5 15l7 5 7-5',
  coins: 'M4 7c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 7v5c0 1.7 3.6 3 8 3s8-1.3 8-3V7M4 12v5c0 1.7 3.6 3 8 3s8-1.3 8-3v-5',
  idcard: 'M3 5h18v14H3zM7 10a2 2 0 1 0 4 0 2 2 0 0 0-4 0M6 16c1-2 5-2 6 0M14 9h4M14 13h4',
  shield: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z',
  bus: 'M5 4h14v12H5zM5 11h14M7 19v-3M17 19v-3',
  home: 'M3 11l9-7 9 7M5 10v10h14V10M10 20v-6h4v6',
  network: 'M12 7a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5M5 21a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5M19 21a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5M11 7l-5 9M13 7l5 9M7.5 18.5h9',
  book: 'M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2zM4 19V5',
  basket: 'M3 9h18l-2 11H5zM8 9l4-6 4 6',
  heart: 'M12 20s-7-4.5-9-9a4.5 4.5 0 0 1 9-3 4.5 4.5 0 0 1 9 3c-2 4.5-9 9-9 9z',
  car: 'M3 13l2-6h14l2 6v5H3zM3 13h18M7 18v2M17 18v2',
  doc: 'M6 3h9l4 4v14H6zM15 3v4h4M9 12h7M9 16h7',
  clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2',
  spark: 'M12 3v6M12 15v6M3 12h6M15 12h6',
};
const ALIAS: Record<string, string> = { users: 'network', family: 'network' };

/** an icon centred on (x, y), `size` px wide */
export function GraphIcon({ name, x, y, size }: { name: string; x: number; y: number; size: number }) {
  const d = P[ALIAS[name] || name] || P.doc;
  const k = size / 24;
  return (
    <path d={d} transform={`translate(${x - size / 2} ${y - size / 2}) scale(${k})`} fill="none" stroke="currentColor"
      strokeWidth={1.6} strokeLinecap="round" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
  );
}
