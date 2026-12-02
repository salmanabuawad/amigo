// Browser facts the audio code depends on (ported from static/chat.js).
const UA = navigator.userAgent;
// iPhone / iPad (Safari, Chrome = CriOS, Firefox = FxiOS: all WebKit) and Mac Safari
export const isApple = /iPhone|iPad|iPod/.test(UA) || (/Macintosh/.test(UA) && navigator.maxTouchPoints > 1)
  || (/Safari/.test(UA) && !/Chrome|Chromium|Android|Edg/.test(UA));
// Apple devices get MP3: their players rejected our AAC/M4A (NotSupportedError, seen in the diagnostics); others Ogg/Opus
export const audioFmt: 'ogg' | 'mp3' = (() => { const a = new Audio(); return !isApple && a.canPlayType('audio/ogg; codecs="opus"') ? 'ogg' : 'mp3'; })();

function silentWav(ms = 300): string {
  const rate = 22050, n = Math.round(rate * ms / 1000), bytes = n * 2;
  const buf = new ArrayBuffer(44 + bytes), v = new DataView(buf);
  const w = (o: number, x: string) => [...x].forEach((c, k) => v.setUint8(o + k, c.charCodeAt(0)));
  w(0, 'RIFF'); v.setUint32(4, 36 + bytes, true); w(8, 'WAVE'); w(12, 'fmt '); v.setUint32(16, 16, true);
  v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true);
  v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, 'data'); v.setUint32(40, bytes, true);   // samples stay 0 = silence
  return URL.createObjectURL(new Blob([buf], { type: 'audio/wav' }));
}
/** a short silent clip played during a tap so that later sound is allowed (blob: — allowed by media-src 'self' blob:) */
export const SILENCE = silentWav();

/** playback diagnostics, batched to /api/public/voice/diag with sendBeacon */
export const diag = (() => {
  const q: { e: string; d: string; t: number }[] = []; let timer = 0;
  return (event: string, detail?: unknown) => {
    q.push({ e: event, d: String(detail ?? '').slice(0, 120), t: Math.round(performance.now()) });
    clearTimeout(timer);
    timer = window.setTimeout(() => {
      const body = JSON.stringify({ events: q.splice(0, 40), fmt: audioFmt, ua: navigator.userAgent.slice(0, 160) });
      try { navigator.sendBeacon('/api/public/voice/diag', new Blob([body], { type: 'application/json' })); } catch { /* */ }
    }, 1500);
  };
})();
