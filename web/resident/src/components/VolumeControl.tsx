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
  useEffect(() => output.onVolume(setVol), []);
  const set = (v: number) => output.setVolume(Math.round(v * 20) / 20);
  const pct = Math.round(vol * 100);
  // always on the screen: − / slider / + (large targets for a touch screen); left-to-right in every language
  return (
    <div className={`vol ${className}`} role="group" aria-label={`${t.volume} ${pct}%`} dir="ltr">
      <button type="button" className="vol-step" aria-label={t.softer} title={t.softer} onClick={() => set(vol - 0.1)}>
        <Icon name="speaker" size={18} /><span aria-hidden="true">−</span>
      </button>
      <input type="range" min={5} max={100} step={5} value={pct} aria-label={t.volume} aria-valuetext={`${pct}%`}
        onChange={(e) => set(Number(e.target.value) / 100)} style={{ ['--pct' as string]: `${pct}%` }} />
      <button type="button" className="vol-step" aria-label={t.louder} title={t.louder} onClick={() => set(vol + 0.1)}>
        <Icon name="speaker" size={22} /><span aria-hidden="true">+</span>
      </button>
    </div>
  );
}
