"""Deterministic answers to questions with several parts (external QA, independent set):

* several PEOPLE, one right ("I am a new oleh and my brother returns as a returning resident — how many shipments does
  each of us get?", "my friend came from Yemen and I from Argentina"): the question is split by the people it names
  (relation words in the six answer languages); each person's own details (origin, returning resident, age, aliyah
  date) decide their rule, and each person gets the rule's verified facts;
* several RIGHTS ("how long am I exempt from National Insurance, and how long from health insurance?"): the question is
  split into its questions; each one is answered from its own record.

Every part is composed by structured_answer.compose from the verified records (no model). When a part cannot be composed
(a field or a translation missing, a key fact left out) the whole question goes to the normal path: nothing is guessed.
"""
from __future__ import annotations

import re

from . import rights_records as RR
from . import structured_answer as SA

# ------------------------------------------------------------------------------------------------ people
# whole words; Hebrew may carry a prefix letter (ו, ש, ל, ב, ה)
_HP = r"(?<![א-ת])[ושלבה]?"
PEOPLE = {
    "brother": rf"{_HP}אחי(?![א-ת])|\bmy (older |younger )?brother\b|\bmon frère\b|\bmi hermano\b|\bмой брат\b|\bбрат\b|ወንድሜ",
    "sister": rf"{_HP}אחותי(?![א-ת])|\bmy sister\b|\bma s(œ|oe)ur\b|\bmi hermana\b|\bмоя сестра\b|\bсестра\b|እህቴ",
    "cousin": rf"{_HP}(בן|בת) (הדוד|הדודה|דודי|דודתי)(?![א-ת])|\bmy cousin\b|\bmon cousin\b|\bma cousine\b|\bmi prim[oa]\b|"
              r"\bмой двоюродный брат\b|\bмоя двоюродная сестра\b|የአጎቴ ልጅ",
    "friend_child": rf"{_HP}(הבן|הבת|הילד|הילדה) של (החבר|החברה|חבר|חברה) שלי|\bmy friend'?s (son|daughter|child|kid)\b|"
                    r"\ble fils de mon ami|\bla fille de mon amie?\b|\bl'enfant de mon amie?\b|\bel hij[oa] de mi amig[oa]\b|"
                    r"\bребён(о|)к (моего друга|моей подруги)\b|\bсын (моего друга|моей подруги)\b|\bдочь (моего друга|моей подруги)\b|"
                    r"የጓደኛዬ ልጅ",
    "friend": rf"{_HP}(חבר|חברה) שלי(?![א-ת])|{_HP}חברתי(?![א-ת])|\bmy friend\b|\bmon ami\b|\bmon amie\b|\bmi amig[oa]\b|"
              r"\bмой друг\b|\bмоя подруга\b|ጓደኛዬ(?! ልጅ)",
    "neighbors": rf"{_HP}(השכנים|השכן|השכנה) שלי|{_HP}השכנים(?![א-ת])|\bmy neighbou?rs?\b|\bmes voisins\b|\bnos voisins\b|"
                 r"\bmon voisin\b|\bma voisine\b|\bmis vecin[oa]s?\b|\bnuestr[oa]s vecin[oa]s\b|\bнаши соседи\b|\bмои соседи\b|"
                 r"\bсоседи\b|\bсосед(ка)?\b|ጎረቤቶቻችን|ጎረቤቴ",
    "parents": rf"{_HP}(ההורים שלי|הורי|ההורים)(?![א-ת])|\bmy parents\b|\bmes parents\b|\bmis padres\b|\bмои родители\b|\bродители\b|ወላጆቼ",
    "father": rf"{_HP}(אבא שלי|אבי)(?![א-ת])|\bmy (father|dad)\b|\bmon père\b|\bmi (padre|papá)\b|\bмой (отец|папа)\b|አባቴ",
    "mother": rf"{_HP}(אמא שלי|אמי)(?![א-ת])|\bmy (mother|mom|mum)\b|\bma mère\b|\bmi (madre|mamá)\b|\bмоя (мать|мама)\b|እናቴ",
}
SELF = {
    "my_child": rf"{_HP}(הבן שלי|הבת שלי|הילד שלי|הילדה שלי|הילדים שלי|ילדי|ילדיי|בני|בתי)(?![א-ת])|\bmy (son|daughter|child|kid)\b|"
                r"\bmon (fils|enfant)\b|\bma fille\b|\bmi (hij[oa]|niñ[oa])\b|\bмой (сын|ребёнок|ребенок)\b|\bмоя дочь\b|ልጄ",
    "self": rf"(?<![א-ת])ו?(אני|עליתי|עלינו|אנחנו)(?![א-ת])|\bI\b|\bI'm\b|\bme\b|\bmoi\b|\bje\b|\bj'|\bnous\b|\byo\b|"
            r"\bnosotr[oa]s\b|\bя\b|\bмы\b|\bእኔ\b|እኛ",
}
BOTH = (r"(?<![א-ת])(שנינו|שתינו|שניהם|שתיהן|לכל אחד מאיתנו)(?![א-ת])|\bboth\b|\beach of us\b|\bles deux\b|"
        r"\btou(s|tes) les deux\b|\bl[oa]s dos\b|\bambos\b|\bambas\b|\bоба\b|\bобе\b|\bкаждый из нас\b|ሁለታችንም|ለእያንዳንዳቸው")
# she / he / they: the person named last
PRONOUN = (r"(?<![א-ת])(היא|הוא|הם|הן)(?![א-ת])|\b(she|he|they)\b|\b(elle|il|ils|elles)\b|\b(ella|él|ellos|ellas)\b|"
           r"\b(она|он|они)\b")
_RX = {k: re.compile(v, re.I) for k, v in {**PEOPLE, **SELF}.items()}
_BOTH = re.compile(BOTH, re.I)
_PRON = re.compile(PRONOUN, re.I)
_SENT = re.compile(r"(?<=[.!?;።፧？])\s+|(?<=[።፧])")

LABEL = {
    "self": {"he": "לגביך", "en": "For you", "fr": "Pour vous", "es": "Para usted", "ru": "Для вас", "am": "ለእርስዎ"},
    "my_child": {"he": "לגבי הילד/ה שלך", "en": "For your child", "fr": "Pour votre enfant", "es": "Para su hijo/a",
                 "ru": "Для вашего ребёнка", "am": "ለልጅዎ"},
    "brother": {"he": "לגבי אחיך", "en": "For your brother", "fr": "Pour votre frère", "es": "Para su hermano",
                "ru": "Для вашего брата", "am": "ለወንድምዎ"},
    "sister": {"he": "לגבי אחותך", "en": "For your sister", "fr": "Pour votre sœur", "es": "Para su hermana",
               "ru": "Для вашей сестры", "am": "ለእህትዎ"},
    "cousin": {"he": "לגבי בן/בת הדוד", "en": "For your cousin", "fr": "Pour votre cousin(e)", "es": "Para su primo/a",
               "ru": "Для вашего двоюродного брата / сестры", "am": "ለአጎትዎ ልጅ"},
    "friend": {"he": "לגבי החבר/ה שלך", "en": "For your friend", "fr": "Pour votre ami(e)", "es": "Para su amigo/a",
               "ru": "Для вашего друга / подруги", "am": "ለጓደኛዎ"},
    "friend_child": {"he": "לגבי הילד/ה של החבר/ה", "en": "For your friend's child", "fr": "Pour l'enfant de votre ami(e)",
                     "es": "Para el hijo/a de su amigo/a", "ru": "Для ребёнка вашего друга", "am": "ለጓደኛዎ ልጅ"},
    "neighbors": {"he": "לגבי השכנים", "en": "For your neighbours", "fr": "Pour vos voisins", "es": "Para sus vecinos",
                  "ru": "Для ваших соседей", "am": "ለጎረቤቶችዎ"},
    "parents": {"he": "לגבי ההורים שלך", "en": "For your parents", "fr": "Pour vos parents", "es": "Para sus padres",
                "ru": "Для ваших родителей", "am": "ለወላጆችዎ"},
    "father": {"he": "לגבי אביך", "en": "For your father", "fr": "Pour votre père", "es": "Para su padre",
               "ru": "Для вашего отца", "am": "ለአባትዎ"},
    "mother": {"he": "לגבי אמך", "en": "For your mother", "fr": "Pour votre mère", "es": "Para su madre",
               "ru": "Для вашей матери", "am": "ለእናትዎ"},
    "all": {"he": "לגבי שניכם", "en": "For both of you", "fr": "Pour vous deux", "es": "Para ambos",
            "ru": "Для вас обоих", "am": "ለሁለታችሁም"},
}


def people(text: str) -> tuple[dict[str, str], str] | None:
    """{person: their own words} and the words that concern everyone (the question, "both of us…"), or None when
    the question names fewer than two people."""
    persons: dict[str, list[str]] = {}
    shared: list[str] = []
    lead: list[str] = []          # statements naming nobody: the speaker's own ("I made aliyah in 2026 and my cousin…")
    last_other = None
    for sent in [s for s in _SENT.split(text) if s and s.strip()]:
        marks = []
        for key, rx in _RX.items():
            for m in rx.finditer(sent):
                marks.append((m.start(), m.end(), key))
        for m in _BOTH.finditer(sent):
            marks.append((m.start(), m.end(), "shared"))
        question = bool(re.search(r"[?？፧]", sent))
        if last_other and not question:          # "she is a single mother"; in a question "elle" is the right
            for m in _PRON.finditer(sent):
                marks.append((m.start(), m.end(), last_other))
        # the longest match at a position wins (a friend's child, not the friend)
        marks.sort(key=lambda x: (x[0], -(x[1] - x[0])))
        clean, end = [], -1
        for s, e, k in marks:
            if s >= end:
                clean.append((s, k))
                end = e
        if not clean:
            (shared if question else lead).append(sent)
            continue
        if clean[0][0] > 0:
            (shared if question else lead).append(sent[:clean[0][0]])
        for i, (s, k) in enumerate(clean):
            piece = sent[s:clean[i + 1][0] if i + 1 < len(clean) else len(sent)]
            if question and k in ("self", "shared"):
                shared.append(piece)          # "do I / do we…" in the question: the question itself, for everyone
                continue
            if k == "shared":
                shared.append(piece)
                continue
            persons.setdefault(k, []).append(piece)
            if k not in ("self", "my_child"):
                last_other = k
    if lead:
        if "self" in persons or "my_child" in persons:
            shared += lead                    # the speaker is named: unnamed statements are about everyone
        else:
            persons["self"] = lead + persons.get("self", [])
    others = [k for k in persons if k not in ("self", "my_child")]
    if not others or len(persons) < 2:
        return None
    return {k: " ".join(v) for k, v in persons.items()}, " ".join(shared)


# ------------------------------------------------------------------------------------------------ questions
_AND_Q = re.compile(
    r",?\s+(?=(?:and|y|et|и)\s+(?:how|what|when|from|until|which|do|does|is|are|can|cuánto|cuánta|cuándo|cómo|desde|hasta|"
    r"qué|tengo|tenemos|puedo|comment|combien|quand|à partir|jusqu|est-ce|avons|ai-je|quel|quelle|сколько|когда|как|"
    r"с какого|до какого|какой|какая|можно|положен)\b)|"
    r",?\s+(?=ו(?:כמה|מתי|איך|מאיזה|עד מתי|לכמה|האם|מה|ממתי)(?![א-ת]))", re.I)


# a later question that points back to the first one ("this sum", "it", "that benefit")
_BACK = re.compile(r"\b(this|that|it|these|those|esta|este|esto|eso|esa|ese|ce|cet|cette|ces|celui|celle)\b|"
                   r"\b(эт[оаиуй]|этот|этого|этой|его|её|ее|их)\b|(?<![א-ת])(זה|זאת|אותו|אותה|אותם|הזה|הזאת)(?![א-ת])|ይህ|ይሄ|እሱ", re.I)


def questions(text: str) -> list[str]:
    """The question's separate questions: its sentences that ask, each split at "…, and how/when/what …"."""
    out = []
    for sent in [s for s in re.split(r"(?<=[?？፧])\s*", text) if s and s.strip()]:
        if not re.search(r"[?？፧]", sent):
            continue
        out += [p.strip(" ,") for p in _AND_Q.split(sent) if p and len(p.strip()) > 8]
    return out


# ------------------------------------------------------------------------------------------------ composing
def _number(text: str, n: int) -> str:
    return text.replace("[1]", f"[{n}]")


def _one_sentence(text: str) -> str:
    """A part's sentences joined into one ("…[1]; …[1]."): the person or right named at its start stays in the same
    sentence as each of its facts."""
    return re.sub(r"(\[\d+(?:,\s*\d+)*\])[.።]\s+(?=\S)", r"\1; ", text.strip())


def _name(rec: dict, lang: str) -> str | None:
    try:
        return SA._tr(rec.get("name_he"), lang)
    except SA._Missing:
        return None


def _prepare(rec: dict, told: list[str], aliyah) -> dict:
    from . import applicability as APP
    if RR._RETURNING.search(" ".join(told)):
        # a returning resident is judged by the returning residents' rules (not the olim ones) when the record has them
        ret = [v for v in rec.get("variants") or [] if re.search(r"תושב(ים)? חוזר", str(v.get("group_he") or ""))]
        if ret:
            rec = {**rec, "variants": ret}
    rec = APP.filter_record(rec, told, aliyah)
    rec = RR.for_audience(rec, told)
    have = RR.circumstances(told)
    if have:
        excl = RR.excluded_variants(rec, have)
        if excl:
            rec = {**rec, "variants": [excl[0][0]], "_exclusion": excl[0][1]}
    return rec


def answer_people(question: str, primary: dict, query: str, lang: str, domains: list[str],
                  debug: list | None = None) -> tuple[str, list[dict]] | None:
    """The right asked about, for each person the question names; None when it is not a question about several
    people, when everyone gets the same rule (the normal answer says it), or when a part cannot be composed."""
    split = people(question)
    if not split:
        return None
    persons, shared = split
    # the record as published: the conversation's copy was already narrowed for the whole question (one aliyah date,
    # one group), not for each person
    primary = next((r for r in RR.records() if r["id"] == primary.get("id")), primary)
    # the subject's records: the olim one and, when there is one, the returning residents' one (same domain)
    cands = [r for r in RR.find(f"{query} תושב חוזר", domains, k=6) + [primary]
             if str(r.get("domain")) == str(primary.get("domain"))]
    olim = next((r for r in [primary] + cands if not RR._for_returning(r)), primary)
    returning = next((r for r in [primary] + cands if RR._for_returning(r)), None)
    recs: list[dict] = []
    parts: list[tuple[str, str]] = []
    whole_aliyah = RR.aliyah_date([question])
    for key, own in persons.items():
        told = [f"{own} {shared}"]
        is_returning = bool(RR._RETURNING.search(own))
        aliyah = RR.aliyah_date([own]) or (whole_aliyah if not is_returning else None)
        rec = returning if (is_returning and returning) else olim
        rec = _prepare(rec, told, aliyah)
        text = SA.compose(rec, f"{shared} {own}", "personal", lang, told, search=f"{shared} {own} {query}",
                          aliyah=aliyah)
        if debug is not None:
            debug.append((key, rec["id"], bool(text)))
        if not text:
            return None
        if rec["id"] not in [r["id"] for r in recs]:
            recs.append(rec)
        n = [r["id"] for r in recs].index(rec["id"]) + 1
        parts.append((key, _number(text, n)))
    if len({t for _, t in parts}) == 1:
        return None                                        # the same rule for everyone: the normal answer
    return "\n\n".join(f"{LABEL[k][lang]}: {_one_sentence(t)}" for k, t in parts), recs


def answer_rights(question: str, lang: str, domains: list[str], told: list[str], aliyah, to_hebrew,
                  city_named: bool = False) -> tuple[str, list[dict]] | None:
    """Each of the question's questions answered from its own right's record; None unless there are at least two
    questions about different rights, each matched surely and composed."""
    qs = questions(question)
    if len(qs) < 2:
        return None
    if any(_BACK.search(q) for q in qs[1:]):
        return None                    # "…and can I increase THIS sum?": one right, asked twice — the normal path
    from .conversation import SURE_COVER
    recs: list[dict] = []
    texts: list[str] = []
    for q in qs:
        he = q if lang == "he" else (to_hebrew(q) or "")
        found = RR.find(f"{q} {he}".strip(), [], city_named=city_named)
        if not found or found[0].get("_cover", 0) < SURE_COVER:
            return None
        rec = found[0]
        if RR._for_returning(rec) and not RR._RETURNING.search(question):
            return None                                    # a returning residents' right for an oleh's question
        if rec["id"] in [r["id"] for r in recs]:
            return None                                    # the same right twice: one question, the normal path
        rec = _prepare(rec, told, aliyah)
        text = SA.compose(rec, f"{q} {he}", "specific", lang, told, search=f"{q} {he}", aliyah=aliyah)
        if not text:
            return None
        recs.append(rec)
        name = _name(rec, lang)
        body = _one_sentence(_number(text, len(recs)))
        if name:
            body = body.replace(f"{name}: ", "", 1) if f"{name}: " in body else body
            body = f"{name}: {body}"
        texts.append(body)
    return "\n\n".join(texts), recs
