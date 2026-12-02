// Text → what is spoken and what the one-line caption shows (ported from static/chat.js).
import type { Lang } from '../i18n';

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

/** the answer cut into sentences the voice can read (no citations, links, markdown or list markers) */
export function speakableChunks(text: string, lang: Lang): string[] {
  if (lang !== 'he') text = text.replace(/\(?[֐-׿][֐-׿\s"'׳״-]*\)?/g, ' ');   // a non-Hebrew voice cannot read Hebrew letters
  const clean = text.replace(/\[\d+(?:,\s*\d+)*\]/g, '').replace(/\[([^\]]+)\]\((https?:[^)]+)\)/g, '$1')
    .replace(/https?:\/\/\S+/g, '').replace(/[*_#`>⚠️✅]/gu, '').replace(/^\s*(?:[-•]|\d+[.)])\s*/gm, '');
  const parts = clean.split(/(?<=[.!?።:])\s+|\n+/).map((s) => s.trim()).filter((s) => /[\p{L}\p{N}]/u.test(s));
  const out: string[] = []; let cur = '';
  for (const p of parts) { if ((cur + ' ' + p).length > 260 && cur) { out.push(cur); cur = p; } else cur = cur ? `${cur} ${p}` : p; }
  if (cur) out.push(cur);
  return out.flatMap((c) => (c.length > 580 ? (c.match(/.{1,560}(\s|$)/gs) || [c]) : [c]));
}

/** speaks completed sentences while the answer is still being written */
export class StreamSpeaker {
  private buf = '';
  constructor(private speakText: (text: string) => void) {}
  push(d: string) {
    this.buf += d;
    const m = this.buf.match(/^([\s\S]*[.!?።\n])\s+/);
    if (m && m[1].replace(/\s+/g, ' ').length >= 60) { this.speakText(m[1]); this.buf = this.buf.slice(m[0].length); }
  }
  flush() { if (this.buf.trim()) this.speakText(this.buf); this.buf = ''; }
}

export const endsWithQuestion = (txt: string) => /[?？]\s*$/.test((txt || '').trim().split('\n').filter((x) => x.trim()).pop() || '');
