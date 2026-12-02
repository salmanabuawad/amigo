"""Canonical curated-record representation. No external facts or automatic approval."""
from __future__ import annotations
import re
import unicodedata

SCHEMA_VERSION = 1
FIELDS = {
    'eligibility': 'זכאות', 'not_eligible': 'אי זכאות', 'exceptions': 'חריגים',
    'amounts': 'סכומים', 'deadlines': 'מועדים', 'documents': 'מסמכים',
    'procedure': 'תהליך הגשה', 'contact': 'יצירת קשר', 'netanya_specific': 'מידע לנתניה',
    'limitations': 'סייגים ומגבלות',
}


def field_text(value):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return '\n'.join(v.strip() for v in value if v.strip())
    return ''


def norm(text: str) -> str:
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFC', text)).strip()


def curated(record: dict) -> bool:
    return (record.get('language') == 'he' and record.get('verification_status') in ('partial', 'verified_official')
            and bool(field_text(record.get('answer'))) and 'limitations' in record)


def normalize_record(record: dict) -> dict:
    """Keep original facts, append missing structured facts and limitations, remove exact metadata-only lines.

    Explicitly disputed records retain only their safe interim answer and limitations. Originals remain in review archive.
    """
    r = dict(record)
    if not curated(r):
        return r
    title = field_text(r.get('title'))
    answer = field_text(r.get('answer'))
    if r.get('conflict_review'):
        r['verification_status'] = 'partial'
        r['text'] = '\n'.join(filter(None, [title, answer]))
        for key in FIELDS:
            if key != 'limitations':
                r.pop(key, None)
    text = field_text(r.get('text'))
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped in {f"מקור רשמי: {r.get('url')}", f"מקור לבדיקה: {r.get('url')}"}:
            continue
        if re.fullmatch(r'תקציר ערוך לבדיקה מקצועית; נבדק במקורות נגישים \d{2}\.\d{2}\.\d{4}\.', stripped):
            continue
        lines.append(line)
    text = '\n'.join(lines).strip()
    if title and not text.startswith(title):
        text = title + '\n' + text
    if norm(answer) not in norm(text):
        text += '\n' + answer
    for key, label in FIELDS.items():
        v = r.get(key)
        parts = v if isinstance(v, list) else [v]
        missing = [field_text(p) for p in parts if field_text(p) and norm(field_text(p)) not in norm(text)]
        if missing:
            text += '\n' + label + ': ' + '\n'.join(missing)
    r['text'] = text.strip()
    r['record_schema_version'] = SCHEMA_VERSION
    return r


def catalog_entry(r: dict) -> dict:
    """Normalized service data; evidence locators are metadata, not generated answers."""
    fields = {k: r[k] for k in FIELDS if k in r and field_text(r[k])}
    return {'id': r['id'], 'category': r['category'], 'provider_id': r.get('provider_id'),
            'provider': r.get('provider'), 'jurisdiction': r.get('jurisdiction'), 'language': r.get('language'),
            'question': r.get('question') or r['title'], 'answer': r.get('answer'), 'facts': fields,
            'source': {k: r.get(k) for k in ('url', 'reviewed_at', 'effective_date', 'source_access', 'supporting_evidence', 'evidence_locator')},
            'review': {k: r.get(k) for k in ('verification_status','review_status','conflict_review')},
            'translations': {}, 'schema_version': SCHEMA_VERSION}
