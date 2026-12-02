// The mayor's authorized welcome on the kiosk: his recording plays (one shared element, engine.welcomeAudio, routed
// through the output analyser so the sphere reacts to his voice), caption cues follow it, his photo is shown small with
// the credit and the disclosure labels. When it ends, a short pause and the language step follows; Skip goes there at
// once. A talking-head video, if the server has one, is not shown on the kiosk: the audio track plays instead.
import { useEffect, useRef, useState } from 'react';
import { TK, TW } from '../i18n';
import type { WelcomeMessage } from '../api';
import { afterWelcome, isWelcomeTab, player, useUi, welcomeAudio } from '../engine';
import { audioFmt } from '../audio/platform';
import { Icon } from './Icon';

const AFTER_MS = 1800;

export function KioskWelcome({ msg }: { msg: WelcomeMessage }) {
  const s = useUi();
  const w = TW[s.lang] || TW.en, tk = TK[s.lang];
  const [line, setLine] = useState(msg.cues?.[0]?.text || '');
  const [playing, setPlaying] = useState(false);
  const [needTap, setNeedTap] = useState(false);
  const fill = useRef<HTMLElement>(null);
  const next = useRef(0);

  const start = () => {
    player.unlock(); clearTimeout(next.current);
    welcomeAudio.currentTime = 0;
    welcomeAudio.play().then(() => setNeedTap(false)).catch(() => { setNeedTap(true); setLine(w.tap); });
  };

  useEffect(() => {
    const media = welcomeAudio;
    media.src = audioFmt === 'ogg' ? msg.audio.ogg : msg.audio.mp3;
    const cueAt = (t: number) => (msg.cues || []).find((c) => t >= c.start - 0.05 && t <= c.end + 0.45);
    const onTime = () => {
      const c = cueAt(media.currentTime); if (c) setLine(c.text);
      const d = (isFinite(media.duration) && media.duration > 0) ? media.duration : (msg.duration_s || 1);   // Ogg streams report Infinity
      if (fill.current) fill.current.style.width = `${Math.min(100, (media.currentTime / d) * 100)}%`;
    };
    const onPlay = () => setPlaying(true);
    const onPause = () => setPlaying(false);
    const onEnded = () => {
      setPlaying(false);
      next.current = window.setTimeout(() => { if (isWelcomeTab()) afterWelcome(); }, AFTER_MS);
    };
    media.addEventListener('timeupdate', onTime);
    media.addEventListener('play', onPlay);
    media.addEventListener('pause', onPause);
    media.addEventListener('ended', onEnded);
    start();
    return () => {
      clearTimeout(next.current);
      media.removeEventListener('timeupdate', onTime);
      media.removeEventListener('play', onPlay);
      media.removeEventListener('pause', onPause);
      media.removeEventListener('ended', onEnded);
      media.pause();
    };
    // keyed by message: runs once per welcome
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const photo = s.welcome?.photo;
  return (
    <div className="k-panel k-welcome" data-playing={String(playing)}>
      <div className="k-mayor">
        {photo ? <img src={photo} alt={msg.title} /> : null}
        <div className="k-mayor-t">
          <h1 dir="auto">{msg.title}</h1>
          <div className="k-labels">
            {msg.kind === 'synthetic' ? <span>{w.synthetic}</span> : msg.kind === 'mayor_clone' ? <span>{w.clone}</span> : null}
            {msg.spoken && msg.spoken !== s.lang && w.spokenHe ? <span>{w.spokenHe}</span> : null}
            {msg.ai_translated ? <span>{w.translated}</span> : null}
            {photo && s.welcome?.photo_credit ? <span>{w.credit}: {s.welcome.photo_credit}</span> : null}
          </div>
        </div>
      </div>
      <p className="k-cue" dir="auto" aria-live="polite">{line}</p>
      <div className="k-progress" aria-hidden="true"><i ref={fill} /></div>
      <div className="k-row">
        <button type="button" className={`k-sec${needTap ? ' nudge' : ''}`} onClick={start}>
          <Icon name={needTap ? 'play' : 'replay'} size={28} /><span>{needTap ? w.listen : w.replay}</span>
        </button>
        <button type="button" className="k-sec" onClick={afterWelcome}>
          <Icon name="skip" size={28} /><span>{tk.skip}</span>
        </button>
      </div>
    </div>
  );
}
