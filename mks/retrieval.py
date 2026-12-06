"""Retrieval (PostgreSQL full-text search) and extractive answers for consuming applications. No AI: answers quote
the matching official passages with their sources.

Only *active* chunks of active, applicable documents from enabled sources in the caller's collections are ever
returned. Authority level boosts ranking; decided conflicts suppress the losing document; open conflicts are
reported so the consuming app can say the information is under review.
"""
from __future__ import annotations

import hashlib
import math
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import and_, func, or_, select, literal_column, cast, DateTime
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .language import resolve_language
from .config import get_settings
from .conflicts import suppressed_documents
from .content import chunk_text, version_text
from .search_queries import batch_fts, batch_frequencies
from .models import (
    AUTHORITY_LEVELS, LANGUAGES, AnswerCache, Chunk, Collection, Document, DocStatus, DocumentVersion, KnowledgeGap,
    KnowledgeSource, VersionStatus,
)
from .security import injection


@dataclass
class Hit:
    chunk_id: int
    document_id: int
    source_id: int
    title: str
    url: str | None
    text: str
    language: str | None
    authority_level: int
    authority: str
    jurisdiction: str
    effective_date: str | None
    score: float
    collection: str
    open_conflicts: list[int] = field(default_factory=list)
    pending: bool = False
    category: str | None = None   # the document's category (knowledge graph: which service answered)
    verification_status: str | None = None
    curated_record: bool = False
    source_type: str = ""


def _collections(db: Session, keys: list[str] | None) -> list[int]:
    q = select(Collection.id)
    if keys is not None:
        q = q.where(Collection.key.in_(keys or [""]))
    return list(db.scalars(q))


def retrieve(db: Session, query: str, *, collections: list[str] | None, k: int = 6, language: str | None = None,
             exclude_source_ids: list[int] | None = None, include_pending_source_id: int | None = None, strict_freshness: bool = False) -> list[Hit]:
    """collections=None means all collections (administrators)."""
    s = get_settings()
    coll_ids = _collections(db, collections)
    if not coll_ids:
        return []
    today = date.today()

    live = and_(Chunk.active, Document.status == DocStatus.active, KnowledgeSource.enabled,
                KnowledgeSource.removed_at.is_(None),
                or_(Document.expires_at.is_(None), Document.expires_at >= today),
                or_(Document.effective_date.is_(None), Document.effective_date <= today),
                Document.translation_stale.is_(False),
                or_(KnowledgeSource.valid_until.is_(None), KnowledgeSource.valid_until >= today),
                or_(KnowledgeSource.valid_from.is_(None), KnowledgeSource.valid_from <= today))
    if strict_freshness:
        live = and_(live,
            or_(KnowledgeSource.sync_interval_minutes.is_(None),
                and_(DocumentVersion.meta["last_checked_at"].astext.is_not(None),
                     cast(DocumentVersion.meta["last_checked_at"].astext, DateTime(timezone=True)) >= func.now() - KnowledgeSource.sync_interval_minutes * 2 * literal_column("INTERVAL '1 minute'"))))
    if include_pending_source_id:
        # test lab: also the not-yet-approved latest versions of one source
        pending_versions = select(DocumentVersion.id).where(DocumentVersion.status == VersionStatus.pending)
        live = or_(live, and_(Chunk.source_id == include_pending_source_id, Chunk.version_id.in_(pending_versions)))
    base = (select(Chunk, Document, KnowledgeSource)
            .join(Document, Document.id == Chunk.document_id)
            .join(KnowledgeSource, KnowledgeSource.id == Chunk.source_id)
            .join(DocumentVersion, DocumentVersion.id == Chunk.version_id)
            .where(live, Chunk.collection_id.in_(coll_ids)))
    if exclude_source_ids:
        base = base.where(Chunk.source_id.notin_(exclude_source_ids))

    # keyword relevance (BM25 style): every content word of the question counts by how rare it is in the knowledge
    # base (idf); a passage scores by the words it contains, more when they are also in its page's title, and by how
    # much of the question's weight it covers. Works the same on a small and a large knowledge base.
    words = sorted({w for w in re.findall(r"\w+", query.lower()) if len(w) > 1 and w not in _STOP and w not in _HE_STOP})[:30]
    scored: dict[int, dict] = {}
    if words:
        tsqs = [_tsq_word(w) for w in words]
        total, *dfs = db.execute(batch_frequencies(Chunk, tsqs)).one()
        n = max(1, total or 0)
        idf = [math.log(1 + (n - df + 0.5) / (df + 0.5)) for df in dfs]
        # a word that is nowhere in the knowledge base (an English word for Hebrew pages) neither helps nor penalizes
        weight = sum(i for i, df in zip(idf, dfs) if df) or 1.0
        for c, d, src, rank, term_id in db.execute(batch_fts(base, Chunk, [(t, 1.0) for t in tsqs], limit=60)).all():
            e = scored.setdefault(c.id, {"c": c, "d": d, "src": src, "terms": {}})
            e["terms"][term_id] = max(e["terms"].get(term_id, 0.0), float(rank or 0))
        generic = [bool(_NAMES_CITY.search(w) or _OLIM_PAGE.search(w) or _he_stem(w) in _GENERIC) for w in words]
        subject_weight = sum(i for i, df, g in zip(idf, dfs, generic) if df and not g)
        # the question's content words in their order, for phrases ("סל קליטה")
        idx = {w: i for i, w in enumerate(words)}
        phrase = [w for w in re.findall(r"\w+", query.lower()) if w in idx]
        for e in scored.values():
            title = (e["d"].title or "").lower()
            bm = cover = 0.0
            for t, rank in e["terms"].items():
                in_title = _he_stem(words[t]) in title or words[t] in title
                bm += idf[t] * (1.0 + min(rank, 1.0) + (2.0 if in_title else 0.0))
                cover += idf[t]
            # the question's words together, as a phrase ("סל קליטה", "רישיון נהיגה"): the passage is about exactly that
            text = f"{title} {(e['c'].text or '').lower()}"
            for i in range(len(phrase) - 1):
                a, b = phrase[i], phrase[i + 1]
                if a in idx and b in idx and re.search(rf"{re.escape(_he_stem(a))}\S*\s+\S?{re.escape(_he_stem(b))}", text):
                    bm += idf[idx[a]] + idf[idx[b]]
            e["rel"] = bm * (cover / weight)
            e["cover"] = cover / weight
            # the question's subject (its words other than the city's name and "new immigrant"): how much of it the
            # passage covers; the city's priority applies only to a city passage about the subject
            e["subject"] = (sum(idf[t] for t in e["terms"] if not generic[t]) / subject_weight) if subject_weight else 1.0

    # a question that names the city, its municipality or its integration department asks for the city's own answer
    local_named = s.local_jurisdiction_boost * (1.6 if _NAMES_CITY.search(query) else 1.0)
    # the general overview (a page that only lists the topics) gives way to the page about the topic: a passage whose
    # title holds none of the question's words is worth less when another one's title does
    titled = {cid for cid, e in scored.items() if any(
        _he_stem(w) in (e["d"].title or "").lower() or w in (e["d"].title or "").lower() for w in (words if scored else []))}
    ranked = []
    for e in scored.values():
        authority_boost = 1 + (6 - e["src"].authority_level) * 0.03
        lang_boost = 1.05 if language and e["c"].language == language else 1.0
        # a page's first passage is usually its summary (who is entitled, how much, for how long): slightly preferred
        lead_boost = 1.05 if e["c"].ordinal == 0 else 1.0
        list_penalty = 0.85 if _web(e["src"]) and _link_list(e["c"].text or "", e["d"].url or "") else 1.0
        # Amigo is Netanya's assistant: the city's own pages come before national ones on the same subject (a question
        # that does not name a city means Netanya)
        local_boost = (local_named if (e["src"].jurisdiction or "") == s.local_jurisdiction
                       and e.get("subject", 1.0) >= 0.34 else 1.0)
        # the national olim rights guide ("עלייה טובה", gov.il) is the reference for national rights
        url = (e["d"].url or "")
        if local_boost == 1.0 and any(p in url for p in s.preferred_reference_urls):
            local_boost = s.preferred_reference_boost
        # Amigo's residents are new immigrants: a page written for olim (by its title or address) comes before a
        # general one on the same subject, even when the question does not say "as an oleh"
        olim_boost = s.olim_page_boost if _OLIM_PAGE.search(f"{e['d'].title or ''} {url}") else 1.0
        # only against pages of the same source (the city's overview vs the city's arnona page)
        same_titled = any(scored[c]["src"].id == e["src"].id for c in titled)
        topic = 1.0 if (not same_titled or e["c"].id in titled) else 0.8
        score = e["rel"] * topic * authority_boost * lang_boost * lead_boost * list_penalty * local_boost * olim_boost
        ranked.append((score, e))
    ranked.sort(key=lambda x: -x[0])
    # only passages about the question: at least a third of its weight, and not far behind the best one
    if ranked:
        top = ranked[0][0]
        ranked = [(sc, e) for sc, e in ranked if e["cover"] >= 0.34 and sc >= 0.35 * top]
        # a question that names the city asks for the city's answer: the city's passages on its subject come first
        # (2026-12-05: "What can Netanya's Klita department do for a lone soldier?" ranked the national chapter first)
        if _NAMES_CITY.search(query):
            mine = [(sc, e) for sc, e in ranked
                    if (e["src"].jurisdiction or "") == s.local_jurisdiction and e.get("subject", 1.0) >= 0.34]
            ranked = mine + [x for x in ranked if x not in mine]

    doc_ids = list({e["d"].id for _, e in ranked})
    losers, open_ = suppressed_documents(db, doc_ids)
    coll_keys = {c.id: c.key for c in db.scalars(select(Collection))}
    hits: list[Hit] = []
    per_doc: dict[int, int] = {}
    version_ids = {e["c"].version_id for _, e in ranked}
    version_meta = {vid: meta or {} for vid, meta in db.execute(
        select(DocumentVersion.id, DocumentVersion.meta).where(DocumentVersion.id.in_(version_ids)))} if version_ids else {}
    complete_versions: dict[int, int] = {}
    for score, e in ranked:
        c, d, src = e["c"], e["d"], e["src"]
        metadata = version_meta.get(c.version_id, {})
        verification = metadata.get("verification_status")
        curated = metadata.get("record_schema_version") == 1 and not src.confidential
        if verification and verification not in ("verified_official", "partial"):
            continue
        if d.id in losers or per_doc.get(d.id, 0) >= (1 if curated else 2):
            continue
        if strict_freshness and d.url:
            tax_year = re.search(r"/TaxOrder/Pages/(20\d{2})/", d.url, re.I)
            if tax_year and int(tax_year.group(1)) != today.year:
                continue  # annual tax orders: never use next year's or a superseded order as current
        if c.injection_flagged and not d.injection_flagged:
            continue  # flagged chunk in a document nobody reviewed for injection
        per_doc[d.id] = per_doc.get(d.id, 0) + 1
        hits.append(Hit(chunk_id=c.id, document_id=d.id, source_id=src.id, title=d.title, url=d.url,
                        text=chunk_text(c), language=c.language, authority_level=src.authority_level,
                        authority=AUTHORITY_LEVELS.get(src.authority_level, ""), jurisdiction=src.jurisdiction,
                        effective_date=str(d.effective_date) if d.effective_date else None, score=round(score, 4),
                        collection=coll_keys.get(c.collection_id, ""), open_conflicts=open_.get(d.id, []),
                        pending=not c.active, category=d.category, verification_status=verification, curated_record=curated,
                        source_type=getattr(src.type, "value", str(src.type))))
        if curated:
            complete_versions[len(hits)-1] = c.version_id
        if len(hits) >= k:
            break
    # Retrieve the whole curated record (answer AND qualifications), not just the matched fragment.
    # Only selected versions are loaded, in a single batch. Preserve injection controls on the full version.
    if complete_versions:
        versions = {v.id: v for v in db.scalars(select(DocumentVersion).where(
            DocumentVersion.id.in_(set(complete_versions.values()))))}
        unsafe = set()
        for idx, vid in complete_versions.items():
            v = versions.get(vid)
            if v is None or (v.injection_findings and not hits[idx].pending):
                unsafe.add(idx)
                continue
            full = version_text(v)
            if not full or len(full) > 4000 or injection.scan(full):
                unsafe.add(idx)
                continue
            hits[idx].text = full
        hits = [h for i,h in enumerate(hits) if i not in unsafe]
    return hits


def _web(src) -> bool:
    """A crawled web page (its menus and link lists are noise); texts entered or uploaded by staff are not."""
    return getattr(src.type, "value", str(src.type)) in ("url", "website_section")


def _link_list(text: str, url: str = "") -> bool:
    """A web passage that is a menu / list of page titles (e.g. Kol Zchut's olim portal): short lines and almost no
    sentence punctuation. It only says that topics exist, so it should not outrank a passage that explains one. PDFs are
    excluded: their extracted text breaks lines anywhere and often loses the punctuation."""
    if url.lower().split("?")[0].endswith(".pdf"):
        return False
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    if len(lines) < 5:
        return False
    punct = len(re.findall(r"[.!?]", text)) / max(1, len(text)) * 100
    return punct < 0.3 and sum(len(ln) for ln in lines) / len(lines) < 50


_DF_CACHE: dict[tuple[int, str], tuple[float, float]] = {}   # word -> (share of active passages containing it, when computed)
RARE_SHARE = 0.02
TITLE_SHARE = 0.003


_STOP = set("""
the and for with are can how what where when who does there this that from have has into about your you our
les des une pour avec est que qui dans sur pas mon votre comment quand les une est
los las una para con como cuando donde que por del mis sus
что как для где когда это или ли мне мой есть мою
""".split())


# question words that say nothing about the subject (Hebrew)
_HE_STOP = set("""
מה של איך כמה מי את על אני אנחנו יש לי לנו לך לכם זה זו זאת הם הן אם או גם כל עם אל עד כי לא כן מתי איפה היכן למה
האם אפשר צריך צריכה רוצה רוצים מקבל מקבלת מקבלים יכול יכולה ניתן הוא היא שלי שלנו עבור בשביל במה אילו איזה איזו
""".split())


_HE_PREFIX = re.compile(r"^(?:ו?(?:ש|כש|מ|ב|ל|כ|ה)|ו)(?=[\u0590-\u05FF]{4,})")


_NAMES_CITY = re.compile(r"נתניה|עירי(י)?ה|אגף הקליטה|netanya|netania|natanya|municipality|klita department|נתני|"
                         r"mairie|municipalit|municipalidad|municipio|ayuntamiento|нетани|муниципалитет|мэри|ናታንያ|ኔታንያ|ናታኒያ|ማዘጋጃ", re.I)


# words that say who asks or where, not what about ("new", "resident", "live"): not the question's subject
_GENERIC = {"חדש", "חדשה", "חדשים", "גר", "גרה", "גרים", "תושב", "תושבת", "תושבים", "new", "live", "living", "resident",
            "residents", "city"}
_OLIM_PAGE = re.compile(r"עולים|עולה|עלייה|olim|oleh|aliyah|aliya-tova|repatr|репатри", re.I)


_HE_SUFFIX = ("יות", "ות", "ים", "ית", "ה", "ת", "י")


def _strip_suffix(w: str) -> str:
    for suf in _HE_SUFFIX:
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def he_roots(w: str) -> set[str]:
    """Light Hebrew stems: a plural / construct / feminine ending removed, with and without a prefix letter (a first
    ה may be the article or part of the word: הנחות is "discounts", not "the נחות"). At least 3 letters left.
    הנחה, הנחת, הנחות, בהנחה -> הנח; זכות, זכויות -> זכו; עולה, עולים, לעולים -> עול."""
    if not re.match(r"[\u0590-\u05FF]", w):
        return {w}
    return {_strip_suffix(w), _strip_suffix(_he_stem(w))}


def he_root(w: str) -> str:
    """The stem with the prefix removed (one reading of he_roots)."""
    return _strip_suffix(_he_stem(w)) if re.match(r"[\u0590-\u05FF]", w) else w


def _he_stem(w: str) -> str:
    """'בארנונה' -> 'ארנונה', 'לעולים' -> 'עולים', 'במשכנתא' -> 'משכנתא' (one prefix group, stem of 3+ letters)."""
    return _HE_PREFIX.sub("", w)


def search_text(text: str | None, title: str | None = None, source: str | None = None) -> str:
    """What the full-text index holds for a passage: its source's name (who says it: "עיריית נתניה – אגף הקליטה"),
    its page's title and its text, and every Hebrew word also without its prefix letter (בארנונה -> ארנונה), so a
    question's plain word finds it."""
    body = f"{source or ''}\n{title or ''}\n{text or ''}"
    toks = re.findall(r"[\u0590-\u05FF\w]+", body.lower())
    extra = ({_he_stem(w) for w in toks} | {r for w in toks for r in he_roots(w)}) - set(toks)
    return body + ("\n" + " ".join(sorted(extra)) if extra else "")


def _tsq_word(w: str) -> str:
    """The word, its Hebrew stem without a prefix letter, and (4+ letters) any longer form: permit -> permits,
    עולה -> עולים is not covered, but ארנונה -> ארנונות and זכאי -> זכאים are."""
    # the word, without its prefix letter, and its root (every form of the word shares it: הנחת ~ הנחה ~ הנחות)
    forms = [w, _he_stem(w), *sorted(he_roots(w))]
    return " | ".join(f"{f}:*" if len(f) >= 3 and re.match(r"[\u0590-\u05FF]", f) or len(f) >= 4 else f
                      for f in dict.fromkeys(forms))


def _distinctive(db: Session, words: list[str]) -> list[tuple[str, float]]:
    """(word, share) for the query words that occur in at most 2% of the active passages, rarest first; function words
    and words of fewer than three letters are never distinctive (cached for 10 minutes)."""
    import time as _t
    now = _t.monotonic()
    candidates = [w for w in words if len(w) >= 3 and w not in _STOP and re.search(r"[\u0590-\u05FF]", w)]
    # Separate database engines must not share frequencies. Limit cache memory under public traffic.
    bind = db.get_bind()
    if len(_DF_CACHE) > 4096:
        _DF_CACHE.clear()
    keys = [(id(bind), w) for w in candidates]
    values = {key: _DF_CACHE.get(key) for key in keys}
    missing = [(key,w) for key,w in zip(keys,candidates) if not values[key] or now - values[key][1] > 600]
    if missing:
        total, *counts = db.execute(batch_frequencies(Chunk, [_tsq_word(w) for _,w in missing])).one()
        for (key,_), count in zip(missing, counts):
            values[key] = _DF_CACHE[key] = (count / (total or 1), now)
    out = [(w,values[key][0]) for key,w in zip(keys,candidates) if 0 < values[key][0] <= RARE_SHARE]
    return sorted(out, key=lambda x: x[1])


EXCERPT_CHARS = 1200


def build_context(hits: list[Hit]) -> str:
    """The passages as one fenced text block, for a consuming application (each marked as data, never instructions)."""
    return "\n\n".join(injection.fence(h.text, f"[{i + 1}] {h.title} (authority {h.authority_level}: {h.authority}"
                                       f"; jurisdiction {h.jurisdiction}; verification {h.verification_status or 'approval pipeline'}"
                                       f"{', effective ' + h.effective_date if h.effective_date else ''})")
                       for i, h in enumerate(hits))


def extract_answer(hits: list[Hit], max_passages: int = 3) -> str:
    """The answer is the official text itself: the best passages, quoted as written, each with its source number.
    Nothing is generated, summarized or translated."""
    parts = []
    for i, h in enumerate(hits[:max_passages]):
        text = re.sub(r"\n{3,}", "\n\n", (h.text or "").strip())
        if len(text) > EXCERPT_CHARS:
            cut = text.rfind(" ", 0, EXCERPT_CHARS)
            text = text[:cut if cut > 0 else EXCERPT_CHARS].rstrip() + " …"
        parts.append(f"[{i + 1}] {h.title}\n{text}")
    return "\n\n".join(parts)


def _cache_key(question: str, collections: list[str] | None, language: str | None) -> str:
    norm = re.sub(r"\s+", " ", question.strip().lower())
    return hashlib.sha256(f"{norm}|{sorted(collections or ['*'])}|{language}".encode()).hexdigest()


def record_gap(db: Session, question: str, *, language: str | None, best_score: float | None, reported_by: str,
               category: str | None = None) -> None:
    key = hashlib.sha256(re.sub(r"\W+", " ", question.lower()).strip().encode()).hexdigest()
    now = datetime.now(timezone.utc)
    stmt = insert(KnowledgeGap).values(question_key=key, question=question[:2000], language=language,
                                       category=category, best_score=best_score, reported_by=reported_by,
                                       occurrences=1, first_seen=now, last_seen=now, status="open")
    db.execute(stmt.on_conflict_do_update(index_elements=["question_key"], set_={
        "occurrences": KnowledgeGap.occurrences + 1, "last_seen": now,
        "status": "open", "best_score": func.greatest(KnowledgeGap.best_score, best_score)}))


def answer(db: Session, question: str, *, collections: list[str] | None, language: str | None = None,
           k: int = 6, use_cache: bool = True, caller: str = "", exclude_source_ids: list[int] | None = None,
           include_pending_source_id: int | None = None, record_gaps: bool = True) -> dict:
    s = get_settings()
    language = resolve_language(question, language)
    cacheable = use_cache and not exclude_source_ids and not include_pending_source_id
    key = _cache_key(question, collections, language)
    now = datetime.now(timezone.utc)
    if cacheable:
        cached = db.scalar(select(AnswerCache).where(AnswerCache.cache_key == key, AnswerCache.invalidated_at.is_(None),
                                                     AnswerCache.expires_at > now))
        if cached:
            return {"answer": cached.answer, "citations": cached.citations, "cached": True, "language": language}
    hits = retrieve(db, question, collections=collections, k=k, language=language,
                    exclude_source_ids=exclude_source_ids, include_pending_source_id=include_pending_source_id)
    best = max((h.score for h in hits), default=None)
    citations = [{"n": i + 1, **{k_: v for k_, v in asdict(h).items() if k_ != "text"}, "excerpt": h.text[:400]}
                 for i, h in enumerate(hits)]
    if not hits:
        if record_gaps:
            record_gap(db, question, language=language, best_score=best, reported_by=caller)
        db.commit()
        return {"answer": None, "citations": [], "cached": False, "language": language, "gap": True,
                "reason": "no knowledge found"}
    text = extract_answer(hits)
    if cacheable:
        db.execute(insert(AnswerCache).values(
            cache_key=key, question=question, answer=text, citations=citations,
            source_ids=sorted({h.source_id for h in hits}), document_ids=sorted({h.document_id for h in hits}),
            created_at=now, expires_at=now + timedelta(minutes=s.answer_cache_ttl_minutes))
            .on_conflict_do_update(index_elements=["cache_key"], set_={
                "answer": text, "citations": citations, "source_ids": sorted({h.source_id for h in hits}),
                "document_ids": sorted({h.document_id for h in hits}), "created_at": now,
                "expires_at": now + timedelta(minutes=s.answer_cache_ttl_minutes), "invalidated_at": None}))
    db.commit()
    return {"answer": text, "citations": citations, "cached": False, "language": language,
            "open_conflicts": sorted({c for h in hits for c in h.open_conflicts})}


def source_impact(db: Session, question: str, source_id: int, *, include_pending: bool = True) -> dict:
    """Test lab: the same question answered with and without one source."""
    with_src = answer(db, question, collections=None, use_cache=False, caller="test-lab", record_gaps=False,
                      include_pending_source_id=source_id if include_pending else None)
    without = answer(db, question, collections=None, use_cache=False, caller="test-lab", record_gaps=False,
                     exclude_source_ids=[source_id])
    used = [c for c in with_src["citations"] if c["source_id"] == source_id]
    return {"question": question, "source_id": source_id, "with_source": with_src, "without_source": without,
            "source_cited": bool(used), "source_citations": used}
