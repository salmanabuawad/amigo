"""Resident Rights Profile and proactive rights discovery (owner 2026-12-08: "a rights-realization engine, not a
RAG chatbot").

The profile is what the resident said about themselves in this conversation — read again from their own messages on
every turn, never stored anywhere (no account, no identity number, no medical details; anonymous by design):
aliyah date, age, spouse, children, country of origin, housing, work, single parent, income support, apartment size.

Discovery turns the profile into the rights that may apply, most urgent first (deadlines that run from aliyah, then
value), from the structured rights registry (mks/data/rights) — never a right that is not in it. Two uses:

  * a resident who describes their situation ("I arrived from France two months ago with my wife and three
    children") gets a short personal checklist of rights to check, and is asked which to start with;
  * after an answer about one right, up to two more rights that fit the profile are offered once — not again if the
    resident already heard the offer, never ones already discussed.
"""
from __future__ import annotations

import re
from datetime import date

from . import rights_records as RR

# ------------------------------------------------------------------------------------------------ the profile
_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "un": 1, "une": 1, "deux": 2, "trois": 3,
        "quatre": 4, "cinq": 5, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "один": 1, "одна": 1,
        "два": 2, "две": 2, "три": 3, "четыре": 4, "пять": 5, "двое": 2, "трое": 3, "четверо": 4, "пятеро": 5, "אחד": 1, "אחת": 1, "שני": 2, "שתי": 2, "שניים": 2,
        "שלושה": 3, "שלוש": 3, "ארבעה": 4, "ארבע": 4, "חמישה": 5, "חמש": 5}
_CHILDREN = re.compile(
    r"(\d+|one|two|three|four|five|six|un|une|deux|trois|quatre|cinq|uno|una|dos|tres|cuatro|cinco|"
    r"один|одна|два|две|три|четыре|пять|двое|трое|четверо|пятеро|אחד|אחת|שני|שתי|שניים|שלושה|שלוש|ארבעה|ארבע|חמישה|חמש)\s+"
    r"(children|kids|sons?|daughters?|enfants|fils|filles|niños|hijos|hijas|дет\w*|ребён\w*|ребен\w*|сын\w*|доч\w*|"
    r"ילדים|ילדות|ילד|ילדה|בנים|בנות)", re.I)
_HAS_CHILDREN = re.compile(r"\b(my|our) (child|children|kids|son|daughter)\b|mes enfants|mon (fils|enfant)|ma fille|"
                           r"mis hijos|mi hij[oa]|мо\w* (дет\w*|сын\w*|доч\w*)|наш\w* дет\w*|(?<![א-ת])(ילדיי|הילדים שלי|"
                           r"ילד(ה)? שלי|הבן שלי|הבת שלי|הילדים שלנו)(?![א-ת])|ልጆቼ|ልጄ", re.I)
_SPOUSE = re.compile(r"\b(my|with my) (wife|husband|spouse|partner)\b|ma (femme|épouse)|mon (mari|époux)|"
                     r"mi (esposa|esposo|mujer|marido)|(с )?(мо\w+ )?(жен\w+|муж\w*)\b|(?<![א-ת])(אשתי|בעלי|בת הזוג|בן הזוג|"
                     r"אשתו|עם אשתי|עם בעלי)(?![א-ת])|ሚስቴ|ባለቤቴ", re.I)
_AGE = re.compile(r"\b(?:i am|i'm|aged?|age)\s*(\d{2})\b|\b(\d{2})\s*(?:years? old|ans\b|años\b|лет\b|года?\b)|"
                  r"(?<![א-ת])(?:אני\s+)?בן\s+(\d{2})|(?<![א-ת])(?:אני\s+)?בת\s+(\d{2})|בגיל\s+(\d{2})|"
                  r"(?:j'ai|tengo|мне)\s+(\d{2})", re.I)
_ORIGIN = {
    "France": r"\bfrance\b|\bfrançais|\bfrench\b|צרפת|франци|ፈረንሳይ",
    "Russia/CIS": r"\brussia|russie|rusia|רוסיה|росси|украин|ukrain|אוקראינ|belarus|белорус|kazakh|казах",
    "Ethiopia": r"ethiopia|éthiopie|etiop[ií]a|אתיופי|эфиоп|ኢትዮጵያ",
    "USA/Canada": r"\b(usa|u\.s\.|america|united states|canada)\b|ארה\"?ב|אמריקה|קנדה|сша|америк|канад",
    "Latin America": r"argentin|mexic|brasil|brazil|colombia|venezuel|chile|peru|uruguay|ארגנטינ|מקסיק|ברזיל|аргентин",
    "UK": r"\b(uk|england|britain)\b|angleterre|inglaterra|אנגליה|בריטניה|англи",
}
_RENTING = re.compile(r"\b(rent(ing)?|tenant|lease)\b|\b(je )?lou(e|ons)\b|locataire|alquil\w*|арендую|снима\w+ квартир|"
                      r"(?<![א-ת])(שוכר|שוכרת|שוכרים|בשכירות|שכר דירה)(?![א-ת])|ተከራይ", re.I)
_JOB_SEEK = re.compile(r"looking for (a )?(job|work)|need (a )?(job|work)|unemployed|cherche (un )?(emploi|travail)|"
                       r"busco (trabajo|empleo)|ищу работу|безработн|(?<![א-ת])(מחפש(ת)? עבודה|מובטל(ת)?|צריך עבודה|"
                       r"צריכה עבודה)(?![א-ת])|ሥራ እፈልጋለሁ", re.I)
_RETIRED = re.compile(r"\b(retired|pension(er)?)\b|retraité|jubilad|пенсионер|на пенсии|(?<![א-ת])(פנסיונר|פנסיה|"
                      r"גמלאי)(?![א-ת])|ጡረተኛ", re.I)
_DISABILITY = re.compile(r"\bdisab\w*|handicap\w*|discapacidad|инвалид\w*|(?<![א-ת])(נכות|נכה|מוגבלות)(?![א-ת])|አካል ጉዳት",
                         re.I)
_SOLDIER = re.compile(r"lone soldier|soldat (seul|isolé)|soldado solitario|одинок\w* солдат|חייל(ת)? בודד(ה)?|ብቸኛ ወታደር",
                      re.I)
_M2 = re.compile(r"(\d{2,3})\s*(m²|m2|sq\.? ?m|square met|מ\"?ר|מטר|кв\.? ?м|metros)", re.I)


def build(texts: list[str]) -> dict:
    """The resident's profile from their own messages (newest last). Only what they said; nothing guessed."""
    joined = " ".join(t for t in texts if t)
    p: dict = {}
    if RR._RETURNING.search(joined):
        p["returning"] = True
    when = RR.aliyah_date(texts)
    if when:
        p["aliyah"] = when
        p["months_since_aliyah"] = max(0, (date.today() - when[1]).days // 30)
    m = _CHILDREN.search(joined)
    if m:
        n = m.group(1).lower()
        p["children"] = int(n) if n.isdigit() else _NUM.get(n, 1)
    elif _HAS_CHILDREN.search(joined):
        p["children"] = p.get("children") or 1
    if _SPOUSE.search(joined):
        p["spouse"] = True
    a = _AGE.search(joined)
    if a:
        age = int(next(g for g in a.groups() if g))
        if 16 <= age <= 110:
            p["age"] = age
    for name, rx in _ORIGIN.items():
        if re.search(rx, joined, re.I):
            p["origin"] = name
            break
    if _RENTING.search(joined):
        p["housing"] = "renting"
    circ = RR.circumstances(texts)
    if "owns_home" in circ:
        p["housing"] = "owner"
    if "public_housing" in circ:
        p["housing"] = "public_housing"
    if _JOB_SEEK.search(joined):
        p["work"] = "looking"
    if _RETIRED.search(joined):
        p["work"] = "retired"
    for key in ("single_parent", "income_support"):
        if re.search(RR.APPLIES[key][0], joined, re.I):
            p[key] = True
    if _DISABILITY.search(joined):
        p["disability"] = True
    if _SOLDIER.search(joined):
        p["lone_soldier"] = True
    m2 = _M2.search(joined)
    if m2:
        p["apartment_m2"] = int(m2.group(1))
    return p


def describe(p: dict) -> str:
    """The profile for the model (English, short): what the resident said, so a personal answer uses it."""
    parts = []
    if p.get("aliyah"):
        parts.append(f"immigrated about {p['months_since_aliyah']} months ago")
    for k, label in (("age", "age"), ("children", "children"), ("origin", "from"), ("housing", "housing"),
                     ("work", "work"), ("apartment_m2", "apartment m²")):
        if p.get(k) is not None:
            parts.append(f"{label}: {p[k]}")
    for k in ("returning", "spouse", "single_parent", "income_support", "disability", "lone_soldier"):
        if p.get(k):
            parts.append(k.replace("_", " "))
    return "; ".join(parts)


# ------------------------------------------------------------------------------------------------ discovery
# (record id, why it fits): most urgent first — deadlines that run from aliyah, then value. Only registry rights.
RETURNING_RIGHTS = ["tax-income-exemption-2026-2030-olim", "health-waiting-period-returning-residents",
                    "customs-returning-resident-household-goods", "customs-personal-car-import",
                    "emp-employment-center-olim", "emp-vocational-training-vouchers-olim", "biz-moia-business-info-center"]
# "what am I entitled to?", "information for …": a general question about one's rights, not about one right
_GENERAL = re.compile(r"מה מגיע לי|מה מגיע ל|אילו זכויות|מה הזכויות|זכויות של|מידע ל|what am i entitled|what (rights|benefits)|"
                      r"which (rights|benefits)|information for|info for|my rights|quels? (sont mes )?droits|"
                      r"informations? pour|qu[ée] derechos|informaci[óo]n para|mis derechos|какие (у меня )?права|"
                      r"что мне (положено|полагается)|информаци\w* для|мои права|ምን መብት|መብቶቼ", re.I)


def general_question(question: str) -> bool:
    return bool(_GENERAL.search(question or ""))


def candidates(p: dict) -> list[str]:
    recent = p.get("aliyah") is None or p.get("months_since_aliyah", 0) <= 24
    out: list[str] = []
    # a returning resident (not an oleh): the rights written for returning residents (owner 2026-12-09: "information
    # for returning residents, toshav chozer, not for olim" got only the business information centre)
    if p.get("returning") and p.get("aliyah") is None:
        out += RETURNING_RIGHTS
        recent = False
    if recent:
        out += ["absorption-basket", "health-fund-registration-olim", "arnona-olim-netanya", "rent-assistance-olim",
                "ulpan-government-olim"]
    if p.get("children"):
        out += ["netanya-school-registration-olim", "child-allowance-olim", "hebrew-support-olim-pupils"]
    if p.get("work") == "looking" or recent:
        out += ["emp-employment-center-olim"]
    out += ["tax-credit-points-olim"] if p.get("work") != "retired" else []
    if p.get("age", 0) >= 62 or p.get("work") == "retired":
        out += ["special-old-age-benefit-olim", "netanya-klita-seniors-guidance"]
    if p.get("single_parent"):
        out += ["arnona-single-parent-netanya"]
    if p.get("lone_soldier"):
        out += ["idf-lone-soldier-monthly-grant"]
    if p.get("disability"):
        out += ["arnona-disability-nursing-netanya"]
    if p.get("housing") == "owner":
        out = [x for x in out if x != "rent-assistance-olim"]
    seen, keep = set(), []
    for rid in out:
        if rid not in seen and RR.by_id(rid):
            seen.add(rid)
            keep.append(rid)
    return keep


def _name(rid: str, lang: str) -> str:
    from . import structured_answer as SA
    rec = RR.by_id(rid) or {}
    try:
        return SA._tr(rec.get("name_he") or rid, lang)
    except Exception:  # noqa: BLE001 - a name without a verified translation is left out
        return ""


INTRO = {
    "he": "לפי מה שסיפרתם, אלה הזכויות שכדאי לבדוק, מהדחופה ביותר:",
    "en": "From what you told me, these are the rights worth checking, most urgent first:",
    "fr": "D'après ce que vous m'avez dit, voici les droits à vérifier, du plus urgent au moins urgent :",
    "es": "Según lo que me contó, estos son los derechos que conviene revisar, empezando por el más urgente:",
    "ru": "По вашему рассказу, вот права, которые стоит проверить, начиная с самого срочного:",
    "am": "በነገሩኝ መሠረት፣ ሊያረጋግጧቸው የሚገቡ መብቶች እነዚህ ናቸው፣ ከአስቸኳዩ ጀምሮ፦",
}
ASK_FIRST = {
    "he": "באיזו זכות נתחיל? אפשר לומר את המספר או את השם.",
    "en": "Which one shall we start with? You can say its number or its name.",
    "fr": "Par lequel commençons-nous ? Vous pouvez dire son numéro ou son nom.",
    "es": "¿Por cuál empezamos? Puede decir su número o su nombre.",
    "ru": "С какого начнём? Можно назвать номер или название.",
    "am": "በየትኛው እንጀምር? ቁጥሩን ወይም ስሙን መናገር ይችላሉ።",
}
OFFER = {
    "he": "לפי מצבכם, ייתכן שמגיעות לכם גם: {names}. לבדוק אותן איתכם?",
    "en": "Based on your situation, you may also be entitled to: {names}. Shall I check them with you?",
    "fr": "Selon votre situation, vous pourriez aussi avoir droit à : {names}. Voulez-vous que je les vérifie avec vous ?",
    "es": "Según su situación, también podría tener derecho a: {names}. ¿Quiere que lo revisemos juntos?",
    "ru": "Исходя из вашей ситуации, вам также могут полагаться: {names}. Проверить их вместе с вами?",
    "am": "በሁኔታዎ መሠረት እነዚህም ሊገቡዎት ይችላሉ፦ {names}። አብረን እንፈትሻቸው?",
}
_OFFER_MARK = re.compile("|".join(re.escape(v.split("{names}")[0][:18]) for v in OFFER.values()))


def checklist(p: dict, lang: str, limit: int = 6) -> str | None:
    names = [n for n in (_name(r, lang) for r in candidates(p)[:limit + 2]) if n][:limit]
    if len(names) < 2:
        return None
    lines = [INTRO.get(lang, INTRO["en"])] + [f"{i}. {n}" for i, n in enumerate(names, 1)]
    return "\n".join(lines + [ASK_FIRST.get(lang, ASK_FIRST["en"])])


def offer(p: dict, lang: str, current: list[str], history_texts: list[str]) -> str | None:
    """Up to two more rights that fit the profile, offered once per conversation; none already discussed."""
    if not p.get("aliyah") and not p.get("children") and not p.get("age"):
        return None                                   # nothing about the resident is known: no guessing
    if any(_OFFER_MARK.search(t or "") for t in history_texts):
        return None                                   # offered already (accepted or declined): never repeated
    said = " ".join(history_texts)
    picks = []
    for rid in candidates(p):
        if rid in current:
            continue
        name = _name(rid, lang)
        if name and name not in said:
            picks.append(name)
        if len(picks) == 2:
            break
    if not picks:
        return None
    joiner = {"he": " ו", "en": " and ", "fr": " et ", "es": " y ", "ru": " и ", "am": " እና "}.get(lang, " and ")
    return OFFER.get(lang, OFFER["en"]).format(names=joiner.join(picks) if lang != "he" else ", ".join(picks[:-1]) + joiner + picks[-1] if len(picks) > 1 else picks[0])


# a message that describes the resident's situation without asking anything ("I arrived from France two months ago
# with my wife and three children")
_QUESTION = re.compile(r"\?|^\s*(what|how|where|when|who|which|can|do|does|is|are|should|could|האם|מה|איך|איפה|מתי|מי|"
                       r"כמה|למה|quel|quelle|comment|où|quand|qui|est-ce|qué|cómo|dónde|cuándo|quién|cuánto|что|как|"
                       r"где|когда|кто|сколько|можно)\b|ምን|እንዴት|የት|መቼ|ስንት", re.I)


def describes_situation(question: str, p: dict) -> bool:
    return not _QUESTION.search(question or "") and bool(p.get("aliyah") or p.get("children") or p.get("spouse")
                                                         or p.get("returning"))


def picked(question: str, history: list[dict]) -> str | None:
    """A number (or a name) answering the checklist picks that right: its Hebrew name, to be searched."""
    last = next((m["content"] for m in reversed(history) if m.get("role") == "assistant"), "")
    if not any(v[:20] in last for v in INTRO.values()):
        return None
    lines = [ln for ln in last.splitlines() if re.match(r"^\d+\. ", ln)]
    m = re.match(r"^\s*(?:#|no\.?|number|מספר|номер|n°)?\s*(\d{1,2})\s*[.!]?\s*$", question.strip(), re.I)
    if not m or not (1 <= int(m.group(1)) <= len(lines)):
        return None
    name = lines[int(m.group(1)) - 1].split(". ", 1)[1].strip()
    from . import structured_answer as SA
    for rec in RR.records():                     # back to the right's Hebrew name, which the search knows
        try:
            if name in (rec.get("name_he"), SA._tr(rec.get("name_he") or "", "en"), SA._tr(rec.get("name_he") or "", "fr"),
                        SA._tr(rec.get("name_he") or "", "es"), SA._tr(rec.get("name_he") or "", "ru"),
                        SA._tr(rec.get("name_he") or "", "am")):
                return rec["name_he"]
        except Exception:  # noqa: BLE001
            continue
    return name
