// Writes mks/data/spoken_phrases.json: every fixed text the resident app speaks, cut into the exact chunks the app
// sends to /api/public/voice/speak (its own speakableChunks), per language. The server synthesizes them once in
// advance (python -m mks.cli voice-prewarm), so a resident never waits for ElevenLabs on them.
//   node scripts/spoken-phrases.mjs [extra.json]    extra.json: {lang: [texts]} from the server (greetings, ...)
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import ts from 'typescript';

const SRC = fileURLToPath(new URL('../src/', import.meta.url));
const OUT = fileURLToPath(new URL('../../../mks/data/spoken_phrases.json', import.meta.url));
const dir = mkdtempSync(join(tmpdir(), 'amigo-phrases-'));
const load = async (rel, name) => {
  const js = ts.transpileModule(readFileSync(SRC + rel, 'utf8'),
    { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
  const f = join(dir, name);
  writeFileSync(f, js.replace(/from '\.\.\/i18n'/g, "from './i18n.mjs'"));
  return import(pathToFileURL(f).href);
};
const { T } = await load('i18n.ts', 'i18n.mjs');
const { speakableChunks } = await load('audio/speech.ts', 'speech.mjs');

const extra = process.argv[2] ? JSON.parse(readFileSync(process.argv[2], 'utf8')) : {};
const out = {};
for (const lang of Object.keys(T)) {
  const t = T[lang];
  const texts = [t.intro, t.none, t.down, t.slow, t.error, ...(extra[lang] || [])].filter(Boolean);
  out[lang] = [...new Set(texts.flatMap((x) => speakableChunks(x, lang)))];
}
writeFileSync(OUT, JSON.stringify(out, null, 1) + '\n');
console.log('spoken phrases:', Object.entries(out).map(([l, v]) => `${l} ${v.length}`).join(', '), '->', OUT);
