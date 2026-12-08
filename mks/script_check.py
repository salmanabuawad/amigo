"""Which writing systems a text in each answer language may contain (external QA, 37aa86f: Chinese characters inside
an Amharic answer passed the language check). Language detection alone is not enough: every localized text —
pretranslated record fields, model sentences, the final answer — is checked character by character.

Allowed: the language's own script, Latin (official names, abbreviations, addresses in Latin letters), digits,
punctuation and symbols; Hebrew inside a non-Hebrew text only as a short name followed by its reading in brackets.
Anything else (CJK, Arabic, Cyrillic outside Russian, Ethiopic outside Amharic, Devanagari, Thai, Greek …) is foreign.
"""
from __future__ import annotations

import re

_RANGES = {
    "hebrew": r"֐-׿יִ-ﭏ",
    "arabic": r"؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿",
    "cyrillic": r"Ѐ-ԯ",
    "ethiopic": r"ሀ-᎟ⶀ-⷟꬀-꬯",
    "cjk": r"⺀-⿟　-ヿ㄀-ㇿ㐀-䶿一-鿿ꥠ-꥿가-힯豈-﫿ｦ-ﾟ",
    "indic": r"ऀ-෿",
    "thai_lao": r"฀-໿",
    "greek": r"Ͱ-Ͽ",
    "armenian_georgian": r"԰-֏Ⴀ-ჿ",
}
_RX = {k: re.compile(f"[{v}]") for k, v in _RANGES.items()}
OWN = {"he": "hebrew", "ru": "cyrillic", "am": "ethiopic", "en": None, "fr": None, "es": None}

_SUNDAY = re.compile(r"\bsunday|\bsun\b|\bdimanche|\bdim\b|\bdomingo|\bdom\b|воскресен|\bвс\b|እሁድ|እሑድ|ראשון", re.I)
_MONDAY_FIRST = re.compile(r"\b(monday|lundi|lunes)\s*[-–—]|понедельник\w*\s*[-–—]|ሰኞ\s*[-–—]|from monday|du lundi|de lunes|"
                           r"с понедельника|ከሰኞ", re.I)
_OWN_SUNDAY = {"fr": re.compile(r"dimanche", re.I), "es": re.compile(r"domingo", re.I),
               "ru": re.compile(r"воскресен", re.I), "am": re.compile(r"እሁድ|እሑድ")}
_HE_DAY_RANGE = re.compile(r"(?<![א-ת])א['׳]\s*[-–,]\s*[ב-ה]['׳]")


def foreign(text: str, lang: str | None) -> str | None:
    """The first foreign writing system in the text (e.g. "cjk"), or None when every character is allowed."""
    if not text or lang not in OWN:
        return None
    own = OWN[lang]
    for name, rx in _RX.items():
        if name == own or name == "hebrew":
            continue
        if rx.search(text):
            return name
    # one word in two scripts ("Уולים", "Аגф") is never a name: a mangled Hebrew term (2026-12-08, Russian answers)
    if lang != "he" and re.search(r"[\u05D0-\u05EA][A-Za-zЀ-ԯ\u1200-\u137F]|[A-Za-zЀ-ԯ\u1200-\u137F][\u05D0-\u05EA]", text):
        return "mixed"
    if lang != "he" and _RX["hebrew"].search(text):
        # a Hebrew name / address is allowed only with its reading in brackets, and never as running text
        letters = len(re.sub(r"[\W\d_]", "", text))
        heb = len(_RX["hebrew"].findall(text))
        if heb > 0.25 * max(1, letters) or "(" not in text:
            return "hebrew"
    return None


_WEEKDAY_ANY = re.compile(r"\b(sunday|monday|tuesday|wednesday|thursday|friday|saturday|dimanche|lundi|mardi|mercredi|jeudi|"
                          r"vendredi|samedi|domingo|lunes|martes|miércoles|jueves|viernes|sábado)\b|воскресен|понедельн|"
                          r"вторник|четверг|пятниц|суббот|(?<![\u1200-\u137F])(እሁድ|ሰኞ|ማክሰኞ|ረቡዕ|ሐሙስ|ዓርብ|ቅዳሜ)(?![\u1200-\u137F])", re.I)
_HE_ORDINAL = re.compile(r"(?<![א-ת])(ראשון|שני|שלישי|רביעי|חמישי|שישי)(?![א-ת])")
_DAY_WORD = re.compile(r"\b(days?|d[ií]as?)\b|(?<!à )\bjours?\b|\bд(ень|ня|ней)\b", re.I)
_HE_DAY_CONTEXT = re.compile(r"(?<![א-ת])[בלוהמ]?(ימי|יום|ימים|שבת|שבתות|יומיים|היום)(?![א-ת])|(?<![א-ת])[א-ו]['׳]|"
                             r"חג|ערב|24/7|בחודש|לחודש")


def days_kept(he: str, tr: str, lang: str | None = None) -> bool:
    """A Sunday–Thursday range (א'–ה') must stay a Sunday range in the translation (Amharic "ሰኞ-ሐሙס" was wrong; Russian
    "с понедельника по четверг (Sunday–Thursday)" kept only the English hint): the language's own Sunday word, no
    range starting on Monday, and no English day hint left in another language."""
    if not _HE_DAY_RANGE.search(he):
        # a weekday in the translation of a text that names no day: "חמישי ואילך" (the fifth child on) is not "Friday"
        ordinals = bool(_HE_ORDINAL.search(he))       # "ראשון … חמישי ואילך": the risky Hebrew (also weekday names)
        return not ((_WEEKDAY_ANY.search(tr) or (ordinals and _DAY_WORD.search(tr))) and not _HE_DAY_CONTEXT.search(he))
    if _MONDAY_FIRST.search(tr):
        return False
    if lang and lang != "en":
        own = _OWN_SUNDAY.get(lang)
        if own and not own.search(tr):
            return False
        if re.search(r"\b(sunday|monday|thursday|friday)\b", tr, re.I) and lang not in ("he",):
            return False
        return True
    return bool(_SUNDAY.search(tr))