import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';

// Built into the FastAPI static folder (the server has no Node): /static/resident/assets/…
// scripts/write-chat-html.mjs then writes static/chat.html (the page nginx and FastAPI serve at /) from the manifest.
const outDir = fileURLToPath(new URL('../../mks/admin_ui/static/resident', import.meta.url));

export default defineConfig({
  base: '/static/resident/',
  plugins: [react()],
  build: {
    outDir,
    emptyOutDir: true,
    manifest: true,
    target: 'es2020',
    sourcemap: false,
    modulePreload: { polyfill: false },   // no inline script: CSP is script-src 'self'
    chunkSizeWarningLimit: 1200,
    rollupOptions: {
      output: {
        // React stays with the app; three.js and React Three Fiber load only when the orb is shown (lazy import)
        manualChunks: (id) => (/node_modules\/(react|react-dom|scheduler)\/|vite\/preload-helper|commonjsHelpers/.test(id) ? 'react'
          : /node_modules\/(three|@react-three|three-stdlib)\//.test(id) ? 'orb3d' : undefined),
      },
    },
  },
  server: {
    // `npm run dev`: the API and the shared static files (perlin-noise.png, silence.mp3) come from the local server
    proxy: { '/api': 'http://127.0.0.1:8125', '/static/perlin-noise.png': 'http://127.0.0.1:8125', '/static/silence.mp3': 'http://127.0.0.1:8125' },
  },
});
