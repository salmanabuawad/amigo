// A retrieved source → its organization (department) and service in the knowledge graph. Same rules as
// mks/knowledge_graph.py map_source: record title → URL → website host/path → knowledge source name → "official source".
import type { KnowledgeGraph, Source } from '../api';

export const GENERIC = 'src';
export interface Mapped { department: string; service: string | null; via: 'title' | 'url' | 'host' | 'source' | 'generic' }

export function normUrl(url?: string | null): string {
  // the same as Python's urlsplit-based norm_url: lower-case host, path without a trailing slash, query kept, no fragment
  if (!url) return '';
  const m = /^[a-z][a-z0-9+.-]*:\/\/([^/?#]*)([^?#]*)(\?[^#]*)?/i.exec(url.trim());
  if (!m) return url.trim();
  const host = m[1].replace(/^[^@]*@/, '').replace(/:\d+$/, '').toLowerCase();
  const path = m[2].replace(/\/+$/, '') || '/';
  const q = m[3] && m[3].length > 1 ? m[3] : '';
  return `${host}${path}${q}`;
}
export const normTitle = (t?: string | null) => String(t || '').replace(/\s+/g, ' ').trim();

export function mapSource(g: KnowledgeGraph, s: Source): Mapped {
  const lk = g.lookup || {};
  const svc = new Set(g.services.map((x) => x.id));
  const dept = (id: string) => id.split(':')[0];
  const recordService = s.record_id && lk.byRecord?.[s.record_id];
  if (recordService && svc.has(recordService)) return { department: dept(recordService), service: recordService, via: 'title' };
  const t = normTitle(s.title);
  if (t && lk.byTitle?.[t]) { const id = lk.byTitle[t]; return { department: dept(id), service: id, via: 'title' }; }
  const u = normUrl(s.url);
  const byUrl = lk.byUrl?.[u];
  if (u && byUrl?.length) {
    const id = byUrl.find((c) => s.category && c.endsWith(':' + s.category)) || byUrl[0];
    return { department: dept(id), service: id, via: 'url' };
  }
  if (u) {
    const [host, ...rest] = u.split('/');
    const path = ('/' + rest.join('/')).toLowerCase();
    for (const h of lk.hosts || []) {
      if (host === h.host && path.startsWith(h.path.toLowerCase())) {
        let service = h.service;
        if (!service && s.category && svc.has(`${h.department}:${s.category}`)) service = `${h.department}:${s.category}`;
        return { department: h.department, service, via: 'host' };
      }
    }
  }
  if (s.source_id != null && lk.bySource?.[String(s.source_id)]) {
    const d = lk.bySource[String(s.source_id)];
    const service = s.category && svc.has(`${d}:${s.category}`) ? `${d}:${s.category}` : null;
    return { department: d, service, via: 'source' };
  }
  return { department: GENERIC, service: null, via: 'generic' };
}

/** the contact line of the knowledge record behind a source (fair records only; never a booth number) */
export function contactOf(g: KnowledgeGraph, s: Source): string | null {
  const i = g.lookup?.titleContact?.[normTitle(s.title)];
  return i == null ? null : g.lookup?.contacts?.[i] || null;
}
