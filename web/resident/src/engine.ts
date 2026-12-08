// The resident app's behaviour, ported from static/chat.js: the conversation loop (listen → transcribe → ask → speak →
// listen again), the mayor's welcome hand-over, language handling and local storage. It runs outside React — timing,
// the audio queue and the microphone are imperative — and publishes a small immutable snapshot (UiState) that the
// React screens render. Function names follow chat.js so the two can be compared side by side.
import { useSyncExternalStore } from 'react';
import { T, isLang, type AmigoState, type Lang, type Strings } from './i18n';
import * as api from './api';
import type { AvatarConfig, KnowledgeGraph, PublicConfig, RightsView, VoiceInfo, WelcomeConfig, WelcomeMessage, Source } from './api';

/** idle: nothing asked yet · searching: question sent, no sources yet · lit: sources retrieved (verified = the cited ones)
 *  · none: no verified knowledge (no_knowledge / error) */
/** the rights providers a question is about: routed from the question's words (the answer's, when the question had
 *  none); `lit` once the answer starts, so the drawing follows the voice and text */
export interface RightsRun { id: number; kind: 'none' | 'domains' | 'general'; domains: string[]; providers: api.RpRouted[]; lit: boolean }
export interface GraphRun { id: number; phase: 'idle' | 'searching' | 'lit' | 'none'; sources: Source[]; verified: boolean }
import { audioFmt, diag, isApple } from './audio/platform';
import { createLips } from './audio/lips';
import { Player, type Spoken } from './audio/player';
import { endsWithQuestion, speakableChunks, StreamSpeaker } from './audio/speech';
import { MicRecorder } from './mic';
import { output } from './audio/analysis';

// ------------------------------------------------------------------ local storage (same keys as chat.js)
export const store = {
  get<V>(k: string, d: V): V { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k: string, v: unknown) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode / full */ } },
  del(k: string) { try { localStorage.removeItem(k); } catch { /* */ } },
};
const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);

interface Message { role: 'user' | 'assistant'; content: string; via?: string; sources?: Source[]; status?: string; under_review?: boolean; followups?: string[] }
interface Conversation { id: string; title: string; lang: Lang; updated: number; messages: Message[] }
interface Settings { voice?: boolean; keep?: boolean; large?: boolean }

// ------------------------------------------------------------------ the snapshot React renders
export type Screen = 'boot' | 'welcome-langs' | 'welcome' | 'voice';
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
  /** the question was sent and the knowledge base search (sources) has not answered yet — for the avatar */
  searching: boolean;
  /** the knowledge graph's current answer path: the question's phase and the sources actually retrieved */
  graph: GraphRun;
  knowledge: KnowledgeGraph | null;
  /** the rights-providers registry in the current language, and the current question's providers */
  rights: RightsView | null;
  rightsRun: RightsRun;
  /** a failed request or recording just happened — for the avatar's error look (cleared on the next try) */
  fault: boolean;
  toast: { id: number; text: string } | null;
  avatar: AvatarConfig;
  voice: VoiceInfo | null;
  config: PublicConfig;
  welcome: WelcomeConfig | null;
  welcomeMsg: WelcomeMessage | null;
  welcomeAutoplay: boolean;
  welcomeAttract: boolean;   // started by the idle timer (attract mode): stays on the mayor's page when it ends
  /** changes each time the welcome message is (re)opened, so the screen restarts */
  welcomeKey: number;
}

let ui: UiState = {
  screen: 'boot', lang: 'he', amigo: 'welcoming', caption: { text: '', muted: false }, note: '',
  recording: false, speaking: false, busy: false, lastAnswer: '', searching: false, graph: { id: 0, phase: 'idle', sources: [], verified: false }, knowledge: null, rights: null, rightsRun: { id: 0, kind: 'none', domains: [], providers: [], lit: false }, fault: false, toast: null,
  avatar: { mode: 'orb' }, voice: null, config: { categories: [] }, welcome: null,
  welcomeMsg: null, welcomeAutoplay: false, welcomeAttract: false, welcomeKey: 0,
};
const listeners = new Set<() => void>();
function set(patch: Partial<UiState>) { ui = { ...ui, ...patch }; listeners.forEach((l) => l()); }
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

export const lips = createLips(() => ui.avatar);
export const mic = new MicRecorder();
export const player = new Player(lips, {
  caption: (text) => caption(text),
  speaking: () => { setAmigo('speaking'); paintTalk(); },
  idle: () => onPlayerIdle(),
  blocked: () => onPlayerBlocked(),
});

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
function speakText(text: string) {
  for (const c of speakableChunks(text, lang)) player.enqueue(() => (canSpeak() ? ttsUrl(c) : Promise.resolve(null)), c);
}

function onPlayerIdle() {
  if (amigoState === 'speaking') setAmigo(busy ? 'thinking' : (lastClarify ? 'clarify' : 'completed'));
  paintTalk();
  if (busy) return;
  lastActivityAt = Date.now();   // the quiet period is counted from the end of the answer, not from the question
  if (endAfterReply) { setTimeout(endSession, 600); return; }      // the thank-you reply has been said
  unwatch();
  if (handsFree && !paused && tab === 'voice') {
    setTimeout(() => { if (handsFree && !paused && tab === 'voice' && !busy && !player.busy) void listen(); }, 350);
  }
}
// the browser refused to play without a recent tap: no button for it, the next tap anywhere plays the answer
function onPlayerBlocked() {
  const resume = () => { removeEventListener('pointerdown', resume, true); if (player.blocked) player.resume(); };
  removeEventListener('pointerdown', resume, true);
  addEventListener('pointerdown', resume, { capture: true, once: true });
  // a hands-free conversation must not stall on audio the browser refused: the text is on screen, listen again
  if (handsFree && !paused && tab === 'voice') {
    setTimeout(() => {
      if (!player.blocked || busy || !handsFree || paused || tab !== 'voice') return;
      removeEventListener('pointerdown', resume, true);
      player.stop(); setAmigo('welcoming'); paintTalk();
      void listen();
    }, 1500);
  }
}
function watchBargeIn() {
  if (!handsFree || !mic.stream || isApple) return;
  unwatch();
  // the microphone must be clearly louder than what the loudspeaker plays (mic.ts: learned echo ratio)
  unwatch = mic.watch(() => { diag('barge-in', JSON.stringify(mic.lastGate)); player.stop(); void listen(); }, 0.06, 350, () => output.features().rms);
}
function setHands(on: boolean) {
  handsFree = !!on && canListen();
  // iPhone: the microphone stays open for the visit — every reopen makes Safari ask for permission again
  if (handsFree) { if (!busy && !player.busy) void listen(); } else { unwatch(); mic.finish(); if (!KEEP_MIC) mic.close(); }
}

// ------------------------------------------------------------------ listening
let langLocked = (() => { try { return sessionStorage.getItem('amigo.langLocked') === '1'; } catch { return false; } })();
// a flag tapped by the resident = the answer language from now on (this visit); speech detection no longer switches it
export function lockLang() { langLocked = true; try { sessionStorage.setItem('amigo.langLocked', '1'); } catch { /* */ } }

// The spoken language: a flag the resident tapped is respected (no automatic switching); otherwise it is detected on
// every question with a small Whisper model (about 1 s), and the server only switches on strong evidence. A flag
// tapped by one visitor is released after a pause long enough that the next person at the kiosk is someone else.
const NEW_VISITOR_MS = 2 * 60 * 1000;
const QUESTION_MAX_S = 15;   // owner's rule (2026-12-05): one question, at most 15 seconds (admin: Voice sessions)
// the administrators' voice-session settings (portal → Assistant → Voice sessions), with the owner's defaults
const vs = () => ({ detect_language: 'first_question', max_question_seconds: QUESTION_MAX_S, end_on_thanks: true,
  end_after_idle_seconds: 60, end_when_nobody_present: false, nobody_present_seconds: 20, ...(ui.config?.voice_session || {}) });
let lastTurnAt = 0;
function shouldDetect(): boolean {
  const now = Date.now();
  if (lastTurnAt && now - lastTurnAt > NEW_VISITOR_MS && langLocked) {
    langLocked = false; try { sessionStorage.removeItem('amigo.langLocked'); } catch { /* */ }
  }
  lastTurnAt = now;
  return !langLocked;
}

// iPhone: Safari shows its "Microphone access allowed" bar every time the page opens the microphone, so on Apple
// devices the microphone stays open for the whole visit (released when the page is hidden or closed) instead of per
// question. ?micrelease=1 restores per-question release (if answers turn out too quiet on a device).
const KEEP_MIC = isApple && !new URLSearchParams(location.search).has('micrelease');
if (KEEP_MIC) {
  const release = () => { try { mic.finish(); mic.close(); } catch { /* */ } };
  // released only when the page goes away: closing it when the phone locks or another app opens made Safari ask for
  // permission again on return. iOS pauses the open microphone in the background by itself.
  addEventListener('pagehide', release);
}

async function listen() {
  if (busy || mic.recording) return;
  player.stop(); unwatch();
  try { await mic.open(); } catch { setStatus(t().micDenied); setHands(false); toast(t().micDenied); set({ fault: true }); return; }
  if (tab !== 'voice') openVoice();
  set({ fault: false });
  setStatus(t().listening); setAmigo('listening');
  const recording = mic.record({
    // one complete question: recording stops on the pause after speech, and never runs longer than 15 seconds
    maxSeconds: Math.min(ui.voice?.max_seconds || 60, vs().max_question_seconds || QUESTION_MAX_S),
    onLevel: (l) => { setLevel(l); if (!ui.recording && mic.recording) paintTalk(); },
  });
  paintTalk();   // after record() started, so the talk button shows "stop"
  const blob = await recording;
  const continuing = handsFree && !paused && tab === 'voice';
  if (blob) { if (!KEEP_MIC && (isApple || !handsFree)) mic.close(); idleCycles = 0; }
  if (!blob) {
    // nobody spoke for the quiet period after a conversation: the resident has left — end the session
    const idleS = vs().end_after_idle_seconds;
    if (idleS > 0 && conv && conv.messages.length && Date.now() - lastActivityAt > idleS * 1000) { endSession(); return; }
    if (continuing && ++idleCycles < 15) {      // nobody spoke yet: keep listening (about 2 minutes), no button needed
      setStatus(''); paintTalk();
      setTimeout(() => { if (handsFree && !paused && tab === 'voice' && !busy && !player.busy) void listen(); }, 150);
      return;
    }
    if (!KEEP_MIC) mic.close(); idleCycles = 0;   // iPhone: keep it open (no new permission prompt)
    setStatus(t().tapToTalk); setAmigo('welcoming'); paintTalk(); return;
  }
  setStatus(t().transcribing); setAmigo('thinking'); paintTalk();
  try {
    // detect the language on the first question of a conversation only (about 6 s with detection vs under 1 s
    // without); after that the conversation's language - or the flag the resident tapped - is kept
    const detectNow = shouldDetect();
    const { text, language, unclear } = await api.transcribe(blob, detectNow ? `auto:${lang}` : lang);
    setStatus('');
    // noise or mumbling: ask the resident to repeat — never answer a guessed question (owner's rule, 2026-12-05).
    // The language is not decided from unclear speech either; hands-free listening resumes after the request.
    if (unclear) {
      const msg = t().unclear;
      caption(msg); lastClarify = true; setAmigo('clarify');
      if (canSpeak()) speakText(msg); else if (handsFree) setTimeout(() => { if (!busy && !player.busy) void listen(); }, 1500);
      paintTalk(); return;
    }
    if (detectNow && language && isLang(language) && language !== lang) switchTo(language);
    // the first question after the opening decides the language: kept for the rest of the session (or, if the
    // administrators chose so, detected again on every question)
    if (detectNow && language && isLang(language) && vs().detect_language === 'first_question') lockLang();
    lastActivityAt = Date.now();
    if (text && text.trim()) { void presence.start(); presence.seen(); void ask(text.trim(), { via: 'voice' }); }
    else { setStatus(t().noSpeech); setAmigo('welcoming'); paintTalk(); if (handsFree) setHands(false); }   // not left on "thinking"
  } catch { setStatus(t().voiceErr); set({ fault: true }); setAmigo('welcoming'); if (handsFree) setHands(false); }
}

// ------------------------------------------------------------------ asking
export async function ask(text: string, { via, label }: { via?: string; label?: string } = {}) {
  text = (text || '').trim();
  if (!text || busy) return;
  const tt = t();
  if (!conv) newConversation();
  if (tab !== 'voice') openVoice();
  busy = true;
  player.stop(); unwatch();
  const c = conv!;
  if (!c.title) c.title = (label || text).slice(0, 80);
  const history = c.messages.slice(-12).map(({ role, content }) => ({ role, content: String(content || '').slice(0, 1500) }));
  c.messages.push({ role: 'user', content: text, via });
  caption(`🎤 ${text}`, true);
  const rid = rightsStart(text);
  set({ searching: true, fault: false, graph: { id: ui.graph.id + 1, phase: 'searching', sources: [], verified: false } });
  setAmigo('thinking'); paintTalk();
  let started = false;
  const waitTimer = !usedWaiting ? setTimeout(() => {
    if (!started) { usedWaiting = true; player.enqueue(async () => api.waitingUrl(lang, audioFmt)); }
  }, 900) : 0;
  const result: Message & { status: string; content: string } = { role: 'assistant', content: '', sources: [], status: 'error', under_review: false, followups: [] };
  const speaker = new StreamSpeaker(speakText);
  watchBargeIn();
  try {
    const r = await api.streamChat(
      { question: text, language: lang, language_locked: langLocked, history, mode: 'voice' },
      (ev) => {
        if (ev.type === 'language') {
          if (!langLocked && isLang(ev.language) && ev.language !== lang) switchTo(ev.language);
        } else if (ev.type === 'sources') {
          if (ui.searching) set({ searching: false });
          // the first event: what retrieval found; the second (after the evidence check): the sources the answer cites
          const verified = ev.verified === true;
          set({ graph: { id: ui.graph.id, phase: 'lit', verified, sources: (ev.sources || []).map((x) => ({ ...x, under_review: x.under_review || !!ev.under_review })) } });
          result.sources = ev.sources || []; result.under_review = !!ev.under_review;
          if (!langLocked && ev.language && isLang(ev.language) && ev.language !== lang) switchTo(ev.language);
        } else if (ev.type === 'delta') {
          started = true; rightsLight(rid);
          result.content += ev.text; speaker.push(ev.text);
        } else if (ev.type === 'done') {
          result.status = ev.status; if (ev.answer) result.content = ev.answer; result.followups = ev.followups || [];
          if ((ev as { smalltalk?: string }).smalltalk === 'thanks' && vs().end_on_thanks) endAfterReply = true;
        }
      });
    if (!r.ok) { result.content = r.status === 429 ? tt.slow : r.status === 503 ? tt.down : tt.error; set({ fault: true }); }
  } catch { result.content = tt.down; set({ fault: true }); }
  if (ui.searching) set({ searching: false });
  clearTimeout(waitTimer);
  started = true;
  // the graph keeps the verified path of an answer (also a partial answer or a clarifying question, which cite sources);
  // nothing stays lit without verified knowledge (no_knowledge, errors)
  const cited = result.status === 'answered' || result.status === 'partial' || result.status === 'clarify';
  if (!cited) set({ graph: { ...ui.graph, phase: result.status === 'smalltalk' ? 'idle' : 'none', sources: [], verified: false } });
  lastClarify = result.status === 'clarify' || endsWithQuestion(result.content);
  if (!player.busy) setAmigo(result.status === 'answered' || result.status === 'smalltalk' ? (lastClarify ? 'clarify' : 'completed') : 'welcoming');
  if (result.status === 'answered' || result.status === 'smalltalk' || result.status === 'partial' || result.status === 'clarify') { speaker.flush(); lastAnswer = result.content; }
  else if (result.status === 'no_knowledge') {   // no verified answer: ask the resident to sharpen the question
    const msg = noneMessage();
    speakText(msg); lastAnswer = msg; lastClarify = true; caption(msg);
    if (!player.busy) setAmigo('clarify');
  }
  else { const msg = result.status === 'ai_offline' ? tt.down : (result.content || tt.error); speakText(msg); lastAnswer = msg; if (!cited) set({ fault: true }); }
  rightsAfter(rid, text, result.status === 'answered' || result.status === 'partial' || result.status === 'clarify' ? result.content : '');
  c.messages.push(result);
  saveConv();
  busy = false; paintTalk();
  if (endAfterReply) { if (!player.busy) setTimeout(endSession, 2500); return; }   // shown, not spoken: a moment to read
  if (!player.busy && handsFree) onPlayerIdle();
}

// ------------------------------------------------------------------ presence in front of the kiosk (optional)
// Motion only: the camera picture is reduced to 32×24 grey dots twice a second and compared with the previous one;
// nothing is stored, sent or compared with anyone. Nobody moving in front of the kiosk for the set time ends the session.
const presence = (() => {
  let stream: MediaStream | null = null, timer = 0, last: Uint8ClampedArray | null = null, seenAt = Date.now();
  const canvas = document.createElement('canvas'); canvas.width = 32; canvas.height = 24;
  const video = document.createElement('video'); video.muted = true; video.playsInline = true;
  async function start() {
    if (stream || !vs().end_when_nobody_present || !navigator.mediaDevices?.getUserMedia) return;
    try { stream = await navigator.mediaDevices.getUserMedia({ video: { width: 160, height: 120, facingMode: 'user' }, audio: false }); }
    catch { stream = null; return; }                       // no camera or refused: the other session rules still apply
    video.srcObject = stream; void video.play(); seenAt = Date.now();
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    timer = window.setInterval(() => {
      if (!ctx || video.readyState < 2) return;
      ctx.drawImage(video, 0, 0, 32, 24);
      const px = ctx.getImageData(0, 0, 32, 24).data;
      const grey = new Uint8ClampedArray(32 * 24);
      for (let i = 0; i < grey.length; i++) grey[i] = (px[i * 4] + px[i * 4 + 1] + px[i * 4 + 2]) / 3;
      if (last) { let d = 0; for (let i = 0; i < grey.length; i++) d += Math.abs(grey[i] - last[i]); if (d / grey.length > 3) seenAt = Date.now(); }
      last = grey;
      if (conv && conv.messages.length && !busy && !player.busy && Date.now() - seenAt > vs().nobody_present_seconds * 1000) endSession();
    }, 500);
  }
  function stop() { clearInterval(timer); timer = 0; last = null; stream?.getTracks().forEach((t) => t.stop()); stream = null; }
  addEventListener('pagehide', stop);
  return { start, stop, seen: () => { seenAt = Date.now(); } };
})();

// ------------------------------------------------------------------ the end of a session
// "thank you" from the resident (owner's rule, 2026-12-05): Amigo answers, then the session ends — the conversation,
// the language and the microphone are released and the starting screen returns for the next resident
let endAfterReply = false;
let lastActivityAt = Date.now();
/** the back button on the talking screen: back to the mayor's welcome, as a new visit (nothing of this one kept) */
export function backToWelcome() { endSession(); }

// The quiet period (admin setting "end_after_idle_seconds", e.g. 300 = 5 minutes), checked on a timer:
// - on the talking screen: when nothing happens for that long, the session ends and the mayor's welcome returns (the
//   listening loop gives up after about 2 minutes of silence, so a longer period is only reached by this timer);
// - on the mayor's page (attract mode, owner 2026-12-08): when nobody touches it for that long, the mayor's welcome
//   plays by itself in a randomly chosen language, a different one each time, and the page stays there afterwards.
// Nothing counts as quiet while Amigo answers or speaks or the mayor's welcome plays; a tap, a key or a question on
// the page starts the period again.
let welcomePlaying = false, attractLang = '';
/** the welcome player reports whether the mayor's message is playing (components/Welcome.tsx) */
export function setWelcomePlaying(on: boolean) { welcomePlaying = on; if (on) lastActivityAt = Date.now(); }
function playAttract() {
  const langs = (ui.welcome?.languages || []).filter(isLang);
  const pool = langs.filter((c) => c !== lang && c !== attractLang);
  const choices = pool.length ? pool : langs.filter((c) => c !== lang);
  if (!choices.length) return;
  const code = choices[Math.floor(Math.random() * choices.length)];
  attractLang = code; lastActivityAt = Date.now();
  applyLang(code);
  void showWelcomeMessage({ autoplay: true, attract: true });
}
const touch = () => { lastActivityAt = Date.now(); };
if (typeof window !== 'undefined') {
  for (const ev of ['pointerdown', 'keydown', 'wheel', 'touchmove'] as const) window.addEventListener(ev, touch, { passive: true });
  setInterval(() => {
    const idleS = vs().end_after_idle_seconds;
    if (!(idleS > 0)) return;
    if (busy || player.busy || welcomePlaying) { lastActivityAt = Date.now(); return; }   // waiting for speech is not activity
    if (Date.now() - lastActivityAt <= idleS * 1000) return;
    if (tab === 'voice') endSession();
    else if (tab === 'welcome' && ui.screen === 'welcome' && ui.welcome?.enabled) playAttract();
  }, 5000);
}
function endSession() {
  endAfterReply = false; presence.stop(); lastActivityAt = Date.now();
  player.stop(); try { mic.finish(); if (!KEEP_MIC) mic.close(); } catch { /* */ }
  paused = false; idleCycles = 0;
  langLocked = false; try { sessionStorage.removeItem('amigo.langLocked'); } catch { /* */ }
  newConversation(); lastAnswer = ''; caption('');
  set({ graph: { id: ui.graph.id + 1, phase: 'idle', sources: [], verified: false },
        rightsRun: { id: ui.rightsRun.id + 1, kind: 'none', domains: [], providers: [], lit: false } });
  setAmigo('welcoming'); setStatus(''); paintTalk();
  if (ui.welcome?.enabled) void showWelcomeMessage({ autoplay: false }); else { openVoice(); setStatus(t().anyLang); }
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
  toast(`🌐 ${T[code].name}`);
}
export function applyLang(code: string) {
  lang = isLang(code) ? code : 'he';
  const tt = t();
  document.documentElement.lang = lang; document.documentElement.dir = tt.dir;
  store.set('amigo.lang', lang);
  loadRights();
  if (!canListen() && handsFree) setHands(false);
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

/** "no exact answer" — naming the bodies the map lit for this question, so the voice matches the drawing */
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

// ------------------------------------------------------------------ voice screen actions
export function talkClick() {
  player.unlock(); if (ui.fault) set({ fault: false });
  // audio the browser blocked (or still loading, not audible yet): the tap means "I want to talk", not "stop" —
  // otherwise the tap that resumes the blocked audio is the same tap that stops it, and nothing happens
  if (player.blocked || (player.busy && !ui.speaking)) {
    player.stop(); paused = false; idleCycles = 0; paintTalk();
    if (!busy) void listen();
    return;
  }
  if (player.busy) { player.stop(); setAmigo(lastClarify ? 'clarify' : 'completed'); paintTalk(); return; }
  if (mic.recording) { paused = true; mic.finish(); if (!KEEP_MIC) mic.close(); setStatus(t().tapToTalk); setAmigo('welcoming'); paintTalk(); return; }
  paused = false; idleCycles = 0;
  if (!busy) void listen();
}
export function replayClick() { player.unlock(); player.stop(); speakText(lastAnswer); paintTalk(); }
export function newChatClick() {
  player.stop(); mic.finish(); langLocked = false; try { sessionStorage.removeItem('amigo.langLocked'); } catch { /* */ } newConversation(); lastAnswer = ''; caption(''); set({ graph: { id: ui.graph.id + 1, phase: 'idle', sources: [], verified: false }, rightsRun: { id: ui.rightsRun.id + 1, kind: 'none', domains: [], providers: [], lit: false } }); setStatus(t().anyLang); setAmigo('welcoming'); paintTalk();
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
export async function showWelcomeMessage({ autoplay = true, attract = false }: { autoplay?: boolean; attract?: boolean } = {}) {
  player.stop();
  tab = 'welcome';
  const avail = ui.welcome?.languages || [];
  if (avail.length && !avail.includes(lang)) applyLang(avail.includes('he') ? 'he' : avail[0]);
  const msg = await api.getWelcomeMessage(lang);
  if (!msg) { finishWelcome(); return; }
  set({ screen: 'welcome', welcomeMsg: msg, welcomeAutoplay: autoplay, welcomeAttract: attract, welcomeKey: ui.welcomeKey + 1 });
}
export const welcomeHas = (code: string) => (ui.welcome?.languages || []).includes(code);
export const isWelcomeTab = () => tab === 'welcome';
export function finishWelcome() {
  store.set('amigo.welcomed', 1);
  applyLang(lang);
  // chat.js opened its home page when the browser cannot record; this app has only the voice screen, which then
  // offers the topics instead of the talk button
  if (canListen()) player.unlock();
  newConversation();
  // Amigo's official opening, right after the mayor: shown and spoken; hands-free listening starts when it ends
  const intro = t().intro;
  if (canSpeak()) { speakText(intro); setAmigo('speaking'); }
  openVoice();
  caption(intro);
}

// ------------------------------------------------------------------ boot
export async function boot() {
  diag('boot', `ogg=${new Audio().canPlayType('audio/ogg; codecs="opus"')} mp4=${new Audio().canPlayType('audio/mp4')} fmt=${audioFmt}`);
  if (settings.large) document.documentElement.dataset.size = 'large';
  const params = new URLSearchParams(location.search);
  const urlLang = params.get('lang');
  const browserLang = (navigator.language || '').slice(0, 2);
  const saved = store.get<string | null>('amigo.lang', null);
  lang = isLang(urlLang) ? urlLang : (isLang(saved) ? saved : (isLang(browserLang) ? browserLang : 'he'));
  const currentId = store.get<string | null>('amigo.current', null);
  conv = conversations().find((c) => c.id === currentId) || null;
  applyLang(lang);
  loadRights();   // the rights-providers registry (the old knowledge graph is no longer drawn)
  const [c, v, av] = await Promise.all([api.getConfig(), api.getVoiceInfo(), api.getAvatar()]);
  set({ avatar: av || ui.avatar, config: c || ui.config, voice: v });
  handsFree = settings.keep !== false && canListen();   // a voice conversation: listen again after each answer
  applyLang(lang);
  const welcome = await api.getWelcome();
  set({ welcome });
  const forced = params.has('welcome');
  // the landing page is the mayor's welcome (every visit); ?home (chat.js's home page, not ported) opens the voice screen
  if (welcome?.enabled && !params.has('home')) {
    if (forced && !saved) showWelcomeLangs(); else await showWelcomeMessage({ autoplay: false });
  } else {
    openVoice();
  }
}

// ------------------------------------------------------------------ development hook (not in production builds)
if (import.meta.env.DEV || new URLSearchParams(location.search).has('debug')) {
  (window as unknown as { amigo: unknown }).amigo = { ask, getUi, player, mic, output, finishWelcome };
}
