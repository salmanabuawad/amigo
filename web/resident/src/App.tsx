// The resident app: the opening (language tiles with ?welcome on a first visit, then the mayor's welcome), then the text
// chat. Same page frame as chat.html had (div.app > main.view), so chat.css applies unchanged; on the chat screen the
// question box sits under the scrolling view.
import { useEffect, useRef } from 'react';
import { useUi } from './engine';
import { ChatScreen, Composer } from './components/ChatScreen';
import { WelcomeLangs, WelcomeScreen } from './components/Welcome';

export function App() {
  const s = useUi();
  const view = useRef<HTMLElement>(null);
  const chat = s.screen === 'chat';
  const count = s.messages.length;
  const last = count ? s.messages[count - 1] : null;
  const seen = useRef(0);
  // a new screen (or a reopened welcome message) starts at the top
  useEffect(() => { if (view.current) view.current.scrollTop = 0; }, [s.screen, s.welcomeKey]);
  // follow the conversation: a new message scrolls to the end; while an answer streams in, the view stays at the end
  // unless the reader scrolled up
  useEffect(() => {
    const el = view.current; if (!el || !chat) return;
    const nearEnd = el.scrollHeight - el.scrollTop - el.clientHeight < 160;
    if (!count) el.scrollTop = 0;   // a new conversation starts at the top (the map and the topics)
    else if (count !== seen.current || nearEnd) el.scrollTop = el.scrollHeight;
    seen.current = count;
  }, [chat, count, last?.content, last?.pending]);
  return (
    <>
      <main className="view" id="view" tabIndex={-1} ref={view}>
        {chat ? <ChatScreen />
          : s.screen === 'welcome' ? <WelcomeScreen />
          : s.screen === 'welcome-langs' ? <WelcomeLangs />
          : null}
      </main>
      {chat ? <Composer /> : null}
      {s.toast ? <div key={s.toast.id} className="toast" role="status">{s.toast.text}</div> : null}
    </>
  );
}
