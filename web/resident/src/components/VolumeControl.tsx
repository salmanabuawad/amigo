// Volume on the screen: a speaker button that opens − / slider / + (large, for a touch screen). It sets the volume of
// everything Amigo plays (the mayor's welcome and the answers) through the audio output (src/audio/analysis.ts).
import { useEffect, useState } from 'react';
import { output } from '../audio/analysis';
import { Icon } from './Icon';

const LABEL: Record<string, { volume: string; louder: string; softer: string }> = {
  he: { volume: 'עוצמת קול', louder: 'חזק יותר', softer: 'חלש יותר' },
  en: { volume: 'Volume', louder: 'Louder', softer: 'Softer' },
  fr: { volume: 'Volume', louder: 'Plus fort', softer: 'Moins fort' },
  es: { volume: 'Volumen', louder: 'Más alto', softer: 'Más bajo' },
  ru: { volume: 'Громкость', louder: 'Громче', softer: 'Тише' },
  am: { volume: 'የድምፅ መጠን', louder: 'ከፍ አድርግ', softer: 'ዝቅ አድርግ' },
};

export function VolumeControl({ lang, className = '' }: { lang: string; className?: string }) {
  const t = LABEL[lang] || LABEL.en;
  const [vol, setVol] = useState(output.getVolume());
  const [open, setOpen] = useState(false);
  useEffect(() => output.onVolume(setVol), []);
  useEffect(() => {
    if (!open) return;
    const close = setTimeout(() => setOpen(false), 8000);          // closes by itself after a few seconds
    return () => clearTimeout(close);
  }, [open, vol]);
  const set = (v: number) => output.setVolume(Math.round(v * 20) / 20);
  const pct = Math.round(vol * 100);
  return (
    <div className={`vol ${className}`} data-open={String(open)}>
      <button type="button" className="vol-btn" aria-label={`${t.volume} ${pct}%`} title={`${t.volume} ${pct}%`}
        aria-expanded={open} onClick={() => setOpen(!open)}>
        <Icon name="speaker" size={26} />
      </button>
      {open ? (
        <div className="vol-panel" role="group" aria-label={t.volume} dir="ltr">
          <button type="button" className="vol-step" aria-label={t.softer} onClick={() => set(vol - 0.1)}>−</button>
          <input type="range" min={5} max={100} step={5} value={pct} aria-label={t.volume}
            onChange={(e) => set(Number(e.target.value) / 100)} />
          <button type="button" className="vol-step" aria-label={t.louder} onClick={() => set(vol + 0.1)}>+</button>
          <span className="vol-pct">{pct}%</span>
        </div>
      ) : null}
    </div>
  );
}
