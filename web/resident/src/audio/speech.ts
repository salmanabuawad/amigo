// The one-line caption a played sentence shows (ported from static/chat.js). The text-to-speech helpers that lived here
// (speakableChunks, StreamSpeaker, endsWithQuestion) are gone with the voice.

/** one-line captions: ~38 characters, broken after punctuation */
export function phrasesOf(text: string): string[] {
  const words = String(text || '').replace(/\s+/g, ' ').trim().split(' ').filter(Boolean);
  const out: string[] = []; let cur = '';
  for (const w of words) {
    if ((cur + ' ' + w).trim().length > 38 && cur) { out.push(cur); cur = w; } else cur = cur ? `${cur} ${w}` : w;
    if (/[.!?።,;:]$/.test(w) && cur.length > 18) { out.push(cur); cur = ''; }
  }
  if (cur) out.push(cur);
  return out;
}
