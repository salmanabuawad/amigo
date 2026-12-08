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
    "amount": r"כמה (כסף|זה|עולה|מקבל|משלמ|הנחה|מס|שעות)|how many hours|combien d.heures|cu[aá]ntas horas|сколько часов|ስንት ሰዓት|סכום|גובה ה|כמה אחוז|מה (המס(?![א-ת])|שיעור|גובה)|שיעור המס|how much|amount|"
              r"what (is the )?tax|tax rate|which tax|quel (est le )?(taux|imp[ôo]t|montant)|qu[eé] impuesto|tasa|какой налог|ставк|"
              r"combien|montant|cu[aá]nto (es|dinero|recib|pag)|"
              r"importe|monto|сколько (денег|стоит|получ|плат)|размер|сумм|ምን ያህል (ገንዘብ|ብር)|መጠን|ስንት ነው|ስንት ብር",
    "duration": r"עד מתי|כמה זמן|לכמה זמן|למשך כמה|כמה חודשים|כמה שנים|מאיזה חודש|מתי (מתחיל|נגמר|מסתיים)|תקופ|"
                r"how long|until when|how many (months|years)|from which month|combien de temps|jusqu.[àa] quand|"
                r"pendant combien|dur[ée]e|cu[aá]nto tiempo|hasta cu[aá]ndo|durante cu[aá]nto|cu[aá]ntos (meses|a[nñ]os)|"
                r"duraci[oó]n|как долго|до како|сколько (месяц|лет)|на какой срок|срок|ለስንት|እስከ መቼ|ለምን ያህል ጊዜ",
    "documents": r"מסמכ|אישורים|documents?|papers|pi[èe]ces|justificatif|documentos|papeles|документ|справк|ሰነድ",
    "procedure": r"איך|כיצד|הגש|לרשום|רושמ|להירשם|לממש|מממש|how (do|can|to)|apply|register|claim|comment|demande|"
                 r"s.inscrire|c[oó]mo|solicit|inscrib|как (подать|получить|оформить|записаться)|подать|оформ|"
                 r"እንዴት|ማመልከ|መመዝገብ|እመዘገባ|ልመዘገብ|ይመዘገባ|ምዝገባ|ተመዝገብ",
    "eligibility": r"מי זכאי|האם (אני )?זכאי|זכאי|זכאית|מגיע לי|למי מגיע|who (is|can be) eligible|eligib|am i entitled|"
                   r"who can get|qui a droit|ai-je droit|[ée]ligib|qui peut|qui[eé]n tiene derecho|tengo derecho|"
                   r"qui[eé]n puede|кто имеет право|имею ли|положен|кому положено|могу ли|можно ли (мне|нам) получить|"
                   r"ብቁ|መብት አለኝ|ማን ሊያገኝ|ማግኘት እችላለሁ",
}
ASPECTS["date"] = (r"מתי|עד מתי|תאריך|מועד|until when|\bwhen\b|deadline|which date|\bquand\b|jusqu.[àa] quand|date limite|"
                   r"cu[aá]ndo|hasta cu[aá]ndo|fecha|когда|до какого|срок подачи|дата|መቼ|እስከ መቼ|ቀን")
_ASPECT = {k: re.compile(v, re.I) for k, v in ASPECTS.items()}
_HE_MONTHS = "ינואר|פברואר|מרץ|מרס|אפריל|מאי|יוני|יולי|אוגוסט|ספטמבר|אוקטובר|נובמבר|דצמבר"
_HAS_DATE = re.compile(r"\d{1,2}[./]\d{1,2}([./]\d{2,4})?|\d{1,2}\s*ב?(" + _HE_MONTHS + ")")
_LANG_Q = re.compile(r"שפה|שפות|באיזו שפה|languages?|langues?|idiomas?|язык|ቋንቋ", re.I)
_LANG_NAMES = re.compile(r"אנגלית|רוסית|צרפתית|אמהרית|ספרדית|ערבית|English|Russian|French|Amharic|Spanish")
# "(החל ב-01.01.2026)": when a figure took effect, not when the resident can act
_EFFECTIVE = re.compile(r"\(?\s*(החל|בתוקף|נכון ל)\s*(ב|מ|מה|מיום)?-?\s*\d{1,2}[./]\d{1,2}[./]\d{2,4}\s*\)?")
_HAS_AMOUNT = re.compile(r"₪|%|ש\"ח|שקל")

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
    from .script_check import days_kept, foreign
    if (foreign(out, lang) not in (None, "hebrew") or not days_kept(t, out, lang)) and out != t:
        raise _Missing(t)                     # a corrupted translation is never shown (the model writes instead)
    return RR.transliterate(out, lang)


_HOURS_COUNT = re.compile(r"כמה שעות|how many hours|combien d.heures|cu[aá]ntas horas|сколько часов|ስንት ሰዓት", re.I)


_OPEN_Q = re.compile(r"(?<![א-ת])(פתוח|פתוחה|פתוחים|עובד(ים)?|קבלת קהל)(?![א-ת])|\b(open|opening|ouvert\w*|abiert\w*|"
                     r"работа\w*|открыт\w*|принима\w*)\b|ክፍት", re.I)


def aspects(question: str) -> set[str]:
    a = {k for k, rx in _ASPECT.items() if rx.search(question)}
    if RR._CONTACT_Q.search(question) and not _HOURS_COUNT.search(question):   # "how many hours a week" is a quantity
        a.add("contact")
    if _OPEN_Q.search(question):        # "when is it open / when does it work" asks for the hours, not a date
        a.discard("date")
        a.add("contact")
    if RR._ACTION_Q.search(question):
        a.add("procedure")             # "what do I need to do to get …" asks for the steps
    if "procedure" in a and "documents" in a:
        a.discard("procedure")         # "which documents do I need to apply" asks for the documents
    return a


EXTRA_BUDGET = 450       # characters: optional related facts are added only while the answer stays within this
_URL = re.compile(r"\s*(?:https?://|www\.)\S+")


def _sentence(text: str, lang: str, label: str | None = None) -> str:
    # never a web address in the answer (it is read aloud; the official links are shown separately)
    text = _URL.sub("", text)
    text = re.sub(r"\s*[:;,]\s*(?=[;,.]|$)", "", text)
    text = re.sub(r"[\s.;:,።]+$", "", text)
    body = f"{L[label][lang]}: {text}" if label else text
    return f"{body} [1]{_END.get(lang, '.')}"


# Only the contact details asked about (owner 2026-12-08: "answers too long"): "what is their phone?" gets the phone, not
# the fax, the address, the manager's mobile and the reception hours. Each part of a contact text ("…; …. …") is a
# phone, an address, hours or an e-mail (in any of the six languages: the verified translations keep the parts).
_C_ASK = {
    "phone": r"טלפון|מספר|להתקשר|phone|number|call|téléphone|numéro|appeler|tel[ée]fono|n[uú]mero|llamar|телефон|номер|позвонить|ስልክ|ቁጥር",
    "address": r"איפה|כתובת(?!\s*ה?(מייל|דוא|אימייל|e-?mail))|היכן|נמצא|where|address|located|o[uù]\b|adresse|se trouve|d[oó]nde|direcci[oó]n|где|адрес|находится|расположен|የት|አድራሻ",
    "hours": r"מתי|שעות|ימים|פתוח|קבלת קהל|when|hours|days|open|quand|horaires|jours|ouvert|cu[aá]ndo|horario|d[ií]as|abiert|когда|час|дни|открыт|принима|መቼ|ሰዓት|ቀናት|ክፍት",
    "email": r"מייל|דוא|אימייל|e-?mail|courriel|correo|почт|ኢሜይል",
}
_C_PART = {
    "email": r"@",
    "hours": r"\d{1,2}:\d{2}|קבלת קהל|שעות|ימים|א['׳]\s*[-–]|reception|hours|Sun|accueil|horaires|dimanche|atenci[oó]n|horario|domingo|при[её]м|часы|воскрес|የሥራ|ሰዓት|እሁድ",
    "phone": r"טלפון|פקס|\*\d{3,5}|\d{3,5}\*|\d{2,3}-?\d{7}|phone|fax|t[ée]l[ée]phone|tel[ée]fono|телефон|факс|ስልክ|ፋክስ",
    "address": r"קומה|רחוב|רח['׳]|שד['׳]|כתובת|floor|street|[ée]tage|rue|piso|calle|этаж|улиц|ፎቅ|መንገድ|\b\d{1,3},\s",
}


_NOT_PUBLISHED = {
    "email": {"he": "לא מצאתי כתובת דואר אלקטרוני רשמית שפורסמה; אפשר לפנות בטלפון או דרך טופס הפנייה באתר העירייה",
              "en": "No official e-mail address is published; you can call or use the contact form on the municipality's website",
              "fr": "Aucune adresse e-mail officielle n'est publiée ; vous pouvez appeler ou utiliser le formulaire de contact du site de la mairie",
              "es": "No hay una dirección de correo oficial publicada; puede llamar o usar el formulario de contacto del sitio de la municipalidad",
              "ru": "Официальный адрес электронной почты не опубликован; можно позвонить или воспользоваться формой обращения на сайте муниципалитета",
              "am": "ኦፊሴላዊ የኢሜይል አድራሻ አልታተመም፤ በስልክ ወይም በማዘጋጃ ቤቱ ድረ-ገጽ የመገናኛ ቅጽ ማግኘት ይችላሉ"},
}


def contact_parts(text: str, question: str, lang: str = "en") -> str:
    asked = [k for k, rx in _C_ASK.items() if re.search(rx, question, re.I)]
    if not asked or len(asked) == len(_C_ASK):
        return text
    parts = [p for p in re.split(r";\s*|፤\s*|(?<=[.።])\s+(?=[^\d\s(])", text) if p.strip()]
    if len(parts) < 2:
        return text

    def kind(p: str) -> str:
        for k in ("email", "hours", "phone", "address"):
            if re.search(_C_PART[k], p, re.I):
                return k
        return ""
    keep = [p for p in parts if kind(p) in asked]
    # asked only for a field this office does not publish (an e-mail): say so, and give its phone (QA 2026-12-08:
    # the department's services were listed instead)
    if not keep and asked == ["email"]:
        phone = [p for p in parts if kind(p) == "phone"][:1]
        note = _NOT_PUBLISHED["email"].get(lang, _NOT_PUBLISHED["email"]["en"])
        return f"{note}: {phone[0]}" if phone else note
    if "phone" in asked:              # a fax number is not what a resident who asks for the phone wants to hear
        keep = [re.sub(r",?\s*(פקס|fax|t[ée]l[ée]copie|факс|ፋክስ)\s*:?\s*[\d\-]+", "", p, flags=re.I) for p in keep]
    if not keep:
        return text
    sep = "፤ " if re.search(r"[\u1200-\u137F]", text) else "; "
    said = sep.join(re.sub(r"[\s.;:,።]+$", "", p) for p in keep)
    # the office's own name (the first part names it, "Office: phone") leads, once, when its phone was not asked
    if keep[0] != parts[0] and ":" in parts[0]:
        said = f"{parts[0].split(':', 1)[0].strip()}: {said}"
    return said


def compose(rec: dict, question: str, intent: str, lang: str, told: list[str] | None = None, search: str = "",
            aliyah=None) -> str | None:
    """The answer from the record's fields, or None (the model writes it)."""
    if lang not in L["period"]:
        return None
    try:
        return _compose(rec, question, intent, lang, told or [question], search, aliyah)
    except _Missing:
        return None


def _relevant_items(rec: dict, shown: list[dict], search: str, asked: set[str], used: set[str]) -> list[str]:
    """The record's other verified statements that answer this question best (a registration date in the procedure,
    a deadline in the description …): word overlap with the question (rarity-weighted, the right's own name excluded)
    plus the asked kind of fact (a date, an amount). At most two, only clearly relevant ones."""
    RR.records()
    idf = RR._state["idf"]
    qw = set(RR._words(search)) - set(RR._words(rec.get("name_he") or ""))
    cands: list[str] = []
    for f in ("description_he", "procedure_he", "applicable_dates_he", "contact_he"):
        val = rec.get(f)
        for t in (val if isinstance(val, list) else re.split(r"(?<=[.!?])\s+", str(val or ""))):
            cands.append(str(t))
    for v in shown:
        cands += [str(x) for x in (v.get("eligibility_he") or [])] + [str(v.get("applicable_dates_he") or "")]
    scored = []
    for t in cands:
        t = t.strip()
        if len(t) < 6 or t == "None" or t in used:
            continue
        score = sum(idf.get(w, 0) for w in qw & set(RR._words(t)))
        if "date" in asked and _HAS_DATE.search(_EFFECTIVE.sub("", t)):
            score += 4
        if "amount" in asked and _HAS_AMOUNT.search(t):
            score += 3
        if _LANG_Q.search(search) and _LANG_NAMES.search(t):        # "which languages do they speak?"
            score += 6
        if score >= 4 and ("date" not in asked or _HAS_DATE.search(t) or not any(_HAS_DATE.search(c) for c in cands)):
            scored.append((score, t))
    scored.sort(key=lambda x: -x[0])
    out: list[str] = []
    for _, t in scored:
        w = set(RR._words(t))
        seen = set().union(*(set(RR._words(x)) for x in out + list(used))) if (out or used) else set()
        if w and len(w & seen) >= 0.7 * len(w):
            continue                                   # says what the answer already says
        out.append(t)
        if len(out) == (1 if "date" in asked else 2):
            break
    return out


def _compose(rec: dict, question: str, intent: str, lang: str, told: list[str], search: str = "",
             aliyah=None) -> str | None:
    asked = aspects(question)
    variants = rec.get("variants") or []
    name = _tr(rec.get("name_he"), lang)

    # a stated exclusion: the direct answer is that the right does not apply, and why (external QA d02-09)
    if rec.get("_exclusion"):
        tmpl = CAPPED if "price above the cap" in (rec.get("_filtered") or []) else EXCLUDED
        text = _sentence(tmpl[lang].format(name=name, why=_tr(rec["_exclusion"], lang)), lang)
        if rec.get("contact_he"):
            text += " " + _sentence(_tr(rec["contact_he"], lang), lang, "contact")
        return text

    main = [v for v in variants if not RR._exception_variant(v, told)] or variants
    # the resident's general rules; a special group's rule (soldiers, seniors, low income…) only when they said they
    # belong to it, or when the right has no general rule (external QA d02-09: unnecessary military information)
    mine = [v for v in variants if RR.resident_group_variant(v, told)]
    shown = (mine or main)[:3]          # the resident's own group's rule, when they said which
    out: list[str] = []
    used: set[str] = set()
    omitted: set[str] = set()       # facts left out on purpose: the question asks about something else

    if "contact" in asked and not asked & {"amount", "duration", "eligibility", "documents", "date", "procedure"}:
        if not rec.get("contact_he"):
            return None
        said = contact_parts(_tr(rec['contact_he'], lang), question, lang)
        # the contact text names its office ("אגף הקליטה, עיריית נתניה: …"): the right's name is not said before it too
        return _sentence(said if re.match(r"[^:;\d]{4,80}:", said) else f"{name} — {said}", lang)
    if "documents" in asked:
        if not rec.get("documents_he"):
            return None
        out.append(_sentence(_tr(rec["documents_he"], lang), lang, "documents"))
        used |= set(map(str, rec["documents_he"]))
    if "procedure" in asked or intent == "procedure":
        if not rec.get("procedure_he") and "documents" not in asked:
            return None
        if rec.get("procedure_he"):
            out.append(_sentence(_tr(rec["procedure_he"], lang), lang, "procedure"))
            used |= set(map(str, rec["procedure_he"]))
        if rec.get("documents_he") and "documents" not in asked:      # applying needs the documents too
            out.append(_sentence(_tr(rec["documents_he"], lang), lang, "documents"))
            used |= set(map(str, rec["documents_he"]))
        if rec.get("contact_he") and "documents" not in asked:
            out.append(_sentence(_tr(rec["contact_he"], lang), lang, "contact"))
    facts: list[str] = []
    if out and not asked & {"amount", "duration", "eligibility", "date"}:
        omitted |= {str(v.get(f)) for v in variants for f in ("benefit_he", "duration_he") if v.get(f)} | {str(e) for v in variants for e in v.get("eligibility_he") or []}
    personal: list[str] = []
    if not out or asked & {"amount", "duration", "eligibility", "date"}:
        if not variants:
            if not rec.get("description_he"):
                return None
            facts.append(_sentence(f"{name}: {_tr(rec['description_he'], lang)}", lang))
            used.add(str(rec["description_he"]))
        for v in shown:
            # the applicable rule's own name once rules were filtered for the resident (the right's name may list
            # kinds that do not apply, e.g. "home and business")
            # (and the resident's own group's rule, by its group: "olim from Ethiopia, Yemen and Bnei Menashe")
            lead = _tr(v.get("group_he"), lang) if len(shown) > 1 or rec.get("_filtered") or mine else name
            sents: list[str] = []          # one fact per sentence: no unrelated facts joined (external QA d10-08)
            if v.get("benefit_he") and (not asked & {"duration", "eligibility", "date"} or "amount" in asked):
                sents.append(_tr(v["benefit_he"], lang))
                used.add(str(v["benefit_he"]))
            elif v.get("benefit_he"):
                omitted.add(str(v["benefit_he"]))
            # with the resident's aliyah date, a period counted from aliyah decides "am I (still) entitled?": shown
            # with their own dates even for an eligibility question (deterministic eligibility, external QA)
            from_aliyah = bool(aliyah and v.get("duration_he") and re.search(r"עלי|מעמד", str(v["duration_he"]))
                               and re.search(r"\d|השביעי|השמיני|חודש", str(v["duration_he"]))
                               and not asked & {"amount", "documents", "procedure", "contact"})
            if v.get("duration_he") and (not asked & {"amount", "eligibility"} or asked & {"duration", "date"} or from_aliyah):
                sents.append(f"{L['period'][lang]}: {_tr(v['duration_he'], lang)}")
                used.add(str(v["duration_he"]))
                if aliyah and len(shown) == 1 and (p := personal_period(str(v["duration_he"]), aliyah, lang)
                                                   or personal_until(str(v["duration_he"]), aliyah, lang)):
                    personal.append(_sentence(p, lang))
            elif v.get("duration_he"):
                omitted.add(str(v["duration_he"]))
            # conditions when the question is about eligibility; a deadline condition ("within 12 months of aliyah")
            # also when nothing narrower was asked
            conds = [e for e in v.get("eligibility_he") or [] if str(e) != str(v.get("duration_he")) and (
                     "eligibility" in asked or (not asked and re.search(r"\d+\s*(חודש|שנ|ימים|יום)", str(e))))]
            # a condition capping the benefit by an amount is stated with the benefit, always (external QA d10-08)
            if str(v.get("benefit_he")) in used:
                conds += [m for m in RR.mandatory_conditions(v) if m not in conds]
            if conds and aliyah and v is shown[0] and not personal:
                # a deadline condition ("start studies within 36 months of receiving status") with the resident's own
                # aliyah date: when it ends for them (deterministic eligibility)
                for c in conds:
                    if (p := personal_until(str(c), aliyah, lang)):
                        personal.append(_sentence(p, lang))
                        break
            if conds:
                sents.append(f"{L['conditions'][lang]}: {_tr(conds, lang)}")
                used |= set(map(str, conds))
            omitted |= {str(e) for e in v.get("eligibility_he") or [] if e not in conds}    # not asked about
            excl = [e for e in v.get("exclusions_he") or [] if e and str(e) != "None"]
            if excl and "eligibility" in asked:
                sents.append(f"{L['exclusions'][lang]}: {_tr(excl, lang)}")
            if not sents:
                continue
            facts.append(_sentence(f"{lead}: {sents[0]}", lang))
            facts += [_sentence(x, lang) for x in sents[1:]]
    ended_mark = ENDED[lang].split("{end}")[0].split("{aliyah}")[-1].strip(" ),")   # the "the period ended" words
    if personal and any(ended_mark and ended_mark in p for p in personal):
        # the resident's period has already ended: the answer is that, with the rule; conditions would mislead
        facts = [f for f in facts if not f.startswith(f"{L['conditions'][lang]}:") and not f.startswith(f"{L['exclusions'][lang]}:")]
        return " ".join(personal + facts)
    extra = []
    size = sum(len(x) for x in personal + facts + out)
    for t in _relevant_items(rec, shown, search or question, asked, used):
        try:                                   # an optional related fact without a verified translation is left out
            one = _sentence(_tr(t, lang), lang)
        except _Missing:
            continue
        if size + len(one) > EXTRA_BUDGET:     # optional: only within the answer's length (2026-12-08), never cut
            continue
        extra.append(one)
        size += len(one)
    # the direct answer first: the resident's own dates; for "when / until when", the dates found; then the rule,
    # then how to apply
    if "date" in asked and extra and not personal:
        out = extra + facts + out
    else:
        out = personal + facts + extra + out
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


# ------------------------------------------------------------------------------------------------ personal dates
ENDED = {
    "he": "כבר לא – לפי מועד העלייה שציינתם (בערך {aliyah}), התקופה שלכם הסתיימה בערך ב{end}, אלא אם היו תקופות שהכלל לא סופר (הן מאריכות אותה)",
    "en": "No longer — with the aliyah date you gave (about {aliyah}), your period ended around {end}, unless periods the rule does not count extend it",
    "fr": "Plus maintenant — avec la date d'alyah indiquée (vers {aliyah}), votre période s'est terminée vers {end}, sauf si des périodes non comptées la prolongent",
    "es": "Ya no — con la fecha de aliá indicada (alrededor de {aliyah}), su período terminó hacia {end}, salvo que períodos no contados lo prolonguen",
    "ru": "Уже нет — по указанной вами дате репатриации (примерно: {aliyah}) ваш срок закончился (примерно: {end}), если его не продлевают незасчитываемые периоды",
    "am": "አሁን አይደለም — በገለጹት የስደት ቀን (በግምት {aliyah}) መሠረት፣ የእርስዎ ጊዜ በግምት በ{end} አብቅቷል፤ ደንቡ የማይቆጥራቸው ጊዜያት ካላራዘሙት በስተቀር",
}
UNTIL = {
    "he": "לפי מועד העלייה שציינתם (בערך {aliyah}), התקופה מסתיימת בערך ב{end}; {left}, בתנאי שתעמדו בתנאים (תקופות שהכלל לא סופר מאריכות אותה)",
    "en": "With the aliyah date you gave (about {aliyah}), the period ends around {end}; {left}, if you meet the conditions (periods the rule does not count extend it)",
    "fr": "Avec la date d'alyah indiquée (vers {aliyah}), la période se termine vers {end} ; {left}, si vous remplissez les conditions (les périodes non comptées la prolongent)",
    "es": "Con la fecha de aliá indicada (alrededor de {aliyah}), el período termina hacia {end}; {left}, si cumple las condiciones (los períodos no contados lo prolongan)",
    "ru": "По указанной вами дате репатриации (примерно: {aliyah}) срок заканчивается (примерно: {end}); {left}, если вы соответствуете условиям (незасчитываемые периоды его продлевают)",
    "am": "በገለጹት የስደት ቀን (በግምት {aliyah}) መሠረት፣ ጊዜው በግምት በ{end} ያበቃል፤ {left}፣ ሁኔታዎቹን ካሟሉ (ደንቡ የማይቆጥራቸው ጊዜያት ያራዝሙታል)",
}
LEFT = {
    "he": ("נותרו כ-{n} חודשים", "לפי החישוב התקופה כבר הסתיימה"),
    "en": ("about {n} months remain", "by this calculation the period has already ended"),
    "fr": ("il reste environ {n} mois", "selon ce calcul, la période est déjà terminée"),
    "es": ("quedan unos {n} meses", "según este cálculo, el período ya terminó"),
    "ru": ("осталось около {n} мес.", "по этому расчёту срок уже истёк"),
    "am": ("ወደ {n} ወራት ይቀራሉ", "በዚህ ስሌት ጊዜው አልፏል"),
}


def personal_until(text_he: str, aliyah, lang: str, today=None) -> str | None:
    """"עד 3 שנים מהעלייה" for a resident who said when they immigrated: when the period ends and how much is left
    (calendar arithmetic only; the rule's own exceptions are named in the rule shown after it)."""
    from datetime import date
    m = re.search(r"(?:(?:עד|תוך|בתוך|במשך)\s*)?(\d{1,2})\s*(שנים|שנה|חודשים)\s*מ(?:יום\s*)?(?:ה)?(?:עלייה|עליה|קבלת\s*(?:ה)?מעמד)", text_he)
    lo, hi = aliyah
    if not m:
        return None
    n = int(m.group(1)) * (12 if m.group(2).startswith("שנ") else 1)
    if (hi - lo).days > 62:
        # only an approximate date ("we have lived here 11 years"): said only when the period ended even counted
        # from the latest possible aliyah date
        today_ = today or date.today()
        k_hi = hi.year * 12 + hi.month - 1 + n
        if k_hi >= today_.year * 12 + today_.month - 1:
            return None
    mid = lo + (hi - lo) / 2
    k = mid.year * 12 + mid.month - 1 + n
    end_y, end_m = divmod(k, 12)
    today = today or date.today()
    left = (end_y * 12 + end_m) - (today.year * 12 + today.month - 1)
    names = MONTHS[lang]
    when, end = f"{names[mid.month - 1]} {mid.year}", f"{names[end_m]} {end_y}"
    if left <= 0:
        return ENDED[lang].format(aliyah=when, end=end)
    return UNTIL[lang].format(aliyah=when, end=end, left=LEFT[lang][0].format(n=left))


EXCLUDED = {
    "he": "לא – לפי הכללים הרשמיים, אינכם זכאים ל\"{name}\" במצב שתיארתם: {why}",
    "en": "No — under the official rules, you are not eligible for {name} in the situation you described: {why}",
    "fr": "Non — selon les règles officielles, vous n'avez pas droit à {name} dans votre situation : {why}",
    "es": "No — según las reglas oficiales, usted no tiene derecho a {name} en la situación que describió: {why}",
    "ru": "Нет — по официальным правилам вам не положено: {name} в описанной вами ситуации: {why}",
    "am": "አይ — በኦፊሴላዊ ደንቦች መሠረት፣ እርስዎ በገለጹት ሁኔታ ለ{name} ብቁ አይደሉም፦ {why}",
}
CAPPED = {
    "he": "לפי הכללים הרשמיים, הזכות \"{name}\" אינה חלה במחיר שציינתם. התנאי: {why}",
    "en": "Under the official rules, {name} does not apply at the price you gave. The condition: {why}",
    "fr": "Selon les règles officielles, {name} ne s'applique pas au prix indiqué. La condition : {why}",
    "es": "Según las reglas oficiales, {name} no corresponde al precio indicado. La condición: {why}",
    "ru": "По официальным правилам {name} не предоставляется при указанной цене. Условие: {why}",
    "am": "በኦፊሴላዊ ደንቦች መሠረት፣ {name} በገለጹት ዋጋ አይሰጥም። ሁኔታው፦ {why}",
}
MONTHS = {
    "he": ["ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני", "יולי", "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"],
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
    "fr": ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"],
    "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"],
    "ru": ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь"],
    "am": ["ጃንዩወሪ", "ፌብሩወሪ", "ማርች", "ኤፕሪል", "ሜይ", "ጁን", "ጁላይ", "ኦገስት", "ሴፕቴምበር", "ኦክቶበር", "ኖቬምበር", "ዲሴምበር"],
}
PERSONAL = {
    "he": "לפי חודש העלייה שציינתם ({aliyah}), התקופה היא מ{start} עד {end}, בתנאי שתעמדו בתנאי הזכאות",
    "en": "With the aliyah month you gave ({aliyah}), that is from {start} to {end}, if you meet the eligibility conditions",
    "fr": "Avec le mois d'alyah indiqué ({aliyah}), cela va de {start} à {end}, si vous remplissez les conditions",
    "es": "Con el mes de aliá que indicó ({aliyah}), es de {start} a {end}, si cumple las condiciones",
    "ru": "По указанному вами месяцу репатриации ({aliyah}) это период: {start} – {end}, если вы соответствуете условиям",
    "am": "በገለጹት የስደት ወር ({aliyah}) መሠረት፣ ከ{start} እስከ {end} ነው፣ የብቁነት ሁኔታዎችን ካሟሉ",
}
_ORD = {"הראשון": 1, "השני": 2, "השלישי": 3, "הרביעי": 4, "החמישי": 5, "השישי": 6, "השביעי": 7, "השמיני": 8,
        "התשיעי": 9, "העשירי": 10}
_ORD_Y = {"הראשונה": 1, "השנייה": 2, "השניה": 2, "השלישית": 3, "הרביעית": 4, "החמישית": 5, "השישית": 6,
          "השביעית": 7, "השמינית": 8, "התשיעית": 9, "העשירית": 10}


def _month_index(text: str, kind: str) -> int | None:
    """N in "החודש ה-N" / "החודש השביעי" / "סוף השנה החמישית" (as a month count) after the given word."""
    if kind == "from":
        m = re.search(r"(?:מ|החל מ)החודש\s+(?:ה-?|ה־)?(\d+|" + "|".join(_ORD) + r")", text)
    else:
        m = re.search(r"עד\s+(?:ל)?(?:סוף\s+)?החודש\s+(?:ה-?|ה־)?(\d+|" + "|".join(_ORD) + r")", text)
        if not m:
            y = re.search(r"עד\s+סוף\s+השנה\s+(" + "|".join(_ORD_Y) + r")", text)
            return _ORD_Y[y.group(1)] * 12 if y else None
    if not m:
        return None
    g = m.group(1)
    return int(g) if g.isdigit() else _ORD.get(g)


def personal_period(duration_he: str, aliyah, lang: str) -> str | None:
    """The resident's own months for a period counted from aliyah ("מהחודש השביעי לעלייה ועד החודש ה-30"), when
    they gave the month of their aliyah. Calendar arithmetic only; eligibility is not decided here."""
    lo, hi = aliyah
    if (hi - lo).days > 31 or "עלי" not in duration_he:
        return None                                   # only a known month gives exact months
    a, b = _month_index(duration_he, "from"), _month_index(duration_he, "to")
    if not a or not b or b < a:
        return None

    def month(k: int) -> str:                          # month k counted from the aliyah month (= month 1)
        n = lo.year * 12 + lo.month - 1 + k - 1
        return f"{MONTHS[lang][n % 12]} {n // 12}"
    names = MONTHS[lang]
    return PERSONAL[lang].format(aliyah=f"{names[lo.month - 1]} {lo.year}", start=month(a), end=month(b))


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
