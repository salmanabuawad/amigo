// Amigo Netanya — Knowledge Management administration portal.
// Plain ES module, no build step. All server data is rendered with textContent through h(); never innerHTML.

/* =========================================================================================== constants */

const TOKEN_KEY = 'mks.admin.token';
const FALLBACK_LANGUAGES = { he: 'Hebrew', fr: 'French', en: 'English', es: 'Spanish', am: 'Amharic' };
const FALLBACK_AUTHORITY = {
  1: 'Official legislation and regulations', 2: 'Official government procedures',
  3: 'Official government publications', 4: 'Official municipal information',
  5: 'Verified professional organizations', 6: 'Other approved information sources',
};
const SOURCE_TYPES = {
  url: 'Specific URLs', website_section: 'Website section (crawl)', files: 'Uploaded files', rest_api: 'REST API',
  open_data: 'Open data portal (CKAN)', manual: 'Manual entries', internal_documents: 'Internal documents',
};
const DOC_STATUSES = ['pending_review', 'active', 'rejected', 'expired', 'archived'];
const RULE_STATUSES = ['pending_approval', 'active', 'needs_revalidation', 'rejected', 'retired'];
const APPROVAL_KINDS = { document_version: 'Document versions', eligibility_rule: 'Eligibility rules',
  translation_update: 'Translations', rule_revalidation: 'Rule revalidation' };
const APPROVAL_STATUSES = ['pending', 'approved', 'rejected', 'cancelled'];
const CONFLICT_STATUSES = ['open', 'auto_resolved', 'resolved', 'dismissed'];
const JOB_STATUSES = ['queued', 'running', 'done', 'failed'];
const ERROR_STAGES = ['crawl', 'extract', 'index', 'security'];
const POLICIES = {
  significant: 'Significant changes need approval (default). New documents, large changes, injection findings and conflicts are held for a reviewer; small edits go live automatically.',
  all: 'Every change needs approval. Nothing from this source reaches retrieval without a reviewer decision.',
  none: 'Trusted feed: changes go live automatically. Injection findings and conflicts are still held for review.',
};
const INTERVALS = [['', 'Manual only'], ['60', 'Every hour'], ['360', 'Every 6 hours'], ['1440', 'Daily'],
  ['10080', 'Weekly'], ['custom', 'Custom (minutes)']];

const TONES = {
  active: 'ok', ok: 'ok', approved: 'ok', done: 'ok', clean: 'ok', resolved: 'ok', addressed: 'ok', enabled: 'ok',
  idle: 'outline', archived: 'outline', superseded: 'outline', retired: 'outline', dismissed: 'outline',
  cancelled: 'outline', disabled: 'outline',
  pending: 'warn', pending_review: 'warn', pending_approval: 'warn', partial: 'warn', needs_revalidation: 'warn',
  expired: 'warn', open: 'warn', stale: 'warn', never_synced: 'warn', fresh: 'ok',
  queued: 'info', running: 'info', syncing: 'info', auto_resolved: 'info',
  failed: 'danger', error: 'danger', errors: 'danger', rejected: 'danger', infected: 'danger', removed: 'danger', suspicious: 'danger',
};

/** Knowledge-health states, in display order, with a one-line explanation. */
const KNOWLEDGE_STATES = {
  fresh: 'Synchronized within its interval, no open errors',
  stale: 'Last successful sync is older than twice its interval',
  errors: 'Synchronized, but has open processing errors',
  never_synced: 'No successful synchronization yet',
  queued: 'Waiting for its first synchronization',
  syncing: 'First synchronization is running',
  disabled: 'Disabled: excluded from retrieval',
};
/** Languages of the residents app, in the order the editors expect them (native names). */
const ASSISTANT_LANGS = [['he', 'עברית', 'Hebrew'], ['en', 'English', 'English'], ['fr', 'Français', 'French'],
  ['es', 'Español', 'Spanish'], ['am', 'አማርኛ', 'Amharic'], ['ru', 'Русский', 'Russian']];
const RTL_LANGS = ['he'];

/* =========================================================================================== state */

const store = {
  get() { try { return sessionStorage.getItem(TOKEN_KEY); } catch { return null; } },
  set(v) { try { sessionStorage.setItem(TOKEN_KEY, v); } catch { /* storage unavailable: token lives in memory */ } },
  clear() { try { sessionStorage.removeItem(TOKEN_KEY); } catch { /* ignore */ } },
};

const state = { token: store.get(), me: null, meta: null, counts: null, countsTimer: null, sources: null };
const can = (perm) => !!state.me && Array.isArray(state.me.permissions) && state.me.permissions.includes(perm);
const languages = () => (state.meta && state.meta.languages) || FALLBACK_LANGUAGES;
const authorityLevels = () => (state.meta && state.meta.authority_levels) || FALLBACK_AUTHORITY;
const langName = (c) => (c ? (languages()[c] || c) : 'unknown');
const authorityLabel = (n) => authorityLevels()[n] || authorityLevels()[String(n)] || '';

/* =========================================================================================== API client */

class ApiError extends Error {
  constructor(status, detail) { super(detail); this.status = status; this.detail = detail; }
}

function formatDetail(d) {
  if (d == null) return '';
  if (typeof d === 'string') return d;
  if (Array.isArray(d)) {
    return d.map((e) => (e && e.msg
      ? `${(e.loc || []).filter((x) => x !== 'body').join('.') || 'request'}: ${e.msg}` : JSON.stringify(e))).join('\n');
  }
  return JSON.stringify(d);
}

async function request(method, path, { body, query, form } = {}) {
  let url = path;
  if (query) {
    const qs = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) if (v !== undefined && v !== null && v !== '') qs.set(k, String(v));
    const s = qs.toString();
    if (s) url += `?${s}`;
  }
  const headers = { Accept: 'application/json' };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  let payload;
  if (form) payload = form;
  else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body); }
  let res;
  try {
    res = await fetch(url, { method, headers, body: payload, credentials: 'same-origin', cache: 'no-store' });
  } catch {
    throw new ApiError(0, 'Network error: the server could not be reached.');
  }
  let data = null;
  if (res.status !== 204) {
    const ct = res.headers.get('content-type') || '';
    if (ct.includes('json')) { try { data = await res.json(); } catch { data = null; } } else {
      const t = await res.text().catch(() => '');
      data = t ? { detail: t.slice(0, 400) } : null;
    }
  }
  const detail = formatDetail(data && data.detail);
  if (res.status === 401 && !path.startsWith('/api/auth/login')) {
    handleUnauthorized(detail);
    throw new ApiError(401, detail || 'Session expired');
  }
  if (!res.ok) throw new ApiError(res.status, detail || `${res.status} ${res.statusText}`);
  return data;
}

const api = {
  get: (p, query) => request('GET', p, { query }),
  post: (p, body) => request('POST', p, { body: body ?? {} }),
  patch: (p, body) => request('PATCH', p, { body }),
  put: (p, body) => request('PUT', p, { body }),
  del: (p) => request('DELETE', p),
  upload: (p, form) => request('POST', p, { form }),
};

/* =========================================================================================== DOM helpers */

const $ = (sel, root = document) => root.querySelector(sel);

function append(el, children) {
  for (const c of children.flat(Infinity)) {
    if (c == null || c === false || c === true) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

/** h('a', {href, class, onClick}, ...children) — children are text or nodes; text is never parsed as HTML. */
function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  let deferredValue;
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === 'class') el.className = Array.isArray(v) ? v.filter(Boolean).join(' ') : v;
      else if (k === 'dataset') Object.assign(el.dataset, v);
      else if (k === 'style' && typeof v === 'object') Object.assign(el.style, v);
      else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2).toLowerCase(), v);
      else if (k === 'value') deferredValue = v;
      else if (k === 'checked' || k === 'selected') el[k] = !!v;
      else if (v === true) el.setAttribute(k, '');
      else el.setAttribute(k, String(v));
    }
  }
  append(el, children);
  if (deferredValue !== undefined) el.value = deferredValue;
  return el;
}

/** Only http(s) links from server data; anything else (javascript:, data:) is dropped. */
function safeUrl(u) {
  if (!u) return null;
  try {
    const url = new URL(String(u), location.origin);
    return (url.protocol === 'http:' || url.protocol === 'https:') ? url.href : null;
  } catch { return null; }
}
function extLink(u, text) {
  const href = safeUrl(u);
  if (!href) return text || u || '';
  return h('a', { href, target: '_blank', rel: 'noopener noreferrer', dir: 'auto' }, text || u);
}
const link = (hash, text, attrs = {}) => h('a', { href: hash, ...attrs }, text);
const userText = (text, cls = 'text') => h('pre', { class: cls, dir: 'auto' }, text ?? '');
const auto = (text, tag = 'span', cls) => h(tag, { dir: 'auto', class: cls }, text ?? '');

function debounce(fn, ms = 300) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}
const lines = (s) => String(s || '').split('\n').map((x) => x.trim()).filter(Boolean);
const commaList = (s) => String(s || '').split(',').map((x) => x.trim()).filter(Boolean);
const humanize = (s) => String(s ?? '').replace(/_/g, ' ');
const sum = (o) => Object.values(o || {}).reduce((a, b) => a + (Number(b) || 0), 0);
const fmtNum = (n) => (n == null ? '—' : Number(n).toLocaleString('en'));
const fmtBytes = (n) => (n == null ? '—' : n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(1)} KB`
  : `${(n / 1048576).toFixed(1)} MB`);

/* =========================================================================================== time */

const rtf = new Intl.RelativeTimeFormat('en', { numeric: 'auto', style: 'short' });
function parseDate(v) {
  if (!v) return null;
  let s = String(v);
  if (/T\d\d:\d\d/.test(s) && !/(Z|[+-]\d\d:?\d\d)$/.test(s)) s += 'Z';
  const d = new Date(s);
  return Number.isNaN(d.getTime()) ? null : d;
}
function relText(d) {
  const sec = (d.getTime() - Date.now()) / 1000;
  const a = Math.abs(sec);
  if (a < 45) return sec < 0 ? 'just now' : 'in a moment';
  const units = [[60, 'second'], [3600, 'minute'], [86400, 'hour'], [604800, 'day'], [2629800, 'week'],
    [31557600, 'month'], [Infinity, 'year']];
  const div = { second: 1, minute: 60, hour: 3600, day: 86400, week: 604800, month: 2629800, year: 31557600 };
  for (const [limit, unit] of units) if (a < limit) return rtf.format(Math.round(sec / div[unit]), unit);
  return d.toLocaleString();
}
function timeEl(v, empty = '—') {
  const d = parseDate(v);
  if (!d) return h('span', { class: 'muted' }, empty);
  return h('time', { datetime: d.toISOString(), title: d.toLocaleString() }, relText(d));
}
const dateText = (v) => (v ? String(v).slice(0, 10) : '—');
function duration(a, b) {
  const s = parseDate(a); const e = parseDate(b);
  if (!s || !e) return '—';
  const sec = Math.max(0, Math.round((e - s) / 1000));
  return sec < 60 ? `${sec}s` : sec < 3600 ? `${Math.floor(sec / 60)}m ${sec % 60}s` : `${Math.floor(sec / 3600)}h ${Math.floor((sec % 3600) / 60)}m`;
}

/* =========================================================================================== components */

const chip = (text, tone, attrs = {}) => h('span', { class: ['chip', tone], ...attrs }, text);
const statusChip = (s) => (s ? chip(humanize(s), TONES[s] || '') : chip('—', 'outline'));
const authorityChip = (n) => chip(`L${n}`, n <= 2 ? 'ok' : n <= 4 ? 'info' : 'outline', { title: `Authority ${n}: ${authorityLabel(n)}` });
const langChip = (c) => chip(c || '?', c ? 'outline' : 'warn', { title: langName(c) });

function btn(label, { variant, small, onClick, disabled, title, type = 'button', ...rest } = {}) {
  return h('button', { type, class: ['btn', variant, small && 'small'], onClick, disabled, title, ...rest }, label);
}
function linkBtn(hash, label, variant) { return h('a', { href: hash, class: ['btn', variant] }, label); }

function card(opts, ...children) {
  const { title, actions, cls, level = 'h2' } = opts || {};
  return h('section', { class: ['card', cls] },
    (title || actions) && h('div', { class: 'card-head' }, title && h(level, null, title), actions && h('div', { class: 'row' }, actions)),
    ...children);
}
function pageHead(title, subtitle, actions, crumb) {
  return h('div', { class: 'page-head' },
    h('div', { class: 'titles' }, crumb && h('div', { class: 'breadcrumb' }, crumb), h('h1', { dir: 'auto' }, title),
      subtitle && h('p', { class: 'muted' }, subtitle)),
    actions && h('div', { class: 'actions' }, actions));
}
function emptyState(title, text) {
  return h('div', { class: 'empty' }, h('strong', null, title), text && h('span', null, text));
}
const loading = (text = 'Loading…') => h('div', { class: 'loading', role: 'status' }, h('span', { class: 'spinner', 'aria-hidden': 'true' }), text);
function errorBox(e) {
  return h('div', { class: 'notice danger', role: 'alert' }, h('strong', null, e && e.status === 403 ? 'Not permitted. ' : 'Could not load. '),
    (e && (e.detail || e.message)) || String(e));
}
function kv(pairs) {
  return h('dl', { class: 'kv' }, pairs.filter(Boolean).map(([k, v]) => [h('dt', null, k), h('dd', null, v ?? '—')]));
}
function jsonDetails(obj, label = 'Details') {
  if (obj == null || (typeof obj === 'object' && !Object.keys(obj).length)) return h('span', { class: 'muted' }, '—');
  return h('details', null, h('summary', null, label), h('pre', { class: 'json', dir: 'ltr' }, JSON.stringify(obj, null, 2)));
}

function table(cols, rows, { empty = 'Nothing to show.', emptyText, caption } = {}) {
  if (!rows || !rows.length) return emptyState(empty, emptyText);
  return h('div', { class: 'table-wrap' }, h('table', null,
    caption && h('caption', { class: 'sr-only' }, caption),
    h('thead', null, h('tr', null, cols.map((c) => h('th', { class: c.cls, scope: 'col' }, c.label)))),
    h('tbody', null, rows.map((r) => h('tr', null, cols.map((c) => h('td', { class: c.cls },
      c.render ? c.render(r) : (r[c.key] ?? '—'))))))));
}

function tabs(items, active, onSelect) {
  const bar = h('div', { class: 'tabs', role: 'tablist' });
  const buttons = items.map((it) => h('button', {
    type: 'button', role: 'tab', 'aria-selected': String(it.id === active), tabindex: it.id === active ? '0' : '-1',
    onClick: () => select(it.id),
  }, it.label, it.badge ? [' ', h('span', { class: ['badge', it.badgeTone] }, String(it.badge))] : null));
  function select(id) {
    buttons.forEach((b, i) => { const on = items[i].id === id; b.setAttribute('aria-selected', String(on)); b.tabIndex = on ? 0 : -1; });
    onSelect(id);
  }
  bar.addEventListener('keydown', (ev) => {
    if (ev.key !== 'ArrowRight' && ev.key !== 'ArrowLeft') return;
    const i = buttons.indexOf(document.activeElement);
    if (i < 0) return;
    const n = buttons[(i + (ev.key === 'ArrowRight' ? 1 : buttons.length - 1)) % buttons.length];
    n.focus(); n.click();
  });
  append(bar, buttons);
  return bar;
}

function barList(entries, { tone, emptyLabel = 'No content' } = {}) {
  const max = Math.max(1, ...entries.map((e) => e.value || 0));
  if (!entries.length) return emptyState('No data yet');
  return h('div', { class: 'bars' }, entries.map((e) => h('div', { class: ['bar-row', !e.value && e.flagEmpty && 'empty'] },
    h('span', { class: 'bar-label', title: e.title || e.label, dir: 'auto' }, e.label),
    h('span', { class: 'bar-track', role: 'img', 'aria-label': `${e.label}: ${e.value || 0}` },
      h('span', { class: ['bar-fill', tone], style: { width: `${((e.value || 0) / max) * 100}%` } })),
    h('span', { class: 'bar-value' }, !e.value && e.flagEmpty ? chip(emptyLabel, 'danger') : fmtNum(e.value || 0)))));
}

function findingsList(findings) {
  if (!findings || !findings.length) return null;
  return h('div', null, h('h4', null, `Injection findings (${findings.length})`), findings.map((f) => h('div', { class: 'finding' },
    h('strong', null, humanize(f.type || 'finding')), f.excerpt && h('div', { class: 'excerpt', dir: 'auto' }, f.excerpt))));
}

function diffView(diffLines) {
  if (!diffLines || !diffLines.length) return emptyState('No differences', 'The two versions have identical text.');
  return h('div', { class: 'diff', dir: 'ltr', role: 'region', 'aria-label': 'Differences' }, diffLines.map((l) => {
    let cls = '';
    if (l.startsWith('+++') || l.startsWith('---')) cls = 'file';
    else if (l.startsWith('@@')) cls = 'hunk';
    else if (l.startsWith('+')) cls = 'add';
    else if (l.startsWith('-')) cls = 'del';
    return h('div', { class: cls, dir: 'auto' }, l || ' ');
  }));
}

/* ---------------------------------------------------------------------------- toasts */

function toast(msg, type = 'ok', ms) {
  const box = $('#toasts');
  if (!box) return;
  const t = h('div', { class: ['toast', type], role: type === 'error' ? 'alert' : 'status' },
    h('span', { class: 'msg' }, msg), h('button', { type: 'button', 'aria-label': 'Dismiss', onClick: () => t.remove() }, '×'));
  box.append(t);
  setTimeout(() => t.remove(), ms || (type === 'error' ? 10000 : 5000));
}
function showError(e) {
  if (e && e.status === 401) return;
  toast((e && (e.detail || e.message)) || String(e), 'error');
}

/** Disable an element while an async action runs; errors become toasts. Returns undefined on failure. */
async function withBusy(el, fn) {
  if (el) { el.disabled = true; el.setAttribute('aria-busy', 'true'); }
  try { return await fn(); } catch (e) { showError(e); return undefined; } finally {
    if (el) { el.disabled = false; el.removeAttribute('aria-busy'); }
  }
}

/* ---------------------------------------------------------------------------- dialogs */

/**
 * Modal built on <dialog>. onSubmit(form) may return a value (closes and resolves with it) or
 * undefined/false (stays open, e.g. after an API error). submitLabel null = information dialog.
 */
function modal({ title, content, submitLabel = 'Save', cancelLabel = 'Cancel', danger = false, wide = false, onSubmit } = {}) {
  return new Promise((resolve) => {
    let result = null;
    const submit = submitLabel ? h('button', { type: 'submit', class: ['btn', danger ? 'danger solid' : 'primary'] }, submitLabel) : null;
    const dlg = h('dialog', { class: wide && 'wide', 'aria-labelledby': 'dlg-title' });
    const form = h('form', { method: 'dialog' }, h('h2', { id: 'dlg-title', dir: 'auto' }, title), content,
      h('div', { class: 'dialog-actions' },
        cancelLabel && h('button', { type: 'button', class: 'btn', onClick: () => dlg.close() }, cancelLabel), submit));
    dlg.append(form);
    form.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      if (!onSubmit) { result = true; dlg.close(); return; }
      const r = await withBusy(submit, () => onSubmit(form));
      if (r !== undefined && r !== false) { result = r; dlg.close(); }
    });
    dlg.addEventListener('close', () => { dlg.remove(); resolve(result); });
    document.body.append(dlg);
    dlg.showModal();
  });
}

/** Confirmation; resolves to {note} or null. */
function confirmDialog({ title, message, confirmLabel = 'Confirm', danger = false, note = false, noteLabel = 'Note (optional)', noteRequired = false }) {
  const ta = note ? h('textarea', { id: 'dlg-note', dir: 'auto', required: noteRequired, rows: '3' }) : null;
  return modal({
    title, danger, submitLabel: confirmLabel,
    content: h('div', null, typeof message === 'string' ? h('p', null, message) : message,
      ta && h('div', { class: 'field' }, h('label', { for: 'dlg-note' }, noteLabel), ta)),
    onSubmit: () => ({ note: ta ? ta.value.trim() : '' }),
  });
}

function infoDialog(title, content, wide = true) {
  return modal({ title, content, submitLabel: null, cancelLabel: 'Close', wide });
}

/* ---------------------------------------------------------------------------- form fields */

let fieldSeq = 0;
function field(label, control, help) {
  const id = control.id || `f${++fieldSeq}`;
  control.id = id;
  return h('div', { class: 'field' }, h('label', { for: id }, label), control, help && h('span', { class: 'help' }, help));
}
function checkbox(label, checked, attrs = {}) {
  const input = h('input', { type: 'checkbox', checked, ...attrs });
  return { input, el: h('label', null, input, ' ', label) };
}
function select(options, value, attrs = {}) {
  return h('select', { ...attrs, value: value ?? '' },
    options.map((o) => (Array.isArray(o) ? h('option', { value: o[0] }, o[1]) : h('option', { value: o }, humanize(o)))));
}
const langOptions = (withAuto = 'Any language') => [...(withAuto ? [['', withAuto]] : []),
  ...Object.entries(languages()).map(([c, n]) => [c, `${n} (${c})`])];
function langChecks(selected = []) {
  const boxes = Object.entries(languages()).map(([c, n]) => checkbox(`${n} (${c})`, selected.includes(c), { value: c }));
  return { el: h('div', { class: 'checks' }, boxes.map((b) => b.el)), read: () => boxes.filter((b) => b.input.checked).map((b) => b.input.value) };
}
function readJson(text, what) {
  const t = String(text || '').trim();
  if (!t) return null;
  try { return JSON.parse(t); } catch (e) { throw new ApiError(0, `${what}: invalid JSON (${e.message})`); }
}
const intOrUndef = (v) => (String(v).trim() === '' ? undefined : parseInt(v, 10));

/* =========================================================================================== brand */

function brand(withSub = true) {
  const img = h('img', { src: '/static/logo.png', alt: 'Amigo Netanya' });
  const word = h('span', { class: 'wordmark', hidden: true, 'aria-label': 'Amigo Netanya' },
    'AMIGO', h('span', { class: 'divider', 'aria-hidden': 'true' }, '|'), 'NETANYA');
  const fallback = () => { img.hidden = true; word.hidden = false; };
  img.addEventListener('error', fallback);
  if (img.complete && img.naturalWidth === 0 && img.src) queueMicrotask(() => { if (!img.naturalWidth) fallback(); });
  return h('a', { class: 'brand', href: '#/dashboard' }, img, h('span', { class: 'brand-text' }, word,
    withSub && h('span', { class: 'brand-sub' }, 'Knowledge Management')));
}

/* =========================================================================================== auth & shell */

let unauthorizedShown = false;
function handleUnauthorized(detail) {
  if (unauthorizedShown) return;
  unauthorizedShown = true;
  state.token = null; state.me = null;
  store.clear();
  stopTimers();
  renderLogin(detail && detail !== 'authentication required' ? `Signed out: ${detail}` : 'Your session has ended. Please sign in again.');
}

function stopTimers() {
  if (state.countsTimer) clearInterval(state.countsTimer);
  state.countsTimer = null;
  runCleanups();
}

function renderLogin(message) {
  const user = h('input', { type: 'text', id: 'login-user', autocomplete: 'username', required: true, autocapitalize: 'none', spellcheck: 'false' });
  const pass = h('input', { type: 'password', id: 'login-pass', autocomplete: 'current-password', required: true });
  const submit = btn('Sign in', { variant: 'primary', type: 'submit' });
  const msg = h('div', { role: 'alert' }, message && h('div', { class: 'notice warn' }, message));
  const form = h('form', { class: 'card login-card', 'aria-labelledby': 'login-title' },
    brand(false),
    h('p', { class: 'tagline' }, h('span', null, 'Your friend in your new city'), h('span', { lang: 'he', dir: 'rtl' }, 'החבר שלך בעיר החדשה')),
    h('h1', { id: 'login-title' }, 'Knowledge Management'),
    msg, field('Username', user), field('Password', pass), submit);
  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    msg.replaceChildren();
    const res = await withBusy(submit, async () => {
      try {
        return await api.post('/api/auth/login', { username: user.value.trim(), password: pass.value });
      } catch (e) {
        msg.replaceChildren(h('div', { class: 'notice danger' }, e.detail || 'Sign-in failed'));
        return undefined;
      }
    });
    if (!res) return;
    state.token = res.token;
    store.set(res.token);
    pass.value = '';
    await boot();
  });
  $('#app').replaceChildren(h('div', { class: 'login-wrap' }, form));
  user.focus();
}

async function boot() {
  if (!state.token) { renderLogin(); return; }
  try {
    state.me = await api.get('/api/auth/me');
  } catch (e) {
    if (e.status !== 401) renderLogin(e.detail || 'Could not reach the server.');
    return;
  }
  unauthorizedShown = false;
  try { state.meta = await api.get('/api/admin/meta'); } catch { state.meta = null; }
  renderShell();
  refreshCounts();
  state.countsTimer = setInterval(() => { if (document.visibilityState === 'visible') refreshCounts(); }, 60000);
  if (!location.hash || location.hash === '#' || location.hash === '#/') history.replaceState(null, '', '#/dashboard');
  render();
}

function logout() {
  state.token = null; state.me = null;
  store.clear();
  stopTimers();
  renderLogin('You have been signed out.');
}

const NAV = [
  { section: 'Overview' },
  { id: 'dashboard', label: 'Dashboard', perm: 'dashboard.read' },
  { section: 'Knowledge' },
  { id: 'sources', label: 'Sources', perm: 'sources.read' },
  { id: 'documents', label: 'Documents', perm: 'sources.read' },
  { id: 'approvals', label: 'Approvals', perm: 'sources.read', badge: (c) => c.pending_approvals && c.pending_approvals.total, tone: 'warn' },
  { id: 'conflicts', label: 'Conflicts', perm: 'sources.read', badge: (c) => c.open_conflicts },
  { id: 'rules', label: 'Eligibility rules', perm: 'sources.read' },
  { id: 'gaps', label: 'Knowledge gaps', perm: 'dashboard.read' },
  { id: 'knowledge-health', label: 'Knowledge health', perm: 'dashboard.read' },
  { id: 'translations', label: 'Translations', perm: 'sources.read', tone: 'warn',
    badge: (c) => (c.stale_translations || 0) + ((c.pending_approvals && c.pending_approvals.translation_update) || 0) },
  { section: 'Assistant', any: ['dashboard.read'] },
  { id: 'assistant/categories', label: 'Categories & translations', perm: 'dashboard.read' },
  { id: 'assistant/welcome', label: "Mayor's welcome", perm: 'dashboard.read' },
  { id: 'assistant/voice', label: 'Voice sessions', perm: 'dashboard.read' },
  { id: 'assistant/graph', label: 'Knowledge graph', perm: 'dashboard.read' },
  { id: 'assistant/rights', label: 'Rights providers', perm: 'dashboard.read' },
  { id: 'assistant/reviewed', label: 'Reviewed answers', perm: 'dashboard.read' },
  { section: 'Operations' },
  { id: 'monitoring', label: 'Monitoring', perm: 'sources.read', badge: (c) => c.open_errors },
  { id: 'test', label: 'Test lab', perm: 'test.answer' },
  { id: 'kiosks', label: 'Kiosks', perm: 'kiosks.read' },
  { section: 'Administration', any: ['audit.read', 'users.manage', 'collections.manage', 'clients.manage'] },
  { id: 'conversations', label: 'Conversations', perm: 'audit.read' },
  { id: 'audit', label: 'Audit log', perm: 'audit.read' },
  { id: 'settings', label: 'Settings', anyPerm: ['users.manage', 'collections.manage', 'clients.manage'] },
];

function renderShell() {
  const sidebar = h('nav', { class: 'sidebar', id: 'sidebar', 'aria-label': 'Main navigation' });
  const toggle = btn('☰ Menu', { variant: 'ghost', class: 'btn ghost menu-toggle', 'aria-expanded': 'false', 'aria-controls': 'sidebar' });
  toggle.addEventListener('click', () => {
    const open = sidebar.classList.toggle('open');
    toggle.setAttribute('aria-expanded', String(open));
  });
  const ul = h('ul', { class: 'nav' });
  for (const item of NAV) {
    if (item.section) {
      if (item.any && !item.any.some(can)) continue;
      ul.append(h('li', { class: 'nav-section', 'aria-hidden': 'true' }, item.section));
      continue;
    }
    if (item.perm && !can(item.perm)) continue;
    if (item.anyPerm && !item.anyPerm.some(can)) continue;
    ul.append(h('li', null, h('a', { href: `#/${item.id}`, dataset: { nav: item.id } }, item.label,
      item.badge && h('span', { class: ['badge', item.tone], dataset: { badge: item.id }, hidden: true }))));
  }
  sidebar.append(ul);
  sidebar.addEventListener('click', (ev) => {
    if (ev.target.closest('a')) { sidebar.classList.remove('open'); toggle.setAttribute('aria-expanded', 'false'); }
  });
  const me = state.me;
  $('#app').replaceChildren(
    h('header', { class: 'app-header' }, toggle, brand(), h('span', { class: 'spacer' }),
      h('div', { class: 'user-box' }, h('span', { class: 'who', title: me.username }, me.username), chip(me.role, 'outline'),
        btn('Sign out', { small: true, onClick: logout }))),
    h('div', { class: 'layout' }, sidebar, h('main', { id: 'main', tabindex: '-1' })));
}

async function refreshCounts() {
  if (!can('dashboard.read')) return;
  try { state.counts = await api.get('/api/admin/dashboard'); updateBadges(); } catch { /* badges are best effort */ }
}
function updateBadges() {
  const c = state.counts;
  if (!c) return;
  for (const item of NAV) {
    if (!item.badge) continue;
    const el = document.querySelector(`[data-badge="${item.id}"]`);
    if (!el) continue;
    const n = item.badge(c) || 0;
    el.textContent = String(n);
    el.hidden = !n;
    el.setAttribute('aria-label', `${n} open`);
  }
}

/* =========================================================================================== router */

let cleanups = [];
const onLeave = (fn) => cleanups.push(fn);
function runCleanups() { cleanups.splice(0).forEach((f) => { try { f(); } catch { /* ignore */ } }); }

const ROUTES = [
  { re: /^\/dashboard$/, nav: 'dashboard', perm: 'dashboard.read', render: (r) => screenDashboard(r) },
  { re: /^\/sources$/, nav: 'sources', perm: 'sources.read', render: (r, m, q) => screenSources(r, q) },
  { re: /^\/sources\/new$/, nav: 'sources', perm: 'sources.write', render: (r) => screenSourceEditor(r, null) },
  { re: /^\/sources\/(\d+)\/edit$/, nav: 'sources', perm: 'sources.write', render: (r, m) => screenSourceEditor(r, m[1]) },
  { re: /^\/sources\/(\d+)$/, nav: 'sources', perm: 'sources.read', render: (r, m, q) => screenSourceDetail(r, m[1], q) },
  { re: /^\/documents$/, nav: 'documents', perm: 'sources.read', render: (r, m, q) => screenDocuments(r, q) },
  { re: /^\/documents\/(\d+)$/, nav: 'documents', perm: 'content.preview', render: (r, m) => screenDocument(r, m[1]) },
  { re: /^\/approvals$/, nav: 'approvals', perm: 'sources.read', render: (r, m, q) => screenApprovals(r, q) },
  { re: /^\/conflicts$/, nav: 'conflicts', perm: 'sources.read', render: (r, m, q) => screenConflicts(r, q) },
  { re: /^\/rules$/, nav: 'rules', perm: 'sources.read', render: (r, m, q) => screenRules(r, q) },
  { re: /^\/monitoring$/, nav: 'monitoring', perm: 'sources.read', render: (r, m, q) => screenMonitoring(r, q) },
  { re: /^\/test$/, nav: 'test', perm: 'test.answer', render: (r, m, q) => screenTestLab(r, q) },
  { re: /^\/gaps$/, nav: 'gaps', perm: 'dashboard.read', render: (r, m, q) => screenGaps(r, q) },
  { re: /^\/knowledge-health$/, nav: 'knowledge-health', perm: 'dashboard.read', render: (r, m, q) => screenKnowledgeHealth(r, q) },
  { re: /^\/translations$/, nav: 'translations', perm: 'sources.read', render: (r) => screenTranslations(r) },
  { re: /^\/assistant\/categories$/, nav: 'assistant/categories', perm: 'dashboard.read', render: (r, m, q) => screenCategories(r, q) },
  { re: /^\/assistant\/welcome$/, nav: 'assistant/welcome', perm: 'dashboard.read', render: (r) => screenWelcome(r) },
  { re: /^\/assistant\/voice$/, nav: 'assistant/voice', perm: 'dashboard.read', render: (r) => screenVoiceSessions(r) },
  { re: /^\/assistant\/graph$/, nav: 'assistant/graph', perm: 'dashboard.read', render: (r) => screenKnowledgeGraph(r) },
  { re: /^\/assistant\/rights$/, nav: 'assistant/rights', perm: 'dashboard.read', render: (r, m, q) => screenRightsProviders(r, q) },
  { re: /^\/assistant\/reviewed$/, nav: 'assistant/reviewed', perm: 'dashboard.read', render: (r, m, q) => screenReviewedAnswers(r, q) },
  { re: /^\/kiosks$/, nav: 'kiosks', perm: 'kiosks.read', render: (r) => screenKiosks(r) },
  { re: /^\/kiosks\/enrollments$/, nav: 'kiosks', perm: 'kiosks.manage', render: (r) => screenKioskEnrollments(r) },
  { re: /^\/kiosks\/releases$/, nav: 'kiosks', perm: 'kiosks.read', render: (r) => screenKioskReleases(r) },
  { re: /^\/kiosks\/(k-[0-9a-f]+)$/, nav: 'kiosks', perm: 'kiosks.read', render: (r, m) => screenKioskDetail(r, m[1]) },
  { re: /^\/conversations$/, nav: 'conversations', perm: 'audit.read', render: (r, m, q) => screenConversations(r, q) },
  { re: /^\/audit$/, nav: 'audit', perm: 'audit.read', render: (r, m, q) => screenAudit(r, q) },
  { re: /^\/settings$/, nav: 'settings', anyPerm: ['users.manage', 'collections.manage', 'clients.manage'], render: (r, m, q) => screenSettings(r, q) },
];

function parseHash() {
  const raw = location.hash.replace(/^#/, '') || '/dashboard';
  const i = raw.indexOf('?');
  const path = i < 0 ? raw : raw.slice(0, i);
  const query = Object.fromEntries(new URLSearchParams(i < 0 ? '' : raw.slice(i + 1)));
  return { path: path.replace(/\/+$/, '') || '/dashboard', query };
}
function hashFor(path, query) {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(query || {})) if (v !== undefined && v !== null && v !== '' && v !== false) qs.set(k, String(v));
  const s = qs.toString();
  return `#${path}${s ? `?${s}` : ''}`;
}
const navigate = (path, query) => { location.hash = hashFor(path, query); };
/** Update the query part of the URL without re-rendering (filters, tabs). */
function replaceQuery(patch) {
  const { path, query } = parseHash();
  history.replaceState(null, '', hashFor(path, { ...query, ...patch }));
}

let firstRender = true;
async function render() {
  if (!state.me) return;
  runCleanups();
  const main = $('#main');
  if (!main) return;
  const { path, query } = parseHash();
  const route = ROUTES.find((r) => r.re.test(path));
  document.querySelectorAll('[data-nav]').forEach((a) => {
    if (route && a.dataset.nav === route.nav) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  });
  const root = h('div');
  main.replaceChildren(root);
  if (!firstRender) { main.focus({ preventScroll: true }); window.scrollTo(0, 0); }
  firstRender = false;
  if (!route) { root.append(pageHead('Page not found'), emptyState('Nothing here', 'Use the navigation to continue.')); return; }
  if ((route.perm && !can(route.perm)) || (route.anyPerm && !route.anyPerm.some(can))) {
    root.append(pageHead('Not permitted'), emptyState('Your role does not include this screen.', `Signed in as ${state.me.role}.`));
    return;
  }
  root.append(loading());
  try {
    const sub = h('div');
    await route.render(sub, path.match(route.re), query);
    if (root.isConnected) root.replaceChildren(sub);
  } catch (e) {
    if (e && e.status === 401) return;
    root.replaceChildren(errorBox(e));
  }
}
window.addEventListener('hashchange', render);

/* =========================================================================================== shared loaders */

async function getSources(force = false) {
  if (!state.sources || force) state.sources = await api.get('/api/admin/sources');
  return state.sources;
}
const collections = () => (state.meta && state.meta.collections) || [];

/* =========================================================================================== 1. dashboard */

function tile(label, value, sub, href, tone) {
  const inner = [h('div', { class: 'label' }, label), h('div', { class: 'value' }, fmtNum(value)), sub && h('div', { class: 'sub' }, sub)];
  return href ? h('a', { class: ['tile', tone], href }, inner) : h('div', { class: ['tile', tone] }, inner);
}

async function screenDashboard(root) {
  const d = await api.get('/api/admin/dashboard');
  state.counts = d; updateBadges();
  const pend = d.pending_approvals || {};
  const pendSub = Object.entries(pend).filter(([k, v]) => k !== 'total' && v).map(([k, v]) => `${v} ${humanize(k)}`).join(' · ');
  const rules = d.rules || {};
  root.append(pageHead('Dashboard', 'Knowledge sources, coverage and synchronization at a glance.',
    can('sources.write') && linkBtn('#/sources/new', 'Add source', 'primary')));
  root.append(h('div', { class: 'tiles' },
    tile('Total sources', d.sources.total, null, '#/sources'),
    tile('Active sources', d.sources.active, null, '#/sources?enabled=true'),
    tile('Inactive sources', d.sources.inactive, null, '#/sources?enabled=false', d.sources.inactive ? 'warn' : null),
    tile('Indexed documents', d.indexed_documents, null, '#/documents?status=active', 'info'),
    tile('Pending approvals', pend.total || 0, pendSub || null, '#/approvals', pend.total ? 'warn' : null),
    tile('Open conflicts', d.open_conflicts, null, '#/conflicts', d.open_conflicts ? 'danger' : null),
    tile('Failed syncs (7 days)', d.sync.failed_last_7_days, `${d.sync.sources_failing} source(s) failing now`, '#/monitoring?tab=jobs&status=failed', d.sync.failed_last_7_days ? 'danger' : null),
    tile('Expired documents', d.expired_documents, `${d.expiring_30_days} expiring within 30 days`, '#/documents?status=expired', d.expired_documents || d.expiring_30_days ? 'warn' : null),
    tile('Open errors', d.open_errors, null, '#/monitoring', d.open_errors ? 'danger' : null),
    tile('Stale translations', d.stale_translations, null, '#/translations', d.stale_translations ? 'warn' : null),
    tile('Knowledge gaps', d.knowledge_gaps.open, 'unanswered questions', '#/gaps', 'info'),
    tile('Failed questions (7 days)', d.knowledge_gaps.failed_7_days || 0, `${d.knowledge_gaps.live_lookup_7_days || 0} answered only by a live lookup of an official site`, '#/gaps', d.knowledge_gaps.failed_7_days ? 'danger' : null),
    tile('Outdated sources', d.outdated_sources || 0, 'not synced within two sync intervals', '#/knowledge-health?state=attention', d.outdated_sources ? 'warn' : null),
    tile('Active rules', rules.active || 0, `${rules.pending_approval || 0} pending · ${rules.needs_revalidation || 0} to revalidate`, '#/rules', rules.needs_revalidation ? 'warn' : null)));

  // coverage
  const byLang = d.coverage.by_language || {};
  const langEntries = Object.entries(languages()).map(([c, n]) => ({ label: `${n} (${c})`, value: byLang[c] || 0, flagEmpty: true }));
  for (const [c, v] of Object.entries(byLang)) if (!languages()[c]) langEntries.push({ label: c === 'unknown' ? 'Undetected' : c, value: v });
  const cats = Object.entries(d.coverage.by_category || {}).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({ label: k, value: v }));
  const byAuth = d.coverage.by_authority || {};
  const authEntries = Object.keys(authorityLevels()).map((n) => ({ label: `${n} · ${authorityLabel(n)}`, value: byAuth[n] || 0, title: authorityLabel(n) }));
  const missing = d.coverage.languages_without_content || [];
  root.append(h('div', { class: 'grid' },
    card({ title: 'Coverage by language' },
      missing.length ? h('div', { class: 'notice warn' }, `No active content in: ${missing.map(langName).join(', ')}.`) : null,
      barList(langEntries)),
    card({ title: 'Coverage by category' }, cats.length ? barList(cats, { tone: 'sea' }) : emptyState('No categories yet', 'Assign categories to sources to see coverage.')),
    card({ title: 'Coverage by authority level' }, barList(authEntries, { tone: 'sun' }))));

  // sync & gaps & health
  const jobs = d.sync.jobs || {};
  const health = h('div', null, loading('Checking services…'));
  const khealth = h('div', null, loading('Checking sources…'));
  root.append(h('div', { class: 'grid' },
    card({ title: 'Synchronization' },
      kv([['Last sync', timeEl(d.sync.last, 'never')], ['Next sync', timeEl(d.sync.next, 'none scheduled')],
        ['Jobs', `${jobs.queued || 0} queued · ${jobs.running || 0} running`],
        ['Failing sources', String(d.sync.sources_failing)]]),
      h('h3', { style: { marginTop: '1rem' } }, 'Upcoming'),
      table([
        { label: 'Source', render: (s) => link(`#/sources/${s.id}`, s.name, { dir: 'auto' }) },
        { label: 'Next', render: (s) => timeEl(s.next_sync_at) },
        { label: 'Last', render: (s) => h('span', { class: 'row' }, statusChip(s.last_sync_status), timeEl(s.last_sync_at, 'never')) },
      ], d.sync.upcoming, { empty: 'No scheduled syncs' })),
    card({ title: 'Top knowledge gaps', actions: link('#/gaps', 'All gaps') },
      d.knowledge_gaps.top.length ? h('ul', { class: 'list' }, d.knowledge_gaps.top.map((g) => h('li', null,
        auto(g.question, 'div', 'item-title'),
        h('div', { class: 'row small muted' }, langChip(g.language), `${g.occurrences}× asked`, '·', timeEl(g.last_seen)))))
        : emptyState('No open gaps', 'Every recent question found knowledge.')),
    card({ title: 'Knowledge health', actions: link('#/knowledge-health', 'Details') }, khealth),
    card({ title: 'System health' }, health)));

  api.get('/api/admin/knowledge/health').then((rows) => {
    khealth.replaceChildren(knowledgeStateSummary(rows, (st) => hashFor('/knowledge-health', { state: st })));
  }).catch((e) => khealth.replaceChildren(errorBox(e)));

  api.get('/api/admin/health').then((x) => {
    const st = (v) => (v === 'ok' || v === true ? chip('ok', 'ok') : v === 'disabled' ? chip('disabled', 'outline')
      : h('span', null, chip('problem', 'danger'), ' ', h('span', { class: 'small' }, String(v))));
    health.replaceChildren(kv([
      ['Database', st(x.database)], ['Encryption at rest', x.encryption ? chip('available', 'ok') : chip('not configured', 'warn')],
      ['Antivirus', x.antivirus], ['Last job finished', timeEl(x.last_job_finished, 'never')]]));
  }).catch((e) => health.replaceChildren(errorBox(e)));
}

/* =========================================================================================== 2. sources */

function docSummary(docs) {
  const total = sum(docs);
  return h('span', { class: 'small', title: Object.entries(docs || {}).map(([k, v]) => `${humanize(k)}: ${v}`).join('\n') || 'no documents' },
    `${fmtNum((docs || {}).active || 0)} active`, (docs || {}).pending_review ? [' · ', chip(`${docs.pending_review} pending`, 'warn')] : null,
    h('span', { class: 'muted' }, ` / ${fmtNum(total)}`));
}
function sourceStateChips(s) {
  return h('span', { class: 'chips' }, statusChip(s.removed_at ? 'removed' : s.status),
    !s.removed_at && (s.enabled ? null : chip('disabled', 'outline')), s.confidential && chip('confidential', 'info'));
}

async function screenSources(root, query) {
  const typeSel = select([['', 'All types'], ...Object.entries(SOURCE_TYPES)], query.type || '');
  const enabledSel = select([['', 'Enabled and disabled'], ['true', 'Enabled only'], ['false', 'Disabled only']], query.enabled || '');
  const search = h('input', { type: 'search', placeholder: 'Search by name…', value: query.q || '' });
  const removed = checkbox('Include removed', query.removed === '1');
  const results = h('div');
  root.append(pageHead('Sources', 'Every place knowledge comes from: websites, APIs, open data, files and manual entries.',
    can('sources.write') && linkBtn('#/sources/new', 'Add source', 'primary')),
  card(null, h('div', { class: 'filters' }, field('Type', typeSel), field('Enabled', enabledSel),
    h('div', { class: 'grow' }, field('Search', search)), h('div', { class: 'field inline' }, removed.el)), results));

  async function load() {
    const q = { type: typeSel.value, enabled: enabledSel.value, q: search.value.trim(), removed: removed.input.checked ? '1' : '' };
    replaceQuery(q);
    results.replaceChildren(loading());
    try {
      const list = await api.get('/api/admin/sources', { type: q.type, enabled: q.enabled, q: q.q, include_removed: removed.input.checked || undefined });
      results.replaceChildren(table([
        { label: 'Name', cls: 'wrap', render: (s) => [link(`#/sources/${s.id}`, s.name, { class: 'cell-title', dir: 'auto' }),
          s.description && h('div', { class: 'small muted', dir: 'auto' }, s.description.length > 140 ? `${s.description.slice(0, 140)}…` : s.description)] },
        { label: 'Type', render: (s) => chip(humanize(s.type), 'outline') },
        { label: 'Status', render: sourceStateChips },
        { label: 'Authority', render: (s) => authorityChip(s.authority_level) },
        { label: 'Collection', render: (s) => h('span', { class: 'chips' }, s.collection, s.collection_visibility === 'restricted' && chip('restricted', 'warn')) },
        { label: 'Last sync', cls: 'nowrap', render: (s) => h('span', { class: 'chips' }, statusChip(s.last_sync_status), timeEl(s.last_sync_at, 'never')) },
        { label: 'Documents', cls: 'nowrap', render: (s) => docSummary(s.documents) },
        { label: 'Errors', cls: 'num', render: (s) => (s.open_errors ? h('span', { class: 'badge' }, String(s.open_errors)) : '0') },
      ], list, { empty: 'No sources match', emptyText: can('sources.write') ? 'Add a source to start building the knowledge base.' : undefined, caption: 'Knowledge sources' }));
    } catch (e) { results.replaceChildren(errorBox(e)); }
  }
  typeSel.addEventListener('change', load);
  enabledSel.addEventListener('change', load);
  removed.input.addEventListener('change', load);
  search.addEventListener('input', debounce(load, 350));
  await load();
}

/* =========================================================================================== 3. source editor */

/** Type-specific configuration forms. Each returns {el, read()} where read() builds the config dict. */
const CONFIG_FORMS = {
  url(cfg) {
    const urls = h('textarea', { class: 'code', rows: '5', dir: 'ltr', required: true }, (cfg.urls || []).join('\n'));
    return { el: field('URLs (one per line)', urls, 'Each page is fetched and extracted as one document.'), read: () => ({ urls: lines(urls.value) }) };
  },
  website_section(cfg) {
    const start = h('input', { type: 'url', dir: 'ltr', required: true, value: cfg.start_url || '', placeholder: 'https://www.netanya.muni.il/services/' });
    const depth = h('input', { type: 'number', min: '0', max: '10', value: cfg.max_depth ?? 2 });
    const pages = h('input', { type: 'number', min: '1', value: cfg.max_pages ?? 200 });
    const prefix = h('input', { type: 'text', dir: 'ltr', value: cfg.path_prefix || '', placeholder: '/services/' });
    const inc = h('textarea', { class: 'code', rows: '3', dir: 'ltr' }, (cfg.include_patterns || []).join('\n'));
    const exc = h('textarea', { class: 'code', rows: '3', dir: 'ltr' }, (cfg.exclude_patterns || []).join('\n'));
    const follow = checkbox('Follow linked documents (PDF, Word, Excel)', cfg.follow_documents ?? true);
    const robots = checkbox('Respect robots.txt', cfg.respect_robots ?? true);
    return {
      el: h('div', null, field('Start URL', start),
        h('div', { class: 'fields' }, field('Max depth', depth, '0 = start page only (max 10)'), field('Max pages', pages),
          field('Path prefix', prefix, "Only crawl URLs under this path. Empty = the start URL's directory.")),
        h('div', { class: 'fields' }, field('Include patterns (regex, one per line)', inc), field('Exclude patterns (regex, one per line)', exc)),
        h('div', { class: 'checks' }, follow.el, robots.el)),
      read: () => ({ start_url: start.value.trim(), max_depth: intOrUndef(depth.value), max_pages: intOrUndef(pages.value),
        path_prefix: prefix.value.trim() || undefined, include_patterns: lines(inc.value), exclude_patterns: lines(exc.value),
        follow_documents: follow.input.checked, respect_robots: robots.input.checked }),
    };
  },
  rest_api(cfg) {
    const pag = cfg.pagination || {};
    const t = (v, ph) => h('input', { type: 'text', dir: 'ltr', value: v ?? '', placeholder: ph || '' });
    const n = (v) => h('input', { type: 'number', min: '0', value: v ?? '' });
    const f = {
      url: h('input', { type: 'url', dir: 'ltr', required: true, value: cfg.url || '' }),
      records_path: t(cfg.records_path, 'data.items'), id_field: t(cfg.id_field, 'id'), title_field: t(cfg.title_field, 'title'),
      text_fields: t((cfg.text_fields || []).join(', '), 'description, body'), url_template: t(cfg.url_template, 'https://example.gov.il/item/{id}'),
      date_field: t(cfg.date_field, 'updated_at'),
      params: h('textarea', { class: 'code', rows: '3', dir: 'ltr' }, cfg.params && Object.keys(cfg.params).length ? JSON.stringify(cfg.params, null, 2) : ''),
      ptype: select(['none', 'page', 'offset', 'cursor'], pag.type || 'none'), pparam: t(pag.param, 'page / offset / cursor'),
      psize: n(pag.size), psize_param: t(pag.size_param, 'per_page'), pmax: n(pag.max_pages), pcursor: t(pag.cursor_path, 'next'), pstart: n(pag.start),
    };
    return {
      el: h('div', null, field('Endpoint URL', f.url),
        h('div', { class: 'fields' }, field('Records path', f.records_path, 'Dot path to the list of records; empty = whole response.'),
          field('ID field', f.id_field), field('Title field', f.title_field), field('Text fields (comma separated)', f.text_fields, 'Empty = all fields.'),
          field('URL template', f.url_template, 'Link for each record, e.g. …/{id}'), field('Date field', f.date_field, 'Used as the effective date.')),
        field('Query parameters (JSON object)', f.params),
        h('fieldset', null, h('legend', null, 'Pagination'), h('div', { class: 'fields' }, field('Type', f.ptype), field('Page/offset/cursor parameter', f.pparam),
          field('Page size', f.psize), field('Page size parameter', f.psize_param), field('Max pages', f.pmax, 'Default 50'),
          field('Cursor path', f.pcursor, 'For cursor pagination'), field('First page number', f.pstart, 'For page pagination; default 1')))),
      read: () => {
        const params = readJson(f.params.value, 'Query parameters');
        if (params !== null && (typeof params !== 'object' || Array.isArray(params))) throw new ApiError(0, 'Query parameters must be a JSON object');
        const pagination = { type: f.ptype.value };
        if (f.pparam.value.trim()) pagination.param = f.pparam.value.trim();
        if (f.psize.value) pagination.size = parseInt(f.psize.value, 10);
        if (f.psize_param.value.trim()) pagination.size_param = f.psize_param.value.trim();
        if (f.pmax.value) pagination.max_pages = parseInt(f.pmax.value, 10);
        if (f.pcursor.value.trim()) pagination.cursor_path = f.pcursor.value.trim();
        if (f.pstart.value) pagination.start = parseInt(f.pstart.value, 10);
        const out = { url: f.url.value.trim(), params: params || {}, text_fields: commaList(f.text_fields.value), pagination };
        for (const k of ['records_path', 'id_field', 'title_field', 'url_template', 'date_field']) if (f[k].value.trim()) out[k] = f[k].value.trim();
        return out;
      },
    };
  },
  open_data(cfg) {
    const portal = h('input', { type: 'url', dir: 'ltr', required: true, value: cfg.portal_url || 'https://data.gov.il' });
    const ids = h('textarea', { class: 'code', rows: '4', dir: 'ltr' }, (cfg.dataset_ids || []).join('\n'));
    const org = h('input', { type: 'text', dir: 'ltr', value: cfg.organization || '' });
    const chosen = cfg.formats || ['csv', 'xlsx', 'json', 'pdf'];
    const fmts = ['csv', 'xlsx', 'xls', 'json', 'pdf', 'docx', 'txt'].map((x) => checkbox(x.toUpperCase(), chosen.includes(x), { value: x }));
    const max = h('input', { type: 'number', min: '1', value: cfg.max_resources ?? 50 });
    return {
      el: h('div', null, field('Portal URL', portal, 'CKAN portal, e.g. https://data.gov.il'),
        h('div', { class: 'fields' }, field('Dataset IDs (one per line)', ids), field('Organization', org, 'All datasets of this organization. Give dataset IDs and/or an organization.')),
        h('fieldset', null, h('legend', null, 'Resource formats'), h('div', { class: 'checks' }, fmts.map((c) => c.el))),
        field('Max resources', max)),
      read: () => ({ portal_url: portal.value.trim(), dataset_ids: lines(ids.value), organization: org.value.trim(),
        formats: fmts.filter((c) => c.input.checked).map((c) => c.input.value), max_resources: intOrUndef(max.value) }),
    };
  },
  manual(cfg) {
    const box = h('div');
    const entries = [];
    function addEntry(e = {}) {
      const rec = { id: e.id,
        title: h('input', { type: 'text', dir: 'auto', required: true, value: e.title || '' }),
        text: h('textarea', { dir: 'auto', rows: '6', required: true }, e.text || ''),
        language: select(langOptions('Detect automatically'), e.language || ''),
        date: h('input', { type: 'date', value: e.effective_date || '' }) };
      const fs = h('fieldset', null, h('legend', null, 'Entry'),
        field('Title', rec.title), field('Text', rec.text),
        h('div', { class: 'fields' }, field('Language', rec.language), field('Effective date', rec.date)),
        h('div', { class: 'row end' }, btn('Remove entry', { variant: 'danger', small: true, onClick: () => { entries.splice(entries.indexOf(rec), 1); fs.remove(); } })));
      rec.el = fs;
      entries.push(rec);
      box.append(fs);
      return rec;
    }
    (cfg.entries || []).forEach(addEntry);
    if (!entries.length) addEntry();
    return {
      el: h('div', null, box, btn('+ Add entry', { onClick: () => addEntry().title.focus() })),
      read: () => ({ entries: entries.map((r) => {
        const o = { title: r.title.value.trim(), text: r.text.value };
        if (r.id) o.id = r.id;
        if (r.language.value) o.language = r.language.value;
        if (r.date.value) o.effective_date = r.date.value;
        return o;
      }) }),
    };
  },
  files(cfg) {
    const rows = checkbox('Treat spreadsheet rows as separate records', !!cfg.rows_as_records);
    return { el: h('div', null, h('p', { class: 'muted' }, 'Upload PDF, Word, Excel, CSV or TXT files from the source page after saving. Every file is scanned before it is stored.'), rows.el),
      read: () => ({ rows_as_records: rows.input.checked }) };
  },
  internal_documents(cfg) {
    const urls = h('textarea', { class: 'code', rows: '4', dir: 'ltr' }, (cfg.urls || []).join('\n'));
    const rows = checkbox('Treat spreadsheet rows as separate records', !!cfg.rows_as_records);
    return { el: h('div', null, field('Internal URLs (optional, one per line)', urls, 'Pages on the municipal intranet. Files can also be uploaded after saving.'), rows.el),
      read: () => { const o = { rows_as_records: rows.input.checked }; const u = lines(urls.value); if (u.length) o.urls = u; return o; } };
  },
};

function previewItem(it) {
  if (!it.ok) {
    return card({ cls: 'danger', title: it.target || 'Item failed', level: 'h3' }, h('div', { class: 'notice danger' }, `${it.stage ? `${it.stage}: ` : ''}${it.error}`));
  }
  const mix = Object.entries(it.languages || {});
  return card({ title: it.title || '(untitled)', level: 'h3' },
    kv([it.url && ['URL', extLink(it.url)], ['External ID', h('code', null, it.external_id || '—')],
      ['Detected language', it.language ? `${langName(it.language)} (${it.language})` : chip('not detected', 'warn')],
      mix.length > 1 && ['Language mix', h('span', { class: 'chips' }, mix.map(([l, s]) => chip(`${l} ${Math.round(s * 100)}%`, 'outline')))],
      ['Characters', `${fmtNum(it.chars)}${it.truncated ? ' (preview truncated to 6,000)' : ''}`]]),
    findingsList(it.injection_findings),
    h('h4', null, 'Extracted text'), userText(it.text),
    it.tables && it.tables.length ? [h('h4', null, `Tables (${it.tables.length})`), it.tables.map(tableData)] : null,
    it.eligibility_candidates && it.eligibility_candidates.length ? [h('h4', null, 'Eligibility rule candidates'),
      h('ul', null, it.eligibility_candidates.map((s) => h('li', { dir: 'auto' }, s)))] : null,
    it.meta && Object.keys(it.meta).length ? jsonDetails(it.meta, 'Extraction metadata') : null);
}
/** Render an extracted table (list of rows, or {rows}/{header,rows}) as text cells. */
function tableData(t) {
  let rows = Array.isArray(t) ? t : (t && (t.rows || t.data)) || [];
  if (t && t.header && Array.isArray(t.header)) rows = [t.header, ...rows];
  if (!rows.length || !Array.isArray(rows[0])) return jsonDetails(t, 'Table');
  const [head, ...body] = rows.slice(0, 30);
  return h('div', { class: 'table-wrap', style: { marginBottom: '.5rem' } }, h('table', null,
    h('thead', null, h('tr', null, head.map((c) => h('th', { dir: 'auto' }, String(c ?? ''))))),
    h('tbody', null, body.map((r) => h('tr', null, r.map((c) => h('td', { dir: 'auto' }, String(c ?? ''))))))));
}

async function screenSourceEditor(root, id) {
  const editing = id != null;
  const src = editing ? await api.get(`/api/admin/sources/${id}`) : null;
  if (src && src.removed_at) { root.append(pageHead('Source removed'), emptyState('A removed source cannot be edited.')); return; }
  const s = src || { type: 'url', config: {}, collection: 'public', categories: [], languages: [], authority_level: 6, jurisdiction: 'municipal',
    approval_policy: 'significant', sync_interval_minutes: 1440, enabled: true };
  const types = (state.meta && state.meta.source_types) || Object.keys(SOURCE_TYPES);

  const name = h('input', { type: 'text', dir: 'auto', required: true, minlength: '2', maxlength: '300', value: s.name || '' });
  const description = h('textarea', { dir: 'auto', rows: '2' }, s.description || '');
  const type = select(types.map((t) => [t, SOURCE_TYPES[t] || humanize(t)]), s.type, { disabled: editing });
  const colls = collections();
  const collection = select(colls.length ? colls.map((c) => [c.key, `${c.name} (${c.key})${c.visibility === 'restricted' ? ' — restricted' : ''}`]) : [[s.collection, s.collection]], s.collection);
  const categories = h('input', { type: 'text', dir: 'auto', value: (s.categories || []).join(', '), list: 'cat-list' });
  const catList = h('datalist', { id: 'cat-list' }, ((state.meta && state.meta.categories) || []).map((c) => h('option', { value: c })));
  const langs = langChecks(s.languages || []);
  const authority = select(Object.entries(authorityLevels()).map(([n, l]) => [n, `${n} — ${l}`]), String(s.authority_level));
  const jurisdiction = h('input', { type: 'text', dir: 'auto', value: s.jurisdiction || '' });
  const confidential = checkbox('Confidential — encrypt content at rest', !!s.confidential, { disabled: editing });
  const policyBox = h('div', { class: 'stack' }, Object.entries(POLICIES).map(([k, text]) => h('label', { class: 'field inline', style: { alignItems: 'flex-start', fontWeight: 400 } },
    h('input', { type: 'radio', name: 'policy', value: k, checked: s.approval_policy === k }), h('span', null, h('strong', null, k), ' — ', text))));
  const curInt = s.sync_interval_minutes ? String(s.sync_interval_minutes) : '';
  const preset = INTERVALS.some(([v]) => v === curInt) ? curInt : 'custom';
  const interval = select(INTERVALS, preset);
  const customMin = h('input', { type: 'number', min: '15', max: String(60 * 24 * 90), value: preset === 'custom' ? curInt : '', 'aria-label': 'Custom interval in minutes' });
  const customWrap = h('div', { hidden: preset !== 'custom' }, field('Minutes between syncs', customMin, 'Minimum 15.'));
  interval.addEventListener('change', () => { customWrap.hidden = interval.value !== 'custom'; });
  const validFrom = h('input', { type: 'date', value: s.valid_from || '' });
  const validUntil = h('input', { type: 'date', value: s.valid_until || '' });
  const secrets = h('textarea', { class: 'code', rows: '3', dir: 'ltr', autocomplete: 'off', spellcheck: 'false',
    placeholder: '{"headers": {"Authorization": "Bearer …"}}' });
  const clearSecrets = checkbox('Delete stored secrets', false);
  const enabled = checkbox('Enabled — start the first synchronization right away', s.enabled !== false);

  const cfgBox = h('div');
  let cfgForm;
  function renderConfig() {
    const t = type.value;
    cfgForm = (CONFIG_FORMS[t] || ((c) => ({ el: field('Configuration (JSON)', h('textarea', { class: 'code' }, JSON.stringify(c, null, 2))), read: () => c })))(t === s.type ? (s.config || {}) : {});
    cfgBox.replaceChildren(cfgForm.el);
    previewBtn.disabled = t === 'files';
    previewBtn.title = t === 'files' ? 'Upload files first, then preview them from the source page' : '';
    previewOut.replaceChildren();
  }
  type.addEventListener('change', renderConfig);

  const previewOut = h('div');
  const maxItems = select(['1', '2', '3', '5', '10'], '3', { 'aria-label': 'Items to preview' });
  const previewBtn = btn('Preview extraction', { onClick: () => withBusy(previewBtn, async () => {
    const config = readConfig();
    previewOut.replaceChildren(loading('Fetching and extracting… this may take a while'));
    try {
      const res = await api.post('/api/admin/sources/preview', { type: type.value, config, max_items: parseInt(maxItems.value, 10) });
      previewOut.replaceChildren(h('h3', null, `Preview — ${res.items.length} item(s). Nothing was stored.`),
        res.items.length ? res.items.map(previewItem) : emptyState('No items found', 'Check the configuration.'));
    } catch (e) { previewOut.replaceChildren(errorBox(e)); }
  }) });
  function readConfig() {
    const c = cfgForm.read();
    const orig = s.config || {};
    if (type.value === s.type && orig.headers && Object.keys(orig.headers).length && !c.headers) c.headers = orig.headers; // keep non-secret headers
    for (const k of Object.keys(c)) if (c[k] === undefined) delete c[k];
    return c;
  }
  renderConfig();

  const save = btn(editing ? 'Save changes' : 'Create source', { variant: 'primary', type: 'submit' });
  const form = h('form', { novalidate: false },
    card({ title: 'General' },
      field('Name', name), field('Description', description),
      h('div', { class: 'fields' }, field('Type', type, editing ? 'The type cannot be changed after creation.' : null), field('Collection', collection),
        field('Authority level', authority, 'Used to resolve conflicts: 1 is the most authoritative.'),
        field('Jurisdiction', jurisdiction, 'national, district or municipal:<name>')),
      field('Categories (comma separated)', categories, 'e.g. housing, education, health'), catList,
      h('fieldset', null, h('legend', null, 'Expected languages'), langs.el, h('p', { class: 'help small muted' }, 'Languages are detected per document; this documents what the source is expected to publish.')),
      h('div', { class: 'checks' }, confidential.el), editing && h('p', { class: 'small muted' }, 'Confidentiality is set at creation.')),
    card({ title: 'Approval policy' }, policyBox),
    card({ title: 'Synchronization and validity' },
      h('div', { class: 'fields' }, field('Sync interval', interval), customWrap),
      h('div', { class: 'fields' }, field('Valid from', validFrom), field('Valid until', validUntil, 'Documents expire after this date.')),
      !editing && type.value !== 'files' ? h('div', { class: 'checks' }, enabled.el) : null),
    card({ title: `${SOURCE_TYPES[type.value] ? 'Connection' : 'Configuration'}` }, cfgBox,
      h('div', { class: 'row' }, previewBtn, h('label', { class: 'small muted' }, 'Items: '), maxItems), previewOut),
    card({ title: 'Secrets (write-only)' },
      field('Secrets JSON', secrets, editing ? `Leave empty to keep the current secrets${src.has_secrets ? ' (secrets are stored)' : ' (none stored)'}. Values are encrypted and never shown again.` : 'API keys or auth headers, e.g. {"headers": {"X-Api-Key": "…"}}. Encrypted, never shown again.'),
      editing && src.has_secrets ? clearSecrets.el : null),
    h('div', { class: 'row end' }, linkBtn(editing ? `#/sources/${id}` : '#/sources', 'Cancel'), save));

  form.addEventListener('submit', (ev) => {
    ev.preventDefault();
    withBusy(save, async () => {
      if (!form.reportValidity()) return;
      const policy = (policyBox.querySelector('input[name="policy"]:checked') || {}).value || 'significant';
      let minutes = interval.value === 'custom' ? parseInt(customMin.value, 10) : (interval.value ? parseInt(interval.value, 10) : null);
      if (interval.value === 'custom' && !(minutes >= 15)) throw new ApiError(0, 'Custom interval must be at least 15 minutes');
      const payload = {
        name: name.value.trim(), description: description.value.trim(), collection: collection.value,
        categories: commaList(categories.value), languages: langs.read(), authority_level: parseInt(authority.value, 10),
        jurisdiction: jurisdiction.value.trim() || 'municipal', approval_policy: policy,
        valid_from: validFrom.value || null, valid_until: validUntil.value || null, config: readConfig(),
      };
      const sec = readJson(secrets.value, 'Secrets');
      if (sec !== null && (typeof sec !== 'object' || Array.isArray(sec))) throw new ApiError(0, 'Secrets must be a JSON object');
      if (!editing) {
        Object.assign(payload, { type: type.value, confidential: confidential.input.checked, sync_interval_minutes: minutes,
          enabled: type.value === 'files' ? true : enabled.input.checked });
        if (sec) payload.secrets = sec;
        const res = await api.post('/api/admin/sources', payload);
        state.sources = null;
        toast(res.type === 'files' || res.type === 'internal_documents' ? 'Source created. Upload files to add content.' : 'Source created.');
        navigate(`/sources/${res.id}`, res.type === 'files' ? { tab: 'files' } : undefined);
        return;
      }
      payload.sync_interval_minutes = minutes || 0;
      const patch = {};
      for (const [k, v] of Object.entries(payload)) {
        const before = k === 'sync_interval_minutes' ? (src[k] || 0) : src[k] ?? null;
        if (JSON.stringify(before) !== JSON.stringify(v)) patch[k] = v;
      }
      if (sec) patch.secrets = sec; else if (clearSecrets.input.checked) patch.secrets = {};
      if (!Object.keys(patch).length) { toast('No changes to save.', 'warn'); navigate(`/sources/${id}`); return; }
      await api.patch(`/api/admin/sources/${id}`, patch);
      state.sources = null;
      toast('Source updated.');
      navigate(`/sources/${id}`);
    });
  });
  root.append(pageHead(editing ? `Edit: ${src.name}` : 'Add source', editing ? null : 'Configure where knowledge comes from. Use "Preview extraction" to check the result before saving.',
    null, link(editing ? `#/sources/${id}` : '#/sources', editing ? '← Back to source' : '← Sources')), form);
}

/* =========================================================================================== 4. source detail */

function offlineExplanation(remove) {
  return h('div', null,
    h('p', null, remove ? 'Removing this source takes it out of the knowledge base permanently:' : 'Disabling this source takes it offline until it is enabled again:'),
    h('ul', null,
      h('li', null, 'Its content is excluded from retrieval immediately.'),
      h('li', null, 'Cached answers that used it are invalidated.'),
      remove ? h('li', null, 'Its search index entries are deleted.') : h('li', null, 'Its search index entries are kept so it can be re-enabled quickly.'),
      h('li', null, 'Eligibility rules that depend on it are sent for revalidation.'),
      h('li', null, 'Open conflicts involving it are dismissed; queued syncs are cancelled.'),
      h('li', null, 'History (documents, versions, audit log) is kept.')),
    remove && h('p', null, h('strong', null, 'A removed source cannot be re-enabled; it must be added again.')));
}
function resultCounts(res) {
  return kv(Object.entries(res).filter(([k, v]) => k !== 'ok' && k !== 'source' && typeof v !== 'object').map(([k, v]) => [humanize(k), fmtNum(v)]));
}

async function screenSourceDetail(root, id, query) {
  let s = await api.get(`/api/admin/sources/${id}`);
  const head = h('div');
  const tabBox = h('div');
  const panel = h('div');
  const hasFiles = () => s.type === 'files' || s.type === 'internal_documents';
  let tab = query.tab || 'documents';

  async function reload() { s = await api.get(`/api/admin/sources/${id}`); renderHead(); }

  function renderHead() {
    const live = !s.removed_at;
    const syncBtn = can('sources.sync') && live && s.enabled && s.type !== 'files' ? btn('Sync now', { variant: 'primary', onClick: (ev) => withBusy(ev.currentTarget, async () => {
      const r = await api.post(`/api/admin/sources/${id}/sync`);
      toast(`Synchronization queued (job #${r.job_id}).`);
      await reload();
    }) }) : null;
    const reindexBtn = can('sources.sync') && live ? btn('Reindex', { onClick: async () => {
      if (await reindexSource(s)) await reload();
    } }) : null;
    const toggleBtn = can('sources.write') && live ? (s.enabled
      ? btn('Disable', { onClick: async () => {
        const ok = await confirmDialog({ title: `Disable "${s.name}"?`, message: offlineExplanation(false), confirmLabel: 'Disable source', danger: true });
        if (!ok) return;
        const r = await withBusy(null, () => api.post(`/api/admin/sources/${id}/disable`));
        if (!r) return;
        toast('Source disabled.');
        infoDialog('Source disabled', resultCounts(r), false);
        await reload(); refreshCounts();
      } })
      : btn('Enable', { onClick: (ev) => withBusy(ev.currentTarget, async () => {
        const r = await api.post(`/api/admin/sources/${id}/enable`);
        toast(`Source enabled; ${fmtNum(r.chunks_reactivated)} chunks reactivated.`);
        await reload(); refreshCounts();
      }) })) : null;
    const removeBtn = can('sources.remove') && live ? btn('Remove', { variant: 'danger', onClick: async () => {
      const ok = await confirmDialog({ title: `Remove "${s.name}"?`, message: offlineExplanation(true), confirmLabel: 'Remove source', danger: true });
      if (!ok) return;
      const r = await withBusy(null, () => api.del(`/api/admin/sources/${id}`));
      if (!r) return;
      state.sources = null;
      toast('Source removed.');
      infoDialog('Source removed', h('div', null, h('p', null, 'The source was taken out of retrieval. Summary:'), resultCounts(r)), false);
      await reload(); refreshCounts();
    } }) : null;
    head.replaceChildren(
      pageHead(s.name, s.description, [syncBtn, reindexBtn, toggleBtn,
        can('sources.write') && live && linkBtn(`#/sources/${id}/edit`, 'Edit'),
        can('test.answer') && live && linkBtn(hashFor('/test', { source: id }), 'Test impact'), removeBtn], link('#/sources', '← Sources')),
      s.removed_at ? h('div', { class: 'notice danger' }, 'This source was removed ', timeEl(s.removed_at), '. Its history is kept for audit.') : null,
      card(null, h('div', { class: 'chips', style: { marginBottom: '.75rem' } }, sourceStateChips(s), chip(SOURCE_TYPES[s.type] || s.type, 'outline'),
        s.enabled && !s.removed_at ? chip('enabled', 'ok') : null),
      h('div', { class: 'grid' },
        kv([['Authority', h('span', null, authorityChip(s.authority_level), ' ', s.authority)], ['Collection', h('span', { class: 'chips' }, s.collection, s.collection_visibility === 'restricted' && chip('restricted', 'warn'))],
          ['Jurisdiction', s.jurisdiction], ['Categories', s.categories && s.categories.length ? h('span', { class: 'chips' }, s.categories.map((c) => chip(c, 'outline'))) : '—'],
          ['Expected languages', s.languages && s.languages.length ? s.languages.map(langName).join(', ') : 'any'],
          ['Approval policy', h('span', { title: POLICIES[s.approval_policy] || '' }, s.approval_policy)]]),
        kv([['Sync interval', s.sync_interval_minutes ? `every ${s.sync_interval_minutes} min` : 'manual only'],
          ['Last sync', h('span', { class: 'chips' }, statusChip(s.last_sync_status), timeEl(s.last_sync_at, 'never'))],
          ['Next sync', timeEl(s.next_sync_at, 'not scheduled')], ['Valid', `${dateText(s.valid_from)} → ${dateText(s.valid_until)}`],
          ['Documents', docSummary(s.documents)], ['Secrets', s.has_secrets ? 'stored (encrypted)' : 'none'],
          ['Created', h('span', null, timeEl(s.created_at), s.created_by ? ` by ${s.created_by}` : '')]])),
      jsonDetails(s.config, 'Configuration')));
    renderTabs();
  }

  function renderTabs() {
    const items = [{ id: 'documents', label: 'Documents' }, hasFiles() && { id: 'files', label: 'Files' }, { id: 'runs', label: 'Sync runs' },
      { id: 'errors', label: 'Errors', badge: s.open_errors }, { id: 'rules', label: 'Rules' }].filter(Boolean);
    if (!items.some((i) => i.id === tab)) tab = 'documents';
    tabBox.replaceChildren(tabs(items, tab, (t) => { tab = t; replaceQuery({ tab: t }); renderPanel(); }));
  }

  async function renderPanel() {
    panel.replaceChildren(loading());
    const box = h('div');
    try {
      if (tab === 'documents') await sourceDocuments(box, id);
      else if (tab === 'files') await sourceFiles(box, s, reload);
      else if (tab === 'runs') await sourceRuns(box, id);
      else if (tab === 'errors') await errorsPanel(box, { sourceId: id, onChange: reload });
      else if (tab === 'rules') await rulesPanel(box, { sourceId: id });
      panel.replaceChildren(box);
    } catch (e) { panel.replaceChildren(errorBox(e)); }
  }

  renderHead();
  root.append(head, tabBox, panel);
  await renderPanel();
}

async function sourceDocuments(box, sid) {
  const status = select([['', 'All statuses'], ...DOC_STATUSES.map((x) => [x, humanize(x)])], '');
  const out = h('div');
  async function load() {
    out.replaceChildren(loading());
    try {
      const docs = await api.get(`/api/admin/sources/${sid}/documents`, { status: status.value });
      out.replaceChildren(documentsTable(docs));
    } catch (e) { out.replaceChildren(errorBox(e)); }
  }
  status.addEventListener('change', load);
  box.append(card(null, h('div', { class: 'filters' }, field('Status', status)), out));
  await load();
}

function docFlags(d) {
  return h('span', { class: 'chips' },
    d.original_id && link(`#/documents/${d.original_id}`, chip('translation', 'info')),
    (d.translation_stale || d.stale) && chip('stale translation', 'warn'),
    d.duplicate_of_id && link(`#/documents/${d.duplicate_of_id}`, chip('duplicate', 'outline')),
    d.injection_flagged && chip('injection flagged', 'danger'));
}
function documentsTable(docs, withSource = false) {
  const title = (d) => (can('content.preview') ? link(`#/documents/${d.id}`, d.title || '(untitled)', { class: 'cell-title', dir: 'auto' }) : auto(d.title || '(untitled)', 'span', 'cell-title'));
  return table([
    { label: 'Title', cls: 'wrap', render: (d) => [title(d), d.url && h('div', { class: 'small' }, extLink(d.url))] },
    withSource && { label: 'Source', render: (d) => link(`#/sources/${d.source_id}`, d.source, { dir: 'auto' }) },
    { label: 'Lang', render: (d) => langChip(d.language) },
    { label: 'Status', render: (d) => statusChip(d.status) },
    { label: 'Flags', render: docFlags },
    !withSource && { label: 'Effective', cls: 'nowrap', render: (d) => dateText(d.effective_date) },
    { label: 'Expires', cls: 'nowrap', render: (d) => dateText(d.expires_at) },
    { label: 'Updated', cls: 'nowrap', render: (d) => timeEl(d.updated_at) },
  ].filter(Boolean), docs, { empty: 'No documents', emptyText: 'Documents appear here after a synchronization.' });
}

async function sourceFiles(box, s, onChange) {
  const sid = s.id;
  const listBox = h('div');
  async function loadList() {
    listBox.replaceChildren(loading());
    try {
      const files = await api.get(`/api/admin/sources/${sid}/files`);
      listBox.replaceChildren(table([
        { label: 'File', cls: 'wrap', render: (f) => auto(f.filename, 'span', 'cell-title') },
        { label: 'Size', cls: 'num', render: (f) => fmtBytes(f.size) },
        { label: 'Scan', render: (f) => h('span', null, statusChip(f.scan_status), f.scan_detail && h('div', { class: 'small muted' }, f.scan_detail)) },
        { label: 'Encrypted', render: (f) => (f.encrypted ? chip('yes', 'info') : 'no') },
        { label: 'Uploaded', cls: 'nowrap', render: (f) => h('span', null, timeEl(f.created_at), h('div', { class: 'small muted' }, f.uploaded_by)) },
        { label: '', render: (f) => (can('content.preview') && f.scan_status === 'clean' ? btn('Preview', { small: true, onClick: (ev) => withBusy(ev.currentTarget, async () => {
          const p = await api.get(`/api/admin/sources/${sid}/files/${f.id}/preview`);
          infoDialog(`Preview: ${f.filename}`, p.ok === false ? h('div', { class: 'notice danger' }, p.error) : previewItem(p));
        }) }) : null) },
      ], files, { empty: 'No files uploaded yet' }));
    } catch (e) { listBox.replaceChildren(errorBox(e)); }
  }

  if (can('sources.write') && !s.removed_at) {
    let chosen = [];
    const input = h('input', { type: 'file', multiple: true, class: 'sr-only', id: 'upload-input',
      accept: '.pdf,.doc,.docx,.xls,.xlsx,.csv,.txt,.odt,.ods,.html,.htm,.json' });
    const chosenList = h('ul', { class: 'file-list' });
    const lang = select(langOptions('Detect automatically'), '');
    const results = h('div');
    const uploadBtn = btn('Upload', { variant: 'primary', disabled: true });
    const zone = h('label', { class: 'dropzone', for: 'upload-input' }, h('strong', null, 'Drop files here or choose files'),
      h('div', { class: 'small muted' }, 'PDF, Word, Excel, CSV, TXT. Up to 100 files per upload; each file is scanned for malware.'), input);
    const setFiles = (files) => {
      chosen = [...files];
      chosenList.replaceChildren(...chosen.map((f) => h('li', null, auto(f.name), h('span', { class: 'muted' }, fmtBytes(f.size)))));
      uploadBtn.disabled = !chosen.length;
    };
    input.addEventListener('change', () => setFiles(input.files));
    ['dragenter', 'dragover'].forEach((t) => zone.addEventListener(t, (e) => { e.preventDefault(); zone.classList.add('over'); }));
    ['dragleave', 'drop'].forEach((t) => zone.addEventListener(t, () => zone.classList.remove('over')));
    zone.addEventListener('drop', (e) => { e.preventDefault(); if (e.dataTransfer && e.dataTransfer.files.length) setFiles(e.dataTransfer.files); });
    uploadBtn.addEventListener('click', () => withBusy(uploadBtn, async () => {
      const fd = new FormData();
      chosen.forEach((f) => fd.append('files', f, f.name));
      if (lang.value) fd.append('language', lang.value);
      results.replaceChildren(loading(`Uploading ${chosen.length} file(s)…`));
      let r;
      try { r = await api.upload(`/api/admin/sources/${sid}/files`, fd); } catch (e) { results.replaceChildren(errorBox(e)); throw e; }
      const ok = r.files.filter((f) => f.accepted).length;
      results.replaceChildren(h('div', { class: ['notice', ok === r.files.length ? 'ok' : 'warn'] },
        `${ok} of ${r.files.length} file(s) accepted.`, r.job_id ? ` Processing job #${r.job_id} queued.` : (ok && !s.enabled ? ' The source is disabled, so files will be processed after it is enabled.' : '')),
      h('ul', { class: 'file-list' }, r.files.map((f) => h('li', null, f.accepted ? chip('accepted', 'ok') : chip('rejected', 'danger'), auto(f.filename),
        h('span', { class: 'muted small' }, f.accepted ? (f.scan || '') : `${f.reason || ''}${f.scan_status ? ` (${f.scan_status})` : ''}`)))));
      toast(`${ok} file(s) uploaded.`, ok === r.files.length ? 'ok' : 'warn');
      input.value = ''; setFiles([]);
      await loadList();
      if (onChange) onChange();
    }));
    box.append(card({ title: 'Upload files' }, zone, chosenList, h('div', { class: 'fields' }, field('Language of these files', lang)),
      h('div', { class: 'row' }, uploadBtn), results));
  }
  box.append(card({ title: 'Stored files' }, listBox));
  await loadList();
}

async function sourceRuns(box, sid) {
  const runs = await api.get(`/api/admin/sources/${sid}/runs`);
  box.append(card(null, table([
    { label: '#', cls: 'num', render: (r) => String(r.id) },
    { label: 'Trigger', render: (r) => r.trigger || '—' },
    { label: 'Status', render: (r) => statusChip(r.status || 'running') },
    { label: 'Started', cls: 'nowrap', render: (r) => timeEl(r.started_at) },
    { label: 'Duration', cls: 'nowrap', render: (r) => (r.finished_at ? duration(r.started_at, r.finished_at) : chip('running', 'info')) },
    { label: 'Results', render: (r) => h('span', { class: 'chips' }, Object.entries(r.stats || {}).filter(([, v]) => v)
      .map(([k, v]) => chip(`${v} ${k}`, k === 'errors' ? 'danger' : k === 'held' ? 'warn' : k === 'created' || k === 'updated' ? 'ok' : 'outline'))) },
  ], runs, { empty: 'No synchronization runs yet' })));
}

/* =========================================================================================== documents */

async function screenDocuments(root, query) {
  const q = h('input', { type: 'search', placeholder: 'Title or URL…', value: query.q || '' });
  const status = select([['', 'All statuses'], ...DOC_STATUSES.map((x) => [x, humanize(x)])], query.status || '');
  const language = select(langOptions('All languages'), query.language || '');
  const stale = checkbox('Stale translations only', query.stale === '1');
  const out = h('div');
  async function load() {
    replaceQuery({ q: q.value.trim(), status: status.value, language: language.value, stale: stale.input.checked ? '1' : '' });
    out.replaceChildren(loading());
    try {
      const docs = await api.get('/api/admin/documents', { q: q.value.trim(), status: status.value, language: language.value, stale_translations: stale.input.checked || undefined });
      out.replaceChildren(documentsTable(docs, true), docs.length >= 200 ? h('p', { class: 'small muted' }, 'Showing the 200 most recently updated documents. Refine the search to see more.') : null);
    } catch (e) { out.replaceChildren(errorBox(e)); }
  }
  [status, language, stale.input].forEach((el) => el.addEventListener('change', load));
  q.addEventListener('input', debounce(load, 350));
  root.append(pageHead('Documents', 'Search all documents across sources.'),
    card(null, h('div', { class: 'filters' }, h('div', { class: 'grow' }, field('Search', q)), field('Status', status), field('Language', language),
      h('div', { class: 'field inline' }, stale.el)), out));
  await load();
}

/* =========================================================================================== 5. document detail */

function versionBlock(v, label) {
  return card({ title: `${label} — v${v.version_no}`, level: 'h3', actions: statusChip(v.status) },
    kv([['Title', auto(v.title)], ['Language', v.language ? langName(v.language) : '—'],
      v.change_ratio != null && ['Change', `${Math.round(v.change_ratio * 100)}%`], v.change_summary && ['Summary', auto(v.change_summary)],
      v.restored_from_version && ['Restored from', `v${v.restored_from_version}`],
      ['Created', h('span', null, timeEl(v.created_at), v.created_by ? ` by ${v.created_by}` : '')],
      v.decided_by && ['Decided', h('span', null, timeEl(v.decided_at), ` by ${v.decided_by}`)]]),
    findingsList(v.injection_findings),
    h('h4', null, 'Text'), userText(v.text),
    v.structured && (Array.isArray(v.structured) ? v.structured.length : Object.keys(v.structured).length) ? jsonDetails(v.structured, 'Structured data') : null);
}

async function screenDocument(root, id) {
  const d = await api.get(`/api/admin/documents/${id}`);
  const cur = d.current_version;
  const head = pageHead(d.title || '(untitled)', null, null,
    h('span', null, link('#/sources', 'Sources'), ' / ', link(`#/sources/${d.source.id}`, d.source.name, { dir: 'auto' })));

  // metadata (editable)
  const effective = h('input', { type: 'date', value: d.effective_date || '' });
  const expires = h('input', { type: 'date', value: d.expires_at || '' });
  const category = h('input', { type: 'text', dir: 'auto', value: d.category || '', list: 'doc-cat-list' });
  const saveMeta = btn('Save', { variant: 'primary', small: true, type: 'submit' });
  const metaForm = h('form', null, h('div', { class: 'fields' }, field('Effective date', effective), field('Expires', expires), field('Category', category)),
    h('datalist', { id: 'doc-cat-list' }, ((state.meta && state.meta.categories) || []).map((c) => h('option', { value: c }))), saveMeta);
  metaForm.addEventListener('submit', (ev) => {
    ev.preventDefault();
    withBusy(saveMeta, async () => {
      const patch = {};
      if ((d.effective_date || '') !== effective.value) patch.effective_date = effective.value || null;
      if ((d.expires_at || '') !== expires.value) patch.expires_at = expires.value || null;
      if ((d.category || '') !== category.value.trim()) patch.category = category.value.trim() || null;
      if (!Object.keys(patch).length) { toast('No changes.', 'warn'); return; }
      await api.patch(`/api/admin/documents/${id}`, patch);
      Object.assign(d, patch);
      toast('Document updated; cached answers were invalidated.');
    });
  });

  const summary = card({ title: 'Document' },
    h('div', { class: 'chips', style: { marginBottom: '.75rem' } }, statusChip(d.status), langChip(d.language), authorityChip(d.source.authority_level), docFlags(d)),
    h('div', { class: 'grid' },
      kv([['Source', link(`#/sources/${d.source.id}`, d.source.name, { dir: 'auto' })], ['Authority', d.source.authority],
        ['URL', d.url ? extLink(d.url) : '—'], ['External ID', h('code', null, d.external_id || '—')],
        ['Language', langName(d.language)], ['Active chunks', fmtNum(d.active_chunks)],
        d.original_id && ['Translation of', link(`#/documents/${d.original_id}`, `Document #${d.original_id}`)],
        d.duplicate_of_id && ['Duplicate of', link(`#/documents/${d.duplicate_of_id}`, `Document #${d.duplicate_of_id}`)]]),
      can('sources.write') ? metaForm : kv([['Effective date', dateText(d.effective_date)], ['Expires', dateText(d.expires_at)], ['Category', d.category || '—']])));

  const viewer = h('div');
  const diffOut = h('div');
  const versionsBox = h('div', null, loading());
  const chunksBox = h('div');

  root.append(head, summary,
    d.latest_version ? h('div', { class: 'notice warn' }, `A newer version (v${d.latest_version.version_no}, ${humanize(d.latest_version.status)}) is not active yet.`) : null,
    h('div', { class: 'grid two' },
      cur ? versionBlock(cur, 'Current version') : card({ title: 'Current version' }, emptyState('No active version', 'The first version is awaiting review.')),
      d.latest_version ? versionBlock(d.latest_version, 'Latest (not active)') : null),
    card({ title: 'Versions' }, versionsBox, viewer),
    card({ title: 'Compare versions' }, diffOut),
    translationsCard(d),
    card({ title: 'Eligibility rules from this document' }, d.rules.length ? h('ul', { class: 'list' }, d.rules.map((r) => h('li', null,
      h('div', { class: 'row' }, statusChip(r.status), r.benefit && auto(r.benefit, 'strong')), auto(r.rule_text, 'div')))) : emptyState('No rules extracted')),
    card({ title: 'Chunks', actions: btn('Load chunks', { small: true, onClick: (ev) => withBusy(ev.currentTarget, async () => {
      const chunks = await api.get(`/api/admin/documents/${id}/chunks`);
      chunksBox.replaceChildren(chunks.length ? h('ul', { class: 'list' }, chunks.map((c) => h('li', null,
        h('div', { class: 'row small' }, h('strong', null, `#${c.ordinal}`), `version id ${c.version_id}`, c.active ? chip('active', 'ok') : chip('inactive', 'outline'),
          langChip(c.language), c.injection_flagged && chip('injection flagged', 'danger')),
        userText(c.text, 'text short')))) : emptyState('No chunks'));
    }) }) }, chunksBox));

  // versions
  const versions = await api.get(`/api/admin/documents/${id}/versions`);
  const curNo = cur ? cur.version_no : null;
  versionsBox.replaceChildren(table([
    { label: 'Version', render: (v) => h('span', null, `v${v.version_no}`, v.version_no === curNo ? [' ', chip('current', 'ok')] : null) },
    { label: 'Status', render: (v) => statusChip(v.status) },
    { label: 'Title', cls: 'wrap', render: (v) => auto(v.title) },
    { label: 'Change', render: (v) => [v.change_ratio != null ? `${Math.round(v.change_ratio * 100)}%` : '—', v.change_summary && h('div', { class: 'small muted', dir: 'auto' }, v.change_summary)] },
    { label: 'Created', cls: 'nowrap', render: (v) => h('span', null, timeEl(v.created_at), h('div', { class: 'small muted' }, v.created_by || '')) },
    { label: 'Flags', render: (v) => (v.injection_findings && v.injection_findings.length ? chip(`${v.injection_findings.length} injection`, 'danger') : null) },
    { label: '', cls: 'nowrap', render: (v) => h('span', { class: 'row' },
      btn('View', { small: true, onClick: (ev) => withBusy(ev.currentTarget, async () => {
        const full = await api.get(`/api/admin/documents/${id}/versions/${v.version_no}`);
        viewer.replaceChildren(h('hr'), versionBlock(full, 'Viewing'), btn('Close', { small: true, onClick: () => viewer.replaceChildren() }));
        viewer.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }) }),
      can('versions.restore') && v.version_no !== curNo ? btn('Restore', { small: true, variant: 'danger', onClick: async () => {
        const ok = await confirmDialog({ title: `Restore version ${v.version_no}?`, confirmLabel: 'Restore', danger: true,
          message: h('div', null, h('p', null, `A new version is created with the text of v${v.version_no} and becomes active immediately.`),
            h('p', null, 'The current version is superseded, the document is re-indexed and cached answers are invalidated. History stays linear and nothing is deleted.')) });
        if (!ok) return;
        const r = await withBusy(null, () => api.post(`/api/admin/documents/${id}/versions/${v.version_no}/restore`));
        if (r) { toast(`Restored as v${r.new_version}.`); render(); }
      } }) : null) },
  ], versions, { empty: 'No versions' }));

  // diff
  if (versions.length >= 2) {
    const opts = versions.map((v) => [String(v.version_no), `v${v.version_no} (${humanize(v.status)})`]);
    const a = select(opts, String(versions[1].version_no), { 'aria-label': 'From version' });
    const b = select(opts, String(versions[0].version_no), { 'aria-label': 'To version' });
    const result = h('div');
    const go = btn('Show differences', { onClick: (ev) => withBusy(ev.currentTarget, async () => {
      const r = await api.get(`/api/admin/documents/${id}/diff`, { a: a.value, b: b.value });
      result.replaceChildren(diffView(r.diff));
    }) });
    diffOut.replaceChildren(h('div', { class: 'filters' }, field('From', a), field('To', b), h('div', null, go)), result);
  } else diffOut.replaceChildren(emptyState('Only one version', 'Differences appear once the document changes.'));
}

function translationsCard(d) {
  const items = d.translations || [];
  const list = items.length ? table([
    { label: 'Language', render: (t) => `${langName(t.language)} (${t.language})` },
    { label: 'Status', render: (t) => statusChip(t.status) },
    { label: 'Of version', render: (t) => (t.of_version ? `v${t.of_version}` : '—') },
    { label: 'Freshness', render: (t) => (t.stale ? chip('stale — original changed', 'warn') : chip('up to date', 'ok')) },
    { label: '', render: (t) => link(`#/documents/${t.id}`, 'Open') },
  ], items) : emptyState('No translations', d.original_id ? 'This document is itself a translation.' : undefined);
  let form = null;
  if (can('sources.write') && !d.original_id) {
    const lang = select(Object.entries(languages()).filter(([c]) => c !== d.language).map(([c, n]) => [c, `${n} (${c})`]), '');
    const text = h('textarea', { dir: 'auto', rows: '8', 'aria-label': 'Translation text' });
    const submit = btn('Create translation', { variant: 'primary', type: 'submit' });
    form = h('form', null, h('h3', null, 'Create translation'),
      h('div', { class: 'fields' }, field('Target language', lang)),
      field('Translated text', text, 'Paste the translation. It is stored as a new translation document and waits for approval.'), submit);
    form.addEventListener('submit', (ev) => {
      ev.preventDefault();
      withBusy(submit, async () => {
        if (!text.value.trim()) throw new ApiError(0, 'Paste the translated text first.');
        const r = await api.post(`/api/admin/documents/${d.id}/translations`, { language: lang.value, text: text.value });
        toast('Translation saved.'); navigate(`/documents/${r.translation_document_id}`);
      });
    });
  }
  return card({ title: 'Translations' }, list, form && h('hr'), form);
}

/* =========================================================================================== rules (shared) */

function conditionsTable(conds) {
  if (!conds || !conds.length) return h('p', { class: 'small muted' }, 'No structured conditions.');
  return table([
    { label: 'Field', render: (c) => auto(c.field ?? '—') },
    { label: 'Operator', render: (c) => h('code', null, c.op ?? '—') },
    { label: 'Value', render: (c) => auto(typeof c.value === 'object' && c.value !== null ? JSON.stringify(c.value) : String(c.value ?? '—')) },
  ], conds);
}
function ruleCard(r, { compact = false } = {}) {
  return h('article', { class: compact ? 'side' : 'card' },
    h('div', { class: 'row', style: { marginBottom: '.4rem' } }, statusChip(r.status), r.benefit && auto(r.benefit, 'strong'),
      langChip(r.language), r.extraction_method && chip(r.extraction_method, 'outline'), h('span', { class: 'small muted' }, `Rule #${r.id}`)),
    h('blockquote', { dir: 'auto', style: { margin: '.25rem 0 .5rem', whiteSpace: 'pre-wrap' } }, r.rule_text),
    conditionsTable(r.conditions),
    r.status_reason && h('div', { class: 'notice warn' }, auto(r.status_reason)),
    h('div', { class: 'row small muted', style: { marginTop: '.5rem' } },
      r.document_id && can('content.preview') && link(`#/documents/${r.document_id}`, 'Open document'),
      r.source_id && link(`#/sources/${r.source_id}`, 'Source'),
      r.depends_on_source_ids && r.depends_on_source_ids.length ? `Depends on sources ${r.depends_on_source_ids.join(', ')}` : null,
      h('span', null, 'Created ', timeEl(r.created_at)), r.decided_by && h('span', null, `· decided by ${r.decided_by} `, timeEl(r.decided_at))));
}

async function rulesPanel(box, { sourceId, status = '' } = {}) {
  const rules = await api.get('/api/admin/rules', { source_id: sourceId, status });
  box.append(rules.length ? h('div', null, rules.map((r) => ruleCard(r))) : emptyState('No eligibility rules', 'Rules are extracted from documents and always need a reviewer decision.'));
}

async function screenRules(root, query) {
  let status = query.status || '';
  const out = h('div');
  const load = async () => {
    out.replaceChildren(loading());
    const box = h('div');
    try { await rulesPanel(box, { status }); out.replaceChildren(box); } catch (e) { out.replaceChildren(errorBox(e)); }
  };
  root.append(pageHead('Eligibility rules', 'Rules extracted from documents. A rule is never active without an explicit approval.',
    linkBtn(hashFor('/approvals', { kind: 'eligibility_rule' }), 'Rules awaiting approval')),
  tabs([{ id: '', label: 'All' }, ...RULE_STATUSES.map((s) => ({ id: s, label: humanize(s) }))], status, (s) => { status = s; replaceQuery({ status: s }); load(); }), out);
  await load();
}

/* =========================================================================================== 6. approvals */

async function screenApprovals(root, query) {
  let kind = query.kind || '';
  let status = query.status || 'pending';
  let selected = query.id ? Number(query.id) : null;
  const listBox = h('div');
  const detailBox = h('div');
  const statusSel = select(APPROVAL_STATUSES, status, { 'aria-label': 'Status' });
  const pend = (state.counts && state.counts.pending_approvals) || {};

  async function loadList() {
    replaceQuery({ kind, status, id: selected || '' });
    listBox.replaceChildren(loading());
    try {
      const items = await api.get('/api/admin/approvals', { kind, status });
      if (!items.length) { listBox.replaceChildren(emptyState(`No ${status} approvals`, status === 'pending' ? 'Nothing is waiting for review.' : undefined)); detailBox.replaceChildren(); return; }
      const ul = h('ul', { class: 'list select-list' });
      const buttons = new Map();
      for (const a of items) {
        const b = h('button', { type: 'button', 'aria-current': String(a.id === selected), onClick: () => { selected = a.id; buttons.forEach((x, k) => x.setAttribute('aria-current', String(k === a.id))); replaceQuery({ id: a.id }); loadDetail(); } },
          auto(a.title || `Request #${a.id}`, 'div', 'item-title'),
          h('div', { class: 'row small muted' }, chip(humanize(a.kind), 'outline'), a.source && auto(a.source), timeEl(a.created_at)),
          a.reasons && a.reasons.length ? h('div', { class: 'small', dir: 'auto' }, a.reasons.slice(0, 2).join(' · ')) : null);
        buttons.set(a.id, b);
        ul.append(h('li', null, b));
      }
      listBox.replaceChildren(card(null, h('p', { class: 'small muted' }, `${items.length} request(s)`), ul));
      if (!selected || !buttons.has(selected)) { selected = items[0].id; buttons.get(selected).setAttribute('aria-current', 'true'); }
      await loadDetail();
    } catch (e) { listBox.replaceChildren(errorBox(e)); }
  }

  async function loadDetail() {
    if (!selected) return;
    if (!can('content.preview')) { detailBox.replaceChildren(card(null, emptyState('Details need the content preview permission.'))); return; }
    detailBox.replaceChildren(loading());
    try {
      const a = await api.get(`/api/admin/approvals/${selected}`);
      detailBox.replaceChildren(approvalDetail(a, async () => { selected = null; await refreshCounts(); await loadList(); }));
    } catch (e) { detailBox.replaceChildren(errorBox(e)); }
  }

  statusSel.addEventListener('change', () => { status = statusSel.value; selected = null; loadList(); });
  root.append(pageHead('Approvals', 'Content, rules and translations held for a reviewer decision.'),
    tabs([{ id: '', label: 'All', badge: status === 'pending' ? pend.total : 0, badgeTone: 'warn' },
      ...Object.entries(APPROVAL_KINDS).map(([k, l]) => ({ id: k, label: l, badge: status === 'pending' ? pend[k] : 0, badgeTone: 'warn' }))],
    kind, (k) => { kind = k; selected = null; loadList(); }),
    h('div', { class: 'filters' }, field('Status', statusSel)),
    h('div', { class: 'split' }, listBox, detailBox));
  await loadList();
}

function approvalDetail(a, onDecided) {
  const parts = [];
  parts.push(h('div', { class: 'chips', style: { marginBottom: '.5rem' } }, chip(humanize(a.kind), 'outline'), statusChip(a.status)),
    kv([['Created', timeEl(a.created_at)],
      a.source_id && ['Source', link(`#/sources/${a.source_id}`, `Source #${a.source_id}`)],
      a.document_id && ['Document', link(`#/documents/${a.document_id}`, `Document #${a.document_id}`)]]));
  if (a.reasons && a.reasons.length) parts.push(h('div', { class: 'notice' }, h('strong', null, 'Why this needs review'), h('ul', null, a.reasons.map((r) => h('li', { dir: 'auto' }, r)))));

  if (a.kind === 'document_version' && a.version) {
    const v = a.version;
    parts.push(findingsList(v.injection_findings));
    if (a.conflicts && a.conflicts.length) {
      parts.push(h('h3', null, `Open conflicts (${a.conflicts.length})`), a.conflicts.map((c) => conflictView(c, { compact: true })));
    }
    if (a.diff) parts.push(h('h3', null, 'Changes against the active version'), diffView(a.diff));
    else parts.push(h('p', { class: 'muted small' }, 'No active version — this is the first version of the document.'));
    parts.push(h('details', { open: !a.diff }, h('summary', null, `Proposed text — v${v.version_no}`),
      kv([['Title', auto(v.title)], ['Language', langName(v.language)], v.change_summary && ['Summary', auto(v.change_summary)]]), userText(v.text)));
    if (a.rules && a.rules.length) parts.push(h('h3', null, `Extracted rules (${a.rules.length})`), a.rules.map((r) => ruleCard(r, { compact: true })));
  } else if (a.rule) {
    parts.push(h('h3', null, 'Rule'), ruleCard(a.rule, { compact: true }));
  } else if (a.translation) {
    const t = a.translation;
    parts.push(h('h3', null, 'Translation'), kv([['Language', `${langName(t.language)} (${t.language})`],
      ['Translation document', link(`#/documents/${t.id}`, `Document #${t.id}`)],
      ['Original', t.original_id ? link(`#/documents/${t.original_id}`, `Document #${t.original_id}`) : '—'],
      ['Translated from version', t.of_version ? `v${t.of_version}` : '—']]));
  }

  if (a.status === 'pending' && can('approvals.decide')) {
    const note = h('textarea', { dir: 'auto', rows: '2', placeholder: 'Reason or comment (recorded in the audit log)' });
    const decide = (approve) => async (ev) => {
      if (!approve && !note.value.trim()) {
        const ok = await confirmDialog({ title: 'Reject without a note?', message: 'Adding a reason helps editors fix the source.', confirmLabel: 'Reject anyway', danger: true });
        if (!ok) return;
      }
      const r = await withBusy(ev.currentTarget, () => api.post(`/api/admin/approvals/${a.id}/decision`, { approve, note: note.value.trim() }));
      if (r) { toast(`Request ${r.status}.`); await onDecided(); }
    };
    parts.push(h('hr'), field('Decision note', note), h('div', { class: 'row' },
      btn('Approve', { variant: 'primary', onClick: decide(true) }), btn('Reject', { variant: 'danger', onClick: decide(false) })));
  } else if (a.status !== 'pending') {
    parts.push(h('p', { class: 'muted small' }, 'This request has been decided.'));
  }
  return card({ title: a.title || `Request #${a.id}` }, parts);
}

/* =========================================================================================== 7. conflicts */

function conflictSide(side, label, preferred) {
  return h('div', { class: ['side', preferred && 'preferred'] },
    h('div', { class: 'row', style: { marginBottom: '.35rem' } }, h('strong', null, label), authorityChip(side.authority_level), preferred && chip('preferred', 'ok')),
    h('div', { class: 'item-title' }, can('content.preview') ? link(`#/documents/${side.document_id}`, side.title || `Document #${side.document_id}`, { dir: 'auto' }) : auto(side.title)),
    h('div', { class: 'small muted' }, link(`#/sources/${side.source_id}`, side.source, { dir: 'auto' }), ` · ${authorityLabel(side.authority_level)}`),
    h('pre', { class: 'text short', dir: 'auto', style: { marginTop: '.5rem' } }, side.excerpt || ''));
}
function evaluationView(ev) {
  if (!ev || !Object.keys(ev).length) return null;
  const known = ['decided_by', 'reason', 'figures', 'similarity'];
  const figs = Array.isArray(ev.figures) ? ev.figures : null;
  const rest = Object.fromEntries(Object.entries(ev).filter(([k]) => !known.includes(k)));
  return h('div', { class: 'notice' }, kv([
    ['Decided by', ev.decided_by ? humanize(ev.decided_by) : 'nobody — needs a reviewer'],
    ev.reason && ['Reason', auto(ev.reason)],
    figs && ['Figures', h('span', null, `A: ${(figs[0] || []).join(', ') || '—'}`, h('br'), `B: ${(figs[1] || []).join(', ') || '—'}`)],
    ev.similarity != null && ['Similarity', String(ev.similarity)]]), Object.keys(rest).length ? jsonDetails(rest, 'More') : null);
}
function conflictView(c, { compact = false, onResolved } = {}) {
  const pref = c.preferred_document_id;
  const body = [
    h('div', { class: 'row', style: { marginBottom: '.5rem' } }, statusChip(c.status), h('span', { class: 'small muted' }, `Conflict #${c.id} · `, timeEl(c.created_at))),
    c.description && auto(c.description, 'p'),
    h('div', { class: 'side-by-side' }, conflictSide(c.a, 'A', pref === c.a.document_id), conflictSide(c.b, 'B', pref === c.b.document_id)),
    evaluationView(c.evaluation),
    c.resolved_by && h('p', { class: 'small muted' }, `Resolved by ${c.resolved_by} `, timeEl(c.resolved_at), c.resolution_note ? [': ', auto(c.resolution_note)] : null),
  ];
  if (!compact && can('conflicts.resolve') && (c.status === 'open' || c.status === 'auto_resolved')) {
    const note = h('input', { type: 'text', dir: 'auto', placeholder: 'Note (recorded in the audit log)', 'aria-label': `Note for conflict ${c.id}` });
    const act = (payload, label) => async (ev) => {
      const r = await withBusy(ev.currentTarget, () => api.post(`/api/admin/conflicts/${c.id}/resolve`, { ...payload, note: note.value.trim() }));
      if (r) { toast(`Conflict ${label}.`); refreshCounts(); if (onResolved) onResolved(r); }
    };
    body.push(h('div', { class: 'row', style: { marginTop: '.75rem' } }, h('div', { style: { flex: '1 1 220px' } }, note),
      btn('Prefer A', { variant: 'primary', onClick: act({ preferred_document_id: c.a.document_id }, 'resolved in favour of A') }),
      btn('Prefer B', { variant: 'primary', onClick: act({ preferred_document_id: c.b.document_id }, 'resolved in favour of B') }),
      btn('Dismiss', { onClick: act({ dismiss: true }, 'dismissed') })));
  }
  return compact ? h('div', { class: 'side', style: { marginBottom: '.75rem' } }, body) : card(null, body);
}

async function screenConflicts(root, query) {
  let status = query.status || 'open';
  const out = h('div');
  async function load() {
    replaceQuery({ status });
    out.replaceChildren(loading());
    try {
      const items = await api.get('/api/admin/conflicts', { status });
      out.replaceChildren(items.length ? h('div', null, items.map((c) => conflictView(c, { onResolved: load })))
        : emptyState(`No ${humanize(status)} conflicts`, status === 'open' ? 'Sources currently agree with each other.' : undefined));
    } catch (e) { out.replaceChildren(errorBox(e)); }
  }
  root.append(pageHead('Conflicts', 'Similar statements with different figures across sources. Higher authority wins automatically when possible; the rest needs a reviewer.'),
    tabs(CONFLICT_STATUSES.map((s) => ({ id: s, label: humanize(s), badge: s === 'open' && state.counts ? state.counts.open_conflicts : 0 })), status, (s) => { status = s; load(); }), out);
  await load();
}

/* =========================================================================================== 9. monitoring */

async function errorsPanel(box, { sourceId, onChange, auto: autoMode } = {}) {
  const stage = select([['', 'All stages'], ...ERROR_STAGES.map((s) => [s, s])], '', { 'aria-label': 'Stage' });
  const resolved = checkbox('Show resolved', false);
  const out = h('div');
  async function load(silent) {
    if (!silent) out.replaceChildren(loading());
    try {
      const errs = await api.get('/api/admin/errors', { source_id: sourceId, stage: stage.value, resolved: resolved.input.checked });
      out.replaceChildren(table([
        { label: 'When', cls: 'nowrap', render: (e) => timeEl(e.created_at) },
        !sourceId && { label: 'Source', render: (e) => (e.source_id ? link(`#/sources/${e.source_id}`, e.source || `#${e.source_id}`, { dir: 'auto' }) : '—') },
        { label: 'Stage', render: (e) => chip(e.stage, e.stage === 'security' ? 'danger' : 'outline') },
        { label: 'Target', cls: 'wrap', render: (e) => (safeUrl(e.target) && /^https?:/i.test(e.target) ? extLink(e.target) : auto(e.target || '—', 'span', 'small')) },
        { label: 'Message', cls: 'wrap', render: (e) => auto(e.message, 'span', 'small') },
        { label: '', render: (e) => (!e.resolved && can('sources.write') ? btn('Resolve', { small: true, onClick: (ev) => withBusy(ev.currentTarget, async () => {
          await api.post(`/api/admin/errors/${e.id}/resolve`);
          toast('Error marked as resolved.');
          await load(true); refreshCounts(); if (onChange) onChange();
        }) }) : (e.resolved ? chip('resolved', 'ok') : null)) },
      ].filter(Boolean), errs, { empty: resolved.input.checked ? 'No resolved errors' : 'No open errors', emptyText: resolved.input.checked ? undefined : 'Crawling, extraction and indexing are running cleanly.' }));
    } catch (e) { if (!silent || e.status !== 401) out.replaceChildren(errorBox(e)); }
  }
  stage.addEventListener('change', () => load());
  resolved.input.addEventListener('change', () => load());
  box.append(card(null, h('div', { class: 'filters' }, field('Stage', stage), h('div', { class: 'field inline' }, resolved.el),
    autoMode && h('span', { class: 'small muted' }, 'Refreshes every 10 seconds')), out));
  await load();
  return { refresh: () => load(true) };
}

async function jobsPanel(box, query) {
  const status = select([['', 'All statuses'], ...JOB_STATUSES.map((s) => [s, s])], query.status || '', { 'aria-label': 'Status' });
  const kind = select([['', 'All kinds']], '', { 'aria-label': 'Kind' });
  const out = h('div');
  let jobs = [];
  function draw() {
    const kinds = [...new Set(jobs.map((j) => j.kind))].sort();
    const cur = kind.value;
    kind.replaceChildren(h('option', { value: '' }, 'All kinds'), ...kinds.map((k) => h('option', { value: k }, humanize(k))));
    kind.value = kinds.includes(cur) ? cur : '';
    const rows = kind.value ? jobs.filter((j) => j.kind === kind.value) : jobs;
    out.replaceChildren(table([
      { label: '#', cls: 'num', render: (j) => String(j.id) },
      { label: 'Kind', render: (j) => humanize(j.kind) },
      { label: 'Source', render: (j) => (j.source_id ? link(`#/sources/${j.source_id}`, `#${j.source_id}`) : '—') },
      { label: 'Status', render: (j) => statusChip(j.status) },
      { label: 'Attempts', cls: 'num', render: (j) => String(j.attempts ?? 0) },
      { label: 'Created', cls: 'nowrap', render: (j) => h('span', null, timeEl(j.created_at), h('div', { class: 'small muted' }, j.requested_by || '')) },
      { label: 'Duration', cls: 'nowrap', render: (j) => (j.started_at ? duration(j.started_at, j.finished_at || new Date().toISOString()) : '—') },
      { label: 'Error / result', cls: 'wrap', render: (j) => [j.error && h('div', { class: 'small', style: { color: 'var(--danger)' }, dir: 'auto' }, j.error), j.result && jsonDetails(j.result, 'Result')] },
    ], rows, { empty: 'No jobs' }));
  }
  async function load(silent) {
    replaceQuery({ status: status.value });
    if (!silent) out.replaceChildren(loading());
    try { jobs = await api.get('/api/admin/jobs', { status: status.value }); draw(); } catch (e) { if (e.status !== 401) out.replaceChildren(errorBox(e)); }
  }
  status.addEventListener('change', () => load());
  kind.addEventListener('change', draw);
  box.append(card(null, h('div', { class: 'filters' }, field('Status', status), field('Kind', kind), h('span', { class: 'small muted' }, 'Refreshes every 10 seconds')), out));
  await load();
  return { refresh: () => load(true) };
}

async function screenMonitoring(root, query) {
  let tab = query.tab === 'jobs' ? 'jobs' : 'errors';
  const sourceId = /^\d+$/.test(query.source || '') ? query.source : undefined;
  if (sourceId) await getSources().catch(() => null);
  const panel = h('div');
  let current = null;
  async function show() {
    replaceQuery({ tab });
    panel.replaceChildren(loading());
    const box = h('div');
    if (sourceId && tab === 'errors') {
      const name = ((state.sources || []).find((x) => String(x.id) === sourceId) || {}).name;
      box.append(h('div', { class: 'notice' }, 'Showing errors of ', link(`#/sources/${sourceId}`, name || `source #${sourceId}`, { dir: 'auto' }),
        ' only. ', link('#/monitoring', 'Show all sources')));
    }
    try {
      current = tab === 'jobs' ? await jobsPanel(box, query) : await errorsPanel(box, { auto: true, sourceId });
      panel.replaceChildren(box);
    } catch (e) { panel.replaceChildren(errorBox(e)); }
  }
  const timer = setInterval(() => {
    if (document.visibilityState === 'visible' && panel.isConnected && current) current.refresh();
  }, 10000);
  onLeave(() => clearInterval(timer));
  root.append(pageHead('Monitoring', 'Processing errors and background jobs.'),
    tabs([{ id: 'errors', label: 'Errors', badge: state.counts && state.counts.open_errors }, { id: 'jobs', label: 'Jobs' }], tab, (t) => { tab = t; query = {}; show(); }), panel);
  await show();
}

/* =========================================================================================== 10. test lab */

function citationsList(cites, mineId) {
  if (!cites || !cites.length) return emptyState('No citations');
  return h('div', null, cites.map((c) => h('div', { class: ['citation', mineId && c.source_id === Number(mineId) && 'mine'] },
    h('div', { class: 'row' }, c.n != null && h('strong', null, `[${c.n}]`),
      can('content.preview') ? link(`#/documents/${c.document_id}`, c.title || `Document #${c.document_id}`, { dir: 'auto', class: 'item-title' }) : auto(c.title, 'span', 'item-title'),
      authorityChip(c.authority_level), langChip(c.language), chip(`score ${Number(c.score).toFixed(3)}`, 'outline'),
      c.pending && chip('pending content', 'warn'),
      c.open_conflicts && c.open_conflicts.length ? link(hashFor('/conflicts', { status: 'open' }), chip(`${c.open_conflicts.length} open conflict(s)`, 'danger')) : null,
      mineId && c.source_id === Number(mineId) && chip('tested source', 'info')),
    h('div', { class: 'small muted' }, link(`#/sources/${c.source_id}`, `Source #${c.source_id}`), c.collection ? ` · ${c.collection}` : '',
      c.effective_date ? ` · effective ${dateText(c.effective_date)}` : '', c.url ? [' · ', extLink(c.url, 'original')] : null),
    (c.excerpt || c.text) && h('pre', { class: 'text short', dir: 'auto', style: { marginTop: '.4rem' } }, c.excerpt || c.text))));
}
function answerPanel(title, res, mineId) {
  let msg;
  if (res.answer == null) {
    msg = res.error ? h('div', { class: 'notice warn' }, h('strong', null, 'No answer could be composed. '), auto(res.error), h('div', { class: 'small' }, 'Retrieved citations are shown below.'))
      : h('div', { class: 'notice' }, h('strong', null, 'No answer. '), res.reason || 'No knowledge found for this question.', res.gap ? ' In production this question would be recorded as a knowledge gap.' : '');
  } else msg = h('div', { class: 'answer-text', dir: 'auto' }, res.answer);
  return card({ title, level: 'h3', actions: h('span', { class: 'chips' }, res.cached && chip('cached', 'outline'), res.open_conflicts && res.open_conflicts.length ? chip(`${res.open_conflicts.length} open conflict(s)`, 'danger') : null) },
    msg, h('h4', null, `Citations (${(res.citations || []).length})`), citationsList(res.citations, mineId));
}

async function screenTestLab(root, query) {
  const sources = await getSources().catch(() => []);
  const question = h('textarea', { dir: 'auto', rows: '3', required: true, minlength: '2', maxlength: '2000', placeholder: 'e.g. How do I register my child for kindergarten in Netanya?' });
  const source = select([['', 'No source — answer from all knowledge'], ...sources.filter((s) => !s.removed_at).map((s) => [String(s.id), `${s.name}${s.enabled ? '' : ' (disabled)'}`])], query.source || '');
  const pending = checkbox('Include content of this source that is still pending approval', true);
  const pendWrap = h('div', { hidden: !source.value }, pending.el);
  const colls = collections().map((c) => checkbox(`${c.name} (${c.key})`, true, { value: c.key }));
  const collWrap = h('fieldset', { hidden: !!source.value || !colls.length }, h('legend', null, 'Collections'), h('div', { class: 'checks' }, colls.map((c) => c.el)));
  source.addEventListener('change', () => { pendWrap.hidden = !source.value; collWrap.hidden = !!source.value || !colls.length; replaceQuery({ source: source.value }); });
  const out = h('div');
  const ask = btn('Ask', { variant: 'primary', type: 'submit' });
  const retrieveBtn = btn('Retrieval only');
  const body = () => {
    const b = { question: question.value.trim(), include_pending: pending.input.checked };
    if (source.value) b.source_id = Number(source.value);
    else if (colls.length && colls.some((c) => !c.input.checked)) b.collections = colls.filter((c) => c.input.checked).map((c) => c.input.value);
    return b;
  };
  const form = h('form', null, field('Question', question), h('div', { class: 'fields' }, field('Compare with and without this source', source)), pendWrap, collWrap,
    h('div', { class: 'row' }, ask, retrieveBtn));
  form.addEventListener('submit', (ev) => {
    ev.preventDefault();
    if (!form.reportValidity()) return;
    withBusy(ask, async () => {
      out.replaceChildren(loading('Searching the official sources…'));
      try {
        const b = body();
        const r = await api.post('/api/admin/test/answer', b);
        if (b.source_id) {
          const name = (sources.find((s) => s.id === b.source_id) || {}).name || `#${b.source_id}`;
          out.replaceChildren(h('div', { class: ['notice', r.source_cited ? 'ok' : 'warn'] }, r.source_cited
            ? `The source "${name}" was cited ${r.source_citations.length} time(s).` : `The source "${name}" was not cited for this question.`),
          h('div', { class: 'side-by-side' }, answerPanel('With the source', r.with_source, b.source_id), answerPanel('Without the source', r.without_source, b.source_id)));
        } else out.replaceChildren(answerPanel('Answer', r));
      } catch (e) { out.replaceChildren(errorBox(e)); }
    });
  });
  retrieveBtn.addEventListener('click', () => {
    if (!form.reportValidity()) return;
    withBusy(retrieveBtn, async () => {
      out.replaceChildren(loading('Retrieving…'));
      try {
        const b = body();
        const hits = await api.post('/api/admin/test/retrieve', b);
        out.replaceChildren(card({ title: `Retrieved passages (${hits.length})`, level: 'h3' }, citationsList(hits, b.source_id)));
      } catch (e) { out.replaceChildren(errorBox(e)); }
    });
  });
  /* the public text testing page (/test, /api/test/chat): administrators switch it on or off */
  const pub = await api.get('/api/admin/settings/test_interface').catch(() => null);
  const pubOn = checkbox('Public text testing page at /test and /api/test/chat (no login; same engine as the resident chat)', !!pub?.value?.enabled);
  const pubCard = pub ? card({ title: 'Public testing page' },
    h('p', { class: 'muted' }, 'Lets QA tools, external AI assistants and testers ask Amigo in text, without voice. Conversations are kept in memory for 30 minutes; questions are not stored or recorded as gaps.'),
    pubOn.el,
    can('collections.manage') ? h('div', { class: 'row' }, h('a', { href: '/test', target: '_blank', rel: 'noopener' }, 'Open /test'),
      btn('Save', { variant: 'primary', onClick: (ev) => withBusy(ev.currentTarget, async () => {
        await api.put('/api/admin/settings/test_interface', { enabled: pubOn.input.checked });
        toast(pubOn.input.checked ? 'Public testing page is on.' : 'Public testing page is off.');
      }) })) : null) : null;
  root.append(pageHead('Test lab', 'Ask questions the way residents do and check which knowledge is used. Answers are quoted from official passages; here they are not cached and do not record gaps.'),
    ...(pubCard ? [pubCard] : []), card(null, form), out);
}

/* =========================================================================================== 11. knowledge gaps */

/** A gap's category says what Amigo did: no answer at all, or an answer found only by fetching an official page live
 * (that page should be added to the indexed knowledge). */
function gapKind(g) {
  const c = g.category || '';
  if (c.startsWith('live:')) {
    const url = c.slice(5);
    return h('span', null, h('span', { class: 'chip info' }, 'Answered by live lookup'), ' ',
      h('a', { href: url, target: '_blank', rel: 'noopener' }, 'page to index'));
  }
  if (!c || c === 'unanswered') return h('span', { class: 'chip danger' }, 'Failed: no answer');
  return c;
}

async function screenGaps(root, query) {
  let status = query.status || 'open';
  const out = h('div');
  async function load() {
    replaceQuery({ status });
    out.replaceChildren(loading());
    try {
      const gaps = await api.get('/api/admin/gaps', { status });
      const action = (g, to, label, variant) => btn(label, { small: true, variant, onClick: (ev) => withBusy(ev.currentTarget, async () => {
        await api.patch(`/api/admin/gaps/${g.id}`, { status: to });
        toast(`Gap marked as ${to}.`); refreshCounts(); await load();
      }) });
      out.replaceChildren(table([
        { label: 'Question', cls: 'wrap', render: (g) => auto(g.question, 'span', 'cell-title') },
        { label: 'Asked', cls: 'num', render: (g) => `${g.occurrences}×` },
        { label: 'Lang', render: (g) => langChip(g.language) },
        { label: 'What happened', cls: 'wrap', render: (g) => gapKind(g) },
        { label: 'Best score', cls: 'num', render: (g) => (g.best_score != null ? Number(g.best_score).toFixed(3) : '—') },
        { label: 'Reported by', render: (g) => g.reported_by || '—' },
        { label: 'Last seen', cls: 'nowrap', render: (g) => h('span', null, timeEl(g.last_seen), h('div', { class: 'small muted' }, 'first ', timeEl(g.first_seen))) },
        { label: '', cls: 'nowrap', render: (g) => (can('sources.write') ? h('span', { class: 'row' },
          status !== 'addressed' && action(g, 'addressed', 'Addressed', 'primary'),
          status !== 'dismissed' && action(g, 'dismissed', 'Dismiss'),
          status !== 'open' && action(g, 'open', 'Reopen')) : null) },
      ], gaps, { empty: `No ${status} gaps` }));
    } catch (e) { out.replaceChildren(errorBox(e)); }
  }
  root.append(pageHead('Knowledge gaps', 'Questions residents asked that the indexed knowledge could not answer: failed questions, and questions answered only by fetching an official page live (index that page).'),
    tabs([{ id: 'open', label: 'Open' }, { id: 'addressed', label: 'Addressed' }, { id: 'dismissed', label: 'Dismissed' }], status, (s) => { status = s; load(); }), out);
  await load();
}

/* =========================================================================================== 12. audit log */

function entityLink(type, id) {
  if (!id) return type || '—';
  if (type === 'source') return link(`#/sources/${id}`, `source #${id}`);
  if (type === 'document' && can('content.preview')) return link(`#/documents/${id}`, `document #${id}`);
  return `${type || ''} #${id}`;
}

async function screenAudit(root, query) {
  const f = {
    action: h('input', { type: 'text', value: query.action || '', placeholder: 'e.g. source.' }),
    actor: h('input', { type: 'text', value: query.actor || '', placeholder: 'user:alice' }),
    entity_type: h('input', { type: 'text', value: query.entity_type || '', placeholder: 'source, document…' }),
    entity_id: h('input', { type: 'text', value: query.entity_id || '' }),
  };
  const tbody = h('tbody');
  const wrap = h('div');
  const more = btn('Load older entries');
  const verifyOut = h('div');
  let lastId = null;
  const row = (a) => h('tr', null,
    h('td', { class: 'num' }, String(a.id)), h('td', { class: 'nowrap' }, timeEl(a.ts)), h('td', null, auto(a.actor)),
    h('td', null, h('code', null, a.action)), h('td', null, entityLink(a.entity_type, a.entity_id)), h('td', { class: 'wrap' }, jsonDetails(a.details)));
  async function load(reset) {
    const params = Object.fromEntries(Object.entries(f).map(([k, el]) => [k, el.value.trim()]));
    if (reset) { replaceQuery(params); lastId = null; tbody.replaceChildren(); wrap.replaceChildren(loading()); }
    const rows = await api.get('/api/admin/audit', { ...params, before_id: lastId || undefined, limit: 100 });
    if (reset) {
      wrap.replaceChildren(rows.length ? h('div', { class: 'table-wrap' }, h('table', null, h('thead', null, h('tr', null,
        ['#', 'When', 'Actor', 'Action', 'Entity', 'Details'].map((x) => h('th', { scope: 'col' }, x)))), tbody)) : emptyState('No audit entries match'));
    }
    rows.forEach((a) => tbody.append(row(a)));
    if (rows.length) lastId = rows[rows.length - 1].id;
    more.hidden = rows.length < 100;
  }
  const reload = () => load(true).catch((e) => wrap.replaceChildren(errorBox(e)));
  Object.values(f).forEach((el) => el.addEventListener('input', debounce(reload, 400)));
  more.addEventListener('click', () => withBusy(more, () => load(false)));
  const verify = btn('Verify integrity', { onClick: (ev) => withBusy(ev.currentTarget, async () => {
    verifyOut.replaceChildren(loading('Verifying the hash chain…'));
    const r = await api.get('/api/admin/audit/verify');
    verifyOut.replaceChildren(r.ok ? h('div', { class: 'notice ok' }, h('strong', null, 'Chain intact. '), `${fmtNum(r.checked)} entries verified; no entry was modified or removed.`)
      : h('div', { class: 'notice danger', role: 'alert' }, h('strong', null, 'Integrity check FAILED. '),
        r.tampered ? `Entry #${r.tampered} was modified after it was written.` : `The chain is broken at entry #${r.broken_at} (an entry before it was removed or altered).`,
        ` ${fmtNum(r.checked)} entries verified before the problem.`));
  }) });
  root.append(pageHead('Audit log', 'Every administrative action, hash-chained so tampering can be detected.', verify), verifyOut,
    card(null, h('div', { class: 'filters' }, field('Action starts with', f.action), field('Actor contains', f.actor), field('Entity type', f.entity_type), field('Entity ID', f.entity_id)),
      wrap, h('div', { class: 'row', style: { marginTop: '.75rem' } }, more)));
  await load(true);
}

/* =========================================================================================== 12b. conversations */

const CONV_PATH = { llm: 'Written by the model', structured: 'From a verified record', cache: 'Repeated (cache)',
  registry: 'Rights overview', multipart: 'Several questions', date_no_match: 'Aliyah date did not match',
  smalltalk: 'Small talk' };

async function screenConversations(root, query) {
  const f = {
    q: h('input', { type: 'search', dir: 'auto', value: query.q || '', placeholder: 'Words in the question or answer' }),
    language: h('select', null, h('option', { value: '' }, 'All languages'),
      WLANGS.map(([code, name]) => h('option', { value: code, selected: query.language === code ? '' : null }, name))),
    days: h('select', null, [['1', 'Last 24 hours'], ['7', 'Last 7 days'], ['30', 'Last 30 days'], ['90', 'Last 90 days']]
      .map(([v, l]) => h('option', { value: v, selected: (query.days || '7') === v ? '' : null }, l))),
    session: h('input', { type: 'text', value: query.session || '', placeholder: 'Conversation id' }),
  };
  const list = h('div', { class: 'conv-list' });
  const wrap = h('div', null, list);
  const more = btn('Load older');
  let lastId = null;
  const item = (c) => {
    const ans = h('div', { class: 'conv-a', dir: 'auto', style: { whiteSpace: 'pre-wrap' } }, c.answer || '— no answer —');
    const meta = [timeEl(c.at), c.language ? (WNAME[c.language] || c.language) : '', c.mode === 'voice' ? 'voice' : 'typed',
      CONV_PATH[c.answer_path] || c.answer_path || c.status || '', c.node ? (/^[0-9a-f]{12}$/.test(c.node) ? 'RunPod' : 'AI PC') : '', c.ms != null ? `${(c.ms / 1000).toFixed(1)} s` : '']
      .filter(Boolean);
    const convLink = c.session ? h('a', { href: `#/conversations?session=${encodeURIComponent(c.session)}&days=90`, title: 'Show this whole conversation' }, 'whole conversation') : null;
    return h('article', { class: 'card', style: { marginBottom: '.6rem' } },
      h('div', { class: 'muted', style: { fontSize: '.85em', display: 'flex', gap: '.6rem', flexWrap: 'wrap' } }, ...meta.map((m) => h('span', null, m)), convLink),
      c.previous ? h('div', { class: 'muted', dir: 'auto', style: { fontSize: '.85em', marginTop: '.3rem' } }, 'Earlier: ', c.previous) : null,
      h('div', { class: 'conv-q', dir: 'auto', style: { fontWeight: 600, margin: '.35rem 0' } }, 'Q: ', c.question),
      ans,
      c.records && c.records.length ? h('div', { class: 'muted', style: { fontSize: '.8em', marginTop: '.3rem' } }, 'Records: ', c.records.join(', ')) : null);
  };
  const params = () => ({ q: f.q.value.trim(), language: f.language.value, days: f.days.value, session: f.session.value.trim() });
  async function load(reset) {
    const p = params();
    if (reset) { replaceQuery(p); lastId = null; list.replaceChildren(loading()); }
    const rows = await api.get('/api/admin/chat-log', { ...p, before_id: lastId || undefined, limit: 100 });
    if (reset) list.replaceChildren();
    if (reset && !rows.length) list.replaceChildren(emptyState('No questions match'));
    rows.forEach((c) => list.append(item(c)));
    if (rows.length) lastId = rows[rows.length - 1].id;
    more.hidden = rows.length < 100;
  }
  const reload = () => load(true).catch((e) => list.replaceChildren(errorBox(e)));
  [f.q, f.session].forEach((el) => el.addEventListener('input', debounce(reload, 400)));
  [f.language, f.days].forEach((el) => el.addEventListener('change', reload));
  more.addEventListener('click', () => withBusy(more, () => load(false)));
  const csv = btn('Download CSV', { onClick: (ev) => withBusy(ev.currentTarget, async () => {
    const qs = new URLSearchParams(Object.entries(params()).filter(([, v]) => v)).toString();
    const a = h('a', { href: await authedBlobUrl(`/api/admin/chat-log.csv?${qs}`), download: 'amigo-conversations.csv' });
    document.body.append(a); a.click(); a.remove();
  }) });
  root.append(pageHead('Conversations', 'Each question residents asked and the answer AMIGO gave, newest first. Kept 90 days.', csv),
    card(null, h('div', { class: 'filters' }, field('Search', f.q), field('Language', f.language), field('Period', f.days), field('Conversation', f.session)),
      wrap, h('div', { class: 'row', style: { marginTop: '.75rem' } }, more)));
  await load(true);
}

/* =========================================================================================== 13. settings */

async function screenSettings(root, query) {
  const items = [can('users.manage') && { id: 'users', label: 'Users' }, can('collections.manage') && { id: 'collections', label: 'Collections' },
    can('clients.manage') && { id: 'clients', label: 'API clients' },
    can('collections.manage') && { id: 'integrations', label: 'Integrations' }].filter(Boolean);
  let tab = items.some((i) => i.id === query.tab) ? query.tab : items[0].id;
  const panel = h('div');
  async function show() {
    replaceQuery({ tab });
    panel.replaceChildren(loading());
    const box = h('div');
    try {
      if (tab === 'users') await usersPanel(box);
      else if (tab === 'collections') await collectionsPanel(box);
      else if (tab === 'integrations') await integrationsPanel(box);
      else await clientsPanel(box);
      panel.replaceChildren(box);
    } catch (e) { panel.replaceChildren(errorBox(e)); }
  }
  root.append(pageHead('Settings', 'Users, collections, the applications allowed to use the knowledge API, and keys of outside services.'),
    tabs(items, tab, (t) => { tab = t; show(); }), panel);
  await show();
}

/* keys of outside services, stored encrypted; the portal only ever learns whether a key is set */
async function integrationsPanel(box) {
  const st = await api.get('/api/admin/settings/runpod');
  const reload = async () => { const b = h('div'); await integrationsPanel(b); box.replaceChildren(...b.childNodes); };
  const isSet = !!(st.value && st.value.api_key_set);
  const keyIn = h('input', { type: 'password', autocomplete: 'off', spellcheck: 'false', dir: 'ltr', minlength: '20', maxlength: '200',
    placeholder: isSet ? 'Enter a new key to replace the stored one' : 'Paste the RunPod API key', 'aria-label': 'RunPod API key' });
  const save = btn(isSet ? 'Replace key' : 'Save key', { variant: 'primary', onClick: async (ev) => {
    const k = keyIn.value.trim();
    if (!k) { toast('Paste the key first.', 'error'); return; }
    await withBusy(ev.currentTarget, async () => {
      await api.put('/api/admin/settings/runpod', { api_key: k });
      keyIn.value = ''; toast('RunPod API key saved (encrypted).'); await reload();
    });
  } });
  const remove = isSet && btn('Remove key', { variant: 'danger', onClick: async () => {
    const ok = await confirmDialog({ title: 'Remove the RunPod API key?', message: 'The stored key is deleted. Anything already running at RunPod is not stopped by this.', confirmLabel: 'Remove', danger: true });
    if (!ok) return;
    await api.put('/api/admin/settings/runpod', { clear_api_key: true }); toast('RunPod API key removed.'); await reload();
  } });
  box.append(card({ title: 'RunPod (cloud GPU)' },
    h('p', { class: 'small muted' }, 'The API key of the RunPod account (runpod.io → Settings → API Keys). It is stored encrypted and never shown again; '
      + 'saving it rents nothing and costs nothing.'),
    h('p', null, isSet ? chip('key set', 'ok') : chip('no key', 'outline'),
      st.updated_by ? h('span', { class: 'small muted' }, ` · changed by ${st.updated_by} `, timeEl(st.updated_at)) : ''),
    field('API key', keyIn), h('div', { class: 'row' }, save, remove || '')));
}

const roleHelp = 'admin: everything · editor: sources, uploads, sync · reviewer: approvals, conflicts, restore · viewer: read-only';
function passwordInput() { return h('input', { type: 'password', minlength: '12', required: true, autocomplete: 'new-password' }); }

async function usersPanel(box) {
  const roles = (state.meta && state.meta.roles) || ['admin', 'editor', 'reviewer', 'viewer'];
  const users = await api.get('/api/admin/users');
  const reload = async () => { const b = h('div'); await usersPanel(b); box.replaceChildren(...b.childNodes); };
  const patch = async (u, body, msg) => { await api.patch(`/api/admin/users/${u.id}`, body); toast(msg); await reload(); return true; };
  const create = btn('Add user', { variant: 'primary', onClick: () => {
    const f = { username: h('input', { type: 'text', required: true, minlength: '3', pattern: '[A-Za-z0-9_.@-]+', autocomplete: 'off' }),
      display_name: h('input', { type: 'text', dir: 'auto' }), role: select(roles, 'viewer'), password: passwordInput() };
    modal({ title: 'Add user', submitLabel: 'Create user',
      content: h('div', null, field('Username', f.username, 'Letters, digits and _ . @ -'), field('Display name', f.display_name),
        field('Role', f.role, roleHelp), field('Initial password', f.password, 'At least 12 characters. Share it securely.')),
      onSubmit: async () => {
        await api.post('/api/admin/users', { username: f.username.value.trim(), display_name: f.display_name.value.trim(), role: f.role.value, password: f.password.value });
        toast('User created.'); await reload(); return true;
      } });
  } });
  box.append(card({ title: 'Users', actions: create }, h('p', { class: 'small muted' }, roleHelp), table([
    { label: 'User', render: (u) => h('span', null, h('strong', null, u.username), u.display_name && h('div', { class: 'small muted', dir: 'auto' }, u.display_name)) },
    { label: 'Role', render: (u) => {
      const sel = select(roles, u.role, { 'aria-label': `Role of ${u.username}`, disabled: u.id === state.me.id });
      sel.addEventListener('change', () => withBusy(sel, () => patch(u, { role: sel.value }, `Role of ${u.username} changed to ${sel.value}.`)).then((r) => { if (!r) sel.value = u.role; }));
      return sel;
    } },
    { label: 'Status', render: (u) => (u.active ? chip('active', 'ok') : chip('deactivated', 'outline')) },
    { label: 'Created', cls: 'nowrap', render: (u) => timeEl(u.created_at) },
    { label: '', cls: 'nowrap', render: (u) => h('span', { class: 'row' },
      u.id !== state.me.id && btn(u.active ? 'Deactivate' : 'Activate', { small: true, variant: u.active ? 'danger' : undefined, onClick: async (ev) => {
        const target = ev.currentTarget;
        if (u.active) {
          const ok = await confirmDialog({ title: `Deactivate ${u.username}?`, message: 'The user can no longer sign in; existing sessions stop working. This can be undone.', confirmLabel: 'Deactivate', danger: true });
          if (!ok) return;
        }
        withBusy(target, () => patch(u, { active: !u.active }, `${u.username} ${u.active ? 'deactivated' : 'activated'}.`));
      } }),
      btn('Reset password', { small: true, onClick: () => {
        const pw = passwordInput();
        modal({ title: `Reset password for ${u.username}`, submitLabel: 'Set password', content: field('New password', pw, 'At least 12 characters.'),
          onSubmit: async () => { await api.patch(`/api/admin/users/${u.id}`, { password: pw.value }); toast('Password changed.'); return true; } });
      } })) },
  ], users, { empty: 'No users' })));
}

async function collectionsPanel(box) {
  const items = await api.get('/api/admin/collections');
  const reload = async () => { const b = h('div'); await collectionsPanel(b); box.replaceChildren(...b.childNodes); };
  const create = btn('Add collection', { variant: 'primary', onClick: () => {
    const f = { key: h('input', { type: 'text', required: true, minlength: '2', pattern: '[a-z0-9_-]+', dir: 'ltr' }), name: h('input', { type: 'text', required: true, dir: 'auto' }),
      description: h('textarea', { dir: 'auto', rows: '2' }), visibility: select([['public', 'Public — available to the residents chatbot'], ['restricted', 'Restricted — only explicitly granted applications and administrators']], 'public') };
    modal({ title: 'Add collection', submitLabel: 'Create',
      content: h('div', null, field('Key', f.key, 'Lowercase letters, digits, - and _. Cannot be changed.'), field('Name', f.name), field('Description', f.description), field('Visibility', f.visibility)),
      onSubmit: async () => {
        await api.post('/api/admin/collections', { key: f.key.value.trim(), name: f.name.value.trim(), description: f.description.value.trim(), visibility: f.visibility.value });
        toast('Collection created.');
        try { state.meta = await api.get('/api/admin/meta'); } catch { /* keep old meta */ }
        await reload(); return true;
      } });
  } });
  box.append(card({ title: 'Collections', actions: create }, h('p', { class: 'small muted' }, 'Collections group sources. API clients are granted access per collection; restricted collections are hidden from editors and viewers.'),
    table([
      { label: 'Key', render: (c) => h('code', null, c.key) },
      { label: 'Name', cls: 'wrap', render: (c) => [auto(c.name, 'strong'), c.description && h('div', { class: 'small muted', dir: 'auto' }, c.description)] },
      { label: 'Visibility', render: (c) => chip(c.visibility, c.visibility === 'restricted' ? 'warn' : 'ok') },
      { label: 'Sources', cls: 'num', render: (c) => fmtNum(c.sources) },
    ], items, { empty: 'No collections' })));
}

async function clientsPanel(box) {
  const items = await api.get('/api/admin/clients');
  const reload = async () => { const b = h('div'); await clientsPanel(b); box.replaceChildren(...b.childNodes); };
  const create = btn('Add API client', { variant: 'primary', onClick: async () => {
    const name = h('input', { type: 'text', required: true, minlength: '2', maxlength: '120' });
    const colls = collections().map((c) => checkbox(`${c.name} (${c.key})${c.visibility === 'restricted' ? ' — restricted' : ''}`, c.key === 'public', { value: c.key }));
    const res = await modal({ title: 'Add API client', submitLabel: 'Create and show key',
      content: h('div', null, field('Application name', name, 'e.g. residents-chatbot'),
        h('fieldset', null, h('legend', null, 'Collections it may read'), h('div', { class: 'checks' }, colls.map((c) => c.el)))),
      onSubmit: async () => {
        const chosen = colls.filter((c) => c.input.checked).map((c) => c.input.value);
        if (!chosen.length) throw new ApiError(0, 'Select at least one collection.');
        return api.post('/api/admin/clients', { name: name.value.trim(), collections: chosen });
      } });
    if (!res) return;
    await reload();
    const keyInput = h('input', { type: 'text', readonly: true, value: res.api_key, dir: 'ltr', 'aria-label': 'API key' });
    const copy = btn('Copy', { variant: 'primary', onClick: async () => {
      try { await navigator.clipboard.writeText(res.api_key); toast('API key copied.'); } catch {
        keyInput.select(); toast('Press Ctrl+C to copy the selected key.', 'warn');
      }
    } });
    keyInput.addEventListener('focus', () => keyInput.select());
    infoDialog(`API key for ${res.name}`, h('div', null, h('div', { class: 'notice warn' }, h('strong', null, 'Shown only once. '), res.note || 'Store it in the consuming application now.'),
      h('div', { class: 'secret-box' }, keyInput, copy), h('p', { class: 'small muted' }, 'Send it in the X-API-Key header.')), false);
  } });
  box.append(card({ title: 'API clients', actions: create }, h('p', { class: 'small muted' }, 'Applications (such as the Amigo chatbot) that may query the knowledge API.'), table([
    { label: 'Name', render: (c) => h('strong', null, c.name) },
    { label: 'Key prefix', render: (c) => h('code', null, `mks_${c.key_prefix}_…`) },
    { label: 'Collections', render: (c) => h('span', { class: 'chips' }, (c.collections || []).map((k) => chip(k, 'outline'))) },
    { label: 'Status', render: (c) => (c.active ? chip('active', 'ok') : chip('revoked', 'danger')) },
    { label: 'Created', cls: 'nowrap', render: (c) => timeEl(c.created_at) },
    { label: '', render: (c) => (c.active ? btn('Revoke', { small: true, variant: 'danger', onClick: async () => {
      const ok = await confirmDialog({ title: `Revoke ${c.name}?`, message: 'The application immediately loses access to the knowledge API. This cannot be undone; a new client must be created.', confirmLabel: 'Revoke', danger: true });
      if (!ok) return;
      const r = await withBusy(null, () => api.post(`/api/admin/clients/${c.id}/revoke`));
      if (r) { toast(`${c.name} revoked.`); await reload(); }
    } }) : null) },
  ], items, { empty: 'No API clients' })));
}

/* =========================================================================================== 14. knowledge health */

/** Confirm and queue a background rebuild of one source's keyword search index. Resolves to the API result or null. */
async function reindexSource(s) {
  const ok = await confirmDialog({ title: `Reindex "${s.name}"?`, confirmLabel: 'Reindex',
    message: h('div', null,
      h('p', null, 'Rebuilds the keyword search index of all content of this source. Documents are not fetched again.'),
      h('p', null, 'It runs in the background; follow it under Monitoring → Jobs.')) });
  if (!ok) return null;
  const r = await withBusy(null, () => api.post(`/api/admin/sources/${s.id}/reindex`));
  if (r) toast(`Reindex queued (job #${r.job_id}).`);
  return r || null;
}

const fmtHours = (n) => {
  if (n == null) return '—';
  const v = Number(n);
  if (v < 1) return '<1 h';
  return v < 72 ? `${Math.round(v)} h` : `${Math.round(v / 24)} d`;
};
function freshnessText(r) {
  const every = r.interval_hours ? `every ${Number.isInteger(r.interval_hours) ? r.interval_hours : Number(r.interval_hours).toFixed(1)} h` : 'manual only';
  return r.age_hours == null ? `never synced, ${every}` : `synced ${fmtHours(r.age_hours)} ago, ${every}`;
}

/** Chips with the number of sources in each state; hrefFor(state) makes them links. */
function knowledgeStateSummary(rows, hrefFor) {
  if (!rows.length) return emptyState('No sources yet');
  const counts = {};
  rows.forEach((r) => { counts[r.state] = (counts[r.state] || 0) + 1; });
  const states = [...Object.keys(KNOWLEDGE_STATES), ...Object.keys(counts).filter((k) => !KNOWLEDGE_STATES[k])];
  const attention = (counts.stale || 0) + (counts.errors || 0) + (counts.never_synced || 0);
  return h('div', null,
    h('div', { class: 'state-summary' }, states.filter((st) => counts[st]).map((st) => {
      const inner = [h('span', { class: 'n' }, fmtNum(counts[st])), statusChip(st)];
      return hrefFor ? h('a', { href: hrefFor(st), class: 'state-count', title: KNOWLEDGE_STATES[st] || '' }, inner)
        : h('span', { class: 'state-count', title: KNOWLEDGE_STATES[st] || '' }, inner);
    })),
    h('p', { class: 'small muted', style: { marginTop: '.5rem' } }, attention
      ? `${attention} of ${rows.length} source(s) need attention.` : `All ${rows.length} source(s) are healthy or intentionally disabled.`));
}

async function screenKnowledgeHealth(root, query) {
  let filter = KNOWLEDGE_STATES[query.state] || query.state === 'attention' ? query.state : '';
  let rows = [];
  const summary = h('div');
  const tabBox = h('div');
  const out = h('div');
  const stamp = h('span', { class: 'small muted' });

  const actions = (r) => (can('sources.sync') ? h('span', { class: 'row' },
    r.enabled && r.type !== 'files' && btn('Sync now', { small: true, onClick: (ev) => withBusy(ev.currentTarget, async () => {
      const res = await api.post(`/api/admin/sources/${r.id}/sync`);
      toast(`Synchronization queued (job #${res.job_id}).`);
      await load(true);
    }) }),
    btn('Reindex', { small: true, onClick: async () => { if (await reindexSource(r)) await load(true); } })) : null);

  function draw() {
    const visible = filter === 'attention' ? rows.filter((r) => ['stale', 'errors', 'never_synced'].includes(r.state))
      : filter ? rows.filter((r) => r.state === filter) : rows;
    summary.replaceChildren(knowledgeStateSummary(rows, null));
    const counts = {};
    rows.forEach((r) => { counts[r.state] = (counts[r.state] || 0) + 1; });
    tabBox.replaceChildren(tabs([{ id: '', label: 'All', badge: rows.length, badgeTone: 'outline' },
      { id: 'attention', label: 'Needs attention', badge: (counts.stale || 0) + (counts.errors || 0) + (counts.never_synced || 0), badgeTone: 'warn' },
      ...Object.keys(KNOWLEDGE_STATES).filter((st) => counts[st]).map((st) => ({ id: st, label: humanize(st), badge: counts[st], badgeTone: 'outline' }))],
    filter, (f) => { filter = f; replaceQuery({ state: f }); draw(); }));
    out.replaceChildren(table([
      { label: 'Source', cls: 'wrap', render: (r) => [link(`#/sources/${r.id}`, r.name, { class: 'cell-title', dir: 'auto' }),
        h('div', { class: 'chips', style: { marginTop: '.2rem' } }, chip(SOURCE_TYPES[r.type] || humanize(r.type), 'outline'), authorityChip(r.authority_level))] },
      { label: 'State', render: (r) => h('span', { title: KNOWLEDGE_STATES[r.state] || '' }, statusChip(r.state),
        r.status && r.status !== 'idle' && r.status !== r.state ? h('div', { class: 'small muted' }, humanize(r.status)) : null) },
      { label: 'Freshness', cls: 'fresh', render: (r) => h('span', null, h('span', { title: r.last_success ? `Last success: ${parseDate(r.last_success).toLocaleString()}` : '' }, freshnessText(r)),
        r.next_sync_at && h('div', { class: 'small muted' }, 'next ', timeEl(r.next_sync_at))) },
      { label: 'Indexed / active', cls: 'num', render: (r) => h('span', { class: r.documents_indexed < r.documents_active ? 'warn-text' : null,
        title: r.documents_indexed < r.documents_active ? 'Some active documents have no active index chunks' : '' },
      `${fmtNum(r.documents_indexed)} / ${fmtNum(r.documents_active)}`) },
      { label: 'Open errors', cls: 'num', render: (r) => (r.open_errors ? link(hashFor('/monitoring', { tab: 'errors', source: r.id }),
        h('span', { class: 'badge' }, String(r.open_errors)), { 'aria-label': `${r.open_errors} open errors of ${r.name}`, title: 'Show these errors' }) : '0') },
      { label: '', cls: 'nowrap', render: actions },
    ], visible, { empty: filter ? `No ${filter === 'attention' ? 'sources needing attention' : `${humanize(filter)} sources`}` : 'No sources',
      caption: 'Knowledge health per source' }));
    // Label every cell so the table can collapse into cards on narrow screens.
    const heads = [...out.querySelectorAll('thead th')].map((th) => th.textContent);
    out.querySelectorAll('tbody tr').forEach((tr) => [...tr.children].forEach((td, i) => { if (heads[i]) td.dataset.label = heads[i]; }));
    const wrap = out.querySelector('.table-wrap');
    if (wrap) wrap.classList.add('cards-mobile');
  }

  async function load(silent) {
    if (!silent) out.replaceChildren(loading());
    try {
      rows = await api.get('/api/admin/knowledge/health');
      stamp.replaceChildren('Updated ', h('time', null, new Date().toLocaleTimeString()), ' · refreshes every 15 seconds');
      draw();
    } catch (e) { if (!silent || e.status !== 401) out.replaceChildren(errorBox(e)); }
  }

  const timer = setInterval(() => { if (document.visibilityState === 'visible' && out.isConnected) load(true); }, 15000);
  onLeave(() => clearInterval(timer));
  root.append(pageHead('Knowledge health', 'Freshness, indexing and errors of every source.',
    btn('Refresh', { onClick: (ev) => withBusy(ev.currentTarget, () => load(true)) })),
  card(null, summary), tabBox, card(null, h('div', { class: 'row', style: { marginBottom: '.5rem' } }, stamp), out));
  await load();
}

/* =========================================================================================== 15. translations */

async function screenTranslations(root) {
  const [docs, pending] = await Promise.all([
    api.get('/api/admin/documents', { stale_translations: true }),
    api.get('/api/admin/approvals', { kind: 'translation_update', status: 'pending' }),
  ]);
  const title = (d) => (can('content.preview') ? link(`#/documents/${d.id}`, d.title || '(untitled)', { class: 'cell-title', dir: 'auto' })
    : auto(d.title || '(untitled)', 'span', 'cell-title'));
  root.append(pageHead('Translations', 'Translations whose original document changed, and translation updates waiting for a reviewer.'),
    card({ title: `Outdated translations (${docs.length})` },
      h('p', { class: 'small muted' }, 'The original changed after these translations were made. Open the translation to review and update it.'),
      table([
        { label: 'Translation', cls: 'wrap', render: (d) => title(d) },
        { label: 'Lang', render: (d) => langChip(d.language) },
        { label: 'Original', cls: 'nowrap', render: (d) => (d.original_id ? (can('content.preview') ? link(`#/documents/${d.original_id}`, `Document #${d.original_id}`) : `#${d.original_id}`) : '—') },
        { label: 'Source', render: (d) => link(`#/sources/${d.source_id}`, d.source, { dir: 'auto' }) },
        { label: 'Status', render: (d) => statusChip(d.status) },
        { label: 'Updated', cls: 'nowrap', render: (d) => timeEl(d.updated_at) },
      ], docs, { empty: 'No outdated translations', emptyText: 'Every translation matches the current version of its original.', caption: 'Outdated translations' })),
    card({ title: `Translation updates awaiting approval (${pending.length})`, actions: link(hashFor('/approvals', { kind: 'translation_update' }), 'Open in Approvals') },
      pending.length ? h('ul', { class: 'list' }, pending.map((a) => h('li', null,
        link(hashFor('/approvals', { kind: 'translation_update', id: a.id }), a.title || `Request #${a.id}`, { class: 'item-title', dir: 'auto' }),
        h('div', { class: 'row small muted' }, a.source && auto(a.source), timeEl(a.created_at),
          a.document_id && can('content.preview') ? link(`#/documents/${a.document_id}`, `Document #${a.document_id}`) : null),
        a.reasons && a.reasons.length ? h('div', { class: 'small', dir: 'auto' }, a.reasons.slice(0, 2).join(' · ')) : null)))
        : emptyState('Nothing waiting', 'No translation updates need a reviewer decision.')));
}

/* =========================================================================================== 16. assistant: categories */

const CATEGORY_KEY = '/api/admin/settings/assistant.categories';

function categoryPreview(c, lang) {
  const label = (c.labels || {})[lang];
  const fallback = !label && (c.labels || {}).he;
  return h('div', { class: ['cat-preview', !c.enabled && 'off'], dataset: { color: c.color || '' } },
    h('span', { class: 'cat-icon', 'aria-hidden': 'true' }, (c.icon || '?').slice(0, 2).toUpperCase()),
    h('span', { class: 'cat-text' },
      h('span', { class: 'cat-label', dir: 'auto', lang: label ? lang : 'he' }, label || fallback || '(no label)'),
      h('span', { class: 'cat-meta' }, `${c.icon || 'no icon'} · ${c.color || 'no color'}`, fallback ? ' · Hebrew shown, translation missing' : '')));
}
/** Languages missing a label or a question; Hebrew first. */
function missingLangs(c) {
  return ASSISTANT_LANGS.map(([code]) => code).filter((code) => !String((c.labels || {})[code] || '').trim() || !String((c.prompts || {})[code] || '').trim());
}

async function screenCategories(root, query) {
  const editable = can('collections.manage');
  let data = await api.get(CATEGORY_KEY);
  const icons = data.icons || [];
  const colors = data.colors || [];
  const clone = (v) => JSON.parse(JSON.stringify(v));
  let cats = clone((data.value && data.value.categories) || []);
  let selected = cats.length ? 0 : -1;
  let previewLang = ASSISTANT_LANGS.some(([c]) => c === query.lang) ? query.lang : 'he';
  let editLang = 'he';
  let dirty = false;

  const meta = h('p', { class: 'small muted' });
  const listBox = h('div');
  const editBox = h('div');
  const problem = h('div', { role: 'alert' });
  const dirtyChip = chip('unsaved changes', 'warn', { hidden: true });
  const saveBtn = btn('Save', { variant: 'primary', disabled: !editable });
  const addBtn = btn('+ Add category', { small: true });
  const previewSel = select(ASSISTANT_LANGS.map(([c, n]) => [c, n]), previewLang, { 'aria-label': 'Preview language' });

  const beforeUnload = (ev) => { if (dirty) { ev.preventDefault(); ev.returnValue = ''; } };
  window.addEventListener('beforeunload', beforeUnload);
  onLeave(() => window.removeEventListener('beforeunload', beforeUnload));

  function setDirty(v = true) { dirty = v; dirtyChip.hidden = !v; }
  function drawMeta() {
    meta.replaceChildren(data.updated_at ? h('span', null, 'Last changed ', timeEl(data.updated_at), data.updated_by ? ` by ${data.updated_by}` : '')
      : 'Using the built-in defaults.', editable ? '' : ' Read-only: editing needs the collections permission.');
  }

  function drawList() {
    addBtn.disabled = !editable || cats.length >= 12;
    addBtn.title = cats.length >= 12 ? 'At most 12 categories' : '';
    if (!cats.length) { listBox.replaceChildren(emptyState('No categories', 'Add at least one category; the server requires 1 to 12.')); return; }
    listBox.replaceChildren(h('ul', { class: 'cat-list' }, cats.map((c, i) => {
      const miss = missingLangs(c);
      const en = checkbox('Shown', c.enabled !== false, { disabled: !editable, 'aria-label': `Show category ${c.id}` });
      en.input.addEventListener('change', () => { c.enabled = en.input.checked; setDirty(); drawList(); if (i === selected) drawEditor(); });
      const move = (d) => () => {
        const j = i + d;
        [cats[i], cats[j]] = [cats[j], cats[i]];
        if (selected === i) selected = j; else if (selected === j) selected = i;
        setDirty(); drawList();
        const b = listBox.querySelectorAll('.cat-item')[j];
        if (b) b.querySelector(d < 0 ? '[data-move="up"]' : '[data-move="down"]')?.focus();
      };
      return h('li', { class: ['cat-item', i === selected && 'selected'] },
        h('button', { type: 'button', class: 'cat-select', 'aria-current': String(i === selected), 'aria-label': `Edit category ${c.id}`,
          onClick: () => { selected = i; drawList(); drawEditor(); editBox.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); } },
        categoryPreview(c, previewLang)),
        h('div', { class: 'cat-tools' },
          h('code', { class: 'small' }, c.id || '(no id)'),
          miss.includes('he') ? chip('Hebrew missing', 'danger') : miss.length ? chip(`${miss.length} translation(s) missing`, 'warn', { title: miss.map(langName).join(', ') }) : chip('all languages', 'ok'),
          h('span', { class: 'spacer' }),
          en.el,
          editable && h('span', { class: 'cat-buttons' }, btn('↑', { small: true, disabled: i === 0, title: 'Move up', 'aria-label': `Move ${c.id} up`, dataset: { move: 'up' }, onClick: move(-1) }),
          editable && btn('↓', { small: true, disabled: i === cats.length - 1, title: 'Move down', 'aria-label': `Move ${c.id} down`, dataset: { move: 'down' }, onClick: move(1) }),
          editable && btn('Delete', { small: true, variant: 'danger', onClick: async () => {
            const ok = await confirmDialog({ title: `Delete category "${c.id}"?`, confirmLabel: 'Delete', danger: true,
              message: 'The card and all its translations are removed. Nothing changes for residents until you save.' });
            if (!ok) return;
            cats.splice(i, 1);
            if (selected >= cats.length) selected = cats.length - 1;
            setDirty(); drawList(); drawEditor();
          } }))));
    })));
  }

  function drawEditor() {
    const c = cats[selected];
    if (!c) { editBox.replaceChildren(card(null, emptyState('No category selected'))); return; }
    c.labels = c.labels || {}; c.prompts = c.prompts || {};
    const changed = () => { setDirty(); refreshBadges(); drawList(); };
    const id = h('input', { type: 'text', dir: 'ltr', required: true, pattern: '[A-Za-z0-9_-]+', maxlength: '40', value: c.id || '' });
    id.addEventListener('input', () => { c.id = id.value.trim(); changed(); });
    const icon = select([...(icons.includes(c.icon) ? [] : [['', '— choose —']]), ...icons.map((x) => [x, x])], c.icon || '');
    icon.addEventListener('change', () => { c.icon = icon.value; changed(); });
    const color = select([...(colors.includes(c.color) ? [] : [['', '— choose —']]), ...colors.map((x) => [x, x])], c.color || '');
    const swatch = h('span', { class: 'swatch', dataset: { color: c.color || '' }, 'aria-hidden': 'true' });
    color.addEventListener('change', () => { c.color = color.value; swatch.dataset.color = color.value; changed(); });

    const panes = {};
    for (const [code, native, english] of ASSISTANT_LANGS) {
      const dir = RTL_LANGS.includes(code) ? 'rtl' : 'ltr';
      const label = h('input', { type: 'text', dir, lang: code, maxlength: '120', value: c.labels[code] || '', required: code === 'he' });
      const prompt = h('textarea', { dir, lang: code, rows: '4', maxlength: '600', required: code === 'he' }, c.prompts[code] || '');
      label.addEventListener('input', () => { c.labels[code] = label.value; changed(); });
      prompt.addEventListener('input', () => { c.prompts[code] = prompt.value; changed(); });
      panes[code] = h('div', { role: 'tabpanel', 'aria-label': english, hidden: code !== editLang },
        field(`Card text (${english})${code === 'he' ? ' — required' : ''}`, label, 'What residents see on the card. Up to 120 characters.'),
        field(`Question sent to Amigo (${english})${code === 'he' ? ' — required' : ''}`, prompt, 'Sent as the resident\'s question when the card is tapped. Up to 600 characters.'));
    }
    const strip = tabs(ASSISTANT_LANGS.map(([code, native]) => ({ id: code, label: h('span', { lang: code }, native), badge: 'missing', badgeTone: code === 'he' ? '' : 'warn' })),
      editLang, (code) => { editLang = code; Object.entries(panes).forEach(([k, p]) => { p.hidden = k !== code; }); });
    function refreshBadges() {
      const miss = missingLangs(c);
      strip.querySelectorAll('[role="tab"]').forEach((b, i) => {
        const code = ASSISTANT_LANGS[i][0];
        const badge = b.querySelector('.badge');
        const noLabel = !String(c.labels[code] || '').trim();
        const noPrompt = !String(c.prompts[code] || '').trim();
        badge.hidden = !miss.includes(code);
        badge.textContent = noLabel && noPrompt ? 'missing' : noLabel ? 'no card text' : 'no question';
      });
    }
    refreshBadges();
    const preview = h('div', { class: 'cat-preview-row' }, ASSISTANT_LANGS.map(([code]) => h('div', { class: 'small' }, h('span', { class: 'muted' }, code), categoryPreview(c, code))));
    editBox.replaceChildren(card({ title: `Edit category: ${c.id || '(new)'}`, level: 'h2' },
      h('fieldset', { class: 'bare', disabled: !editable },
        h('div', { class: 'fields' },
          field('ID', id, 'Letters, digits, - and _. Unique; used in statistics.'),
          field('Icon', icon),
          field('Color', h('span', { class: 'swatch-select' }, swatch, color))),
        strip, Object.values(panes)),
      h('details', null, h('summary', null, 'Preview in all languages'), preview)));
  }

  previewSel.addEventListener('change', () => { previewLang = previewSel.value; replaceQuery({ lang: previewLang === 'he' ? '' : previewLang }); drawList(); });
  addBtn.addEventListener('click', () => {
    let n = cats.length + 1;
    while (cats.some((c) => c.id === `category-${n}`)) n += 1;
    cats.push({ id: `category-${n}`, icon: icons[0] || '', color: colors[0] || '', enabled: true, labels: {}, prompts: {} });
    selected = cats.length - 1; editLang = 'he';
    setDirty(); drawList(); drawEditor();
    editBox.scrollIntoView({ behavior: 'smooth', block: 'start' });
    const first = editBox.querySelector('input'); if (first) first.focus({ preventScroll: true });
  });
  saveBtn.addEventListener('click', () => withBusy(saveBtn, async () => {
    problem.replaceChildren();
    const payload = { categories: cats.map((c) => ({ ...c, id: String(c.id || '').trim(),
      labels: Object.fromEntries(Object.entries(c.labels || {}).map(([k, v]) => [k, String(v).trim()]).filter(([, v]) => v)),
      prompts: Object.fromEntries(Object.entries(c.prompts || {}).map(([k, v]) => [k, String(v).trim()]).filter(([, v]) => v)) })) };
    let r;
    try { r = await api.put(CATEGORY_KEY, payload); } catch (e) {
      if (e.status === 422 || e.status === 0) {
        problem.replaceChildren(h('div', { class: 'notice danger' }, h('strong', null, 'Not saved. '), auto(e.detail || e.message)));
        problem.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      }
      throw e;
    }
    const keepId = cats[selected] && cats[selected].id;
    cats = clone(r.value.categories);
    selected = Math.max(0, cats.findIndex((c) => c.id === keepId));
    data = await api.get(CATEGORY_KEY).catch(() => data);
    setDirty(false); drawMeta(); drawList(); drawEditor();
    toast('Categories saved. Residents see them within a minute.');
  }));
  const resetBtn = editable ? btn('Reset to defaults', { variant: 'danger', onClick: async (ev) => {
    const target = ev.currentTarget;
    const ok = await confirmDialog({ title: 'Reset categories to the defaults?', confirmLabel: 'Reset', danger: true,
      message: 'All categories, their order and every translation are replaced by the built-in defaults. Your changes cannot be recovered.' });
    if (!ok) return;
    await withBusy(target, async () => {
      const r = await api.del(CATEGORY_KEY);
      cats = clone(r.value.categories); selected = cats.length ? 0 : -1;
      data = await api.get(CATEGORY_KEY).catch(() => data);
      problem.replaceChildren();
      setDirty(false); drawMeta(); drawList(); drawEditor();
      toast('Categories reset to the defaults.');
    });
  } }) : null;

  drawMeta(); drawList(); drawEditor();
  root.append(pageHead('Categories & translations', 'The cards residents see when they open Amigo, and the question each card asks.',
    editable ? [dirtyChip, resetBtn, saveBtn] : null),
  meta, problem,
  h('div', { class: 'split cat-split' },
    card({ title: 'Categories', actions: [field('Preview language', previewSel), editable && addBtn] }, listBox),
    editBox),
  editable ? h('div', { class: 'row end' }, btn('Save', { variant: 'primary', onClick: () => saveBtn.click() })) : null);
}

/* =========================================================================================== 18. the mayor's welcome */

const WLANGS = [['he', 'עברית'], ['en', 'English'], ['fr', 'Français'], ['es', 'Español'], ['ru', 'Русский'], ['am', 'አማርኛ']];
const WNAME = Object.fromEntries(WLANGS);
const KIND_LABEL = { synthetic: 'Synthetic voice (not the mayor)', mayor_clone: "Mayor's cloned voice (consented)", mayor_recording: "Mayor's own recording" };

async function authedBlobUrl(path) {
  const res = await fetch(path, { headers: { Authorization: `Bearer ${state.token}` }, cache: 'no-store' });
  if (!res.ok) throw new ApiError(res.status, `${res.status}`);
  return URL.createObjectURL(await res.blob());
}

function cuePlayer(rec) {
  const audio = h('audio', { controls: true, preload: 'none', style: { width: '100%' } });
  const line = h('p', { class: 'cue-line', dir: 'auto' }, rec.cues?.[0]?.text || '');
  let loaded = false;
  audio.addEventListener('play', async () => {
    if (loaded) return;
    loaded = true;
    try { audio.src = await authedBlobUrl(`/api/admin/welcome/recordings/${rec.id}/audio`); audio.play(); } catch (e) { toast('Could not load the audio', 'danger'); }
  });
  audio.addEventListener('timeupdate', () => {
    const t = audio.currentTime;
    const c = (rec.cues || []).find((x) => t >= x.start && t <= x.end + 0.4);
    if (c && line.textContent !== c.text) line.textContent = c.text;
  });
  return h('div', { class: 'cue-player' }, audio, line);
}

function videoPreview(r) {
  const v = h('video', { controls: true, preload: 'none', playsinline: true, class: 'talking-preview' });
  let loaded = false;
  v.addEventListener('play', async () => { if (loaded) return; loaded = true; v.src = await authedBlobUrl(`/api/admin/welcome/recordings/${r.id}/video`); v.play(); });
  return h('div', null, chip(`Animated photo · ${r.video_engine}`, 'info'), v);
}
function videoUpload(r) {
  const f = h('input', { type: 'file', accept: 'video/mp4,video/webm,video/quicktime' });
  const eng = h('input', { type: 'text', dir: 'ltr', placeholder: 'Tool used (e.g. SadTalker, HeyGen)' });
  return h('details', null, h('summary', null, 'Add the animated photo (lip-synced to this recording)'),
    h('p', { class: 'small muted' }, 'Allowed only under a consent for an animated likeness. Its length must match this recording; it is published with it after approval.'),
    h('div', { class: 'row' }, f, eng, btn('Upload video', { small: true, onClick: (ev) => withBusy(ev.currentTarget, async () => {
      if (!f.files[0]) throw new ApiError(0, 'Choose a video');
      const fd = new FormData(); fd.append('file', f.files[0]); fd.append('engine', eng.value.trim());
      await api.upload(`/api/admin/welcome/recordings/${r.id}/video`, fd); toast('Video attached.'); render(); }) })));
}

async function screenWelcome(root) {
  const editable = can('collections.manage');
  const approver = can('approvals.decide');
  const st = await api.get('/api/admin/welcome');
  const setting = st.setting || {};
  const scripts = Object.fromEntries((st.scripts || []).map((x) => [x.language, x]));
  const recsBy = {};
  for (const r of st.recordings || []) (recsBy[r.language] ||= []).push(r);
  const publishedCount = (st.recordings || []).filter((r) => r.published).length;
  const likenessLangs = new Set((st.consents || []).filter((c) => c.active && c.allows_likeness).flatMap((c) => c.languages || []));

  /* ---- switch */
  const enabled = checkbox('Show the welcome to residents (only published languages appear)', !!setting.enabled);
  const showPhoto = checkbox("Show the mayor's photo (only when its use is authorized)", setting.show_photo !== false);
  const spoken = select([['he', 'Hebrew; other languages get subtitles unless they have their own published recording (recommended)'], ['each', 'A separate recording per language']], setting.spoken || 'he');
  const saveSet = btn('Save', { variant: 'primary', onClick: (ev) => withBusy(ev.currentTarget, async () => {
    await api.put('/api/admin/welcome/setting', { enabled: enabled.input.checked, show_photo: showPhoto.input.checked, spoken: spoken.value });
    toast('Welcome settings saved.'); render();
  }) });
  const statusCard = card({ title: 'Status' },
    h('div', { class: 'chips' },
      chip(setting.enabled ? 'Shown to residents' : 'Off', setting.enabled ? 'ok' : 'outline'),
      chip(`${publishedCount} language(s) published`, publishedCount ? 'ok' : 'warn'),
      chip(st.consents?.some((c) => c.active) ? 'Voice consent on file' : 'No voice consent', st.consents?.some((c) => c.active) ? 'ok' : 'outline')),
    h('fieldset', { class: 'bare', disabled: !editable },
      h('div', { class: 'checks' }, enabled.el, showPhoto.el),
      field('Spoken language', spoken, 'With Hebrew: publish the Hebrew recording, and approve each translation; it appears as subtitles timed sentence by sentence (keep the same number of sentences).'),
      editable && h('div', { class: 'row end' }, saveSet)));

  /* ---- photo */
  const ph = st.photo;
  const img = h('img', { class: 'mayor-photo', alt: "Mayor's photo", hidden: true });
  if (ph) authedBlobUrl('/api/admin/welcome/photo').then((u) => { img.src = u; img.hidden = false; }).catch(() => {});
  const photoFile = h('input', { type: 'file', accept: 'image/jpeg,image/png' });
  const photoSource = h('input', { type: 'text', dir: 'ltr', placeholder: 'Where the photo comes from' });
  const photoCredit = h('input', { type: 'text', dir: 'auto', placeholder: 'Photo credit' });
  const photoAuth = checkbox('The municipality authorized using this photo in Amigo', !!ph?.authorized);
  const photoNote = h('input', { type: 'text', dir: 'auto', value: ph?.note || '', placeholder: 'Who authorized it, and how (e.g. spokesperson by email, date)' });
  const photoCard = card({ title: "Mayor's photo" },
    h('div', { class: 'photo-row' }, img,
      h('div', null,
        ph ? kv([['Source', auto(ph.source || '—')], ['Credit', auto(ph.credit || '—')], ['Use authorized', chip(ph.authorized ? 'yes' : 'not yet', ph.authorized ? 'ok' : 'warn')],
          ['Note', auto(ph.note || '—')], ['Updated', h('span', null, timeEl(ph.updated_at), ` by ${ph.updated_by}`)]]) : emptyState('No photo yet'),
        h('fieldset', { class: 'bare', disabled: !editable },
          h('div', { class: 'checks' }, photoAuth.el), field('Authorization note', photoNote),
          editable && h('div', { class: 'row end' },
            ph ? btn('Save authorization', { onClick: (ev) => withBusy(ev.currentTarget, async () => {
              await api.put('/api/admin/welcome/photo', { authorized: photoAuth.input.checked, note: photoNote.value.trim() }); toast('Saved.'); render(); }) }) : null),
          h('details', null, h('summary', null, ph ? 'Replace the photo' : 'Upload a photo'),
            field('Image', photoFile), field('Source', photoSource), field('Credit', photoCredit),
            editable && btn('Upload', { variant: 'primary', onClick: (ev) => withBusy(ev.currentTarget, async () => {
              if (!photoFile.files[0]) throw new ApiError(0, 'Choose an image');
              const fd = new FormData(); fd.append('file', photoFile.files[0]); fd.append('source', photoSource.value); fd.append('credit', photoCredit.value);
              fd.append('authorized', photoAuth.input.checked ? 'true' : 'false'); fd.append('note', photoNote.value);
              await api.upload('/api/admin/welcome/photo', fd); toast('Photo saved.'); render(); }) }))))));

  /* ---- per language: script + recordings */
  const langCards = WLANGS.map(([code, name]) => {
    const sc = scripts[code] || { text: '', status: 'draft', origin: code === 'en' ? 'original' : 'ai_translated' };
    const ta = h('textarea', { rows: '6', dir: 'auto', lang: code, maxlength: '1500' }, sc.text || '');
    const origin = select([['original', 'Original'], ['ai_translated', 'AI-translated (needs review)'], ['human_translated', 'Translated by a person']], sc.origin);
    const recs = recsBy[code] || [];
    const saveScript = btn('Save text', { onClick: (ev) => withBusy(ev.currentTarget, async () => {
      const r = await api.put(`/api/admin/welcome/scripts/${code}`, { text: ta.value.trim(), origin: origin.value });
      toast(r.status === 'draft' ? 'Saved. The changed text needs approval again.' : 'Saved.'); render(); }) });
    const approveScript = sc.status !== 'approved' ? btn("Mark approved by the mayor's office", { onClick: async (ev) => {
      const target = ev.currentTarget;
      const r = await confirmDialog({ title: `Approve the ${name} welcome text?`, confirmLabel: 'Approve', note: true, noteRequired: true,
        noteLabel: "Who in the mayor's office approved it, and how", message: 'Record the approval exactly as it was given. Published recordings must read an approved text.' });
      if (!r) return;
      await withBusy(target, () => api.post(`/api/admin/welcome/scripts/${code}/approve`, { note: r.note })); toast('Text approved.'); render();
    } }) : null;
    const upFile = h('input', { type: 'file', accept: 'audio/*' });
    const upload = h('details', null, h('summary', null, "Upload the mayor's own recording"),
      h('p', { class: 'small muted' }, 'Needs an active consent record. Read exactly the approved text.'), upFile,
      btn('Upload', { onClick: (ev) => withBusy(ev.currentTarget, async () => {
        if (!upFile.files[0]) throw new ApiError(0, 'Choose a recording');
        const fd = new FormData(); fd.append('file', upFile.files[0]);
        await api.upload(`/api/admin/welcome/recordings/${code}/upload`, fd); toast('Recording uploaded.'); render(); }) }));
    const recRows = recs.map((r) => {
      const pr = r.pronunciation || {};
      const cer = typeof pr.cer === 'number' ? pr.cer : null;
      const prChip = cer == null ? chip(pr.error ? 'check failed' : 'not checked', 'outline', { title: pr.error || '' })
        : chip(`${Math.round((1 - cer) * 100)}% understood`, cer <= 0.08 ? 'ok' : cer <= 0.2 ? 'warn' : 'danger', { title: `Heard back: ${pr.heard || ''}` });
      return h('div', { class: 'rec' },
        h('div', { class: 'row' }, chip(KIND_LABEL[r.kind] || r.kind, r.kind === 'synthetic' ? 'info' : 'ok'),
          r.ai_translated ? chip('AI-translated text', 'warn') : null, statusChip(r.status), r.published ? chip('Published', 'ok') : null, prChip,
          h('span', { class: 'small muted' }, `${r.duration_s}s · ${r.voice} · `, timeEl(r.created_at))),
        cuePlayer(r),
        r.has_video ? videoPreview(r) : null,
        editable && r.status === 'pending' && likenessLangs.has(r.language) ? videoUpload(r) : null,
        pr.heard ? h('details', null, h('summary', { class: 'small' }, 'What the speech recognizer heard'), h('p', { dir: 'auto', class: 'small' }, pr.heard)) : null,
        h('div', { class: 'row end' },
          approver && r.status === 'pending' ? btn('Reject', { small: true, variant: 'danger', onClick: async (ev) => {
            const t = ev.currentTarget; const d = await confirmDialog({ title: 'Reject this recording?', confirmLabel: 'Reject', danger: true, note: true });
            if (d) { await withBusy(t, () => api.post(`/api/admin/welcome/recordings/${r.id}/decide`, { approve: false, note: d.note })); render(); } } }) : null,
          approver && r.status === 'pending' ? btn('Approve & publish', { small: true, variant: 'primary', onClick: async (ev) => {
            const t = ev.currentTarget; const d = await confirmDialog({ title: `Publish this ${name} recording?`, confirmLabel: 'Publish', note: true,
              message: `Residents choosing ${name} will hear it, labeled "${KIND_LABEL[r.kind]}". It replaces the recording published now.` });
            if (d) { await withBusy(t, () => api.post(`/api/admin/welcome/recordings/${r.id}/decide`, { approve: true, note: d.note })); toast('Published.'); render(); } } }) : null,
          approver && r.published ? btn('Unpublish', { small: true, onClick: (ev) => withBusy(ev.currentTarget, async () => { await api.post(`/api/admin/welcome/recordings/${r.id}/unpublish`); render(); }) }) : null));
    });
    return card({ title: `${name}`, actions: [chip(sc.status === 'approved' ? "Text approved by the mayor's office" : 'Text not approved', sc.status === 'approved' ? 'ok' : 'warn'),
      sc.origin === 'ai_translated' ? chip('AI-translated — native speaker review needed', 'warn') : null] },
      h('fieldset', { class: 'bare', disabled: !editable },
        field('Welcome text', ta, sc.approved_by ? `Approved by ${sc.approved_by}: ${sc.approval_note}` : 'Edit freely; any change needs approval again.'),
        h('div', { class: 'row' }, field('Text origin', origin), h('span', { class: 'spacer' }), saveScript, approveScript)),
      editable ? upload : null,
      recRows.length ? h('div', { class: 'recs' }, recRows) : h('p', { class: 'small muted' }, 'No recordings yet.'));
  });

  /* ---- consent */
  const cPerson = h('input', { type: 'text', dir: 'auto', value: 'Avi Salama', required: true });
  const cScope = h('textarea', { rows: '3', dir: 'auto', required: true }, "Use of my voice for the approved welcome messages of Amigo Netanya only, in the languages listed. Not for any other text.");
  const cGranted = h('input', { type: 'date', required: true });
  const cExpires = h('input', { type: 'date' });
  const cClone = checkbox('Allows an AI clone of the voice', false);
  const cCloud = checkbox('Allows processing by ElevenLabs (cloud)', false);
  const cLikeness = checkbox('Allows an AI-animated (lip-synced) version of his photo', false);
  const cLangs = WLANGS.map(([c, n]) => ({ c, box: checkbox(n, true) }));
  const cDoc = h('input', { type: 'file', accept: '.pdf,image/*,audio/*', required: true });
  const consentForm = h('form', { class: 'model-form' },
    h('div', { class: 'fields' }, field('Person', cPerson), field('Signed / recorded on', cGranted), field('Expires (optional)', cExpires)),
    field('Scope (as signed)', cScope),
    h('div', { class: 'checks' }, cClone.el, cCloud.el, cLikeness.el), h('div', { class: 'checks' }, cLangs.map((x) => x.box.el)),
    field('Signed consent or recorded consent statement', cDoc, 'PDF, image or audio. Stored encrypted; only administrators can open it.'),
    h('div', { class: 'row end' }, btn('Record consent', { variant: 'primary', type: 'submit' })));
  consentForm.addEventListener('submit', (ev) => {
    ev.preventDefault(); if (!consentForm.reportValidity()) return;
    withBusy(consentForm.querySelector('button[type=submit]'), async () => {
      const fd = new FormData();
      fd.append('person', cPerson.value.trim()); fd.append('scope', cScope.value.trim()); fd.append('granted_on', cGranted.value);
      if (cExpires.value) fd.append('expires_on', cExpires.value);
      fd.append('allows_clone', cClone.input.checked ? 'true' : 'false'); fd.append('allows_cloud', cCloud.input.checked ? 'true' : 'false'); fd.append('allows_likeness', cLikeness.input.checked ? 'true' : 'false');
      fd.append('languages', cLangs.filter((x) => x.box.input.checked).map((x) => x.c).join(',')); fd.append('document', cDoc.files[0]);
      await api.upload('/api/admin/welcome/consents', fd); toast('Consent recorded.'); render();
    });
  });
  const consentRows = (st.consents || []).map((c) => {
    return h('div', { class: 'rec' },
      h('div', { class: 'row' }, h('strong', { dir: 'auto' }, c.person), chip(c.active ? 'active' : c.revoked_at ? 'revoked' : 'not active', c.active ? 'ok' : 'danger'),
        c.allows_clone ? chip('clone allowed', 'info') : chip('no clone', 'outline'), c.allows_cloud ? chip('ElevenLabs allowed', 'info') : null,
        c.allows_likeness ? chip('animated photo allowed', 'info') : null,
        c.clone_voice ? chip('clone voice created', 'ok') : null, h('span', { class: 'small muted' }, `${(c.languages || []).join(', ')} · ${dateText(c.granted_on)}${c.expires_on ? ` → ${dateText(c.expires_on)}` : ''}`)),
      h('p', { class: 'small', dir: 'auto' }, c.scope),
      h('div', { class: 'row' },
        btn('Open document', { small: true, onClick: async () => { const u = await authedBlobUrl(`/api/admin/welcome/consents/${c.id}/document`); window.open(u, '_blank', 'noopener'); } }),
        c.active && editable ? btn('Revoke', { small: true, variant: 'danger', onClick: async (ev) => {
          const t = ev.currentTarget; const ok = await confirmDialog({ title: 'Revoke this consent?', danger: true, confirmLabel: 'Revoke',
            message: "Everything published with the mayor's voice under it is unpublished at once, and the cloned voice is deleted from ElevenLabs." });
          if (ok) { await withBusy(t, () => api.post(`/api/admin/welcome/consents/${c.id}/revoke`)); render(); } } }) : null));
  });
  const consentCard = card({ title: "Consent for the mayor's voice" },
    h('div', { class: 'notice' }, "Public interviews are not consent. The mayor's voice (his recordings or a clone) can be used only with a signed or recorded consent on file, within its scope, languages and dates. Revoking it unpublishes those recordings at once."),
    consentRows.length ? h('div', { class: 'recs' }, consentRows) : emptyState('No consent on file', 'Recordings use a generic synthetic voice until then.'),
    editable ? h('details', null, h('summary', null, 'Record a consent'), consentForm) : null);

  root.append(pageHead("Mayor's welcome", 'A short multilingual welcome shown when a new immigrant first opens Amigo. Nothing is shown until a text is approved by the mayor\'s office and a recording is approved and published.'),
    h('div', { class: 'grid' }, statusCard, photoCard), consentCard, ...langCards);
}


/* =========================================================================================== knowledge graph */
/* The municipal knowledge graph the resident app draws while Amigo answers: organizations, the services each one has
   knowledge for, and links between organizations covering the same service. Built from the knowledge base; labels and
   icons can be edited here (six languages), or the whole graph as JSON. */
const KG_LANGS = ['he', 'en', 'fr', 'es', 'ru', 'am'];
const KG_ICONS = ['plane', 'stethoscope', 'briefcase', 'graduation', 'building', 'hands', 'coins', 'idcard', 'shield', 'bus', 'home',
  'users', 'book', 'basket', 'heart', 'car', 'doc', 'family', 'clock', 'spark'];
async function screenKnowledgeGraph(root) {
  const editable = can('collections.manage');
  const st = await api.get('/api/admin/settings/knowledge_graph');
  const g = JSON.parse(JSON.stringify(st.value || {}));
  g.departments = g.departments || []; g.services = g.services || []; g.links = g.links || [];
  const render = () => { root.replaceChildren(); screenKnowledgeGraph(root); };
  const save = (ev, value) => withBusy(ev.currentTarget, async () => {
    await api.put('/api/admin/settings/knowledge_graph', value || g); toast('Knowledge graph saved.'); render(); });
  const labelInputs = (obj, key, max) => h('div', { class: 'grid' }, KG_LANGS.map((l) => {
    const inp = h('input', { type: 'text', dir: l === 'he' ? 'rtl' : 'auto', lang: l, maxlength: String(max), value: (obj[key] || {})[l] || '' });
    inp.addEventListener('input', () => { obj[key] = { ...(obj[key] || {}), [l]: inp.value }; });
    return field(`${key === 'short' ? 'Short' : 'Label'} (${l})`, inp);
  }));
  const iconSel = (obj) => { const s = select(KG_ICONS.map((i) => [i, i]), obj.icon); s.addEventListener('change', () => { obj.icon = s.value; }); return s; };
  const deptName = (id) => ((g.departments.find((d) => d.id === id) || {}).labels || {}).he || id;
  const svcName = (id) => { const s = g.services.find((x) => x.id === id); return s ? `${deptName(s.department)} · ${(s.labels || {}).he || s.category}` : id; };

  const deptCards = g.departments.map((d) => h('details', { class: 'card' },
    h('summary', null, h('strong', { dir: 'auto' }, (d.labels || {}).he || d.id), ` · ${d.id} · ${d.kind || ''} · ${d.records || 0} records · `,
      `${g.services.filter((s) => s.department === d.id).length} services`),
    h('fieldset', { class: 'bare', disabled: !editable },
      field('Icon (line icon)', iconSel(d)), labelInputs(d, 'labels', 120), labelInputs(d, 'short', 40),
      h('h3', null, 'Services'),
      ...g.services.filter((s) => s.department === d.id).map((s) => h('div', { class: 'card' },
        h('div', { class: 'row' }, h('strong', null, s.id), chip(`${s.records || 0} records`, 'outline'), iconSel(s),
          editable && btn('Remove', { small: true, variant: 'danger', onClick: () => { g.services = g.services.filter((x) => x !== s);
            g.links = g.links.filter((l) => l.source !== s.id && l.target !== s.id); save({ currentTarget: document.activeElement }); } })),
        labelInputs(s, 'labels', 120))))));

  const linkRows = g.links.map((l) => h('li', null, h('span', { dir: 'auto' }, `${svcName(l.source)}  ⟷  ${svcName(l.target)}`), ' ',
    chip(l.category || l.kind || 'shared', 'outline'), ' ',
    editable && btn('Remove', { small: true, onClick: (ev) => { g.links = g.links.filter((x) => x !== l); save(ev); } })));
  const svcOpts = g.services.map((s) => [s.id, svcName(s.id)]);
  const la = select(svcOpts, svcOpts[0]?.[0]), lb = select(svcOpts, svcOpts[1]?.[0]);
  const addLink = editable && h('div', { class: 'row' }, la, lb, btn('Add relationship', { onClick: (ev) => {
    if (la.value === lb.value) { toast('Choose two different services.', 'warn'); return; }
    g.links.push({ source: la.value, target: lb.value, kind: 'shared', category: '' }); save(ev); } }));

  const json = h('textarea', { rows: '18', dir: 'ltr', spellcheck: 'false', class: 'mono' }, JSON.stringify(st.value, null, 1));
  const stats = (st.value && st.value.stats) || {};
  root.append(pageHead('Knowledge graph', 'The map of organizations and services the resident app lights up while Amigo answers. Built only from the approved knowledge base; booth numbers are never shown.',
    editable && [btn('Regenerate from knowledge base', { onClick: (ev) => withBusy(ev.currentTarget, async () => {
      const ok = await confirmDialog({ title: 'Regenerate the graph?', message: 'Rebuilds organizations, services, relationships and the source lookup from the knowledge base. Label and icon edits made here are replaced.', confirmLabel: 'Regenerate' });
      if (!ok) return;
      const r = await api.post('/api/admin/knowledge-graph/regenerate');
      toast(`Rebuilt: ${r.departments} organizations, ${r.services} services, ${r.links} relationships.`); render(); }) }),
    btn('Save', { variant: 'primary', onClick: (ev) => save(ev) })]),
    card({ title: 'Coverage' }, h('p', { class: 'small' },
      stats.records ? `${stats.mapped_records}/${stats.records} knowledge records mapped to an organization · ${stats.records_with_unique_url_mapping} by an unambiguous URL · ${stats.urls} distinct URLs · ${Object.keys((st.value.lookup || {}).bySource || {}).length} knowledge sources mapped by name` : 'No statistics (edited by hand).'),
      h('p', { class: 'small muted' }, `Updated by ${st.updated_by || 'the generator (default)'}${st.updated_at ? ' · ' + new Date(st.updated_at).toLocaleString() : ''}`)),
    card({ title: `Organizations (${g.departments.length})` }, ...deptCards),
    card({ title: `Relationships (${g.links.length})` }, h('p', { class: 'small muted' }, 'Organizations that cover the same service are linked in the drawing.'),
      h('ul', null, linkRows), addLink),
    card({ title: 'JSON editor' }, h('p', { class: 'small muted' }, 'The whole graph, including the source lookup (by title, URL, host/path and knowledge source).'),
      h('fieldset', { class: 'bare', disabled: !editable }, json,
        h('div', { class: 'row end' }, btn('Save JSON', { onClick: (ev) => {
          let v; try { v = JSON.parse(json.value); } catch (e) { toast('Invalid JSON: ' + e.message, 'error'); return; }
          save(ev, v); } })))));
}

/* =========================================================================================== rights providers */

const RP_LANGS = ['en', 'fr', 'es', 'ru', 'am'];
const RP_ROLE = { grants: 'Grants the right', assists: 'Assists' };
/** candidate entitlement phrases of a summary ("א, ב וג" → א, ב, ג); an entitlement must quote the summary */
function rpPhrases(summary) {
  const out = [];
  for (const part of String(summary || '').split(/\s*,\s*/)) {
    const bits = part.split(/\s+ו(?=[^\s])/);
    if (bits.length > 1) out.push(...bits.map((b) => b.trim())); else out.push(part.trim());
  }
  return [...new Set(out.filter(Boolean).filter((x) => String(summary).includes(x)))];
}

async function screenRightsProviders(root, q) {
  const editable = can('collections.manage');
  const tab = (q && q.tab) || 'providers';
  const data = await api.get('/api/admin/rights-providers');
  const go = (hash) => { if (location.hash === hash) render(); else location.hash = hash; };   // a new hash renders by itself
  const reload = (t) => go(`#/assistant/rights?tab=${t || tab}`);
  const byId = Object.fromEntries(data.providers.map((p) => [p.id, p]));
  const groupName = (g) => (data.groups.find((x) => x.id === g) || {}).name_he || g;
  const statusChip = (p) => chip(p.verification_status === 'verified' ? 'verified' : 'not verified', p.verification_status === 'verified' ? 'ok' : 'warn');

  async function editProvider(p) {
    const isNew = !p;
    p = p || { id: '', name_he: '', services_summary_he: '', group: 'netanya', parent_id: '', parent_name_he: '', kind: 'provider', enabled: true,
      verification_status: 'pending', official_source_url: '', verified_at: '' };
    const f = {
      id: h('input', { type: 'text', value: p.id, disabled: !isNew, pattern: '[a-z][a-z0-9_]{1,39}', required: true, dir: 'ltr' }),
      name: h('input', { type: 'text', value: p.name_he, required: true, dir: 'rtl', maxlength: '200' }),
      summary: h('textarea', { rows: '2', dir: 'rtl' }, p.services_summary_he || ''),
      group: select(data.groups.map((g) => [g.id, g.name_he]), p.group),
      parent: select([['', '— none —'], ...data.groups.filter((g) => g.id !== 'supporting').map((g) => [g.id, `group: ${g.name_he}`]),
        ...data.providers.filter((x) => x.id !== p.id).map((x) => [x.id, x.name_he])], p.parent_id || ''),
      parentName: h('input', { type: 'text', value: p.parent_name_he || '', dir: 'rtl' }),
      kind: select([['provider', 'Rights provider'], ['supporting', 'Supporting organization (never grants)']], p.kind),
      status: select([['pending', 'pending'], ['in_review', 'in review'], ['verified', 'verified']], p.verification_status),
      url: h('input', { type: 'url', value: p.official_source_url || '', dir: 'ltr', placeholder: 'https://…' }),
      at: h('input', { type: 'date', value: p.verified_at || '' }),
    };
    const en = checkbox('Shown to residents (enabled)', p.enabled);
    const ok = await modal({
      title: isNew ? 'Add organization' : `Edit · ${p.name_he}`, wide: true,
      content: h('div', null,
        h('div', { class: 'grid' }, field('Id', f.id, 'Stable, never reused: a–z, 0–9, _'), field('Name (Hebrew)', f.name)),
        field('Services summary (Hebrew)', f.summary, 'Entitlements shown to residents are quoted from this text.'),
        h('div', { class: 'grid' }, field('Branch', f.group), field('Parent', f.parent), field('Parent name (as given)', f.parentName)),
        h('div', { class: 'grid' }, field('Kind', f.kind), field('Verification', f.status), field('Official source', f.url), field('Verified on', f.at)),
        en.el),
      onSubmit: async () => {
        const body = { name_he: f.name.value, services_summary_he: f.summary.value, group: f.group.value, parent_id: f.parent.value || null,
          parent_name_he: f.parentName.value || null, kind: f.kind.value, enabled: en.input.checked, verification_status: f.status.value,
          official_source_url: f.url.value || null, verified_at: f.at.value || null };
        if (isNew) await api.post('/api/admin/rights-providers/providers', { id: f.id.value, ...body });
        else await api.put(`/api/admin/rights-providers/providers/${encodeURIComponent(p.id)}`, body);
        return true;
      },
    });
    if (ok) { toast('Saved.'); reload('providers'); }
  }

  async function editLink(domain, ln) {
    const isNew = !ln;
    const provSel = select(data.providers.map((p) => [p.id, `${p.name_he}${p.kind === 'supporting' ? ' (supporting)' : ''}`]), ln ? ln.provider_id : data.providers[0].id,
      { disabled: !isNew });
    const role = select([['grants', RP_ROLE.grants], ['assists', RP_ROLE.assists]], ln ? ln.role : 'grants');
    const box = h('div', { class: 'checks' });
    const other = h('input', { type: 'text', dir: 'rtl', placeholder: 'Another phrase — must appear in the summary' });
    const paint = () => {
      const p = byId[provSel.value] || {};
      const chosen = new Set(ln ? ln.entitlements_he : []);
      box.replaceChildren(h('p', { class: 'small muted', dir: 'rtl' }, p.services_summary_he || '(no summary)'),
        ...rpPhrases(p.services_summary_he).map((ph) => checkbox(ph, chosen.has(ph), { value: ph }).el));
    };
    provSel.addEventListener('change', paint); paint();
    const ok = await modal({
      title: `${isNew ? 'Link an organization to' : 'Edit link ·'} ${domain.name_he}`, wide: true,
      content: h('div', null, h('div', { class: 'grid' }, field('Organization', provSel), field('Role', role)),
        field('Entitlements (quoted from the summary)', box), field('Other phrase', other)),
      onSubmit: async () => {
        const ents = [...box.querySelectorAll('input:checked')].map((i) => i.value);
        if (other.value.trim()) ents.push(other.value.trim());
        const body = { role: role.value, entitlements_he: ents };
        if (isNew) await api.post('/api/admin/rights-providers/links', { domain_id: domain.id, provider_id: provSel.value, ...body });
        else await api.put(`/api/admin/rights-providers/links/${ln.id}`, body);
        return true;
      },
    });
    if (ok) { toast('Saved.'); reload('domains'); }
  }

  async function editDomain(d) {
    const name = h('input', { type: 'text', value: d.name_he, dir: 'rtl', required: true });
    const en = checkbox('Shown to residents (enabled)', d.enabled);
    const kws = Object.fromEntries(['he', ...RP_LANGS].map((l) => [l, h('textarea', { rows: '2', dir: l === 'he' ? 'rtl' : 'ltr', lang: l }, ((d.keywords || {})[l] || []).join(', '))]));
    const ok = await modal({
      title: `Domain · ${d.name_he}`, wide: true,
      content: h('div', null, field('Name (Hebrew)', name), en.el,
        h('h3', null, 'Routing words'), h('p', { class: 'small muted' }, 'A question is routed to this domain when it contains one of these words (start of a word; Hebrew prefixes ו, ה, ב, ל, מ, ש, כ allowed). They are never shown to residents.'),
        h('div', { class: 'grid' }, Object.entries(kws).map(([l, ta]) => field(l, ta)))),
      onSubmit: async () => {
        const keywords = Object.fromEntries(Object.entries(kws).map(([l, ta]) => [l, ta.value.split(',').map((x) => x.trim()).filter(Boolean)]));
        await api.put(`/api/admin/rights-providers/domains/${encodeURIComponent(d.id)}`, { name_he: name.value, enabled: en.input.checked, keywords });
        return true;
      },
    });
    if (ok) { toast('Saved.'); reload('domains'); }
  }

  const head = pageHead('Rights providers',
    'Who provides which rights (AMIGO_RIGHTS_PROVIDERS.json). The resident app routes each question to a rights domain and lights its providers. Routing is guidance, not eligibility; entitlements are quoted from each provider’s summary.',
    [linkBtn('#/assistant/rights?tab=providers', 'Providers'), linkBtn('#/assistant/rights?tab=domains', 'Domains & links'),
      linkBtn('#/assistant/rights?tab=translations', 'Translations'),
      btn('Export JSON', { onClick: async () => {
        const j = await api.get('/api/admin/rights-providers/export');
        const a = h('a', { href: URL.createObjectURL(new Blob([JSON.stringify(j, null, 2)], { type: 'application/json' })), download: 'AMIGO_RIGHTS_PROVIDERS.export.json' });
        a.click(); } }),
      editable && tab === 'providers' && btn('Add organization', { variant: 'primary', onClick: () => editProvider(null) })]);
  root.append(head, h('p', { class: 'small muted' }, `Question matcher: ${data.matcher || 'unknown'} — residents' questions are matched against the word lists of each rights domain.`));

  if (tab === 'providers') {
    for (const g of data.groups) {
      const rows = data.providers.filter((p) => p.group === g.id);
      root.append(card({ title: `${g.name_he} (${rows.length})` },
        g.id === 'supporting' && h('p', { class: 'small muted' }, 'Supporting organizations help residents realize a right; they never grant one and are not shown on the residents’ map.'),
        table([
          { label: 'Organization', render: (p) => h('span', { dir: 'auto' }, h('strong', null, p.name_he), h('br'), h('small', { class: 'muted mono' }, p.id)) },
          { label: 'Services', render: (p) => h('span', { dir: 'rtl' }, p.services_summary_he || '—') },
          { label: 'Parent', render: (p) => (p.parent_id ? (byId[p.parent_id] ? byId[p.parent_id].name_he : `group: ${groupName(p.parent_id)}`) : (p.parent_name_he || '—')) },
          { label: 'Domains', render: (p) => String(data.domains.filter((d) => d.links.some((l) => l.provider_id === p.id)).length) },
          { label: 'Status', render: (p) => h('span', null, statusChip(p), ' ', p.enabled ? chip('on', 'outline') : chip('disabled', 'danger'),
            p.official_source_url ? [' ', h('a', { href: p.official_source_url, target: '_blank', rel: 'noopener' }, 'source')] : '') },
          { label: '', render: (p) => editable && h('div', { class: 'row' },
            btn('Edit', { small: true, onClick: () => editProvider(p) }),
            btn(p.enabled ? 'Disable' : 'Enable', { small: true, onClick: (ev) => withBusy(ev.currentTarget, async () => {
              await api.put(`/api/admin/rights-providers/providers/${encodeURIComponent(p.id)}`, { enabled: !p.enabled }); reload('providers'); }) }),
            p.origin === 'admin' && btn('Delete', { small: true, variant: 'danger', onClick: (ev) => withBusy(ev.currentTarget, async () => {
              if (!(await confirmDialog({ title: `Delete ${p.name_he}?`, message: 'Only organizations added here can be deleted, and only without domain links.', confirmLabel: 'Delete', danger: true }))) return;
              await api.del(`/api/admin/rights-providers/providers/${encodeURIComponent(p.id)}`); reload('providers'); }) })) },
        ], rows)));
    }
  } else if (tab === 'domains') {
    root.append(h('p', { class: 'muted' }, `${data.domains.length} rights domains. A general question (“what rights do I have?”) shows these domains; a specific one lights the organizations linked here.`));
    for (const d of data.domains) {
      root.append(card({ title: d.name_he, actions: editable && [btn('Edit domain', { small: true, onClick: () => editDomain(d) }),
        btn('Link organization', { small: true, onClick: () => editLink(d, null) })] },
        h('p', { class: 'small muted' }, d.id, ' · ', d.enabled ? 'shown' : 'hidden', ' · ',
          Object.entries(d.keywords || {}).map(([l, w]) => `${l}: ${w.length}`).join(' · '), ' routing words'),
        table([
          { label: 'Organization', render: (l) => h('span', { dir: 'auto' }, (byId[l.provider_id] || {}).name_he || l.provider_id, (byId[l.provider_id] || {}).enabled === false ? [' ', chip('disabled', 'danger')] : '') },
          { label: 'Role', render: (l) => chip(RP_ROLE[l.role] || l.role, l.role === 'grants' ? 'ok' : 'outline') },
          { label: 'Entitlements shown', render: (l) => h('span', { dir: 'rtl' }, l.entitlements_he.join(' · ') || '—') },
          { label: '', render: (l) => editable && h('div', { class: 'row' }, btn('Edit', { small: true, onClick: () => editLink(d, l) }),
            btn('Remove', { small: true, variant: 'danger', onClick: (ev) => withBusy(ev.currentTarget, async () => {
              await api.del(`/api/admin/rights-providers/links/${l.id}`); reload('domains'); }) })) },
        ], d.links, { empty: 'No organization is linked: residents asking about this domain see nothing highlighted.' })));
    }
  } else {
    const lang = (q && q.lang) || 'en';
    const tr = await api.get('/api/admin/rights-providers/translations', { lang });
    const st = data.translations.by_language;
    const langTabs = h('div', { class: 'row' }, RP_LANGS.map((l) => linkBtn(`#/assistant/rights?tab=translations&lang=${l}`,
      `${l.toUpperCase()} · ${st[l].approved}/${data.translations.texts} approved`, l === lang ? 'primary' : '')));
    const rows = tr.items.map((it) => {
      const inp = h('input', { type: 'text', value: it.text || '', dir: lang === 'he' ? 'rtl' : 'auto', lang });
      const save = (approve) => (ev) => withBusy(ev.currentTarget, async () => {
        await api.put('/api/admin/rights-providers/translations', { he: it.he, lang, text: inp.value, approve });
        toast(approve ? 'Approved.' : 'Saved.'); go(`#/assistant/rights?tab=translations&lang=${lang}`); });
      return { ...it, inp, save };
    });
    root.append(card({ title: 'Translations' },
      h('p', { class: 'small muted' }, 'Translations are written by people. Approve each one after checking it (especially Amharic). Text without a translation is shown in English, then Hebrew.'),
      langTabs,
      table([
        { label: 'Hebrew', render: (r) => h('span', { dir: 'rtl' }, r.he) },
        { label: lang, render: (r) => r.inp },
        { label: 'Status', render: (r) => chip(r.status, r.status === 'approved' ? 'ok' : r.status === 'missing' ? 'danger' : 'warn') },
        { label: '', render: (r) => editable && h('div', { class: 'row' }, btn('Save', { small: true, onClick: r.save(false) }), btn('Approve', { small: true, variant: 'primary', onClick: r.save(true) })) },
      ], rows)));
  }
}

/* =========================================================================================== reviewed answers */

const RA_LANGS = ['en', 'fr', 'es', 'ru', 'am'];
async function screenReviewedAnswers(root, q) {
  const editable = can('collections.manage');
  const rows = await api.get('/api/admin/reviewed-answers');
  const filter = (q && q.status) || 'all';
  const go = (hash) => { if (location.hash === hash) render(); else location.hash = hash; };
  const shown = rows.filter((a) => filter === 'all' || a.status === filter);
  const count = (st) => rows.filter((a) => a.status === st).length;
  const tone = (st) => (st === 'approved' ? 'ok' : st === 'disabled' ? 'danger' : 'warn');

  async function open(a) {
    const ta = h('textarea', { rows: '5', dir: 'rtl' }, a.answer_he);
    const proc = h('input', { type: 'text', dir: 'rtl', value: a.procedure || '' });
    const docs = h('input', { type: 'text', dir: 'rtl', value: a.documents || '' });
    const trs = Object.fromEntries(RA_LANGS.map((l) => [l, h('textarea', { rows: '4', dir: 'auto', lang: l }, ((a.translations || {})[l] || {}).text || '')]));
    const busy = (fn) => (ev) => withBusy(ev.currentTarget, async () => { await fn(); toast('Saved.'); dlg.close(); go(`#/assistant/reviewed?status=${filter}`); });
    const trStatus = (l) => { const t = (a.translations || {})[l]; return chip(t ? t.status : 'missing', t && t.status === 'approved' ? 'ok' : t ? 'warn' : 'danger'); };
    const content = h('div', null,
      h('p', { class: 'small muted', dir: 'rtl' }, a.question_he, ' · ', a.agency || '', ' · questions: ', (a.question_ids || []).join(', ')),
      field('Answer (Hebrew) — residents get exactly this text', ta),
      h('div', { class: 'grid' }, field('How to apply', proc), field('Documents', docs)),
      h('p', null, h('strong', null, 'Official sources: '), ...(a.source_refs || []).map((r) => [h('a', { href: r.url, target: '_blank', rel: 'noopener' }, r.url), ' ', h('small', { class: 'muted' }, `(snapshot ${String(r.downloaded_at || '').slice(0, 10)})`), h('br')])),
      a.changed_since_approval ? h('p', { class: 'notice warn' }, 'Changed since it was approved: approve it again to serve it.') : null,
      h('h3', null, 'Translations'),
      h('p', { class: 'small muted' }, 'Served in a language only when its translation is approved and the Hebrew text has not changed since.'),
      ...RA_LANGS.map((l) => h('div', { class: 'card' },
        h('div', { class: 'row' }, h('strong', null, l.toUpperCase()), trStatus(l),
          editable && btn('Save', { small: true, onClick: busy(() => api.put(`/api/admin/reviewed-answers/${a.id}/translations/${l}`, { text: trs[l].value, approve: false })) }),
          editable && btn('Approve', { small: true, variant: 'primary', onClick: busy(() => api.put(`/api/admin/reviewed-answers/${a.id}/translations/${l}`, { text: trs[l].value, approve: true })) })),
        trs[l])));
    const actions = editable && h('div', { class: 'row' },
      btn('Save Hebrew text', { onClick: busy(() => api.put(`/api/admin/reviewed-answers/${a.id}`, { answer_he: ta.value, procedure: proc.value, documents: docs.value })) }),
      btn(a.status === 'disabled' ? 'Enable (as draft)' : 'Disable', { variant: 'danger', onClick: busy(() => api.post(`/api/admin/reviewed-answers/${a.id}/status`, { status: a.status === 'disabled' ? 'draft' : 'disabled' })) }),
      btn('Approve Hebrew answer', { variant: 'primary', onClick: busy(async () => {
        if (ta.value.trim() !== a.answer_he.trim()) await api.put(`/api/admin/reviewed-answers/${a.id}`, { answer_he: ta.value, procedure: proc.value, documents: docs.value });
        await api.post(`/api/admin/reviewed-answers/${a.id}/approve`); }) }));
    const dlg = h('dialog', { class: 'wide' });
    const close = h('button', { type: 'button', class: 'btn', onClick: () => dlg.close() }, 'Close');
    dlg.append(h('div', { class: 'dialog-body' }, h('h2', { dir: 'auto' }, `${a.id} · `, chip(a.status, tone(a.status))), content, h('div', { class: 'dialog-actions' }, actions, close)));
    dlg.addEventListener('close', () => dlg.remove());
    document.body.append(dlg); dlg.showModal();
  }

  const qin = h('input', { type: 'text', dir: 'auto', placeholder: 'Type a resident question to see which answer it gets' });
  const qlang = select(['he', ...RA_LANGS].map((l) => [l, l]), 'he');
  const qout = h('span', { class: 'small' });
  root.append(pageHead('Reviewed answers',
    'Answers to common questions, written from the official sources. Residents get one as it is — the same text every time, instantly — only after staff approve it (and each language’s translation). Everything else goes through the regular answer pipeline.'),
    card({ title: 'Check a question' }, h('div', { class: 'row' }, qin, qlang, btn('Check', { onClick: (ev) => withBusy(ev.currentTarget, async () => {
      const r = await api.post('/api/admin/reviewed-answers/match', { question: qin.value, language: qlang.value });
      qout.textContent = r.answer_id ? `→ ${r.answer_id} (${r.how}) · ${r.served ? 'served in this language' : 'not served yet (not approved in this language)'}` : '→ no reviewed answer: the regular pipeline answers';
    }) }), qout)),
    h('div', { class: 'row' }, ['all', 'draft', 'approved', 'disabled'].map((st) => linkBtn(`#/assistant/reviewed?status=${st}`,
      `${st} (${st === 'all' ? rows.length : count(st)})`, st === filter ? 'primary' : ''))),
    card({ title: `${shown.length} answers` }, table([
      { label: 'Question', render: (a) => h('span', { dir: 'rtl' }, a.question_he) },
      { label: 'Answer', render: (a) => h('span', { dir: 'rtl', class: 'small' }, a.answer_he.length > 140 ? a.answer_he.slice(0, 140) + '…' : a.answer_he) },
      { label: 'Status', render: (a) => h('span', null, chip(a.status, tone(a.status)), a.changed_since_approval ? [' ', chip('changed', 'warn')] : '') },
      { label: 'Served in', render: (a) => (a.served_in || []).join(', ') || '—' },
      { label: '', render: (a) => btn(editable ? 'Review' : 'View', { small: true, onClick: () => open(a) }) },
    ], shown)));
}

/* =========================================================================================== start */

boot();


/* =========================================================================================== voice sessions */
async function screenVoiceSessions(root) {
  const st = await api.get('/api/admin/settings/voice_session');
  const v = st.value || {};
  const editable = can('collections.manage');
  const detect = select([['first_question', "The resident's first question after Amigo's opening; that language is kept for the session (recommended)"],
                         ['every_question', 'Every question (the language may change during the session)']], v.detect_language || 'first_question');
  const num = (val, min, max) => h('input', { type: 'number', min: String(min), max: String(max), step: '1', value: String(val) });
  const maxQ = num(v.max_question_seconds ?? 15, 5, 30);
  const unclear = checkbox('When the question is not clear (noise, mumbling), ask the resident to repeat it instead of answering a guess', v.ask_repeat_when_unclear !== false);
  const noise = select([['low', 'Low — ask to repeat only when the speech is clearly garbled (recommended)'],
                        ['medium', 'Medium'], ['high', 'High — ask to repeat at any doubt about the words']], v.noise_sensitivity || 'low');
  const thanks = checkbox('End the session when the resident says "thank you"', v.end_on_thanks !== false);
  const idle = num(v.end_after_idle_seconds ?? 60, 0, 600);
  const cam = checkbox('End the session when the kiosk camera sees nobody in front of it (motion only — no faces are compared, nothing is stored or sent)', !!v.end_when_nobody_present);
  const camSec = num(v.nobody_present_seconds ?? 20, 5, 300);
  const save = btn('Save', { variant: 'primary', onClick: (ev) => withBusy(ev.currentTarget, async () => {
    await api.put('/api/admin/settings/voice_session', {
      detect_language: detect.value, max_question_seconds: Number(maxQ.value), end_on_thanks: thanks.input.checked,
      ask_repeat_when_unclear: unclear.input.checked, noise_sensitivity: noise.value,
      end_after_idle_seconds: Number(idle.value), end_when_nobody_present: cam.input.checked, nobody_present_seconds: Number(camSec.value) });
    toast('Voice session settings saved. Residents get them on their next visit.'); render();
  }) });
  root.append(pageHead('Voice sessions', 'How Amigo listens to a resident and when a session ends (the conversation, its language and the microphone are released and the starting screen returns for the next resident).'),
    card({ title: 'Language' }, field('Detect the spoken language on', detect)),
    card({ title: 'Question length and clarity' }, field('Maximum length of one question, in seconds (recording also stops by itself when the resident finishes speaking)', maxQ), unclear.el,
      field('Sensitivity to noise (how readily Amigo asks the resident to repeat)', noise)),
    card({ title: 'Ending a session' }, thanks.el,
      field('End the session after this many seconds with nobody speaking (0 = never)', idle),
      cam.el, field('…after this many seconds with nobody in front of the camera', camSec),
      h('p', { class: 'muted' }, 'No biometrics: Amigo never compares voices or faces to tell one resident from another.')),
    editable ? h('div', { class: 'row' }, save) : h('p', { class: 'muted' }, 'You can view these settings; changing them needs the collections.manage permission.'));
}


/* =========================================================================================== KortexD kiosks */
const KIOSK_STATE_TONE = { IDLE: 'ok', ACTIVE_SESSION: 'info', USER_DETECTED: 'info', SESSION_RESET: 'info',
  STARTING: 'outline', CONNECTING: 'outline', UPDATING: 'warn', MAINTENANCE: 'warn', OFFLINE: 'danger', ERROR: 'danger' };
const fmtUptime = (s) => (s == null ? '—' : s < 3600 ? `${Math.floor(s / 60)} min` : s < 86400 ? `${Math.floor(s / 3600)} h`
  : `${Math.floor(s / 86400)} d ${Math.floor((s % 86400) / 3600)} h`);

async function screenKiosks(root) {
  const data = await api.get('/api/admin/kiosks');
  const manage = can('kiosks.manage');
  const rows = data.kiosks || [];
  const newCode = btn('New enrollment code', { variant: 'primary', onClick: () => kioskEnrollDialog() });
  root.append(pageHead('Kiosks', 'KortexD Kiosk computers: status, configuration, commands and software versions. '
      + 'A new kiosk is installed from https://amigo.kortexd.com/kiosk/download with a one-time enrollment code. '
      + 'To open AMIGO when the PC is switched on, run the auto-start script on it as Administrator.',
      manage ? [newCode, linkBtn('#/kiosks/releases', 'Releases'), linkBtn('#/kiosks/enrollments', 'Enrollment codes'), autostartBtn()]
        : [linkBtn('#/kiosks/releases', 'Releases'), autostartBtn()]),
    card({ title: `${rows.length} kiosks · latest release ${data.latest_version || '—'}` }, table([
      { label: 'Kiosk', render: (k) => h('span', null, link(`#/kiosks/${k.id}`, k.name || k.id), h('div', { class: 'small muted' }, k.id)) },
      { label: 'Location', render: (k) => auto(`${k.municipality || ''}${k.municipality && k.location ? ' · ' : ''}${k.location || ''}`) },
      { label: 'Status', render: (k) => h('span', null, chip(k.online ? 'online' : 'offline', k.online ? 'ok' : 'danger'), ' ',
        k.enabled ? '' : chip('disabled', 'danger'), k.maintenance ? chip('maintenance', 'warn') : '',
        k.online ? chip(k.state, KIOSK_STATE_TONE[k.state] || 'outline') : '') },
      { label: 'Version', render: (k) => h('span', null, k.installed_version || '—',
        k.available_version && k.available_version !== k.installed_version ? h('div', { class: 'small muted' }, `→ ${k.available_version}`) : '') },
      { label: 'Screen', render: (k) => (k.screen && k.screen.width ? `${k.screen.width}×${k.screen.height} ${k.screen.orientation || ''}` : '—') },
      { label: 'Last heartbeat', render: (k) => timeEl(k.last_heartbeat, 'never') },
      { label: 'Last error', render: (k) => (k.last_error ? h('span', { class: 'small' }, k.last_error.slice(0, 80)) : '—') },
    ], rows, { empty: 'No kiosk enrolled yet. Create an enrollment code, then run the installer on the kiosk computer.' })));
  const t = setInterval(async () => { if (location.hash === '#/kiosks') { clearInterval(t); render(); } }, 30000);
  onLeave(() => clearInterval(t));
}

/* the auto-start script (automatic sign-in, no sleep, Update active hours): an authenticated download */
function autostartBtn() {
  return btn('Auto-start script', { title: 'Enable-AmigoAutoStart.ps1: run on the kiosk PC in PowerShell as Administrator',
    onClick: async () => {
      try {
        const url = await authedBlobUrl('/api/admin/kiosk-tools/Enable-AmigoAutoStart.ps1');
        const a = h('a', { href: url, download: 'Enable-AmigoAutoStart.ps1' });
        document.body.append(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 10000);
      } catch (e) { toast(`Download failed: ${e.message}`, 'error'); }
    } });
}

async function kioskEnrollDialog() {
  const name = h('input', { type: 'text', maxlength: '120' });
  const muni = h('input', { type: 'text', maxlength: '120', value: 'Netanya' });
  const loc = h('input', { type: 'text', maxlength: '200' });
  const hours = h('input', { type: 'number', min: '1', max: '336', value: '48' });
  const res = await modal({ title: 'New kiosk enrollment code', submitLabel: 'Create code',
    content: h('div', null, field('Kiosk name', name), field('Municipality', muni), field('Physical location', loc),
      field('Valid for (hours)', hours, 'The code can be used once, by one kiosk, within this time.')),
    onSubmit: () => api.post('/api/admin/kiosk-enrollments', { label: name.value, name: name.value, municipality: muni.value,
      location: loc.value, valid_hours: Number(hours.value) }) });
  if (res) {
    await infoDialog('Enrollment code', h('div', null, h('p', null, 'Enter this code in the installer on the kiosk computer. It is shown only now.'),
      h('p', { class: 'mono', style: 'font-size:2rem;letter-spacing:.1em' }, res.code),
      h('p', { class: 'muted' }, `Valid until ${new Date(res.expires_at).toLocaleString()}.`)), false);
    render();
  }
}

async function screenKioskEnrollments(root) {
  const data = await api.get('/api/admin/kiosk-enrollments');
  root.append(pageHead('Enrollment codes', 'One-time codes that let a new kiosk register. The codes themselves are never stored (only a keyed hash).',
      [btn('New enrollment code', { variant: 'primary', onClick: () => kioskEnrollDialog() })], link('#/kiosks', '← Kiosks')),
    card({}, table([
      { label: 'Label', render: (e) => auto(e.label || '—') },
      { label: 'Status', render: (e) => chip(e.status, { open: 'ok', used: 'info', expired: 'outline', revoked: 'danger' }[e.status]) },
      { label: 'Kiosk', render: (e) => (e.kiosk_id ? link(`#/kiosks/${e.kiosk_id}`, e.kiosk_id) : '—') },
      { label: 'Created', render: (e) => h('span', null, timeEl(e.created_at), h('div', { class: 'small muted' }, e.created_by)) },
      { label: 'Expires', render: (e) => timeEl(e.expires_at) },
      { label: '', render: (e) => (e.status === 'open' ? btn('Revoke', { small: true, onClick: async () => {
        if (await confirmDialog({ title: 'Revoke code?', message: 'The code can no longer be used.', danger: true, confirmLabel: 'Revoke' })) {
          await api.del(`/api/admin/kiosk-enrollments/${e.id}`); toast('Revoked.'); render(); } } }) : '') },
    ], data.enrollments)));
}

async function screenKioskReleases(root) {
  const data = await api.get('/api/admin/kiosk-releases');
  const manage = can('kiosks.manage');
  root.append(pageHead('Kiosk releases', 'Signed KortexD Kiosk versions. Kiosks install the latest active release of their channel '
      + '(or the version pinned for them) when no visitor is using them. Withdrawing a release rolls kiosks back to the previous one.',
      null, link('#/kiosks', '← Kiosks')),
    card({}, table([
      { label: 'Version', render: (r) => h('b', null, r.version) },
      { label: 'Channel', render: (r) => chip(r.channel, 'outline') },
      { label: 'Status', render: (r) => chip(r.status, r.status === 'active' ? 'ok' : 'danger') },
      { label: 'Published', render: (r) => h('span', null, timeEl(r.published_at), h('div', { class: 'small muted' }, r.published_by)) },
      { label: 'Files', render: (r) => h('div', { class: 'small' }, Object.entries(r.files).map(([k, f]) =>
        h('div', null, `${f.name} · ${fmtBytes(f.size)} · SHA-256 ${f.sha256.slice(0, 16)}…`))) },
      { label: 'Notes', render: (r) => auto(r.notes || '') },
      { label: '', render: (r) => (!manage ? '' : btn(r.status === 'active' ? 'Withdraw (roll back)' : 'Reactivate', { small: true,
        onClick: async () => {
          const withdraw = r.status === 'active';
          if (!(await confirmDialog({ title: `${withdraw ? 'Withdraw' : 'Reactivate'} ${r.version}?`, danger: withdraw,
            message: withdraw ? 'Kiosks running this version return to the previous active release.' : 'Kiosks may update to this version again.',
            confirmLabel: withdraw ? 'Withdraw' : 'Reactivate' }))) return;
          await api.post(`/api/admin/kiosk-releases/${r.version}/status`, { status: withdraw ? 'withdrawn' : 'active' });
          toast('Saved.'); render();
        } })) },
    ], data.releases, { empty: 'No release published yet.' })));
}

async function screenKioskDetail(root, kid) {
  const [{ kiosk: k, commands }, { logs }, rel] = await Promise.all([api.get(`/api/admin/kiosks/${kid}`),
    api.get(`/api/admin/kiosks/${kid}/logs?limit=200`), api.get('/api/admin/kiosk-releases')]);
  const manage = can('kiosks.manage');
  const c = k.config;
  const dis = manage ? {} : { disabled: true };
  const inp = (v, attrs = {}) => h('input', { type: 'text', value: v ?? '', ...dis, ...attrs });
  const num = (v, min, max) => h('input', { type: 'number', min: String(min), max: String(max), value: String(v), ...dis });
  const name = inp(k.name, { maxlength: '120' }); const muni = inp(k.municipality); const loc = inp(k.location);
  const url = inp(k.app_url, { maxlength: '300' });
  const orient = select([['auto', 'Automatic (follow the screen)'], ['portrait', 'Portrait (1080×1920)'], ['landscape', 'Landscape (1920×1080)'],
    ['portrait-flipped', 'Portrait, flipped'], ['landscape-flipped', 'Landscape, flipped']], c.orientation, dis);
  const vol = num(c.volume, 0, 100); const idle = num(c.inactivity_seconds, 15, 3600);
  const presence = checkbox('Presence detection with the camera (local motion only: no recognition, nothing recorded or sent)', c.presence_detection, dis);
  const oh = c.operating_hours || {};
  const ohOn = checkbox('Operating hours (outside them the kiosk shows the closed screen)', oh.enabled, dis);
  const ohOpen = inp(oh.open, { type: 'time' }); const ohClose = inp(oh.close, { type: 'time' });
  const dayNames = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  const days = dayNames.map((d, i) => checkbox(d, (oh.days || []).includes(i), dis));
  const mic = inp(c.preferred_microphone); const cam = inp(c.preferred_camera); const spk = inp(c.preferred_speaker);
  const bt = inp(c.bluetooth_headset, { maxlength: '17', placeholder: 'AA:BB:CC:DD:EE:FF', dir: 'ltr', spellcheck: 'false' });
  const btMic = checkbox("Use the headset's microphone (otherwise the kiosk's own microphone; the headset then plays at full quality)", c.headset_microphone !== false, dis);
  const exitKey = inp(c.exit_key ?? 'x', { maxlength: '1' });
  const uw = c.update_window || {};
  const uwStart = inp(uw.start, { type: 'time' }); const uwEnd = inp(uw.end, { type: 'time' });
  const channel = select([['stable', 'Stable'], ['pilot', 'Pilot']], k.channel, dis);
  const versions = (rel.releases || []).filter((r) => r.status === 'active');
  const pin = select([['', `Follow the channel (latest: ${k.available_version || '—'})`], ...versions.map((r) => [r.version, `Pin to ${r.version}`])],
    k.pinned_version || '', dis);
  const enabled = checkbox('Kiosk enabled (a disabled kiosk shows the out-of-service screen)', k.enabled, dis);
  const maint = checkbox('Maintenance mode', k.maintenance, dis);
  const pinIn = h('input', { type: 'password', inputmode: 'numeric', pattern: '[0-9]{6,12}', autocomplete: 'new-password',
    placeholder: k.admin_pin_set ? '(set — leave empty to keep)' : '(not set)', ...dis });
  const save = btn('Save', { variant: 'primary', onClick: (ev) => withBusy(ev.currentTarget, async () => {
    await api.patch(`/api/admin/kiosks/${kid}`, { name: name.value, municipality: muni.value, location: loc.value,
      app_url: url.value, channel: channel.value, enabled: enabled.input.checked, maintenance: maint.input.checked,
      ...(pin.value ? { pinned_version: pin.value } : { unpin: true }),
      ...(pinIn.value ? { admin_pin: pinIn.value } : {}),
      config: { orientation: orient.value, volume: Number(vol.value), inactivity_seconds: Number(idle.value),
        presence_detection: presence.input.checked, preferred_microphone: mic.value, preferred_camera: cam.value,
        preferred_speaker: spk.value, bluetooth_headset: bt.value.trim(), headset_microphone: btMic.input.checked, exit_key: exitKey.value, update_window: { start: uwStart.value, end: uwEnd.value },
        operating_hours: { enabled: ohOn.input.checked, open: ohOpen.value, close: ohClose.value,
          days: days.map((d, i) => (d.input.checked ? i : -1)).filter((i) => i >= 0) } } });
    toast('Saved. The kiosk applies it within a minute.'); render();
  }) });
  const cmdBtn = (cmd, label, opts = {}) => btn(label, { small: true, variant: opts.danger ? 'danger' : '', disabled: !manage || (opts.power && !can('kiosks.power')),
    title: opts.power && !can('kiosks.power') ? 'Needs the kiosks.power permission' : '', onClick: async () => {
      let notBefore = null;
      if (opts.schedule) {
        const when = h('input', { type: 'datetime-local' });
        const r = await modal({ title: label, submitLabel: 'Schedule', content: h('div', null, field('When (empty = now)', when)), onSubmit: () => ({ when: when.value }) });
        if (!r) return;
        notBefore = r.when ? new Date(r.when).toISOString() : null;
      } else if (!(await confirmDialog({ title: `${label}?`, message: `Send “${label}” to ${k.name || k.id}. It is recorded in the audit log.`,
        danger: !!opts.danger, confirmLabel: 'Send' }))) return;
      await api.post(`/api/admin/kiosks/${kid}/commands`, { command: cmd, not_before: notBefore });
      toast('Command sent.'); render();
    } });
  const dev = k.devices || {};
  const list = (xs) => (xs && xs.length ? xs.join(', ') : '—');
  const decommission = btn('Decommission', { variant: 'danger', disabled: !manage, onClick: async () => {
    if (!(await confirmDialog({ title: `Decommission ${k.name || k.id}?`, danger: true, confirmLabel: 'Decommission',
      message: 'Its credential stops working at once and its logs are deleted. To use the computer again, run setup with a new enrollment code.' }))) return;
    await api.del(`/api/admin/kiosks/${kid}`); toast('Decommissioned.'); navigate('/kiosks');
  } });
  root.append(pageHead(k.name || k.id, `${k.id} · ${k.hostname || ''}`, manage ? [decommission] : null, link('#/kiosks', '← Kiosks')),
    card({ title: 'Status' }, h('dl', { class: 'kv' },
      ...[['Online', chip(k.online ? 'online' : 'offline', k.online ? 'ok' : 'danger')], ['State', chip(k.state, KIOSK_STATE_TONE[k.state] || 'outline')],
        ['Installed version', `${k.installed_version || '—'}${k.previous_version ? ` (previous ${k.previous_version})` : ''}`],
        ['Available version', k.available_version || '—'], ['Last heartbeat', timeEl(k.last_heartbeat, 'never')],
        ['Uptime', fmtUptime(k.uptime_s)], ['Operating system', k.os_version || '—'],
        ['Screen', k.screen && k.screen.width ? `${k.screen.width}×${k.screen.height}, ${k.screen.orientation || ''}, scale ${k.screen.scale || 1}` : '—'],
        ['Cameras', list(dev.cameras)], ['Microphones', list(dev.microphones)], ['Audio outputs', list(dev.speakers)],
        ['Touch', dev.touch ? `${dev.touch} touch points` : '—'],
        ['Application health', Object.entries(k.health || {}).map(([a, b]) => `${a}: ${b}`).join(' · ') || '—'],
        ['Server connectivity', k.server_connectivity || '—'], ['Last error', k.last_error || '—'], ['Address', k.last_ip || '—']]
        .flatMap(([a, b]) => [h('dt', null, a), h('dd', null, b)]))),
    card({ title: 'Commands' }, h('div', { class: 'row' }, cmdBtn('restart_app', 'Restart application'), cmdBtn('reset_session', 'End visitor session'),
      cmdBtn('reload_config', 'Reload configuration'), cmdBtn('update_now', 'Update', { schedule: true }), cmdBtn('rollback', 'Roll back to previous version', { danger: true }),
      cmdBtn('maintenance_on', 'Maintenance on'), cmdBtn('maintenance_off', 'Maintenance off'), cmdBtn('reboot', 'Restart computer', { danger: true, power: true })),
      table([{ label: 'Command', render: (x) => x.command }, { label: 'Status', render: (x) => statusChip(x.status) },
        { label: 'Result', render: (x) => x.result || '' }, { label: 'By', render: (x) => x.created_by },
        { label: 'Sent', render: (x) => timeEl(x.created_at) }, { label: 'Scheduled', render: (x) => (x.not_before ? timeEl(x.not_before) : '—') }],
      commands, { empty: 'No commands yet.' })),
    card({ title: 'Assignment' }, field('Device name', name), field('Municipality', muni), field('Physical location', loc),
      field('Application URL', url, 'Only approved HTTPS origins are accepted.'), enabled.el, maint.el,
      field('Exit key (one letter; empty = none)', exitKey, 'Pressing this key on a keyboard (not while typing in a text field) closes AMIGO, like Alt+F4. It opens again from the AMIGO icon or at the next sign-in.'),
      field('Local administrator PIN (6–12 digits)', pinIn, 'Opens the hidden administrator mode on the kiosk (long press in the top-left corner). Stored only as a hash.')),
    card({ title: 'Display and devices' }, field('Screen orientation', orient), field('Audio volume (0–100)', vol),
      field('Preferred microphone (part of the device name; empty = Windows default)', mic), field('Preferred camera', cam), field('Preferred speaker', spk),
      field('Bluetooth headset address (MAC)', bt, 'To find the address: leave this empty, put the headset in pairing mode next to the kiosk, and within a minute Application health shows "headset: none — nearby in pairing mode: Name AA:BB:CC:DD:EE:FF" (needs the kiosk service 1.2.3 or later). Enter it here; the kiosk then pairs exactly that headset (keep it in pairing mode), keeps it connected and plays AMIGO through it. Empty = no headset. The headset needs the kiosk service 1.2.0 or later (installed with setup.exe).'), btMic.el),
    card({ title: 'Sessions and hours' }, field('Reset the visitor session after this many seconds without touch or sound', idle), presence.el,
      ohOn.el, h('div', { class: 'row' }, field('Opens', ohOpen), field('Closes', ohClose)), h('div', { class: 'row' }, ...days.map((d) => d.el))),
    card({ title: 'Software updates' }, field('Channel', channel), field('Version', pin, 'Pinning to an earlier version rolls the kiosk back to it.'),
      h('div', { class: 'row' }, field('Preferred update window from', uwStart), field('to', uwEnd))),
    manage ? h('div', { class: 'row' }, save) : h('p', { class: 'muted' }, 'Changing kiosks needs the kiosks.manage permission.'),
    card({ title: `Operational logs (${logs.length})` }, table([
      { label: 'Time', render: (l) => timeEl(l.ts) }, { label: 'Level', render: (l) => chip(l.level, { error: 'danger', warn: 'warn' }[l.level] || 'outline') },
      { label: 'Event', render: (l) => l.event }, { label: 'Message', render: (l) => auto(l.message) },
      { label: 'Data', render: (l) => h('span', { class: 'small mono' }, Object.keys(l.data || {}).length ? JSON.stringify(l.data) : '') },
    ], logs, { empty: 'No logs yet. Visitor conversations are never logged.' })));
}
