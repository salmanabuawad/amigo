// The resident app's behaviour, ported from static/chat.js: the conversation loop (listen → transcribe → ask → speak →
// listen again), the mayor's welcome hand-over, language handling and local storage. It runs outside React — timing,
// the audio queue and the microphone are imperative — and publishes a small immutable snapshot (UiState) that the
// React screens render. Function names follow chat.js so the two can be compared side by side.
// Kiosk additions: an attract screen (IDLE) → Start or visitor detection → the mayor's welcome → the conversation
// language → the conversation → End (or inactivity) → the session is cleared and the attract screen returns.
import { useSyncExternalStore } from 'react';
import { T, isLang, type AmigoState, type Lang, type Strings } from './i18n';
import * as api from './api';
import type { PublicConfig, VoiceInfo, WelcomeConfig, WelcomeMessage, Source } from './api';
import { audioFmt, diag, isApple, SILENCE } from './audio/platform';
import { output } from './audio/analysis';
import { Player, type Spoken } from './audio/player';
import { endsWithQuestion, speakableChunks, StreamSpeaker } from './audio/speech';
import { MicRecorder } from './mic';

// ------------------------------------------------------------------ local storage (same keys as chat.js)
export const store = {
  get<V>(k: string, d: V): V { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k: string, v: unknown) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode / full */ } },
  del(k: string) { try { localStorage.removeItem(k); } catch { /* */ } },
};
const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);

interface Message { role: 'user' | 'assistant'; content: string; via?: string; sources?: Source[]; status?: string; under_review?: boolean; followups?: string[] }
interface Conversation { id: string; title: string; lang: Lang; updated: number; messages: Message[] }
interface Settings { voice?: boolean; keep?: boolean; large?: boolean; contrast?: boolean }

// ------------------------------------------------------------------ the snapshot React renders
export type Screen = 'boot' | 'attract' | 'welcome-langs' | 'welcome' | 'langs' | 'voice';
export interface UiState {
  screen: Screen;
  lang: Lang;
  amigo: AmigoState;
  caption: { text: string; muted: boolean };
  note: string;
  recording: boolean;
  speaking: boolean;
  busy: boolean;
  lastAnswer: string;
  toast: { id: number; text: string } | null;
  /** the attract screen's short "visitor detected" moment before the welcome */
  visitor: boolean;
  /** the last error to show (cleared when the resident tries again) */
  error: string;
  /** the server answers (false: offline look + reconnecting) */
  online: boolean;
  muted: boolean;
  large: boolean;
  contrast: boolean;
  /** what the resident said last (subtitles) */
  heard: string;
  /** Amigo's answer as spoken sentences, and the one playing now (-1: none) */
  chunks: string[];
  chunkIdx: number;
  /** seconds left before the inactivity timeout clears the session (0: no warning) */
  idleWarn: number;
  voice: VoiceInfo | null;
  config: PublicConfig;
  welcome: WelcomeConfig | null;
  welcomeMsg: WelcomeMessage | null;
  welcomeAutoplay: boolean;
  /** changes each time the welcome message is (re)opened, so the screen restarts */
  welcomeKey: number;
}

let ui: UiState = {
  screen: 'boot', lang: 'he', amigo: 'welcoming', caption: { text: '', muted: false }, note: '',
  recording: false, speaking: false, busy: false, lastAnswer: '', toast: null,
  visitor: false, error: '', online: true, muted: false, large: false, contrast: false,
  heard: '', chunks: [], chunkIdx: -1, idleWarn: 0, voice: null, config: { categories: [] }, welcome: null,
  welcomeMsg: null, welcomeAutoplay: false, welcomeKey: 0,
};
const listeners = new Set<() => void>();
const DEBUG = new URLSearchParams(location.search).has('debug');
/** ?debug: a timeline of the engine's states (window.amigo.timeline) */
const timeline: string[] = [];
function set(patch: Partial<UiState>) {
  ui = { ...ui, ...patch };
  if (DEBUG && ('amigo' in patch || 'screen' in patch || 'speaking' in patch || 'recording' in patch || 'error' in patch)) {
    timeline.push(`${Math.round(performance.now())} ${ui.screen} ${ui.amigo} rec=${ui.recording} spk=${ui.speaking} busy=${ui.busy}${ui.error ? ' err' : ''}`);
    if (timeline.length > 400) timeline.shift();
  }
  listeners.forEach((l) => l());
}
const subscribe = (l: () => void) => { listeners.add(l); return () => { listeners.delete(l); }; };
export const getUi = () => ui;
export const useUi = () => useSyncExternalStore(subscribe, getUi);

// the microphone level (≈16 times a second while listening) goes to the wave and the orb without a React render
const levelListeners = new Set<(l: number) => void>();
export function onLevel(fn: (l: number) => void) { levelListeners.add(fn); return () => { levelListeners.delete(fn); }; }
function setLevel(l: number) { levelListeners.forEach((fn) => fn(l)); }

// ------------------------------------------------------------------ state (module-level, as in chat.js)
let lang: Lang = 'he';
let tab: 'home' | 'welcome' | 'voice' = 'home';
let conv: Conversation | null = null;
let busy = false;
let handsFree = false, usedWaiting = false;
let lastAnswer = '';
let lastClarify = false;
let paused = false, idleCycles = 0;   // continuous listening on the avatar screen
let amigoState: AmigoState = 'welcoming', settleTimer = 0;
let unwatch: () => void = () => {};
const settings: Settings = store.get<Settings>('amigo.settings', {});
const t = (): Strings => T[lang];

export const mic = new MicRecorder();
export const player = new Player({
  caption: (text) => caption(text),
  speaking: (id) => { setAmigo('speaking'); if (id >= 0 && id !== ui.chunkIdx) set({ chunkIdx: id }); paintTalk(); },
  idle: () => onPlayerIdle(),
  blocked: () => onPlayerBlocked(),
});

/** the mayor's welcome plays through one element for the page's life (one Web Audio source node per element) */
export const welcomeAudio = new Audio();
welcomeAudio.preload = 'auto'; welcomeAudio.setAttribute('playsinline', '');
output.register(welcomeAudio, () => (ui.welcomeMsg?.env ? { env: ui.welcomeMsg.env, fps: ui.welcomeMsg.fps || 25 } : null));

export const canSpeak = () => !!ui.voice?.tts?.[lang];
export const canListen = () => !!ui.voice?.stt?.[lang] && MicRecorder.supported();

function conversations(): Conversation[] { return store.get<Conversation[]>('amigo.conversations', []); }
function saveConv() {
  if (!conv || !conv.messages.length) return;
  conv.updated = Date.now();
  const all = conversations().filter((c) => c.id !== conv!.id);
  all.unshift(JSON.parse(JSON.stringify(conv)));
  store.set('amigo.conversations', all.slice(0, 50));
  store.set('amigo.current', conv.id);
}

// ------------------------------------------------------------------ small UI pieces
let toastTimer = 0;
function toast(text: string) {
  clearTimeout(toastTimer);
  set({ toast: { id: Date.now(), text } });
  toastTimer = window.setTimeout(() => set({ toast: null }), 1800);
}
function caption(text: string, muted = false) {
  const c = ui.caption;
  if (c.text !== (text || '')) set({ caption: { text: text || '', muted: !!muted } });
}
function setStatus(s: string) {
  if (s && s === t().tapToTalk) s = '';      // no "tap and start talking" line: the big talk button says it
  set({ note: s || '' });
}
function paintTalk() {
  set({ recording: !!mic.recording, speaking: player.busy, busy, lastAnswer });
}
function setAmigo(state: AmigoState) {
  amigoState = state;
  clearTimeout(settleTimer);
  set({ amigo: state });
  if (state === 'completed') settleTimer = window.setTimeout(() => setAmigo('welcoming'), 5000);
}

// ------------------------------------------------------------------ speaking
async function ttsUrl(text: string): Promise<Spoken> {
  // the server synthesizes the sentence and answers with a real HTTPS address for it: iPhone browsers refuse to play
  // blob: addresses
  const r = await api.speak(text, lang, audioFmt);
  if (!r.ok) { diag('speak-http', r.status); return null; }
  const { url, env, fps } = await r.json();
  diag('speak-url', url && String(url).slice(-8));
  return url ? { url, env: env || '', fps: fps || 25 } : null;
}
/** speaks the text sentence by sentence; each sentence is also added to the subtitles (ui.chunks) */
function speakText(text: string) {
  const chunks = [...ui.chunks];
  for (const c of speakableChunks(text, lang)) {
    const id = chunks.push(c) - 1;
    player.enqueue(() => (canSpeak() ? ttsUrl(c) : Promise.resolve(null)), c, id);
  }
  set({ chunks });
}

function onPlayerIdle() {
  if (amigoState === 'speaking') setAmigo(busy ? 'thinking' : (lastClarify ? 'clarify' : 'completed'));
  paintTalk();
  if (busy) return;
  unwatch();
  if (handsFree && !paused && tab === 'voice') {
    setTimeout(() => { if (handsFree && !paused && tab === 'voice' && !busy && !player.busy) void listen(); }, 350);
  }
}
// the browser refused to play without a recent tap: no button for it, the next tap anywhere plays the answer
function onPlayerBlocked() {
  const resume = () => { removeEventListener('pointerdown', resume, true); player.resume(); };
  removeEventListener('pointerdown', resume, true);
  addEventListener('pointerdown', resume, { capture: true, once: true });
}
function watchBargeIn() {
  if (!handsFree || !mic.stream || isApple) return;
  unwatch();
  // the microphone must be clearly louder than what the loudspeaker plays (mic.ts: learned echo ratio)
  unwatch = mic.watch(() => { diag('barge-in', JSON.stringify(mic.lastGate)); player.stop(); void listen(); }, 0.06, 350, () => output.features().rms);
}
function setHands(on: boolean) {
  handsFree = !!on && canListen();
  if (handsFree) { if (!busy && !player.busy) void listen(); } else { unwatch(); mic.finish(); mic.close(); }
}

// ------------------------------------------------------------------ listening
let langLocked = (() => { try { return sessionStorage.getItem('amigo.langLocked') === '1'; } catch { return false; } })();
// a flag tapped by the resident = the answer language from now on (this visit); speech detection no longer switches it
export function lockLang() { langLocked = true; try { sessionStorage.setItem('amigo.langLocked', '1'); } catch { /* */ } }

async function listen() {
  if (busy || mic.recording) return;
  player.stop(); unwatch();
  const gen = session;
  try { await mic.open(); } catch { setStatus(t().micDenied); setHands(false); setError(t().micDenied); return; }
  if (gen !== session) { mic.close(); return; }
  if (tab !== 'voice') openVoice();
  setError('');
  setStatus(t().listening); setAmigo('listening');
  const recording = mic.record({
    maxSeconds: Math.min(ui.voice?.max_seconds || 45, 60),
    onLevel: (l) => { setLevel(l); if (l > 0.04) noteActivity(); if (!ui.recording && mic.recording) paintTalk(); },
  });
  paintTalk();   // after record() started, so the talk button shows "stop"
  const blob = await recording;
  if (gen !== session) return;               // the session ended while recording
  const continuing = handsFree && !paused && tab === 'voice';
  if (blob) { if (isApple || !handsFree) mic.close(); idleCycles = 0; }
  if (!blob) {
    if (continuing && ++idleCycles < 15) {      // nobody spoke yet: keep listening (about 2 minutes), no button needed
      setStatus(''); paintTalk();
      setTimeout(() => { if (handsFree && !paused && tab === 'voice' && !busy && !player.busy) void listen(); }, 150);
      return;
    }
    mic.close(); idleCycles = 0;
    setStatus(t().tapToTalk); setAmigo('welcoming'); paintTalk(); return;
  }
  setStatus(t().transcribing); setAmigo('thinking'); paintTalk();
  try {
    // the first question of a conversation is detected (Amigo answers in the language the person spoke); after that the
    // conversation's language is kept - or the one the resident chose with a flag - so Whisper listens once, not twice
    const detectNow = !langLocked && !(conv && conv.messages && conv.messages.length);
    const { text, language } = await api.transcribe(blob, detectNow ? `auto:${lang}` : lang);
    if (gen !== session) return;
    setStatus('');
    if (!langLocked && language && isLang(language) && language !== lang) switchTo(language);
    if (text && text.trim()) void ask(text.trim(), { via: 'voice' });
    else { setStatus(t().noSpeech); setAmigo('welcoming'); paintTalk(); if (handsFree) setHands(false); }
  } catch {
    if (gen !== session) return;
    setStatus(t().voiceErr); setError(t().voiceErr); setAmigo('welcoming'); if (handsFree) setHands(false); void probe();
  }
}

// ------------------------------------------------------------------ asking
export async function ask(text: string, { via, label }: { via?: string; label?: string } = {}) {
  text = (text || '').trim();
  if (!text || busy) return;
  const tt = t();
  if (!conv) newConversation();
  if (tab !== 'voice') openVoice();
  busy = true;
  const gen = session;
  player.stop(); unwatch();
  const c = conv!;
  if (!c.title) c.title = (label || text).slice(0, 80);
  const history = c.messages.slice(-12).map(({ role, content }) => ({ role, content: String(content || '').slice(0, 1500) }));
  c.messages.push({ role: 'user', content: text, via });
  caption(text, true);
  set({ heard: text, chunks: [], chunkIdx: -1, error: '' });
  noteActivity();
  setAmigo('thinking'); paintTalk();
  let started = false;
  const waitTimer = !usedWaiting ? setTimeout(() => {
    if (!started && gen === session) { usedWaiting = true; player.enqueue(async () => api.waitingUrl(lang, audioFmt)); }
  }, 900) : 0;
  const result: Message & { status: string; content: string } = { role: 'assistant', content: '', sources: [], status: 'error', under_review: false, followups: [] };
  const speaker = new StreamSpeaker(speakText);
  watchBargeIn();
  try {
    const r = await api.streamChat(
      { question: text, language: via === 'voice' || history.length ? lang : null, history, mode: 'voice' },
      (ev) => {
        if (gen !== session) return;
        if (ev.type === 'sources') {
          result.sources = ev.sources || []; result.under_review = !!ev.under_review;
          if (!langLocked && !history.length && ev.language && isLang(ev.language) && ev.language !== lang) switchTo(ev.language);
        } else if (ev.type === 'delta') {
          started = true;
          result.content += ev.text; speaker.push(ev.text);
        } else if (ev.type === 'done') {
          result.status = ev.status; if (ev.answer) result.content = ev.answer; result.followups = ev.followups || [];
        }
      });
    if (!r.ok) result.content = r.status === 429 ? tt.slow : r.status === 503 ? tt.down : tt.error;
    setOnline(true);
  } catch { result.content = tt.down; void probe(); }
  clearTimeout(waitTimer);
  if (gen !== session) return;               // End conversation while the answer was coming: drop it
  started = true;
  lastClarify = result.status === 'answered' && endsWithQuestion(result.content);
  if (!player.busy) setAmigo(result.status === 'answered' || result.status === 'smalltalk' ? (lastClarify ? 'clarify' : 'completed') : 'welcoming');
  if (result.status === 'answered' || result.status === 'smalltalk') { speaker.flush(); lastAnswer = result.content; }
  else if (result.status === 'no_knowledge') { speakText(tt.none); lastAnswer = tt.none; }
  else { const msg = result.status === 'ai_offline' ? tt.down : (result.content || tt.error); speakText(msg); lastAnswer = msg; setError(msg); paused = true; }   // no automatic listening against a failing service: the resident taps to try again
  c.messages.push(result);
  saveConv();
  busy = false; paintTalk();
  if (!player.busy && handsFree) onPlayerIdle();
}

// ------------------------------------------------------------------ conversation and screens
function newConversation() {
  player.stop(); usedWaiting = false; lastAnswer = ''; lastClarify = false;
  conv = { id: uid(), title: '', lang, updated: Date.now(), messages: [] };
  store.set('amigo.current', conv.id);
}
/** what chat.js's renderVoice() reset: an empty caption line and the "speak in any language" note on a new conversation */
function renderVoice() {
  set({ screen: 'voice', caption: { text: '', muted: false }, note: conv && conv.messages.length ? '' : t().anyLang });
  paintTalk();
}
function openVoice() {
  if (!conv) newConversation();
  tab = 'voice'; renderVoice();
  paused = false;
  if (handsFree && canListen()) setTimeout(() => { if (tab === 'voice' && !busy && !player.busy && !mic.recording) void listen(); }, 300);
}

function switchTo(code: Lang) {
  applyLang(code);
  if (conv) conv.lang = code;
  toast(T[code].name);
}
export function applyLang(code: string) {
  lang = isLang(code) ? code : 'he';
  const tt = t();
  document.documentElement.lang = lang; document.documentElement.dir = tt.dir;
  store.set('amigo.lang', lang);
  if (!canListen() && handsFree) setHands(false);
  set({ lang });
}

// ------------------------------------------------------------------ voice screen actions
export function talkClick() {
  player.unlock(); setError('');
  if (player.busy) { player.stop(); setAmigo(lastClarify ? 'clarify' : 'completed'); paintTalk(); return; }
  if (mic.recording) { paused = true; mic.finish(); mic.close(); setStatus(t().tapToTalk); setAmigo('welcoming'); paintTalk(); return; }
  paused = false; idleCycles = 0;
  if (!busy) void listen();
}
export function replayClick() { player.unlock(); player.stop(); set({ chunks: [], chunkIdx: -1 }); speakText(lastAnswer); paintTalk(); }
export function newChatClick() {
  player.stop(); mic.finish(); newConversation(); lastAnswer = ''; caption(''); set({ heard: '', chunks: [], chunkIdx: -1, error: '' });
  setStatus(t().anyLang); setAmigo('welcoming'); paintTalk();
}
/** a flag on the talking screen: that language from now on, and the tap that turns the microphone on */
export function voiceLangPick(code: Lang) {
  lockLang();
  player.unlock(); player.stop(); try { mic.finish(); } catch { /* */ }
  if (code !== lang) { switchTo(code); renderVoice(); }
  paused = false; idleCycles = 0; handsFree = canListen();
  setAmigo('welcoming'); setStatus('');
  const go = () => { if (tab !== 'voice' || busy || player.busy) return; if (mic.recording) { setTimeout(go, 80); return; } void listen(); };
  go();
}
/** without a microphone (or speech recognition for the language), the topics from /api/public/config can be asked */
export function askCategory(prompt: string, label: string) { player.unlock(); newConversation(); openVoice(); void ask(prompt, { label }); }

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
  const gen = session;
  const msg = await api.getWelcomeMessage(lang);
  if (gen !== session) return;
  if (!msg) { afterWelcome(); return; }
  set({ screen: 'welcome', welcomeMsg: msg, welcomeAutoplay: autoplay, welcomeKey: ui.welcomeKey + 1 });
}
export const welcomeHas = (code: string) => (ui.welcome?.languages || []).includes(code);
export const isWelcomeTab = () => tab === 'welcome';
export function finishWelcome() {
  store.set('amigo.welcomed', 1);
  applyLang(lang);
  // chat.js opened its home page when the browser cannot record; this app has only the voice screen, which then
  // offers the topics instead of the talk button
  if (canListen()) player.unlock();
  newConversation(); openVoice();
}

// ------------------------------------------------------------------ boot
export async function boot() {
  diag('boot', `ogg=${new Audio().canPlayType('audio/ogg; codecs="opus"')} mp4=${new Audio().canPlayType('audio/mp4')} fmt=${audioFmt}`);
  applyAccess();
  addEventListener('online', () => void probe());
  addEventListener('offline', () => setOnline(false));
  const params = new URLSearchParams(location.search);
  const urlLang = params.get('lang');
  const browserLang = (navigator.language || '').slice(0, 2);
  const saved = store.get<string | null>('amigo.lang', null);
  // the kiosk starts every visit in its home language (?lang=, else the browser's, else Hebrew), not the previous
  // visitor's; ?home (the voice screen directly) keeps the saved language as before
  homeLang = isLang(urlLang) ? urlLang : (isLang(browserLang) ? browserLang : 'he');
  lang = params.has('home') ? (isLang(urlLang) ? urlLang : (isLang(saved) ? saved : homeLang)) : homeLang;
  const currentId = store.get<string | null>('amigo.current', null);
  conv = conversations().find((c) => c.id === currentId) || null;
  applyLang(lang);
  // the sphere replaces every avatar mode on the kiosk: /api/public/avatar is no longer read here
  const [c, v] = await Promise.all([api.getConfig(), api.getVoiceInfo()]);
  set({ config: c || ui.config, voice: v });
  if (!c && !v) setOnline(false); else if (!navigator.onLine) setOnline(false);
  handsFree = settings.keep !== false && canListen();   // a voice conversation: listen again after each answer
  applyLang(lang);
  const welcome = await api.getWelcome();
  set({ welcome });
  // the landing page is the kiosk's attract screen (IDLE); ?home opens the voice screen directly
  if (params.has('home')) openVoice(); else set({ screen: 'attract' });
  setInterval(idleTick, 1000);
}

// ------------------------------------------------------------------ kiosk: visit, session, inactivity, access, status
let session = 0;                 // incremented by endSession(): late answers / recordings of the old visit are dropped
let homeLang: Lang = 'he';       // the language the attract screen returns to
let visitTimer = 0, presenceQuietUntil = 0;
let pickedOnAttract = false;
const IDLE_MS = (() => { const v = Number(new URLSearchParams(location.search).get('idle')); return v > 0 ? v * 1000 : 90_000; })();
const WARN_MS = Math.min(15_000, IDLE_MS / 3);
let lastActivity = performance.now();

function setError(msg: string) { if (ui.error !== msg) set({ error: msg }); }

/** Start (tap) or visitor detection on the attract screen: VISITOR_DETECTED for a moment, then the mayor's welcome */
export function startVisit(source: 'tap' | 'presence' = 'tap', pick?: Lang) {
  if (ui.screen !== 'attract' || ui.visitor) return;
  noteActivity();
  if (source === 'tap') {
    player.unlock();
    // the same tap allows the welcome element to play later (iPhone): a silent clip now
    try { welcomeAudio.src = isApple ? '/static/silence.mp3' : SILENCE; void welcomeAudio.play().catch(() => {}); } catch { /* */ }
  }
  pickedOnAttract = !!pick;
  if (pick) { lockLang(); applyLang(pick); }
  set({ visitor: true });
  clearTimeout(visitTimer);
  const gen = session;
  visitTimer = window.setTimeout(() => {
    if (gen !== session) return;
    set({ visitor: false });
    if (ui.welcome?.enabled && welcomeHas(lang)) void showWelcomeMessage({ autoplay: true });
    else afterWelcome();
  }, 1500);
}
/** optional camera/sensor hook: starts the flow only from the attract screen, never during a conversation */
export function visitorDetected() {
  if (ui.screen !== 'attract' || ui.visitor || performance.now() < presenceQuietUntil) return false;
  startVisit('presence');
  return true;
}
/** the welcome finished or was skipped: the language step (or straight to the conversation when the resident
 *  already chose a language on the attract screen) */
export function afterWelcome() {
  welcomeAudio.pause();
  noteActivity();
  if (pickedOnAttract) { startConversation(lang); return; }
  tab = 'welcome';
  set({ screen: 'langs' });
}
/** the conversation language was chosen: the voice conversation starts listening (hands-free) */
export function startConversation(code: Lang) {
  noteActivity();
  welcomeAudio.pause();
  lockLang(); applyLang(code);
  store.set('amigo.welcomed', 1);
  player.unlock();
  handsFree = settings.keep !== false && canListen();
  newConversation();
  set({ heard: '', chunks: [], chunkIdx: -1, error: '' });
  openVoice();
}
/** End conversation (or the inactivity timeout): stop everything, forget this visit, back to the attract screen */
export function endSession() {
  session++;
  clearTimeout(visitTimer); clearTimeout(settleTimer);
  player.stop(); unwatch(); unwatch = () => {};
  try { mic.finish(); } catch { /* */ } mic.close();
  welcomeAudio.pause();
  busy = false; paused = false; idleCycles = 0; lastAnswer = ''; lastClarify = false; usedWaiting = false; conv = null;
  handsFree = settings.keep !== false && canListen();
  // kiosk privacy: this visit's conversation is removed from the device (settings such as text size stay)
  store.del('amigo.conversations'); store.del('amigo.current');
  langLocked = false; try { sessionStorage.removeItem('amigo.langLocked'); } catch { /* */ }
  pickedOnAttract = false;
  tab = 'home';
  presenceQuietUntil = performance.now() + 20_000;   // a camera hook does not restart for the person walking away
  setMuted(false);
  applyLang(homeLang);
  set({ screen: 'attract', visitor: false, caption: { text: '', muted: false }, note: '', heard: '', chunks: [], chunkIdx: -1,
    error: '', idleWarn: 0, lastAnswer: '', welcomeMsg: null, recording: false, speaking: false, busy: false });
  setAmigo('welcoming');
}

/** a tap, a key, the resident's voice, Amigo speaking: the visit is still going on */
export function noteActivity() { lastActivity = performance.now(); if (ui.idleWarn) set({ idleWarn: 0 }); }
function idleTick() {
  if (ui.screen === 'attract' || ui.screen === 'boot') { if (ui.idleWarn) set({ idleWarn: 0 }); return; }
  if (busy || player.busy || (!welcomeAudio.paused && !welcomeAudio.ended)) { noteActivity(); return; }
  const left = IDLE_MS - (performance.now() - lastActivity);
  if (left <= 0) { endSession(); return; }
  const warn = left <= WARN_MS ? Math.ceil(left / 1000) : 0;
  if (warn !== ui.idleWarn) set({ idleWarn: warn });
}

export function setMuted(m: boolean) { output.setMuted(m); if (ui.muted !== m) set({ muted: m }); }
function applyAccess() {
  const d = document.documentElement.dataset;
  if (settings.large) d.size = 'large'; else delete d.size;
  if (settings.contrast) d.contrast = 'high'; else delete d.contrast;
  set({ large: !!settings.large, contrast: !!settings.contrast });
}
export function toggleLarge() { settings.large = !settings.large; store.set('amigo.settings', settings); applyAccess(); }
export function toggleContrast() { settings.contrast = !settings.contrast; store.set('amigo.settings', settings); applyAccess(); }

function setOnline(on: boolean) {
  if (ui.online === on) return;
  set({ online: on });
  if (!on) schedProbe();
}
let probeTimer = 0;
function schedProbe() { clearTimeout(probeTimer); probeTimer = window.setTimeout(() => void probe(), 8000); }
/** is the server reachable? (after a network failure, and every 8 s while offline) */
async function probe() {
  const v = await api.getVoiceInfo();
  if (v) { if (!ui.voice) set({ voice: v }); setOnline(true); } else { setOnline(false); schedProbe(); }
}

// ------------------------------------------------------------------ development hook (not in production builds)
if (import.meta.env.DEV || DEBUG) {
  (window as unknown as { amigo: unknown }).amigo = { timeline, ask, getUi, player, mic, output, welcomeAudio, finishWelcome, visitorDetected, endSession, startVisit };
}
