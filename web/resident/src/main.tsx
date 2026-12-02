import { createRoot } from 'react-dom/client';
import './chat.css';
import { App } from './App';
import { boot } from './engine';

createRoot(document.getElementById('root')!).render(<App />);
void boot();
