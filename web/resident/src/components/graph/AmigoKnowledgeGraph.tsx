// Resident-facing service tree. Highlight only actual retrieval/citation events, never a fabricated route.
import { useMemo } from 'react';
import type { AmigoState } from '../../i18n';
import type { KnowledgeGraph, Labels } from '../../api';
import type { GraphRun } from '../../engine';
import { contactOf } from '../../graph/mapSource';
import { buildPath } from './ConversationPath';
import { GraphIcon } from './GraphIcon';

import logo01 from './fair-logos/01.png';
import logo02 from './fair-logos/02.png';
import logo03 from './fair-logos/03.png';
import logo04 from './fair-logos/04.png';
import logo05 from './fair-logos/05.png';
import logo06 from './fair-logos/06.png';
import logo07 from './fair-logos/07.png';
import logo08 from './fair-logos/08.png';
import logo09 from './fair-logos/09.png';
import logo10 from './fair-logos/10.png';
import logo11 from './fair-logos/11.png';
import logo12 from './fair-logos/12.png';
import logo13 from './fair-logos/13.png';
const LOGOS: Record<string,string> = {'01': logo01, '02': logo02, '03': logo03, '04': logo04, '05': logo05, '06': logo06, '07': logo07, '08': logo08, '09': logo09, '10': logo10, '11': logo11, '12': logo12, '13': logo13};
const FAIR_IDS = Object.keys(LOGOS).sort();
const FAIR_LABEL: Record<string,string> = {he:"הגופים המשתתפים ביריד",en:"Rights fair participants",fr:"Participants au salon des droits",es:"Participantes en la feria de derechos",ru:"Участники ярмарки прав",am:"በመብቶች አውደ ርዕይ ተሳታፊዎች"};
const SUPPORT_LABEL: Record<string,string> = {he:"מקורות וגופים נוספים (לא דוכני היריד)",en:"Supporting sources (not fair participants)",fr:"Sources complémentaires (hors salon)",es:"Fuentes complementarias (fuera de la feria)",ru:"Дополнительные источники (не участники ярмарки)",am:"ተጨማሪ ምንጮች (የአውደ ርዕይ ተሳታፊዎች አይደሉም)"};
const TXT: Record<string, string[]> = {
  he: ['מפת שירותים','מחלקות וגופים','שירותים רלוונטיים','מקורות שנמצאו','מקורות לתשובה','מידע בבדיקה','יצירת קשר','גופים נוספים','מחפש מידע…','לא נמצא מידע מבוסס'],
  en: ['Service map','Departments & agencies','Relevant services','Retrieved sources','Answer sources','Under review','Contact','Other agencies','Searching information…','No supported information found'],
  fr: ['Carte des services','Services et organismes','Services concernés','Sources trouvées','Sources de la réponse','En cours de vérification','Contact','Autres organismes','Recherche en cours…','Aucune information étayée trouvée'],
  es: ['Mapa de servicios','Departamentos y organismos','Servicios pertinentes','Fuentes encontradas','Fuentes de la respuesta','En revisión','Contacto','Otros organismos','Buscando información…','No se encontró información respaldada'],
  ru: ['Карта услуг','Отделы и ведомства','Подходящие услуги','Найденные источники','Источники ответа','На проверке','Контакты','Другие ведомства','Поиск информации…','Нет подтверждающей информации'],
  am: ['የአገልግሎት ካርታ','ክፍሎችና ተቋማት','ተዛማጅ አገልግሎቶች','የተገኙ ምንጮች','የመልስ ምንጮች','በግምገማ ላይ','አድራሻ','ሌሎች ተቋማት','መረጃ በመፈለግ ላይ…','የተደገፈ መረጃ አልተገኘም'],
};
export interface AmigoKnowledgeGraphProps {
  graph: KnowledgeGraph | null; run: GraphRun; state: AmigoState; recording: boolean;
  lang: string; dir: 'rtl' | 'ltr'; className?: string;
}
function NodeIcon({ name }: { name: string }) {
  return <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><GraphIcon name={name} x={12} y={12} size={21}/></svg>;
}
function safeUrl(value?: string) {
  try { const u = new URL(value || ''); return u.protocol === 'https:' || u.protocol === 'http:' ? u.href : undefined; } catch { return undefined; }
}
export function AmigoKnowledgeGraph({ graph, run, state, recording, lang, dir, className = '' }: AmigoKnowledgeGraphProps) {
  const t = TXT[lang] || TXT.en;
  const label = (v?: Labels) => v?.[lang] || v?.en || v?.he || '';
  const path = useMemo(() => graph && run.phase === 'lit' ? buildPath(graph, run.sources, run.sources.length) : null, [graph, run.phase, run.sources]);
  const all = graph?.departments || [];
  const active = all.filter(d => path?.departments.has(d.id));
  const fair = FAIR_IDS.flatMap(id => all.filter(d => d.id === id));
  const other = fair.filter(d => !path?.departments.has(d.id));
  const organizationIcon = (d: typeof all[number]) => LOGOS[d.id] ? <img className="akg-fair-logo" src={LOGOS[d.id]} alt=""/> : <NodeIcon name={d.icon}/>;
  const phase = recording || state === 'listening' ? 'listening' : run.phase === 'searching' ? 'searching' : state === 'speaking' ? 'speaking' : run.phase;
  const tile = (d: typeof all[number]) => <div key={d.id} className="akg-tree-tile">{organizationIcon(d)}<span dir="auto">{label(d.labels)}</span></div>;
  return <section className={`akg akg-tree ${className}`} dir={dir} data-phase={phase} data-lit={!!active.length} aria-label={t[0]}>
    <div className="akg-tree-root"><span className="akg-tree-indicator" aria-hidden="true"/>AMIGO</div>
    <div className={`akg-tree-trunk ${active.length ? 'active' : ''}`} aria-hidden="true"/>
    {run.phase === 'searching' && <p className="akg-tree-status" role="status">{t[8]}</p>}
    {run.phase === 'none' && <p className="akg-tree-status" role="status">{t[9]}</p>}
    {active.length ? <>
      <h3 className="akg-tree-heading">{t[1]}</h3>
      <div className="akg-tree-branches" key={run.id}>
        {active.map(d => {
          const services = (graph?.services || []).filter(s => s.department === d.id && path?.services.has(s.id));
          const sources = path?.sources.filter(s => s.department === d.id) || [];
          const contacts = run.verified && graph ? [...new Set(sources.filter(s => !s.underReview).map(s => contactOf(graph, s.source)).filter((v): v is string => !!v))] : [];
          return <article className="akg-tree-branch" key={d.id}>
            {!FAIR_IDS.includes(d.id) && <p className="akg-tree-heading">{SUPPORT_LABEL[lang] || SUPPORT_LABEL.en}</p>}
            <div className="akg-tree-dept">{organizationIcon(d)}<strong dir="auto">{label(d.labels)}</strong></div>
            {services.length > 0 && <><div className="akg-tree-trunk active" aria-hidden="true"/><div className="akg-tree-heading">{t[2]}</div><div className="akg-tree-services">{services.map(s => <div className="akg-tree-service" key={s.id}><NodeIcon name={s.icon}/><span dir="auto">{label(s.labels)}</span></div>)}</div></>}
            {sources.length > 0 && <details className="akg-tree-details"><summary>{run.verified ? t[4] : t[3]} ({sources.length})</summary><ul>{sources.map(s => {
              const href = safeUrl(s.source.url); const service = services.find(v => v.id === s.service);
              const name = label(service?.labels) || label(d.labels) || t[3];
              return <li key={s.key}>{href ? <a href={href} target="_blank" rel="noopener noreferrer" title={s.title} dir="auto">{name}</a> : <span title={s.title} dir="auto">{name}</span>}{s.underReview && <small> · {t[5]}</small>}</li>;
            })}</ul></details>}
            {contacts.map(c => <p className="akg-tree-contact" key={c}><b>{t[6]}:</b> <span dir="auto">{c}</span></p>)}
          </article>;
        })}
      </div>
      {!!other.length && <details className="akg-tree-details akg-tree-other"><summary>{FAIR_LABEL[lang] || FAIR_LABEL.en} ({other.length})</summary><div className="akg-tree-grid">{other.map(tile)}</div></details>}
    </> : <><h3 className="akg-tree-heading">{FAIR_LABEL[lang] || FAIR_LABEL.en} ({fair.length})</h3><div className="akg-tree-grid">{other.map(tile)}</div></>}
  </section>;
}
