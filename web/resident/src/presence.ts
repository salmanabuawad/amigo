// Optional visitor detection for the kiosk — OFF unless the page is opened with ?presence=1.
//
// A prototype only: the camera is read at 160×120, each sample is reduced to a 48×36 grey grid in memory and compared
// with the previous one (frame differencing). Nothing else is computed: no faces, no recognition, no tracking, and no
// image is ever stored, sent or shown — the single previous grid is overwritten at every sample. When enough of the
// grid changes for three samples in a row (about 0.75 s), visitorDetected() is called; the engine ignores it unless
// the attract screen is showing (it never interrupts a conversation) and for 20 s after a visit ended. Manual Start
// always works with or without this. Other sensors (a PIR or a kiosk SDK) can call window.amigoKiosk.visitorDetected().
import { visitorDetected } from './engine';

const W = 48, H = 36;

export function startPresence() {
  const params = new URLSearchParams(location.search);
  (window as unknown as { amigoKiosk: unknown }).amigoKiosk = { visitorDetected };
  if (params.get('presence') !== '1' || !navigator.mediaDevices?.getUserMedia) return;
  const changedShare = Number(params.get('presence_share')) || 0.08;   // share of grid cells that must change
  void (async () => {
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: { width: 160, height: 120, frameRate: 8, facingMode: 'user' }, audio: false });
    } catch (e) { console.warn('presence: no camera', e); return; }
    const video = document.createElement('video');
    video.muted = true; video.playsInline = true; video.srcObject = stream;
    try { await video.play(); } catch { /* */ }
    const cv = document.createElement('canvas'); cv.width = W; cv.height = H;
    const ctx = cv.getContext('2d', { willReadFrequently: true });
    if (!ctx) return;
    let prev: Uint8Array | null = null, hits = 0;
    setInterval(() => {
      if (document.hidden || video.readyState < 2) return;
      ctx.drawImage(video, 0, 0, W, H);
      const px = ctx.getImageData(0, 0, W, H).data;
      const cur = new Uint8Array(W * H);
      for (let i = 0; i < W * H; i++) cur[i] = (px[i * 4] * 77 + px[i * 4 + 1] * 151 + px[i * 4 + 2] * 28) >> 8;
      if (prev) {
        let changed = 0;
        for (let i = 0; i < cur.length; i++) if (Math.abs(cur[i] - prev[i]) > 24) changed++;
        hits = changed / cur.length > changedShare ? hits + 1 : 0;
        if (hits >= 3) { hits = 0; visitorDetected(); }
      }
      prev = cur;
    }, 250);
  })();
}
