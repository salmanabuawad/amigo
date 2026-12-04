"""Layer B of the answer engine: structured rights records in the 15 rights domains, answered without a language model.

Every record comes from the structured knowledge records (knowledge/fair-2026, via `knowledge_graph.load_inputs`); this
module never writes a condition, amount or document of its own. It only
  * assigns each record a primary rights domain (1-15, `mks/data/rights_domains.json`) by a fixed rule: an explicit
    override for the record, else its provider, else its category (`assign_domain`); the assignment is a proposal
    (`domain_status: "proposed"`) until a reviewer confirms it;
  * finds the domains a question is about from the per-language domain keywords (`domains_for`), used by layer C as
    a metadata filter;
  * renders a record as a structured card (`card`), with field labels in the resident's language and the record's own
    Hebrew text, its official source and verification date;
  * evaluates personal eligibility only against machine-readable conditions (`evaluate`): a record whose conditions
    are free text is "possibly applicable", never "eligible".
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
LANGS = ("he", "en", "fr", "es", "ru", "am")

# provider id -> domain, for providers whose records all belong to one domain
PROVIDER_DOMAIN = {
    "02": 4,   # מינהלת הרופאים: licensing of medical professions (domain 4 holds LIC)
    "03": 13,  # ביזנס IL
    "04": 6,   # מינהל הסטודנטים
    "06": 12,  # מינהל רווחה עירוני
    "07": 10,  # רשות המסים (customs records are moved to 11 by OVERRIDES)
    "08": 15,  # רשות האוכלוסין וההגירה (domain 15 holds IDP / CIT)
    "09": 9,   # ביטוח לאומי
    "10": 4,   # שירות התעסוקה
    "11": 15,  # משרד התחבורה (domain 15 holds DRV / TRP)
    "12": 2,   # מעוף לדיור
    "13": 12,  # קליטה מיטיבה
}
# providers without an id
PROVIDER_NAME_DOMAIN = {"ביטוח לאומי": 9, "עיריית נתניה – רישוי עסקים": 13}
# category -> domain, for the providers that span several domains (01 משרד העלייה והקליטה, 05 אגף קליטה עירוני)
CATEGORY_DOMAIN = {
    "aliyah": 1, "basket": 1, "welfare": 1, "family": 1, "elderly": 1,
    "housing": 2, "arnona": 3, "employment": 4, "unemployment": 9, "education": 5, "students": 6, "ulpan": 7,
    "health": 8, "medical": 8, "national_insurance": 9, "maternity": 9, "disability": 9, "tax": 10,
    "business": 13, "community": 15, "parking": 15, "transport": 15, "driving": 15, "population": 15,
}
# the municipal absorption department's own services are Netanya municipal services, except these categories
MUNICIPAL_PROVIDER = "05"
MUNICIPAL_KEEP = {"arnona": 3, "education": 5, "ulpan": 7}
OVERRIDES = {
    # customs and personal imports (רשות המסים records about מכס / יבוא)
    **{rid: 11 for rid in ("FAIR-042", "FAIR-095", "FAIR-121", "FAIR-122", "FAIR-124", "FAIR-354", "FAIR-355",
                           "FAIR-356", "FAIR-358", "FAIR-359", "FAIR-360", "FAIR-361")},
    # military service (lone soldiers)
    "FAIR-188": 14, "FAIR-209": 14,
    # sheltered housing for senior olim
    "FAIR-175": 2,
    # health insurance: registering with a קופת חולים, health tax, waiting periods (ביטוח לאומי records)
    **{rid: 8 for rid in ("FAIR-048", "FAIR-049", "FAIR-050", "FAIR-131", "FAIR-132", "FAIR-133", "FAIR-134")},
}

FIELDS = ("eligibility", "not_eligible", "exceptions", "amounts", "deadlines", "documents", "procedure", "contact",
          "netanya_specific", "limitations")
LABELS = {
    "description": {"he": "תשובה", "en": "Answer", "fr": "Réponse", "es": "Respuesta", "ru": "Ответ", "am": "መልስ"},
    "eligibility": {"he": "תנאי זכאות", "en": "Eligibility", "fr": "Conditions d'éligibilité",
                    "es": "Requisitos", "ru": "Условия", "am": "የብቁነት ሁኔታዎች"},
    "not_eligible": {"he": "מי אינו זכאי", "en": "Not eligible", "fr": "Non éligibles", "es": "No tienen derecho",
                     "ru": "Не имеют права", "am": "ብቁ ያልሆኑ"},
    "exceptions": {"he": "חריגים", "en": "Exceptions", "fr": "Exceptions", "es": "Excepciones", "ru": "Исключения",
                   "am": "ልዩ ሁኔታዎች"},
    "amounts": {"he": "סכומים והטבות", "en": "Benefits and amounts", "fr": "Montants et avantages",
                "es": "Beneficios e importes", "ru": "Льготы и суммы", "am": "ጥቅሞች እና መጠኖች"},
    "deadlines": {"he": "מועדים", "en": "Deadlines", "fr": "Délais", "es": "Plazos", "ru": "Сроки", "am": "የጊዜ ገደቦች"},
    "documents": {"he": "מסמכים נדרשים", "en": "Required documents", "fr": "Documents requis",
                  "es": "Documentos necesarios", "ru": "Необходимые документы", "am": "የሚያስፈልጉ ሰነዶች"},
    "procedure": {"he": "איך מגישים", "en": "How to apply", "fr": "Comment faire la demande",
                  "es": "Cómo solicitar", "ru": "Как подать заявление", "am": "እንዴት ማመልከት"},
    "contact": {"he": "יצירת קשר", "en": "Contact", "fr": "Contact", "es": "Contacto", "ru": "Контакты",
                "am": "አድራሻ"},
    "netanya_specific": {"he": "בנתניה", "en": "In Netanya", "fr": "À Netanya", "es": "En Netanya",
                         "ru": "В Нетании", "am": "በኔታንያ"},
    "limitations": {"he": "סייג", "en": "Note", "fr": "Remarque", "es": "Nota", "ru": "Примечание", "am": "ማሳሰቢያ"},
    "authority": {"he": "הגורם האחראי", "en": "Responsible authority", "fr": "Organisme responsable",
                  "es": "Organismo responsable", "ru": "Ответственный орган", "am": "ኃላፊነት ያለው አካል"},
    "source": {"he": "מקור רשמי", "en": "Official source", "fr": "Source officielle", "es": "Fuente oficial",
               "ru": "Официальный источник", "am": "ኦፊሴላዊ ምንጭ"},
    "verified_on": {"he": "נבדק בתאריך", "en": "Checked on", "fr": "Vérifié le", "es": "Verificado el",
                    "ru": "Проверено", "am": "የተረጋገጠበት ቀን"},
}
# never "you are eligible": a card describes a right that may apply; eligibility is decided by the authority
APPLICABILITY = {
    "possibly_applicable": {
        "he": "זו זכות שעשויה לחול עליך. הזכאות האישית נקבעת על ידי הגורם האחראי.",
        "en": "This right may apply to you. Personal eligibility is decided by the responsible authority.",
        "fr": "Ce droit peut vous concerner. L'éligibilité personnelle est décidée par l'organisme responsable.",
        "es": "Este derecho puede aplicarse a usted. La elegibilidad personal la decide el organismo responsable.",
        "ru": "Это право может к вам относиться. Личное право решает ответственный орган.",
        "am": "ይህ መብት ሊመለከትዎ ይችላል። የግል ብቁነት የሚወሰነው በኃላፊነት ባለው አካል ነው።",
    },
    "under_review": {
        "he": "המידע ברשומה זו עדיין בבדיקה מול המקור הרשמי.",
        "en": "The information in this record is still being checked against the official source.",
        "fr": "Les informations de cette fiche sont encore en cours de vérification auprès de la source officielle.",
        "es": "La información de este registro aún se está verificando con la fuente oficial.",
        "ru": "Информация в этой записи ещё проверяется по официальному источнику.",
        "am": "በዚህ መዝገብ ያለው መረጃ ከኦፊሴላዊው ምንጭ ጋር እየተረጋገጠ ነው።",
    },
}


@dataclass
class RightsRecord:
    id: str
    domain: int
    domains: list[int]
    subdomain: str | None
    title: str
    description: str
    eligibility: str | list[str] | None
    not_eligible: str | list[str] | None
    exceptions: str | list[str] | None
    amounts: str | list[str] | None
    deadlines: str | list[str] | None
    documents: str | list[str] | None
    procedure: str | list[str] | None
    contact: str | list[str] | None
    netanya_specific: str | list[str] | None
    limitations: str | list[str] | None
    authority: str | None
    authority_id: str | None
    jurisdiction: str | None
    url: str | None
    source_passage: str | None
    verified_on: str | None
    effective_date: str | None
    expires_on: str | None
    language: str
    verification_status: str
    review_status: str
    domain_status: str = "proposed"
    conditions: list[dict] = field(default_factory=list)   # machine-readable [{field, op, value}]; none yet
    derived_fields: list[str] = field(default_factory=list)  # filled from the record's own text (pending review)

    @property
    def verified(self) -> bool:
        return self.verification_status == "verified_official"   # "conflict" and "partial" are not


@lru_cache(maxsize=1)
def domains() -> list[dict]:
    return json.loads((DATA / "rights_domains.json").read_text(encoding="utf-8"))["domains"]


def assign_domain(rec: dict) -> int:
    rid, pid, cat = rec.get("id"), rec.get("provider_id"), rec.get("category")
    if rid in OVERRIDES:
        return OVERRIDES[rid]
    if pid == MUNICIPAL_PROVIDER:
        return MUNICIPAL_KEEP.get(cat, 15)
    if pid in PROVIDER_DOMAIN:
        return PROVIDER_DOMAIN[pid]
    if not pid and rec.get("provider") in PROVIDER_NAME_DOMAIN:
        return PROVIDER_NAME_DOMAIN[rec["provider"]]
    return CATEGORY_DOMAIN[cat]


def _kw_hits(text: str, lang: str) -> list[int]:
    low = text.lower()
    return [int(d["id"]) for d in domains() if any(k.lower() in low for k in d["keywords"].get(lang, []))]


def domains_for(question: str, language: str) -> list[int]:
    """The rights domains a question mentions, by the domains' keywords in its language (and Hebrew, for Hebrew terms
    inside a question in another language). Empty when none match: the caller must then not filter."""
    hits = _kw_hits(question, language)
    if language != "he" and re.search(r"[֐-׿]", question):
        hits += [d for d in _kw_hits(question, "he") if d not in hits]
    return hits


def _clean(v):
    """Trimmed text, or a list of trimmed items (documents are sometimes a list); None when empty."""
    if isinstance(v, list):
        items = [x.strip() for x in v if isinstance(x, str) and x.strip()]
        return items or None
    return v.strip() if isinstance(v, str) and v.strip() else None


def _text(v) -> str:
    return "; ".join(v) if isinstance(v, list) else v


def from_record(rec: dict, overlay: dict | None = None) -> RightsRecord:
    """A source record as a RightsRecord. `overlay` (structured-fields.jsonl) fills EMPTY fields only, with values found
    word for word in the record's own text; they are listed in `derived_fields`."""
    if overlay:
        rec = {**rec, **{k: v for k, v in overlay.items() if not rec.get(k)}}
    primary = assign_domain(rec)
    extra = [d for d in _kw_hits(rec.get("title") or "", "he") if d != primary]
    if rec.get("conflict_review"):
        status = "conflict"
    else:
        status = rec.get("verification_status") or "unverified"
    return RightsRecord(
        id=rec["id"], domain=primary, domains=[primary] + extra, subdomain=rec.get("category"),
        title=rec.get("title") or rec.get("question") or "", description=_clean(rec.get("answer")) or "",
        **{f: _clean(rec.get(f)) for f in FIELDS},
        authority=_clean(rec.get("provider")) or _clean(rec.get("organization")), authority_id=rec.get("provider_id"),
        jurisdiction=rec.get("jurisdiction"), url=rec.get("url"), source_passage=_clean(rec.get("supporting_evidence")),
        verified_on=rec.get("reviewed_at"), effective_date=_clean(rec.get("effective_date")), expires_on=None,
        language=rec.get("language") or "he", verification_status=status,
        review_status=rec.get("review_status") or "pending", derived_fields=sorted(overlay or {}))


OVERLAY = "structured-fields.jsonl"      # deploy/tools/extract_fields.py: verbatim structured fields, pending review


def _overlay(root: Path) -> dict[str, dict]:
    for p in (root / "knowledge/fair-2026" / OVERLAY, root / OVERLAY):
        if p.exists():
            out = {}
            for line in p.read_text(encoding="utf-8").splitlines():
                o = json.loads(line)
                if o.get("review_status") != "rejected" and o.get("fields"):
                    out[o["id"]] = o["fields"]
            return out
    return {}


def load(root: Path | None = None, overlay: bool = True) -> dict[str, RightsRecord]:
    from .knowledge_graph import KB_SNAPSHOT, load_inputs
    if root is None:
        repo = Path(__file__).resolve().parents[1]
        root = repo if (repo / "knowledge/fair-2026").exists() else KB_SNAPSHOT
    records, _ = load_inputs(root)
    extra = _overlay(root) if overlay else {}
    return {r["id"]: from_record(r, extra.get(r["id"])) for r in records}


def card(r: RightsRecord, language: str) -> dict:
    """The structured answer for one record: labelled fields (labels in `language`, values as in the record), the
    official source, the verification date, and the applicability notice. Never a personal eligibility decision."""
    lang = language if language in LANGS else "en"
    lab = {k: v.get(lang, v["en"]) for k, v in LABELS.items()}
    sections = [{"field": "description", "label": lab["description"], "text": r.description}] if r.description else []
    sections += [{"field": f, "label": lab[f], "text": _text(getattr(r, f)), "items": getattr(r, f)}
                 for f in FIELDS if getattr(r, f)]
    if r.authority:
        sections.append({"field": "authority", "label": lab["authority"], "text": r.authority})
    notices = [APPLICABILITY["possibly_applicable"].get(lang, APPLICABILITY["possibly_applicable"]["en"])]
    if not r.verified:
        notices.append(APPLICABILITY["under_review"].get(lang, APPLICABILITY["under_review"]["en"]))
    return {"record_id": r.id, "domain": r.domain, "title": r.title, "content_language": r.language,
            "sections": sections, "source": {"url": r.url, "label": lab["source"], "authority": r.authority},
            "verified_on": r.verified_on, "verified_on_label": lab["verified_on"], "effective_date": r.effective_date,
            "verification_status": r.verification_status, "applicability": "possibly_applicable",
            "notices": notices}


def render_text(c: dict) -> str:
    lines = [c["title"]]
    lines += [f"{s['label']}: {s['text']}" for s in c["sections"]]
    if c["source"]["url"]:
        lines.append(f"{c['source']['label']}: {c['source']['url']}")
    if c["verified_on"]:
        lines.append(f"{c['verified_on_label']}: {c['verified_on']}")
    lines += c["notices"]
    return "\n".join(lines)


_OPS = {
    "eq": lambda a, b: a == b, "ne": lambda a, b: a != b, "lt": lambda a, b: a < b, "le": lambda a, b: a <= b,
    "gt": lambda a, b: a > b, "ge": lambda a, b: a >= b, "in": lambda a, b: a in b,
}


def evaluate(r: RightsRecord, facts: dict) -> dict:
    """Personal eligibility against the record's machine-readable conditions only.
    "not_determined" when the record has none (its conditions are free text) or a needed fact is missing;
    "conditions_met" / "conditions_not_met" otherwise. Even "conditions_met" is not a decision: the authority decides."""
    if not r.conditions:
        return {"result": "not_determined", "reason": "no_structured_conditions", "missing": []}
    missing = [c["field"] for c in r.conditions if c["field"] not in facts]
    if missing:
        return {"result": "not_determined", "reason": "missing_facts", "missing": missing}
    failed = [c for c in r.conditions if not _OPS[c["op"]](facts[c["field"]], c["value"])]
    return {"result": "conditions_not_met" if failed else "conditions_met", "reason": "structured_conditions",
            "failed": failed, "missing": []}


def domain_counts(records: dict[str, RightsRecord]) -> dict[int, dict]:
    out = {int(d["id"]): {"name_he": d["name_he"], "records": 0, "verified": 0} for d in domains()}
    for r in records.values():
        out[r.domain]["records"] += 1
        out[r.domain]["verified"] += r.verified
    return out


def export(records: dict[str, RightsRecord], path: Path) -> None:
    path.write_text("".join(json.dumps(asdict(r), ensure_ascii=False) + "\n" for r in records.values()), encoding="utf-8")


def load_from_sources(dsn: str) -> dict[str, RightsRecord]:
    """Records from the knowledge sources in the admin portal: one record per ACTIVE chunk of an enabled, public,
    non-confidential source (the app's own crawl / upload pipeline extracted, de-duplicated and versioned it). The text
    is the official page's own wording, so it counts as verified against its source as of the day it was read."""
    import psycopg
    sql = """
        SELECT c.id, c.document_id, c.ordinal, c.text, d.title, d.url, d.effective_date, d.expires_at, d.category,
               s.id, s.name, s.jurisdiction, s.authority_level, v.created_at::date, d.language
        FROM chunks c
        JOIN documents d ON d.id = c.document_id
        JOIN document_versions v ON v.id = c.version_id
        JOIN knowledge_sources s ON s.id = c.source_id
        JOIN collections col ON col.id = c.collection_id
        WHERE c.active AND c.text IS NOT NULL AND s.enabled AND s.removed_at IS NULL AND NOT s.confidential
          AND (s.valid_until IS NULL OR s.valid_until >= CURRENT_DATE)
          AND (s.valid_from IS NULL OR s.valid_from <= CURRENT_DATE)
          AND (d.expires_at IS NULL OR d.expires_at >= CURRENT_DATE)
          AND col.key = 'public' AND d.duplicate_of_id IS NULL
        ORDER BY s.id, c.document_id, c.ordinal"""
    out: dict[str, RightsRecord] = {}
    with psycopg.connect(dsn.replace("postgresql+psycopg://", "postgresql://")) as conn, conn.cursor() as cur:
        cur.execute(sql)
        for (cid, did, ordinal, text, title, url, eff, exp, cat, sid, sname, juris, level, read_on, lang) in cur:
            rid = f"S{sid}-D{did}-C{ordinal}"
            title = (title or "").strip() or sname
            kw = _kw_hits(f"{title} {text[:400]}", "he")
            out[rid] = RightsRecord(
                id=rid, domain=kw[0] if kw else 15, domains=kw or [15], subdomain=cat, title=title,
                description=text.strip(), eligibility=None, not_eligible=None, exceptions=None, amounts=None,
                deadlines=None, documents=None, procedure=None, contact=None, netanya_specific=None, limitations=None,
                authority=sname, authority_id=f"source:{sid}", jurisdiction=juris, url=url, source_passage=None,
                verified_on=read_on.isoformat() if read_on else None,
                effective_date=eff.isoformat() if eff else None, expires_on=exp.isoformat() if exp else None,
                language=lang or "he", verification_status="verified_official", review_status="source",
                domain_status="keywords")
    return out
