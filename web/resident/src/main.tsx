import { createRoot } from 'react-dom/client';
import './kiosk.css';
import { App } from './App';
import { boot } from './engine';
import { startPresence } from './presence';

createRoot(document.getElementById('root')!).render(<App />);
void boot();
startPresence();
