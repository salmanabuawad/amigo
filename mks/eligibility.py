"""Deterministic rights eligibility (owner 2026-12-08: "use deterministic rules for consequential eligibility
decisions; the local model explains, it does not invent eligibility rules").

evaluate(record, profile, told) → one of the statuses below, from the structured registry record's own rules and
what the resident said — never from the model:

  NOT_ELIGIBLE_UNDER_IDENTIFIED_RULE  a stated circumstance meets one of the right's exclusions (public housing, a
                                      price above the cap, too few years abroad), or the stated aliyah date fits none
                                      of its date rules
  APPLICATION_DEADLINE_PASSED         the right's period counted from aliyah has ended for the stated aliyah date
  ALREADY_UTILIZED                    the resident said they already receive / received this right
  ADDITIONAL_INFORMATION_REQUIRED     the right has several rules and the deciding fact (aliyah date, family
                                      status…) is not known yet
  LIKELY_ELIGIBLE                     the resident's stated group and aliyah date fit a rule and no exclusion applies
  POTENTIALLY_ELIGIBLE                a rule may apply; nothing stated rules it out
  OFFICIAL_DETERMINATION_REQUIRED     the right depends on an assessment by the authority (income test, committee,
                                      medical or professional assessment) — only the office can say

Never a guarantee: even LIKELY_ELIGIBLE means "the stated facts fit the published rule"; the responsible authority
decides. The status is reported with every answer (done event "eligibility", the QA API) and used to order rights.
"""
from __future__ import annotations

import re
from datetime import date

from . import rights_records as RR

STATUSES = ("POTENTIALLY_ELIGIBLE", "LIKELY_ELIGIBLE", "NOT_ELIGIBLE_UNDER_IDENTIFIED_RULE",
            "ADDITIONAL_INFORMATION_REQUIRED", "OFFICIAL_DETERMINATION_REQUIRED", "ALREADY_UTILIZED",
            "APPLICATION_DEADLINE_PASSED")

# an assessment only the authority makes (income test, committee, medical / professional / degree evaluation)
_ASSESSED = re.compile(r"מבחן הכנסה|מבחן הכנסות|ועדה|ועדת|הערכה רפואית|אחוזי נכות|בדיקת זכאות|שיקול דעת|"
                       r"הערכת תואר|הכרה בתואר|לפי החלטת")
# "I already get / got X"
_ALREADY = re.compile(r"\b(already (get|got|receive|received|have|had|use|used))\b|déjà|ya (recib|tengo|tuve|us)|"
                      r"уже (получа|получил|есть)|(?<![א-ת])(כבר (מקבל|קיבל|קיבלתי|מקבלת|יש לי|ניצלתי|השתמשתי))(?![א-ת])|"
                      r"አስቀድሜ", re.I)
_PERIOD_FROM_ALIYAH = re.compile(r"(\d{1,2})\s*(שנים|שנה|חודשים)\s*מ(?:יום\s*)?(?:ה)?(?:עלייה|עליה|קבלת\s*(?:ה)?מעמד)")


# a period counted from aliyah / registration as an oleh / receiving the status: "עד 3 שנים מהעלייה",
# "שנה אחת מתוך 24 חודשים המתחילים ביום הרישום … כעולה", "בתוך 12 חודשים מיום קבלת מעמד עולה"
_FROM_ALIYAH = re.compile(r"עלייה|עליה|כעולה|מעמד|הרישום|רישומו|הגעה|ההגעה")
_SPAN = re.compile(r"(\d{1,3})\s*(שנים|שנה|חודשים|חודש)")


def _period_ended(text_he: str, aliyah, today=None) -> bool:
    text_he = text_he or ""
    if not aliyah or not _FROM_ALIYAH.search(text_he) or re.search(r"ללא הגבלת זמן|לכל החיים", text_he):
        return False
    spans = [int(k) * (12 if u.startswith("שנ") else 1) for k, u in _SPAN.findall(text_he)]
    if not spans:
        return False
    n = max(spans)                                   # the outer window ("one year out of 24 months" → 24 months)
    hi = aliyah[1]                                   # counted from the latest possible aliyah date: never too early
    today = today or date.today()
    return hi.year * 12 + hi.month - 1 + n < today.year * 12 + today.month - 1


def evaluate(rec: dict, profile: dict, told: list[str]) -> str:
    variants = rec.get("variants") or []
    if rec.get("_exclusion") or rec.get("_date_no_match"):
        return "NOT_ELIGIBLE_UNDER_IDENTIFIED_RULE"
    joined = " ".join(told or [])
    name = str(rec.get("name_he") or "")
    if _ALREADY.search(joined) and _named(rec, joined):
        return "ALREADY_UTILIZED"
    aliyah = profile.get("aliyah")
    if aliyah and variants and all(_period_ended(str(v.get("duration_he") or ""), aliyah) for v in variants):
        return "APPLICATION_DEADLINE_PASSED"
    rules = " ".join(str(x) for v in variants for x in [v.get("benefit_he"), *(v.get("eligibility_he") or [])])
    if _ASSESSED.search(rules):
        return "OFFICIAL_DETERMINATION_REQUIRED"
    if len(variants) > 1 and RR.clarification([rec], told, "en"):
        return "ADDITIONAL_INFORMATION_REQUIRED"
    if aliyah and (rec.get("_applies") or len(variants) == 1):
        return "LIKELY_ELIGIBLE"
    return "POTENTIALLY_ELIGIBLE"


def _named(rec: dict, text: str) -> bool:
    """The resident's words name this right (its Hebrew name, a translation of it, or one of its aliases)."""
    from . import structured_answer as SA
    low = text.lower()
    names = [str(rec.get("name_he") or ""), *(rec.get("aliases_he") or [])]
    for lang in ("en", "fr", "es", "ru", "am"):
        try:
            names.append(SA._tr(rec.get("name_he") or "", lang))
        except Exception:  # noqa: BLE001
            pass
    for n in names:
        words = [w for w in re.findall(r"\w{4,}", n.lower()) if w not in ("netanya", "נתניה", "immigrants", "עולים")][:2]
        if words and all(w in low for w in words):
            return True
    return False


EXPIRED = {
    "he": "כנראה כבר לא – לפי מועד העלייה שציינתם, תקופת הזכאות ל\"{name}\" (הנספרת מהעלייה) הסתיימה. רק הגוף האחראי יכול לאשר זאת סופית.",
    "en": "Most likely no longer — with the aliyah date you gave, the eligibility period for {name}, counted from aliyah, has ended. Only the responsible office can confirm this.",
    "fr": "Probablement plus — avec la date d'alyah indiquée, la période d'éligibilité pour {name}, comptée depuis l'alyah, est terminée. Seul le service responsable peut le confirmer.",
    "es": "Probablemente ya no — con la fecha de aliá que indicó, el período de derecho a {name}, contado desde la aliá, ha terminado. Solo la oficina responsable puede confirmarlo.",
    "ru": "Скорее всего, уже нет — по указанной вами дате репатриации срок права на «{name}», отсчитываемый от репатриации, истёк. Окончательно это может подтвердить только ответственное ведомство.",
    "am": "ምናልባት ከእንግዲህ አይደለም — በሰጡት የአሊያ ቀን መሠረት፣ ለ{name} ከአሊያ ጀምሮ የሚቆጠረው የብቁነት ጊዜ አልፏል። የመጨረሻ ማረጋገጫ የሚሰጠው ኃላፊነት ያለው ቢሮ ብቻ ነው።",
}
