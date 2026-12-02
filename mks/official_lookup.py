"""Official-source lookup: the step before Amigo says "I have no information".

When the indexed knowledge does not answer a question, this agent looks for the answer on the approved official
websites themselves, live:

1. It picks candidate pages from a catalogue of official pages Amigo already knows (every document ever ingested
   from an allowlisted official host, including pages of earlier or archived sources), by matching the question's
   words - and the Hebrew terms of a question in another language - against page titles and URL paths.
2. It fetches the best two or three pages live (a page may have changed or never been indexed), extracts them like
   ingestion does, and returns their most relevant passages as sources.

Privacy: the resident's question never leaves this computer. No search engine or search API is called; only fixed
public page addresses from the catalogue are fetched (GET, no query text, no cookies). Every lookup is recorded as a
knowledge gap with the page that answered it, so an administrator can add that page to the indexed knowledge.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import unquote, urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from .extract import ExtractionError, by_content_type, chunk_text, strip_boilerplate
from .models import AUTHORITY_LEVELS, Document, KnowledgeSource
from .retrieval import Hit
from .security import injection
from .security.ssrf import UnsafeURL, safe_get

log = logging.getLogger("mks.official_lookup")

# hosts the agent may fetch from, with the authority level of what it finds there
APPROVED_HOSTS = {
    "www.netanya.muni.il": 4,
    "www.btl.gov.il": 2,
    "www.kolzchut.org.il": 5,
}
FETCH_TIMEOUT_S = 4.0
MAX_PAGES = 3
CATALOGUE_TTL_S = 600

_STOP = set("""
של על את עם או אם גם כי מה מי איך איפה מתי למה האם יש אין לי לנו אני אתם הם זה זו כל עוד רק כדי לא כן
the a an of to in on for and or is are be can i my we our do does how what where when who which with at from
about me there any have has get it this that le la les de des du un une et ou est pour en à au aux je mon ma
el los las del y o es para por con que en mi и в на с по для как что где когда я мой это ли есть ли
""".split())
_HE_PREFIX = re.compile(r"^[והבלמשכ]{1,2}(?=[֐-׿]{3,})")

# Hebrew search words → the words official URLs use for them (page paths are English: /Arnona/.../OlimDiscounts.aspx)
_PATH_ALIASES = {"ארנונה": "arnona", "עולים": "olim aliyah", "עולה": "olim", "הנחה": "discounts", "הנחות": "discounts",
                 "חינוך": "education", "רווחה": "welfare", "קליטה": "integration", "אולפן": "ulpan",
                 "תעסוקה": "employment", "דיור": "housing", "גן": "kindergarten", "ילדים": "children",
                 "בית": "school", "ספר": "school", "מלגה": "scholarship", "סטודנטים": "students"}
HOST_BONUS = {"www.netanya.muni.il": 0.15}      # Netanya's own pages first for a Netanya assistant

_lock = threading.Lock()
_catalogue: list[tuple[str, str, int, int, str]] = []   # (match text, url, document id, source id, title)
_loaded_at = 0.0


def _tokens(text: str) -> set[str]:
    out = set()
    for w in re.findall(r"[\w֐-׿]{2,}", text.lower()):
        if w in _STOP or w.isdigit():
            continue
        out.add(w)
        stem = _HE_PREFIX.sub("", w)
        if stem != w:
            out.add(stem)
    return out


def _path_words(url: str) -> str:
    """'/Residents/Arnona/CSRC/RPTD/Pages/OlimDiscounts.aspx' -> 'residents arnona csrc rptd olim discounts'."""
    path = unquote(urlsplit(url).path)
    path = re.sub(r"\.(aspx|html?|php|pdf)$", "", path, flags=re.I).replace("Pages/", "/")
    path = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", path)
    return re.sub(r"[/_\-.]+", " ", path).lower()


def _load(db: Session) -> list[tuple[str, str, int, int, str]]:
    global _catalogue, _loaded_at
    with _lock:
        if _catalogue and time.monotonic() - _loaded_at < CATALOGUE_TTL_S:
            return _catalogue
        rows = db.execute(select(Document.title, Document.url, Document.id, Document.source_id)
                          .where(Document.url.is_not(None))).all()
        best: dict[str, tuple] = {}
        for title, url, doc_id, src_id in rows:
            host = urlsplit(url).netloc.lower()
            if host not in APPROVED_HOSTS or url.lower().endswith((".jpg", ".png")):
                continue
            key = url.split("#")[0].lower()
            if key not in best or doc_id > best[key][2]:
                best[key] = (f"{title} {_path_words(url)}", url, doc_id, src_id, title)
        _catalogue = list(best.values())
        _loaded_at = time.monotonic()
        return _catalogue


def query_tokens(question: str, hebrew_terms: str = "") -> set[str]:
    """A Hebrew question's own words; for another language, the Hebrew terms it maps to (its own words only help to
    match English URL paths and would otherwise dilute the score)."""
    base = question if re.search(r"[\u0590-\u05FF]{3,}", question) or not hebrew_terms else hebrew_terms
    q = _tokens(base)
    for w in list(q):
        q |= set(_PATH_ALIASES.get(w, "").split())
    return q


def candidates(db: Session, q: set[str], limit: int = MAX_PAGES) -> list[tuple[float, str, int, int, str]]:
    if not q:
        return []
    scored = []
    for text, url, doc_id, src_id, title in _load(db):
        t = _tokens(text)
        hit = q & t
        if len(hit) < 2:
            continue
        # share of the question's words the page title covers, favouring specific (long) words
        score = sum(min(len(w), 8) for w in hit) / sum(min(len(w), 8) for w in q)
        score += HOST_BONUS.get(urlsplit(url).netloc.lower(), 0)
        scored.append((score, url, doc_id, src_id, title))
    scored.sort(key=lambda x: -x[0])
    return scored[:limit]


def _fetch(url: str):
    try:
        r = safe_get(url, timeout=FETCH_TIMEOUT_S, max_bytes=5 * 1024 * 1024)
        if r.status >= 400:
            return None
        return r, by_content_type(r.content_type or "text/html", r.content, r.url)
    except (UnsafeURL, ExtractionError, ValueError) as e:
        log.info("official lookup: %s: %s", url, e)
    except Exception as e:  # noqa: BLE001 - network errors: the other pages still count
        log.info("official lookup: %s: %s", url, e)
    return None


def lookup(db: Session, question: str, hebrew_terms: str = "", *, k: int = 4,
           min_score: float = 0.34) -> list[Hit]:
    """Live passages from approved official pages for a question the indexed knowledge did not answer."""
    started = time.monotonic()
    q = query_tokens(question, hebrew_terms)
    cands = [c for c in candidates(db, q) if c[0] >= min_score]
    if not cands:
        return []
    with ThreadPoolExecutor(max_workers=len(cands)) as pool:
        fetched = list(pool.map(lambda c: _fetch(c[1]), cands))
    hits: list[Hit] = []
    for (score, url, doc_id, src_id, title), res in zip(cands, fetched):
        if res is None:
            continue
        r, ex = res
        text = strip_boilerplate(injection.sanitize(ex.text))
        if len(text) < 80:
            continue
        host = urlsplit(url).netloc.lower()
        level = APPROVED_HOSTS.get(host, 6)
        src = db.get(KnowledgeSource, src_id)
        for i, part in enumerate(chunk_text(text, 1000, 120)):
            overlap = len(q & _tokens(part)) / max(1, len(q))
            hits.append(Hit(chunk_id=0, document_id=doc_id, source_id=src_id, title=ex.title or title, url=r.url,
                            text=part, language=None, authority_level=level,
                            authority=AUTHORITY_LEVELS.get(level, ""),
                            jurisdiction=src.jurisdiction if src else "", effective_date=None,
                            score=round(0.5 * score + 0.5 * overlap + (0.05 if i == 0 else 0), 3),
                            collection="public"))
    hits.sort(key=lambda h: -h.score)
    log.info("official lookup: %d passages from %d pages in %.1fs", len(hits), len(cands), time.monotonic() - started)
    return hits[:k]
