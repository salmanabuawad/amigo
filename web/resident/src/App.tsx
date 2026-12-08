// The resident app: the mayor's welcome, then the voice conversation. Same page frame as chat.html had
// (div.app > main.view), so chat.css applies unchanged.
import { useEffect, useRef } from 'react';
import { useUi } from './engine';
import { VoiceScreen } from './components/VoiceScreen';
import { WelcomeLangs, WelcomeScreen } from './components/Welcome';
import { SWITCH_PAGE, SwitchBar } from './components/SwitchBar';
import { KioskOnly } from './components/KioskOnly';

export function App() {
  const s = useUi();
  const view = useRef<HTMLElement>(null);
  useEffect(() => { if (view.current) view.current.scrollTop = 0; }, [s.screen, s.welcomeKey]);
  if (s.config?.access && !s.config.access.allowed) return <KioskOnly />;   // the chat is at the kiosks only
  return (
    <>
      {SWITCH_PAGE ? <SwitchBar /> : null}
      <main className="view" id="view" tabIndex={-1} ref={view}>
        {s.screen === 'voice' ? <VoiceScreen />
          : s.screen === 'welcome' ? <WelcomeScreen />
          : s.screen === 'welcome-langs' ? <WelcomeLangs />
          : null}
      </main>
      {s.toast ? <div key={s.toast.id} className="toast" role="status">{s.toast.text}</div> : null}
    </>
  );
}
