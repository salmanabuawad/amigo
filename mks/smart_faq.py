"""Opt-in exact-match public FAQ fast path. No model, network or fuzzy guessing.
A reviewed translation is bound to the exact bundled content hash, an active approved
canonical record, a current source, and a finite expiry. Any miss falls back to RAG.
"""
from __future__ import annotations
import hashlib
import json
import logging
import re
import unicodedata
from datetime import date
from functools import lru_cache
from pathlib import Path

log = logging.getLogger(__name__)
DATA = Path(__file__).parent / 'data' / 'smart_faq.json'
LANGS = ('he', 'en', 'fr', 'es', 'ru', 'am')


def normalize(text: str) -> str:
    # Keep words, numbers, apostrophes and interior punctuation; never drop qualifiers.
    s = unicodedata.normalize('NFC', text).casefold().replace('’', "'").replace('‘', "'")
    s = re.sub(r'\s+', ' ', s).strip()
    return s.strip(' ?!¿¡.።؟')


def fingerprint(entry: dict) -> str:
    return hashlib.sha256(json.dumps(entry, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


@lru_cache(maxsize=1)
def entries() -> tuple[dict, ...]:
    return tuple(json.loads(DATA.read_text(encoding='utf-8')))


@lru_cache(maxsize=1)
def index() -> dict:
    result = {}
    for e in entries():
        for q in [e['question'], *e['aliases']]:
            key = (e['language'], normalize(q))
            if key in result and result[key]['id'] != e['id']:
                raise ValueError('ambiguous FAQ alias: ' + str(key))
            result[key] = e
    return result


def match(question: str, language: str, *, history, collections, approvals: dict,
          today: date | None = None) -> dict | None:
    if history or collections != ['public'] or language not in LANGS or not approvals:
        return None
    e = index().get((language, normalize(question)))
    today = today or date.today()
    if not e or not date.fromisoformat(e['source_checked_on']) <= today <= date.fromisoformat(e['expires_on']):
        return None
    # The operator reviews and approves individual translations, not the entire file.
    if approvals.get(e['id']) != fingerprint(e):
        return None
    return e


def read_approvals(path: str | None) -> dict:
    if not path:
        return {}
    try:
        obj = json.loads(Path(path).read_text(encoding='utf-8'))
        return obj if isinstance(obj, dict) else {}
    except (OSError, ValueError):
        log.warning('FAQ approval manifest unavailable; using standard retrieval')
        return {}


def approved_source(db, e: dict) -> dict | None:
    """One indexed canonical-record query + conflict check; no embedding or LLM.
    Fail closed on changes, withdrawn sources, expired records, ambiguous active copies,
    or an open/losing conflict even against a document outside the retrieval set.
    """
    from sqlalchemy import and_, or_, select, exists, func, cast, DateTime, literal_column
    from .models import Collection, Document, DocumentVersion, KnowledgeSource, Conflict, ConflictStatus, DocStatus, VersionStatus, Visibility, Chunk
    from .knowledge_records import norm
    from .extract import _norm, strip_boilerplate
    today = date.today()
    d, v, s, c = Document, DocumentVersion, KnowledgeSource, Collection
    conflict = exists(select(Conflict.id).where(or_(Conflict.document_a_id == d.id, Conflict.document_b_id == d.id),
        or_(Conflict.status == ConflictStatus.open, and_(Conflict.status.in_([ConflictStatus.resolved, ConflictStatus.auto_resolved]), Conflict.preferred_document_id.is_not(None), Conflict.preferred_document_id != d.id))))
    # Explicit public scope, approved current version, active searchable chunk and live source.
    rows = db.execute(select(d,v,s).select_from(d).join(s,s.id==d.source_id).join(c,c.id==s.collection_id)
        .join(v,v.id==d.current_version_id).where(d.external_id=='record:'+e['record_id'], c.key=='public',
          c.visibility==Visibility.public, d.status==DocStatus.active, v.status==VersionStatus.approved,
          v.document_id==d.id, s.enabled.is_(True), s.confidential.is_(False), s.removed_at.is_(None),
          d.translation_stale.is_(False), d.injection_flagged.is_(False),
          or_(d.expires_at.is_(None), d.expires_at>=today), or_(d.effective_date.is_(None),d.effective_date<=today),
          or_(s.valid_until.is_(None),s.valid_until>=today),or_(s.valid_from.is_(None),s.valid_from<=today),
          or_(s.sync_interval_minutes.is_(None), and_(v.meta['last_checked_at'].astext.is_not(None),
              cast(v.meta['last_checked_at'].astext,DateTime(timezone=True))>=func.now()-s.sync_interval_minutes*2*literal_column("INTERVAL '1 minute'"))),
          exists(select(Chunk.id).where(Chunk.document_id==d.id,Chunk.version_id==v.id,Chunk.active.is_(True))), ~conflict)).all()
    if len(rows)!=1:
        return None
    doc,ver,src=rows[0]
    if not ver.text or norm(ver.text)!=norm(strip_boilerplate(_norm(e['canonical_text']))) or (ver.meta or {}).get('conflict_review'):
        return None
    return {'n':1,'title':e['source_title'],'url':e['source_url'],'authority':'Official source',
            'authority_level':src.authority_level,'excerpt':e['source_basis'],'under_review':False,
            'source_id':src.id,'document_id':doc.id,'record_id':e['record_id'],'category':e['category']}


def events(entry: dict, source: dict, question: str):
    lang=entry['language']; answer=entry['answer']+' [1]'
    yield {'type':'sources','verified':True,'sources':[source],'under_review':False,'query':question,'language':lang}
    yield {'type':'delta','text':answer}
    yield {'type':'done','status':'answered','answer':answer,'language':lang,'followups':[], 'outcome':'answered','answer_path':'smart_faq'}
