// The mayor's welcome: the message (video, or audio with his photo), caption cues in sync, a progress bar, replay and
// mute, disclosure labels, photo credit and the language flags. When it ends, a short pause (the bar fills again) and
// Amigo Netanya takes over by itself; any tap on the screen cancels the automatic move. Ported from static/chat.js
// (renderWelcomeMessage / renderWelcomeLangs).
import { useEffect, useRef, useState } from 'react';
import { LANG_ORDER, T, TW, type Lang } from '../i18n';
import type { WelcomeMessage } from '../api';
import { applyLang, finishWelcome, isWelcomeTab, player, showWelcomeMessage, useUi, welcomeHas } from '../engine';
import { audioFmt } from '../audio/platform';
import { output } from '../audio/analysis';
import { Avatar } from './Avatar';
import { Icon } from './Icon';
import { LangIcons } from './LangIcons';

const AUTO_NEXT_MS = 3500;

/** first visit with ?welcome: choose a language (the tile tap is also the gesture that allows sound) */
export function WelcomeLangs() {
  const s = useUi();
  const pick = (code: Lang) => { applyLang(code); if (welcomeHas(code)) void showWelcomeMessage(); else finishWelcome(); };
  return (
    <section className="welcome wl-langs">
      <div className="wl-hellos" aria-hidden="true">{LANG_ORDER.map((c) => <span key={c} lang={c}>{TW[c].hello}</span>)}</div>
      <div className="wl-brand">
        <Avatar cls="wl-mascot" state={s.amigo} cfg={s.avatar} />
        <div className="wordmark"><span>AMIGO</span><i aria-hidden="true" /><span>NETANYA</span></div>
      </div>
      <h1 className="wl-choose">{LANG_ORDER.map((c) => <span key={c} lang={c} dir={T[c].dir}>{TW[c].choose}</span>)}</h1>
      <div className="wl-grid" role="group">
        {LANG_ORDER.map((code, i) => (
          <button key={code} type="button" className={`wl-tile wl-${i}`} lang={code} dir={T[code].dir} onClick={() => pick(code)}>
            <span className="wl-hello">{TW[code].hello}</span><span className="wl-name">{T[code].name}</span>
          </button>
        ))}
      </div>
    </section>
  );
}

export function WelcomeScreen() {
  const s = useUi();
  if (!s.welcomeMsg) return null;
  return <WelcomeMessageView key={s.welcomeKey} msg={s.welcomeMsg} autoplay={s.welcomeAutoplay} />;
}

function WelcomeMessageView({ msg, autoplay }: { msg: WelcomeMessage; autoplay: boolean }) {
  const s = useUi();
  const w = TW[s.lang] || TW.en;
  const talking = !!msg.video;
  const videoRef = useRef<HTMLVideoElement>(null);
  const mediaRef = useRef<HTMLMediaElement | null>(null);
  const portraitRef = useRef<HTMLDivElement>(null);
  const barRef = useRef<HTMLDivElement>(null);
  const fillRef = useRef<HTMLElement>(null);
  const autoNext = useRef(0);
  const mounted = useRef(true);
  const [line, setLine] = useState(msg.cues?.[0]?.text || '');
  const [playing, setPlaying] = useState(false);
  const [done, setDone] = useState(false);
  const [muted, setMuted] = useState(false);
  const [started, setStarted] = useState(false);   // the first playback happened (▶ becomes ↻, the photo stops pulsing)
  const env = msg.env || '', fps = msg.fps || 25;

  const cancelAuto = () => { clearTimeout(autoNext.current); autoNext.current = 0; barRef.current?.classList.remove('auto'); };
  const start = () => {
    const media = mediaRef.current; if (!media) return;
    player.unlock(); cancelAuto(); media.currentTime = 0; setDone(false);
    media.play().catch(() => { setLine(w.tap); });
  };

  // the media element (a <video> in the portrait, or an Audio() outside the page) and its events
  useEffect(() => {
    mounted.current = true;
    const media: HTMLMediaElement = talking ? videoRef.current! : new Audio();
    mediaRef.current = media;
    media.preload = 'auto'; media.setAttribute('playsinline', '');
    media.src = talking ? msg.video! : (audioFmt === 'ogg' ? msg.audio.ogg : msg.audio.mp3);
    output.register(media, () => (env ? { env, fps } : null));   // the sphere (where shown) follows the mayor's voice
    const portrait = portraitRef.current!;
    const cueAt = (t: number) => (msg.cues || []).find((c) => t >= c.start - 0.05 && t <= c.end + 0.45);
    let pulse = 0, glow = 0;
    // the ring around the photo follows the loudness of the voice (no change to the face itself)
    const ringTick = () => {
      const i = Math.floor((media.currentTime + 0.04) * fps);
      const raw = !media.paused && i < env.length ? parseInt(env[i], 16) / 15 : 0;
      glow = raw > glow ? glow * 0.3 + raw * 0.7 : glow * 0.75 + raw * 0.25;
      portrait.style.setProperty('--lvl', glow.toFixed(3));
    };
    const onTime = () => {
      const c = cueAt(media.currentTime); if (c) setLine(c.text);
      const d = (isFinite(media.duration) && media.duration > 0) ? media.duration : (msg.duration_s || 1);   // Ogg streams report Infinity
      if (fillRef.current) fillRef.current.style.width = `${Math.min(100, (media.currentTime / d) * 100)}%`;
    };
    const onPlay = () => { setPlaying(true); setStarted(true); if (env) { clearInterval(pulse); pulse = window.setInterval(ringTick, 40); } };
    const onStopRing = () => { clearInterval(pulse); portrait.style.setProperty('--lvl', '0'); };
    const onPause = () => { onStopRing(); setPlaying(false); };
    const onEnded = () => {
      onStopRing(); setPlaying(false); setDone(true);
      const bar = barRef.current;
      cancelAuto();
      if (bar) { bar.style.setProperty('--auto-ms', `${AUTO_NEXT_MS}ms`); void bar.offsetWidth; bar.classList.add('auto'); }
      autoNext.current = window.setTimeout(() => { autoNext.current = 0; if (isWelcomeTab() && mounted.current) finishWelcome(); }, AUTO_NEXT_MS);
    };
    media.addEventListener('timeupdate', onTime);
    media.addEventListener('play', onPlay);
    media.addEventListener('pause', onPause);
    media.addEventListener('ended', onEnded);
    if (autoplay) start();   // a language tap is the gesture that allows sound
    return () => {
      output.unregister(media);
      mounted.current = false;
      clearInterval(pulse); clearTimeout(autoNext.current);
      media.removeEventListener('timeupdate', onTime);
      media.removeEventListener('play', onPlay);
      media.removeEventListener('pause', onPause);
      media.removeEventListener('ended', onEnded);
      media.pause();
    };
    // the view is keyed by message: these never change during its life
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const onPortrait = () => {
    if (!started) { start(); return; }                         // first tap on the photo: the mayor speaks
    cancelAuto(); mediaRef.current?.pause(); finishWelcome();  // tap again (while he speaks or after): on to Amigo Netanya
  };
  const onMute = () => { const m = mediaRef.current; if (!m) return; m.muted = !m.muted; setMuted(m.muted); };
  const onLang = (code: Lang) => {
    // the language of the welcome and of Amigo's opening only: the resident's first question decides the session's
    // language (owner's rule, 2026-12-05)
    mediaRef.current?.pause(); applyLang(code);
    if (welcomeHas(code)) void showWelcomeMessage(); else finishWelcome();
  };

  // landing page (no autoplay): ▶ until the first playback, then ↻; the photo itself can be tapped
  const firstPlay = !autoplay && !started;
  const playLabel = firstPlay ? w.listen : w.replay;
  const muteLabel = muted ? w.unmute : w.mute;
  const photo = s.welcome?.photo;
  const portraitCls = `wl-portrait${talking ? ' talking' : !photo ? ' no-photo' : ''}${firstPlay ? ' tap-to-play' : ''}`;
  return (
    <section className={`welcome wl-msg${env ? ' voice-ring' : ''}${done ? ' done' : ''}`} data-playing={String(playing)}
      onPointerDown={() => { if (autoNext.current) cancelAuto(); }}>
      <div ref={portraitRef} className={portraitCls} style={{ cursor: 'pointer' }} onClick={onPortrait}>
        {talking ? <video ref={videoRef} className="wl-video" playsInline preload="auto" aria-label={msg.title} />
          : photo ? <img src={photo} alt={msg.title} />
          : <Avatar cls="wl-mascot-big" state={s.amigo} cfg={s.avatar} />}
        {talking || photo ? <><span className="wl-ring" /><span className="wl-ring r2" /></> : null}
      </div>
      <h1 className="wl-title" dir="auto">{msg.title}</h1>
      <div className="wl-labels">
        {msg.kind === 'synthetic' ? <span className="wl-label">🤖 {w.synthetic}</span>
          : msg.kind === 'mayor_clone' ? <span className="wl-label">🤖 {w.clone}</span> : null}
        {msg.spoken && msg.spoken !== s.lang && w.spokenHe ? <span className="wl-label">🗣️ {w.spokenHe}</span> : null}
        {talking ? <span className="wl-label">🎬 {w.animated}</span> : null}
        {msg.ai_translated ? <span className="wl-label">🌐 {w.translated}</span> : null}
      </div>
      <p className="wl-line" dir="auto" aria-live="polite">{line}</p>
      <div ref={barRef} className="wl-bar"><i ref={fillRef} /></div>
      <div className="wl-ctls">
        <button type="button" className="wl-ctl" aria-label={playLabel} title={playLabel} onClick={start}>
          <Icon name={firstPlay ? 'play' : 'replay'} size={22} />
        </button>
        <button type="button" className="wl-ctl" aria-label={muteLabel} title={muteLabel} aria-pressed={muted} onClick={onMute}>
          <Icon name={muted ? 'mute' : 'speaker'} size={22} />
        </button>
      </div>
      {photo && s.welcome?.photo_credit ? <p className="wl-credit">{w.credit}: {s.welcome.photo_credit}</p> : null}
      <LangIcons cls="wl-langbar" lang={s.lang} onPick={onLang} />
    </section>
  );
}
