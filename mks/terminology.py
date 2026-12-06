"""Semantic checks for localized text beyond the writing system (external QA 72cd36b):

* `issues(source_he, text, lang)` — a translation of a verified Hebrew text: forbidden renderings of controlled terms
  (mks/data/terminology.json), an eligibility group the Hebrew does not mention ("students" for olim), and, for a
  controlled term in the Hebrew, at least one approved rendering where the language has one;
* `answer_issues(answer, lang, source_he)` — a final answer against the Hebrew of the records it used: forbidden
  renderings, added groups, and sentences in another Latin-script language (English inside a French answer);
* `other_latin_language(sentence, lang)` — the sentence is clearly English/French/Spanish while the answer is not.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data" / "terminology.json"


@lru_cache(maxsize=1)
def _data() -> dict:
    d = json.loads(DATA.read_text(encoding="utf-8"))
    for t in d["terms"]:
        t["_he"] = re.compile(t["he"])
        t["_ok"] = {k: re.compile(v, re.I) for k, v in t["approved"].items()}
        t["_bad"] = {k: re.compile(v, re.I) for k, v in t["forbidden"].items()}
    for g in d["groups"]:
        g["_he"] = re.compile(g["he"])
        g["_txt"] = {k: re.compile(v, re.I) for k, v in g["text"].items()}
    return d


def _readable(pattern: str) -> str:
    """A rendering pattern as words for the translator: "minist[eè]re de l.Ali?ya?h?" → "ministère de l'Aliyah"."""
    x = re.sub(r"\[([^\]])[^\]]*\]", r"\1", pattern)          # [eè] → e … (first choice)
    x = re.sub(r"\[([^\]]*)\]", r"\1", x)
    x = re.sub(r"\\w\*|\\b|\\s\??|\(\?[^)]*\)", lambda m: " " if m.group(0).startswith("\\s") else "", x)
    x = re.sub(r"\((?:[^()|]*\|)*([^()|]*)\)\??", lambda m: m.group(0).strip("()?").split("|")[0], x)
    x = x.replace("?", "").replace("\\", "")
    x = re.sub(r"(?<=\b[lLdD])\.(?=[A-ZÉa-zé])", "'", x)
    return re.sub(r"\s+", " ", x).strip()


def approved_terms(lang: str) -> str:
    """The dictionary as lines for the translator's instructions."""
    out = []
    for t in _data()["terms"]:
        if lang in t["approved"]:
            forms = (t.get("display") or {}).get(lang) or " / ".join(_readable(x) for x in t["approved"][lang].split("|")[:3])
            out.append(f"- {t['he'].split('|')[0]} = {forms}")
    return "\n".join(out)


def _forbidden(text: str, lang: str) -> list[str]:
    return [f"forbidden rendering of '{t['id']}'" for t in _data()["terms"]
            if lang in t["_bad"] and t["_bad"][lang].search(text)]


def _groups_added(source_he: str, text: str, lang: str) -> list[str]:
    return [f"eligibility group '{g['id']}' not in the source" for g in _data()["groups"]
            if lang in g["_txt"] and g["_txt"][lang].search(text) and not g["_he"].search(source_he)]


def issues(source_he: str, text: str, lang: str) -> list[str]:
    if lang == "he" or not text:
        return []
    out = _forbidden(text, lang) + _groups_added(source_he, text, lang)
    for t in _data()["terms"]:
        ok = t["_ok"].get(lang)
        if ok and t["id"] != "oleh" and t["_he"].search(source_he) and not ok.search(text):
            out.append(f"'{t['id']}' not rendered with an approved term")
    if lang in _LATIN and (other_latin_language(text, lang) or english_in(text, lang)):
        out.append("a sentence in another language")
    return out


def sentence_ok(sentence: str, lang: str | None, sources_he: str) -> bool:
    """A model-written sentence keeps controlled terms and the sources' groups (dropped otherwise, like a sentence
    with a number the sources do not have)."""
    if not lang or lang == "he":
        return True
    return not (_forbidden(sentence, lang) or _groups_added(sources_he, sentence, lang))


def answer_issues(answer: str, lang: str | None, source_he: str) -> list[str]:
    if not lang or lang == "he" or not answer:
        return []
    out = _forbidden(answer, lang) + _groups_added(source_he, answer, lang)
    if lang in _LATIN:
        for s in re.split(r"(?<=[.!?:;])\s+|\n+", answer):
            if other_latin_language(s, lang) or english_in(s.split(":")[0], lang):
                out.append(f"a sentence in another language: {s[:60]!r}")
                break
    return out


# ------------------------------------------------------------------------------------------------ Latin-script languages
_LATIN = ("en", "fr", "es")
_STOP = {
    "en": set("the and of to for with who which that is are be from by not this those have has will can or your you their "
              "they it on at as an".split()),
    "fr": set("le la les des du de et pour avec qui que est sont être par pas ce ces ont a sera peut ou votre vous leur "
              "ils elle sur au aux un une".split()),
    "es": set("el la los las del de y para con quien que es son ser por no este estos han ha será puede o su usted sus "
              "ellos ella en al un una".split()),
}


_EN_ONLY = set("who which the from until within arrived years year months date and of with after before reached "
               "retirement age immigrants new".split())


def english_in(text: str, lang: str) -> bool:
    """A short French / Spanish text that is in fact English ("Immigrants who arrived until 29.2.2024"): two or more
    English-only words and none of the language's own function words."""
    if lang not in ("fr", "es"):
        return False
    words = re.findall(r"[a-záéíóúñüàâçèêëîïôûœ']+", text.lower())
    en = sum(w in _EN_ONLY for w in words)
    own = sum(w in _STOP[lang] for w in words)
    return en >= 2 and own == 0


def other_latin_language(sentence: str, lang: str) -> bool:
    """True when the sentence's function words are clearly another Latin-script language (≥ 4 of them, and at least
    three times as many as of the answer's own language)."""
    words = re.findall(r"[a-záéíóúñüàâçèêëîïôûœ']+", sentence.lower())
    if len(words) < 5:
        return False
    own = sum(w in _STOP[lang] for w in words)
    for other in _LATIN:
        if other == lang:
            continue
        n = sum(w in _STOP[other] for w in words)
        if n >= 4 and n >= 3 * max(1, own):
            return True
    return False
