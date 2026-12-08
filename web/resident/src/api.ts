// The resident app's calls to the AMIGO server (same request shapes as static/chat.js). Same origin only.
import type { Lang } from './i18n';

export interface Category {
  id: string; icon?: string; color?: string; enabled?: boolean;
  labels?: Partial<Record<string, string>>; prompts?: Partial<Record<string, string>>;
}
export interface VoiceSession { detect_language: 'first_question' | 'every_question'; max_question_seconds: number; end_on_thanks: boolean;
  end_after_idle_seconds: number; end_when_nobody_present: boolean; nobody_present_seconds: number }
export interface PublicConfig { categories: Category[]; voice_answers_default?: boolean; voice_session?: VoiceSession;
  /** kiosk-only mode (owner 2026-12-09): allowed=false means this browser is not a kiosk and not signed-in staff */
  access?: { kiosk_only: boolean; allowed: boolean } }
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
/** the rights-providers registry (GET /api/public/rights-providers; AMIGO_RIGHTS_PROVIDERS.json), in one language */
export interface RpGroup { id: string; label: string }
export interface RpProvider {
  id: string; group: string; parent_id: string | null; label: string; summary: string;
  verification_status: string; official_source_url: string | null; verified_at: string | null;
}
export interface RpLink { provider: string; role: 'grants' | 'assists'; entitlements: string[] }
export interface RpDomain { id: string; label: string; links: RpLink[] }
export interface RightsView {
  version: number; language: string; center: { label: string; sub: string };
  groups: RpGroup[]; providers: RpProvider[]; domains: RpDomain[]; machine_translated: number; status: string;
}
export interface RpRouted { provider: string; role: 'grants' | 'assists'; entitlements: string[] }
export interface RightsRoute {
  kind: 'none' | 'domains' | 'general'; domains: string[]; providers: RpRouted[]; via?: string | null;
  match?: { question_id: string; score: number; references: { url: string; check_status?: string }[]; independent_verification_date: string | null } | null;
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
export const getRights = (lang: Lang) => getJson<RightsView>(`/api/public/rights-providers?lang=${lang}`);
export async function routeRights(question: string, language: string, answer = ''): Promise<RightsRoute | null> {
  try {
    const r = await fetch('/api/public/rights-providers/route', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question, answer, language }),
    });
    return r.ok ? ((await r.json()) as RightsRoute) : null;
  } catch { return null; }
}
export const getWelcome = () => getJson<WelcomeConfig>('/api/public/welcome');
export const getWelcomeMessage = (lang: Lang) => getJson<WelcomeMessage>(`/api/public/welcome/${lang}`);

export async function transcribe(blob: Blob, language: string): Promise<{ text?: string; language?: string; unclear?: boolean }> {
  const fd = new FormData();
  fd.append('audio', blob, 'speech' + (String(blob.type).includes('mp4') ? '.m4a' : '.webm'));
  fd.append('language', language);
  const r = await retrying(() => fetch('/api/public/voice/transcribe', { method: 'POST', body: fd }));
  if (!r.ok) throw new Error(String(r.status));
  return r.json();
}

export async function speak(text: string, language: Lang, format: string): Promise<Response> {
  return fetch('/api/public/voice/speak', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, language, format, as_url: true }),
  });
}

/** The AMIGO node (AI server) that wrote the last answer, from the web server's X-Amigo-Node header ("pc", "pod");
 *  shown by the switch bar on /switch (components/SwitchBar.tsx). */
export const lastNode = (() => {
  let v = ''; const subs = new Set<(n: string) => void>();
  return {
    get: () => v,
    set: (n: string | null) => { if (n && n !== v) { v = n; subs.forEach((f) => f(v)); } },
    on: (f: (n: string) => void) => { subs.add(f); return () => { subs.delete(f); }; },
  };
})();

/** One more try, 0.8 s later, when the web server had no node for this request (the AI server was switching to the
 *  other node: 502/503/504) or the connection failed; nothing has been answered in that case, so it is safe. */
async function retrying(send: () => Promise<Response>): Promise<Response> {
  try {
    const r = await send();
    if (r.status !== 502 && r.status !== 503 && r.status !== 504) return r;
  } catch { /* the network or the web server: try once more */ }
  await new Promise((ok) => setTimeout(ok, 800));
  return send();
}

export const waitingUrl = (lang: Lang, fmt: string) => `/api/public/voice/waiting?lang=${lang}&fmt=${fmt}`;

/** POST /api/public/chat/stream and hand each SSE event (`sources`, `delta`, `done`) to onEvent. Resolves with the
 *  HTTP status (0 when there was no readable body). Throws on network failure. */
export async function streamChat(
  body: { question: string; language: Lang | null; language_locked?: boolean; history: HistoryTurn[]; mode: 'voice' | 'chat';
          session?: string },
  onEvent: (ev: StreamEvent) => void,
): Promise<{ ok: boolean; status: number }> {
  const r = await retrying(() => fetch('/api/public/chat/stream', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }));
  lastNode.set(r.headers.get('X-Amigo-Node'));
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
