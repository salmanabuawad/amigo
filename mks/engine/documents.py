"""Rights records -> retrieval documents: one document per record (never split, so a record's eligibility conditions,
exceptions and amounts always travel together), with its domain and verification status as metadata."""
from __future__ import annotations

import hashlib
import re

from ..rights_engine import FIELDS, LABELS, RightsRecord, _text

_PREFIX = re.compile(r"^[ובלמהשכ]{1,2}(?=[֐-׿]{3,})")


def record_text(r: RightsRecord) -> str:
    """The record as labelled Hebrew text: what is embedded, searched and shown to the model."""
    parts = [r.title]
    if r.description:
        parts.append(r.description)
    for f in FIELDS:
        v = getattr(r, f)
        if v:
            parts.append(f"{LABELS[f]['he']}: {_text(v)}")
    if r.authority:
        parts.append(f"{LABELS['authority']['he']}: {r.authority}")
    return "\n".join(parts)


def meta(r: RightsRecord) -> dict:
    return {"record_id": r.id, "domain": r.domain, "domains": r.domains, "subdomain": r.subdomain, "title": r.title,
            "authority": r.authority, "jurisdiction": r.jurisdiction, "url": r.url, "verified_on": r.verified_on,
            "effective_date": r.effective_date, "language": r.language,
            "verification_status": r.verification_status, "verified": r.verified}


def content_hash(r: RightsRecord) -> str:
    return hashlib.sha256((record_text(r) + "\x00" + repr(sorted(meta(r).items()))).encode()).hexdigest()


def stem(word: str) -> str:
    """A Hebrew word without its one- or two-letter prefix (ו, ה, ב, ל, מ, ש, כ): בארנונה -> ארנונה."""
    return _PREFIX.sub("", word)


def to_documents(records: dict[str, RightsRecord]):
    from haystack import Document
    return [Document(id=r.id, content=record_text(r), meta={**meta(r), "content_hash": content_hash(r)})
            for r in records.values()]
