// The row of round flags along the bottom of the welcome and talking screens; the language name is written under each
// (flag emoji are not drawn on Windows, so the flags are inline SVG).
import { LANG_ORDER, T, type Lang } from '../i18n';

function Flag({ code }: { code: Lang }) {
  const f = (() => {
    switch (code) {
      case 'he': return (<>
        <rect width="30" height="30" fill="#fff" /><rect y="4" width="30" height="3.4" fill="#0038B8" /><rect y="22.6" width="30" height="3.4" fill="#0038B8" />
        <path d="M15 9.6l4.7 8.1h-9.4zM15 20.4l-4.7-8.1h9.4z" fill="none" stroke="#0038B8" strokeWidth="1.3" /></>);
      case 'en': return (<>
        <rect width="30" height="30" fill="#012169" /><path d="M0 0L30 30M30 0L0 30" stroke="#fff" strokeWidth="6" />
        <path d="M0 0L30 30M30 0L0 30" stroke="#C8102E" strokeWidth="2" /><path d="M15 0v30M0 15h30" stroke="#fff" strokeWidth="10" />
        <path d="M15 0v30M0 15h30" stroke="#C8102E" strokeWidth="6" /></>);
      case 'ru': return (<><rect width="30" height="10" fill="#fff" /><rect y="10" width="30" height="10" fill="#0039A6" /><rect y="20" width="30" height="10" fill="#D52B1E" /></>);
      case 'fr': return (<><rect width="10" height="30" fill="#002395" /><rect x="10" width="10" height="30" fill="#fff" /><rect x="20" width="10" height="30" fill="#ED2939" /></>);
      case 'es': return (<><rect width="30" height="30" fill="#AA151B" /><rect y="7.5" width="30" height="15" fill="#F1BF00" /></>);
      case 'am': return (<>
        <rect width="30" height="10" fill="#078930" /><rect y="10" width="30" height="10" fill="#FCDD09" /><rect y="20" width="30" height="10" fill="#DA121A" />
        <circle cx="15" cy="15" r="6" fill="#0F47AF" />
        <path d="M15 10.4l1.1 3.4h3.5l-2.8 2.1 1.1 3.4-2.9-2.1-2.9 2.1 1.1-3.4-2.8-2.1h3.5z" fill="none" stroke="#FCDD09" strokeWidth=".9" /></>);
    }
  })();
  return <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 30 30" aria-hidden="true">{f}</svg>;
}

export function LangIcons({ cls, lang, onPick }: { cls: string; lang: Lang; onPick: (code: Lang) => void }) {
  return (
    <nav className={`lang-icons ${cls}`} aria-label={T[lang].language || 'Language'}>
      {LANG_ORDER.map((code) => (
        <button key={code} type="button" className="wl-lang-ico" lang={code} dir={T[code].dir} title={T[code].name} aria-label={T[code].name}
          aria-pressed={code === lang} onClick={() => onPick(code)}>
          <b><Flag code={code} /></b><span>{T[code].name}</span>
        </button>
      ))}
    </nav>
  );
}
