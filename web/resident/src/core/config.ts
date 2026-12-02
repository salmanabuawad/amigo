// AmigoIntelligenceCore — the tunable look in one place (colours, density, beams, label). Everything is procedural.
export const CORE_LABEL = 'AI';

/** colours as #rrggbb (converted for the shaders and the 2D fallback) */
export const COLORS = {
  discInner: '#0e2c66',   // the dark navy disc, centre
  discOuter: '#050f2b',   //                  and edge
  discRing: '#2f6fd6',    // faint concentric rings inside the disc
  halo: '#5aa8ff',        // soft blue halo on the light page
  cyan: '#38d6ff',
  ice: '#d8f6ff',         // bright dots, beam core
  blue: '#2a6cf0',
  violet: '#8a5cff',
  magenta: '#c05cff',
  pedestal: '#0a1d48',    // the platform body
  amber: '#ffae3c',       // error tint
};

/** geometry in disc radii (disc radius = 1, centre = 0,0) */
export const LAYOUT = {
  canvas: { left: -1.4, right: 1.4, top: 1.5, bottom: -1.6 },   // the canvas reaches beyond the disc (beam, arcs, pedestal)
  globe: { x: 0, y: 0.06, r: 0.6 },
  pedestal: { y: -0.86, squash: 0.2, r: 0.8 },
  arcs: [1.06, 1.11, 1.17],
};

/** density per quality level (adaptive: frame time picks the level; phones and Safari start at "lite") */
export const QUALITY = [
  { name: 'high', dpr: 1.75, globe: 1800, inner: 480, stream: 260, links: 3, waveLines: 7 },
  { name: 'medium', dpr: 1.25, globe: 1200, inner: 320, stream: 200, links: 2, waveLines: 6 },
  { name: 'lite', dpr: 1, globe: 750, inner: 180, stream: 140, links: 2, waveLines: 4 },
  { name: 'min', dpr: 0.75, globe: 450, inner: 100, stream: 100, links: 0, waveLines: 3 },
] as const;

/** wave ribbons crossing the equator (amplitude in disc radii, k = spatial frequency) */
export const WAVES = [
  { amp: 0.3, k: 3.0, speed: 1.0, phase: 0.0 },
  { amp: 0.22, k: 4.2, speed: -1.35, phase: 2.1 },
  { amp: 0.15, k: 5.5, speed: 1.7, phase: 4.0 },
];
