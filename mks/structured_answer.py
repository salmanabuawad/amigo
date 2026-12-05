"""Deterministic answers from a verified structured rights record, in the six languages (external QA, d69d807 P1:
latency and fidelity).

The answer states only the record's verified fields that the question asks about (amount, period, documents, how to
apply, whom to contact, who is eligible), each sentence citing the record [1]. Hebrew uses the record's own text; the
other languages use mks/data/rights/i18n/<lang>.json, machine translations made once by the local model and accepted
only when every number of the Hebrew is in them (deploy/tools/translate_records.py). No model call, no arithmetic, no
eligibility decision. Returns None whenever a needed field or translation is missing: the model then writes the
answer, as before.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from . import rights_records as RR

I18N = Path(__file__).parent / "data" / "rights" / "i18n"

ASPECTS = {
    "amount": r"כמה (כסף|זה|עולה|מקבל|משלמ|הנחה)|סכום|גובה ה|כמה אחוז|how much|amount|combien|montant|cu[aá]nto (es|dinero|recib|pag)|"
              r"importe|monto|сколько (денег|стоит|получ|плат)|размер|сумм|ምን ያህል (ገንዘብ|ብር)|መጠን",
    "duration": r"עד מתי|כמה זמן|לכמה זמן|למשך כמה|כמה חודשים|כמה שנים|מאיזה חודש|מתי (מתחיל|נגמר|מסתיים)|תקופ|"
                r"how long|until when|how many (months|years)|from which month|combien de temps|jusqu.[àa] quand|"
                r"pendant combien|dur[ée]e|cu[aá]nto tiempo|hasta cu[aá]ndo|durante cu[aá]nto|cu[aá]ntos (meses|a[nñ]os)|"
                r"duraci[oó]n|как долго|до како|сколько (месяц|лет)|на какой срок|срок|ለስንት|እስከ መቼ|ለምን ያህል ጊዜ",
    "documents": r"מסמכ|אישורים|documents?|papers|pi[èe]ces|justificatif|documentos|papeles|документ|справк|ሰነድ",
    "procedure": r"איך|כיצד|הגש|לרשום|רושמ|להירשם|לממש|מממש|how (do|can|to)|apply|register|claim|comment|demande|"
                 r"s.inscrire|c[oó]mo|solicit|inscrib|как (подать|получить|оформить|записаться)|подать|оформ|"
                 r"እንዴት|ማመልከ",
    "eligibility": r"מי זכאי|האם (אני )?זכאי|זכאי|זכאית|מגיע לי|למי מגיע|who (is|can be) eligible|eligib|am i entitled|"
                   r"who can get|qui a droit|ai-je droit|[ée]ligib|qui peut|qui[eé]n tiene derecho|tengo derecho|"
                   r"qui[eé]n puede|кто имеет право|имею ли|положен|кому положено|ብቁ|መብት አለኝ|ማን ሊያገኝ",
}
_ASPECT = {k: re.compile(v, re.I) for k, v in ASPECTS.items()}

L = {   # sentence labels
    "period": {"he": "תקופה", "en": "Period", "fr": "Durée", "es": "Duración", "ru": "Срок", "am": "ጊዜ"},
    "conditions": {"he": "תנאים", "en": "Conditions", "fr": "Conditions", "es": "Condiciones", "ru": "Условия",
                   "am": "ሁኔታዎች"},
    "exclusions": {"he": "סייגים", "en": "Exceptions", "fr": "Exceptions", "es": "Excepciones",
                   "ru": "Исключения", "am": "ልዩ ሁኔታዎች"},
    "documents": {"he": "המסמכים הנדרשים", "en": "Documents needed", "fr": "Documents nécessaires",
                  "es": "Documentos necesarios", "ru": "Нужные документы", "am": "የሚያስፈልጉ ሰነዶች"},
    "procedure": {"he": "איך מגישים", "en": "How to apply", "fr": "Comment faire la demande", "es": "Cómo solicitarlo",
                  "ru": "Как подать", "am": "እንዴት እንደሚያመለክቱ"},
    "contact": {"he": "פנייה", "en": "Contact", "fr": "Contact", "es": "Contacto", "ru": "Куда обращаться",
                "am": "አድራሻ"},
    "authority": {"he": "הגוף האחראי", "en": "Responsible office", "fr": "Organisme responsable",
                  "es": "Organismo responsable", "ru": "Ответственное ведомство", "am": "ኃላፊው ተቋም"},
}
_SEP = {"he": "; ", "am": "፤ "}
_END = {"am": "።"}


@lru_cache(maxsize=8)
def _table(lang: str) -> dict:
    p = I18N / f"{lang}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


class _Missing(Exception):
    pass


def _tr(text, lang: str) -> str:
    if isinstance(text, list):
        return _SEP.get(lang, "; ").join(_tr(x, lang) for x in text if x and str(x) != "None")
    t = str(text or "").strip()
    if not t or t == "None":
        return ""
    if lang == "he":
        return t
    out = _table(lang).get(t)
    if not out:
        raise _Missing(t)
    return RR.transliterate(out, lang)


def aspects(question: str) -> set[str]:
    a = {k for k, rx in _ASPECT.items() if rx.search(question)}
    if RR._CONTACT_Q.search(question):
        a.add("contact")
    if "procedure" in a and "documents" in a:
        a.discard("procedure")         # "which documents do I need to apply" asks for the documents
    return a


def _sentence(text: str, lang: str, label: str | None = None) -> str:
    text = re.sub(r"[\s.;:,።]+$", "", text)
    body = f"{L[label][lang]}: {text}" if label else text
    return f"{body} [1]{_END.get(lang, '.')}"


def compose(rec: dict, question: str, intent: str, lang: str, told: list[str] | None = None) -> str | None:
    """The answer from the record's fields, or None (the model writes it)."""
    if lang not in L["period"]:
        return None
    try:
        return _compose(rec, question, intent, lang, told or [question])
    except _Missing:
        return None


def _compose(rec: dict, question: str, intent: str, lang: str, told: list[str]) -> str | None:
    asked = aspects(question)
    variants = rec.get("variants") or []
    main = [v for v in variants if not RR._exception_variant(v, told)] or variants
    # the main rules first (special groups after), at most three
    # the resident's general rules; a special group's rule (soldiers, seniors, low income…) only when they said they
    # belong to it, or when the right has no general rule (external QA d02-09: unnecessary military information)
    mine = [v for v in variants if RR.resident_group_variant(v, told)]
    shown = (mine or main)[:3]          # the resident's own group's rule, when they said which
    out: list[str] = []
    omitted: set[str] = set()       # facts left out on purpose: the question asks about something else
    name = _tr(rec.get("name_he"), lang)

    if "contact" in asked and not asked & {"amount", "duration", "eligibility", "documents"}:
        if not rec.get("contact_he"):
            return None
        out.append(_sentence(f"{name} — {_tr(rec['contact_he'], lang)}", lang))
        return " ".join(out)
    if "documents" in asked:
        if not rec.get("documents_he"):
            return None
        out.append(_sentence(_tr(rec["documents_he"], lang), lang, "documents"))
    if "procedure" in asked or intent == "procedure":
        if not rec.get("procedure_he") and "documents" not in asked:
            return None
        if rec.get("procedure_he"):
            out.append(_sentence(_tr(rec["procedure_he"], lang), lang, "procedure"))
        if rec.get("contact_he"):
            out.append(_sentence(_tr(rec["contact_he"], lang), lang, "contact"))
    facts: list[str] = []
    if out and not asked & {"amount", "duration", "eligibility"}:
        omitted |= {str(v.get(f)) for v in variants for f in ("benefit_he", "duration_he") if v.get(f)} | {str(e) for v in variants for e in v.get("eligibility_he") or []}
    if not out or asked & {"amount", "duration", "eligibility"}:
        if not variants:
            if not rec.get("description_he"):
                return None
            facts.append(_sentence(f"{name}: {_tr(rec['description_he'], lang)}", lang))
        for v in shown:
            lead = _tr(v.get("group_he"), lang) if len(shown) > 1 else name
            parts = []
            if v.get("benefit_he") and (not asked & {"duration", "eligibility"} or "amount" in asked):
                parts.append(_tr(v["benefit_he"], lang))
            elif v.get("benefit_he"):
                omitted.add(str(v["benefit_he"]))
            if v.get("duration_he") and (not asked & {"amount", "eligibility"} or "duration" in asked):
                parts.append(f"{L['period'][lang]}: {_tr(v['duration_he'], lang)}")
            elif v.get("duration_he"):
                omitted.add(str(v["duration_he"]))
            # a condition with a deadline or a period is a key fact of the right ("within 12 months of aliyah")
            conds = [e for e in v.get("eligibility_he") or [] if str(e) != str(v.get("duration_he"))
                     and str(e) not in parts and (
                     "eligibility" in asked or intent == "personal" or re.search(r"\d+\s*(חודש|שנ|ימים|יום)", str(e)))]
            if conds:
                parts.append(f"{L['conditions'][lang]}: {_tr(conds, lang)}")
            excl = [e for e in v.get("exclusions_he") or [] if e and str(e) != "None"]
            if excl and ("eligibility" in asked or intent == "personal"):
                parts.append(f"{L['exclusions'][lang]}: {_tr(excl, lang)}")
            if not parts:
                continue
            facts.append(_sentence(f"{lead}: " + _SEP.get(lang, "; ").join(parts), lang))
    out = facts + out                    # the facts asked about first, then documents / how to apply
    if not out:
        return None
    # the answer must state every key fact of the right (amounts, periods, deadlines) — else the model writes it
    text = " ".join(out)
    shown_texts = {str(x) for v in shown for x in [v.get("benefit_he"), v.get("duration_he"), *(v.get("eligibility_he") or [])]}
    required = [(t, own) for t, own in RR.key_facts(rec, intent, question)
                if own not in omitted and (own in shown_texts or own == rec.get("contact_he"))]
    if RR.missing_facts(required, text, question):
        return None
    return text


def fact_sentences(facts: list[str], lang: str) -> list[str] | None:
    """Key facts a written answer left out, as sentences from the record's verified text (instead of a second model
    call); None when one of them has no verified translation."""
    out = []
    try:
        for f in facts:
            f = str(f)
            if f.startswith("המסמכים הנדרשים: "):
                out.append(_sentence(_tr(f.split(": ", 1)[1].split("; "), lang), lang, "documents"))
            elif f in _table(lang) or lang == "he":
                out.append(_sentence(_tr(f, lang), lang))
            elif ": " in f:
                group, own = f.split(": ", 1)
                out.append(_sentence(f"{_tr(group, lang)}: {_tr(own, lang)}", lang))
            else:
                out.append(_sentence(_tr(f, lang), lang))
    except _Missing:
        return None
    return out
