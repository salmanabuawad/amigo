// The resident app's behaviour, ported from static/chat.js: the opening screens (the language tiles and the mayor's
// welcome), then the text conversation (type a question → stream the answer and its official sources), language
// handling and local storage. It runs outside React and publishes a small
// immutable snapshot (UiState) that the React screen renders. Function names follow chat.js where they still exist.
import { useSyncExternalStore } from 'react';
import { T, isLang, type AmigoState, type Lang, type Strings } from './i18n';
import * as api from './api';
import type { AvatarConfig, PublicConfig, RightsView, Source, WelcomeConfig, WelcomeMessage } from './api';
import { Player } from './audio/player';
import { output } from './audio/analysis';

/** the rights providers a question is about: routed from the question's words (the answer's, when the question had
 *  none); `lit` once the answer starts, so the drawing follows the text */
export interface RightsRun { id: number; kind: 'none' | 'domains' | 'general'; domains: string[]; providers: api.RpRouted[]; lit: boolean }
/** idle: nothing asked yet · searching: question sent, no sources yet · lit: sources retrieved (verified = the cited ones)
 *  · none: no verified knowledge (no_knowledge / error) */
export interface GraphRun { id: number; phase: 'idle' | 'searching' | 'lit' | 'none'; sources: Source[]; verified: boolean }

// ------------------------------------------------------------------ local storage (same keys as chat.js)
export const store = {
  get<V>(k: string, d: V): V { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k: string, v: unknown) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode / full */ } },
  del(k: string) { try { localStorage.removeItem(k); } catch { /* */ } },
};
const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);

export interface Message {
  role: 'user' | 'assistant'; content: string; sources?: Source[]; status?: string; under_review?: boolean; followups?: string[];
  /** the answer is still streaming */
  pending?: boolean;
}
interface Conversation { id: string; title: string; lang: Lang; updated: number; messages: Message[] }
interface Settings { large?: boolean }

// ------------------------------------------------------------------ the snapshot React renders
export type Screen = 'boot' | 'welcome-langs' | 'welcome' | 'chat';
export interface UiState {
  screen: Screen;
  lang: Lang;
  /** Amigo's state, for the wave pill on the opening screens */
  amigo: AmigoState;
  /** the current conversation, the last message possibly still streaming */
  messages: Message[];
  busy: boolean;
  /** the knowledge graph's current answer path: the question's phase and the sources actually retrieved */
  graph: GraphRun;
  /** the rights-providers registry in the current language, and the current question's providers */
  rights: RightsView | null;
  rightsRun: RightsRun;
  toast: { id: number; text: string } | null;
  /** the avatar's look: always the default (GET /api/public/avatar is gone) */
  avatar: AvatarConfig;
  config: PublicConfig;
  welcome: WelcomeConfig | null;
  welcomeMsg: WelcomeMessage | null;
  welcomeAutoplay: boolean;
  /** changes each time the welcome message is (re)opened, so the screen restarts */
  welcomeKey: number;
}

let ui: UiState = {
  screen: 'boot', lang: 'he', amigo: 'welcoming', messages: [], busy: false,
  graph: { id: 0, phase: 'idle', sources: [], verified: false },
  rights: null, rightsRun: { id: 0, kind: 'none', domains: [], providers: [], lit: false },
  toast: null, avatar: { mode: 'orb' }, config: { categories: [] }, welcome: null,
  welcomeMsg: null, welcomeAutoplay: false, welcomeKey: 0,
};
const listeners = new Set<() => void>();
function set(patch: Partial<UiState>) { ui = { ...ui, ...patch }; listeners.forEach((l) => l()); }
const subscribe = (l: () => void) => { listeners.add(l); return () => { listeners.delete(l); }; };
export const getUi = () => ui;
export const useUi = () => useSyncExternalStore(subscribe, getUi);

// ------------------------------------------------------------------ state (module-level, as in chat.js)
let lang: Lang = 'he';
let tab: 'home' | 'welcome' | 'chat' = 'home';
let conv: Conversation | null = null;
let busy = false;
const settings: Settings = store.get<Settings>('amigo.settings', {});
const t = (): Strings => T[lang];

/** plays nothing by itself any more (no spoken answers): the mayor's welcome uses its unlock() — the tap that allows
 *  sound on iPhones — and stop() */
export const player = new Player({ caption: () => {}, speaking: () => {}, idle: () => {}, blocked: () => {} });

function conversations(): Conversation[] { return store.get<Conversation[]>('amigo.conversations', []); }
function saveConv() {
  if (!conv || !conv.messages.length) return;
  conv.updated = Date.now();
  const all = conversations().filter((c) => c.id !== conv!.id);
  all.unshift(JSON.parse(JSON.stringify(conv)));
  store.set('amigo.conversations', all.slice(0, 50));
  store.set('amigo.current', conv.id);
}
/** publish the conversation's messages (copied, so React sees a new array) */
function paintMessages(extra?: Message) {
  const list = conv ? conv.messages.slice() : [];
  if (extra) list.push({ ...extra });
  set({ messages: list, busy });
}

// ------------------------------------------------------------------ small UI pieces
let toastTimer = 0;
function toast(text: string) {
  clearTimeout(toastTimer);
  set({ toast: { id: Date.now(), text } });
  toastTimer = window.setTimeout(() => set({ toast: null }), 1800);
}

// ------------------------------------------------------------------ the answer language
let langLocked = (() => { try { return sessionStorage.getItem('amigo.langLocked') === '1'; } catch { return false; } })();
// a flag tapped by the resident = the answer language from now on (this visit); the server no longer switches it
export function lockLang() { langLocked = true; try { sessionStorage.setItem('amigo.langLocked', '1'); } catch { /* */ } }
function unlockLang() { langLocked = false; try { sessionStorage.removeItem('amigo.langLocked'); } catch { /* */ } }

// A flag tapped by one visitor is released after a pause long enough that the next person at the kiosk is someone else;
// otherwise the server detects the language of each question and only switches on strong evidence.
const NEW_VISITOR_MS = 2 * 60 * 1000;
let lastTurnAt = 0;
function releaseStaleLock() {
  const now = Date.now();
  if (lastTurnAt && now - lastTurnAt > NEW_VISITOR_MS && langLocked) unlockLang();
  lastTurnAt = now;
}

// ------------------------------------------------------------------ asking
export async function ask(text: string, { label }: { label?: string } = {}) {
  text = (text || '').trim();
  if (!text || busy) return;
  const tt = t();
  releaseStaleLock();
  if (!conv) newConversation();
  if (tab !== 'chat') openChat();
  busy = true;
  const c = conv!;
  if (!c.title) c.title = (label || text).slice(0, 80);
  const history = c.messages.slice(-12).map(({ role, content }) => ({ role, content: String(content || '').slice(0, 1500) }));
  c.messages.push({ role: 'user', content: text });
  const rid = rightsStart(text);
  const result: Message & { status: string; content: string } = { role: 'assistant', content: '', sources: [], status: 'error', under_review: false, followups: [], pending: true };
  set({ graph: { id: ui.graph.id + 1, phase: 'searching', sources: [], verified: false } });
  paintMessages(result);
  try {
    const r = await api.streamChat(
      { question: text, language: lang, language_locked: langLocked, history, mode: 'chat' },
      (ev) => {
        if (ev.type === 'language') {
          if (!langLocked && isLang(ev.language) && ev.language !== lang) switchTo(ev.language);
        } else if (ev.type === 'sources') {
          // the first event: what retrieval found; the second (after the evidence check): the sources the answer cites
          const verified = ev.verified === true;
          set({ graph: { id: ui.graph.id, phase: 'lit', verified, sources: (ev.sources || []).map((x) => ({ ...x, under_review: x.under_review || !!ev.under_review })) } });
          result.sources = ev.sources || []; result.under_review = !!ev.under_review;
          if (!langLocked && ev.language && isLang(ev.language) && ev.language !== lang) switchTo(ev.language);
          paintMessages(result);
        } else if (ev.type === 'delta') {
          rightsLight(rid);
          result.content += ev.text;
          paintMessages(result);
        } else if (ev.type === 'done') {
          result.status = ev.status; if (ev.answer) result.content = ev.answer; result.followups = ev.followups || [];
        }
      });
    if (!r.ok) result.content = r.status === 429 ? tt.slow : r.status === 503 ? tt.down : tt.error;
  } catch { result.content = tt.down; }
  // the graph keeps the verified path of an answer (also a partial answer or a clarifying question, which cite sources);
  // nothing stays lit without verified knowledge (no_knowledge, errors)
  const cited = result.status === 'answered' || result.status === 'partial' || result.status === 'clarify';
  if (!cited) set({ graph: { ...ui.graph, phase: result.status === 'smalltalk' ? 'idle' : 'none', sources: [], verified: false } });
  if (result.status === 'no_knowledge') {   // no verified answer: ask the resident to sharpen the question
    result.content = noneMessage(); result.sources = [];
  } else if (!cited && result.status !== 'smalltalk') {
    result.content = result.status === 'ai_offline' ? tt.down : (result.content || tt.error);
    result.sources = [];
  }
  rightsAfter(rid, text, cited ? result.content : '');
  delete result.pending;
  c.messages.push(result);
  saveConv();
  busy = false;
  paintMessages();
}

// ------------------------------------------------------------------ conversation
function newConversation() {
  conv = { id: uid(), title: '', lang, updated: Date.now(), messages: [] };
  store.set('amigo.current', conv.id);
}

function switchTo(code: Lang) {
  applyLang(code);
  if (conv) conv.lang = code;
  toast(`🌐 ${T[code].name}`);
}
export function applyLang(code: string) {
  lang = isLang(code) ? code : 'he';
  const tt = t();
  document.documentElement.lang = lang; document.documentElement.dir = tt.dir;
  store.set('amigo.lang', lang);
  loadRights();
  set({ lang });
}

let rightsLang = '';
function loadRights() {
  if (rightsLang === lang) return;
  rightsLang = lang;
  const want = lang;
  void api.getRights(want).then((r) => { if (r && want === lang) set({ rights: r }); });
}
function rightsStart(question: string) {
  const id = ui.rightsRun.id + 1;
  set({ rightsRun: { id, kind: 'none', domains: [], providers: [], lit: false } });
  void api.routeRights(question, lang).then((r) => {
    if (!r || ui.rightsRun.id !== id) return;
    set({ rightsRun: { ...ui.rightsRun, kind: r.kind, domains: r.domains, providers: r.providers || [] } });
  });
  return id;
}
function rightsLight(id: number) { if (ui.rightsRun.id === id && !ui.rightsRun.lit) set({ rightsRun: { ...ui.rightsRun, lit: true } }); }
function rightsAfter(id: number, question: string, answer: string) {
  rightsLight(id);
  if (ui.rightsRun.kind !== 'none' || !answer) return;
  void api.routeRights(question, lang, answer).then((r) => {
    if (r && ui.rightsRun.id === id && r.kind === 'domains') set({ rightsRun: { ...ui.rightsRun, kind: r.kind, domains: r.domains, providers: r.providers || [] } });
  });
}

/** "no exact answer" — naming the bodies the map lit for this question, so the text matches the drawing */
function noneMessage(): string {
  const tt = t(), v = ui.rights, run = ui.rightsRun;
  if (!v || run.kind !== 'domains') return tt.none;
  const names: string[] = [];
  for (const p of run.providers) {
    if (p.role !== 'grants') continue;
    const label = p.provider.startsWith('g:') ? v.groups.find((g) => 'g:' + g.id === p.provider)?.label
      : v.providers.find((x) => x.id === p.provider)?.label;
    if (label && !names.includes(label)) names.push(label);
    if (names.length === 3) break;
  }
  if (!names.length) return tt.none;
  const orgs = names.length === 1 ? names[0] : names.slice(0, -1).join(', ') + tt.and + names[names.length - 1];
  return tt.noneProviders.replace('{orgs}', orgs);
}

// ------------------------------------------------------------------ screen actions
export function newChatClick() {
  if (busy) return;
  unlockLang(); newConversation();
  set({ graph: { id: ui.graph.id + 1, phase: 'idle', sources: [], verified: false }, rightsRun: { id: ui.rightsRun.id + 1, kind: 'none', domains: [], providers: [], lit: false } });
  paintMessages();
}
/** a flag: that language from now on (this visit) */
export function langPick(code: Lang) {
  lockLang();
  if (code !== lang) switchTo(code);
}
/** a topic from /api/public/config (or a rights domain): asked as a new question */
export function askCategory(prompt: string, label: string) { void ask(prompt, { label }); }

// ------------------------------------------------------------------ the mayor's welcome
export function showWelcomeLangs() {
  tab = 'welcome';
  set({ screen: 'welcome-langs' });
}
export async function showWelcomeMessage({ autoplay = true }: { autoplay?: boolean } = {}) {
  player.stop();
  tab = 'welcome';
  const avail = ui.welcome?.languages || [];
  if (avail.length && !avail.includes(lang)) applyLang(avail.includes('he') ? 'he' : avail[0]);
  const msg = await api.getWelcomeMessage(lang);
  if (!msg) { finishWelcome(); return; }
  set({ screen: 'welcome', welcomeMsg: msg, welcomeAutoplay: autoplay, welcomeKey: ui.welcomeKey + 1 });
}
export const welcomeHas = (code: string) => (ui.welcome?.languages || []).includes(code);
export const isWelcomeTab = () => tab === 'welcome';
/** after the mayor: a new conversation on the chat screen, which opens with Amigo's introduction */
export function finishWelcome() {
  store.set('amigo.welcomed', 1);
  applyLang(lang);
  newConversation();
  openChat();
}
function openChat() {
  if (!conv) newConversation();
  tab = 'chat';
  set({ screen: 'chat' });
  paintMessages();
}

// ------------------------------------------------------------------ boot
export async function boot() {
  if (settings.large) document.documentElement.dataset.size = 'large';
  const params = new URLSearchParams(location.search);
  const urlLang = params.get('lang');
  const browserLang = (navigator.language || '').slice(0, 2);
  const saved = store.get<string | null>('amigo.lang', null);
  lang = isLang(urlLang) ? urlLang : (isLang(saved) ? saved : (isLang(browserLang) ? browserLang : 'he'));
  const currentId = store.get<string | null>('amigo.current', null);
  conv = conversations().find((c) => c.id === currentId) || null;
  // a conversation saved by an earlier version may hold an unfinished answer: keep only finished messages
  if (conv) conv.messages = conv.messages.filter((m) => !m.pending);
  applyLang(lang);
  paintMessages();
  // the topics come from the config: retry a few times (a busy server may answer 429), never leave them out
  let c = await api.getConfig();
  for (let i = 1; !c && i <= 4; i++) {
    await new Promise((r) => setTimeout(r, 1500 * i));
    c = await api.getConfig();
  }
  if (c) set({ config: { ...c, categories: c.categories || [] } });
  const welcome = await api.getWelcome();
  set({ welcome });
  const forced = params.has('welcome');
  // the landing page is the mayor's welcome (every visit); ?welcome on a first visit opens the language tiles first;
  // ?home opens the chat directly
  if (welcome?.enabled && !params.has('home')) {
    if (forced && !saved) showWelcomeLangs(); else await showWelcomeMessage({ autoplay: false });
  } else {
    openChat();
  }
}

// ------------------------------------------------------------------ development hook (not in production builds)
if (import.meta.env.DEV || new URLSearchParams(location.search).has('debug')) {
  (window as unknown as { amigo: unknown }).amigo = { ask, getUi, player, output, finishWelcome };
}
