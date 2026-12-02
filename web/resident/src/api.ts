// The resident app's calls to the AMIGO server (same request shapes as static/chat.js). Same origin only.
import type { Lang } from './i18n';

export interface Category {
  id: string; icon?: string; color?: string; enabled?: boolean;
  labels?: Partial<Record<string, string>>; prompts?: Partial<Record<string, string>>;
}
export interface PublicConfig { categories: Category[]; voice_answers_default?: boolean }
export interface VoiceInfo { stt?: Partial<Record<string, boolean>>; tts?: Partial<Record<string, boolean>>; max_seconds?: number }
export interface Visemes { url: string; levels: number; cols: number; tile_w: number; tile_h: number; box?: [number, number, number, number] }
export interface AvatarConfig { mode: 'orb' | 'illustrated' | 'video' | string; clips?: Record<string, string>; visemes?: Visemes; aspect?: number }
export interface WelcomeConfig { enabled?: boolean; languages?: string[]; titles?: Record<string, string>; photo?: string; photo_credit?: string }
export interface Cue { start: number; end: number; text: string }
export interface WelcomeMessage {
  language: string; spoken?: string; title: string; text?: string; kind?: string; ai_translated?: boolean;
  video?: string; audio: { ogg: string; mp3: string }; cues?: Cue[]; env?: string; fps?: number; duration_s?: number;
}
export interface Source {
  title?: string; url?: string; authority?: string; effective_date?: string; excerpt?: string;
  n?: number; under_review?: boolean; source_id?: number; document_id?: number; category?: string | null; record_id?: string;
}
/** the municipal knowledge graph (GET /api/public/knowledge-graph; built from the knowledge base) */
export type Labels = Partial<Record<string, string>>;
export interface KgDepartment { id: string; kind: string; labels: Labels; short?: Labels; icon: string; records: number }
export interface KgService { id: string; department: string; category: string; labels: Labels; icon: string; records: number }
export interface KgLink { source: string; target: string; kind: string; category?: string }
export interface KnowledgeGraph {
  version: number; center: { id: string; labels: Labels };
  departments: KgDepartment[]; services: KgService[]; links: KgLink[];
  lookup: {
    byTitle?: Record<string, string>; byUrl?: Record<string, string[]>; byRecord?: Record<string, string>;
    hosts?: { host: string; path: string; department: string; service: string | null }[];
    bySource?: Record<string, string>; titleContact?: Record<string, number>; contacts?: string[];
  };
}
export interface HistoryTurn { role: string; content: string }
export type StreamEvent =
  | { type: 'language'; language: string }
  | { type: 'sources'; verified?: boolean; sources?: Source[]; under_review?: boolean; language?: string }
  | { type: 'delta'; text: string }
  | { type: 'done'; status: string; answer?: string | null; followups?: string[] };

const getJson = <T>(url: string): Promise<T | null> =>
  fetch(url).then((r) => (r.ok ? (r.json() as Promise<T>) : null)).catch(() => null);

export const getConfig = () => getJson<PublicConfig>('/api/public/config');
export const getVoiceInfo = () => getJson<VoiceInfo>('/api/public/voice/info');
export const getAvatar = () => getJson<AvatarConfig>('/api/public/avatar');
export const getKnowledgeGraph = () => getJson<KnowledgeGraph>('/api/public/knowledge-graph');
export const getWelcome = () => getJson<WelcomeConfig>('/api/public/welcome');
export const getWelcomeMessage = (lang: Lang) => getJson<WelcomeMessage>(`/api/public/welcome/${lang}`);

export async function transcribe(blob: Blob, language: string): Promise<{ text?: string; language?: string }> {
  const fd = new FormData();
  fd.append('audio', blob, 'speech' + (String(blob.type).includes('mp4') ? '.m4a' : '.webm'));
  fd.append('language', language);
  const r = await fetch('/api/public/voice/transcribe', { method: 'POST', body: fd });
  if (!r.ok) throw new Error(String(r.status));
  return r.json();
}

export async function speak(text: string, language: Lang, format: string): Promise<Response> {
  return fetch('/api/public/voice/speak', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, language, format, as_url: true }),
  });
}

export const waitingUrl = (lang: Lang, fmt: string) => `/api/public/voice/waiting?lang=${lang}&fmt=${fmt}`;

/** POST /api/public/chat/stream and hand each SSE event (`sources`, `delta`, `done`) to onEvent. Resolves with the
 *  HTTP status (0 when there was no readable body). Throws on network failure. */
export async function streamChat(
  body: { question: string; language: Lang | null; language_locked?: boolean; history: HistoryTurn[]; mode: 'voice' | 'chat' },
  onEvent: (ev: StreamEvent) => void,
): Promise<{ ok: boolean; status: number }> {
  const r = await fetch('/api/public/chat/stream', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  if (!r.ok || !r.body) return { ok: false, status: r.status };
  const reader = r.body.getReader(); const dec = new TextDecoder(); let buf = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf('\n\n')) >= 0) {
      const line = buf.slice(0, i).trim(); buf = buf.slice(i + 2);
      if (!line.startsWith('data:')) continue;
      let ev: StreamEvent; try { ev = JSON.parse(line.slice(5)); } catch { continue; }
      onEvent(ev);
    }
  }
  return { ok: true, status: r.status };
}
