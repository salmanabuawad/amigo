"""Local language detection for Hebrew, Amharic, English, French, Spanish and Russian (script + stop-word statistics).

No model and no network: Hebrew and Amharic are identified by script (Hebrew block / Ethiopic block); Latin-script text
is told apart by stop-word and diacritic frequency.
"""
from __future__ import annotations

import re

SUPPORTED = ("he", "fr", "en", "es", "am", "ru")

_STOP = {
    "en": set("the and of to in is for that with on are be by this as or from at it your you will an not have".split()),
    "fr": set("le la les de des et en du un une est pour que qui dans sur au aux par vous ne pas avec ce sont".split()),
    "es": set("el la los las de del y en un una es para que por con se su al lo como más sus usted son".split()),
}
_ACCENTS = {"fr": set("éèêàçùâîôœë"), "es": set("ñáíóúü¿¡")}


# Distinctive short questions and greetings; shared stopwords cannot decide a language.
_HINTS = {
    "en": "hello hi thanks please what where when how who can could need help rights discount rent school work benefits housing documents apply eligible yes do does there get returning",
    "fr": "bonjour salut merci bonsoir où comment combien pourquoi puis pouvez voudrais souhaite besoin droits réduction logement loyer école travail aide démarches éligible oui quels quel quelle peut peux quoi centre sans francophones conseiller nouveaux avantage hypothécaire ont impôt crédit je veux mon mes suis qui contacter faire reporter alyah olé",
    "es": "hola gracias buenos dónde cómo cuánto cuándo cuál puedo quiero necesito ayuda derechos descuento vivienda alquiler escuela trabajo trámites requisitos elegible sí qué quién puede servicios tiene pasa llegué mayo enero hijo hija soy mi mis aliá olé",
}
_HINTS = {k: set(v.split()) for k,v in _HINTS.items()}
_SHARED = {w for words in _STOP.values() for w in words if sum(w in x for x in _STOP.values()) > 1}


def detect(text: str) -> str | None:
    sample = re.sub(r"https?://\S+|[\w.+-]+@[\w.-]+", " ", text[:20000]).lower()
    scripts = {"he": r"[\u05d0-\u05ea]", "am": r"[\u1200-\u137f]", "ru": r"[\u0400-\u052f]"}
    counts = {k: len(re.findall(v, sample)) for k,v in scripts.items()}
    lat = len(re.findall(r"[a-zà-ÿœ]", sample))
    total = lat + sum(counts.values())
    if total < 2:
        return None
    best = max(counts, key=counts.get)
    # A majority script is decisive. For mixed script questions, look for language-specific
    # function words before treating a foreign service name as the question language.
    if counts[best] >= 2 and counts[best] > total * .5:
        return best
    words = re.findall(r"[a-zà-ÿœ]+", sample)
    scores = {lang: sum(1 for w in words if w in stop and w not in _SHARED)
              + sum(3 for w in words if w in _HINTS[lang]) for lang,stop in _STOP.items()}
    for lang, acc in _ACCENTS.items():
        scores[lang] += sum(1 for ch in sample if ch in acc)
    ranked = sorted(scores, key=scores.get, reverse=True)
    if sum(v > 0 for v in counts.values()) == 1 and counts[best] >= 5:
        cues = {
            "ru": r"\b(?:что|как|где|когда|какие|какой|можно|могу|нужно|сколько|почему|есть)\b",
            "he": r"\b(?:מה|איך|איפה|האם|כמה|מתי|צריך|אפשר|למה|היכן)\b",
            "am": r"(?:ምን|እንዴት|የት|መቼ|ስንት|እችላለሁ)",
        }
        if re.search(cues[best], sample) and scores[ranked[0]] < 3:
            return best
        if counts[best] >= 6 and counts[best] >= total * .25 and scores[ranked[0]] < 2:
            return best
    if scores[ranked[0]] >= 2 and scores[ranked[0]] - scores[ranked[1]] >= 2:
        return ranked[0]
    return None


def resolve_language(text: str, hint: str | None = None, *, locked: bool = False) -> str:
    """A flag explicitly chosen by the resident wins; an automatic hint is not a lock."""
    if locked and hint in SUPPORTED:
        return hint
    found = detect(text)
    if found:
        return found
    if hint in SUPPORTED:
        return hint
    # nothing decided: the script does ("forms", "where do I go" are not Hebrew)
    if re.search(r"[a-zA-Z]", text) and not re.search(r"[\u0590-\u05FF\u1200-\u137F\u0400-\u04FF]", text):
        return "en"
    if re.search(r"[\u0400-\u04FF]", text):
        return "ru"
    if re.search(r"[\u1200-\u137F]", text):
        return "am"
    return "he"


def answer_language_ok(text: str, expected: str) -> bool:
    """Reject clear language drift, not proper names, loanwords or ambiguous short text."""
    actual = detect(text)
    return actual is None or actual == expected

def detect_mixture(text: str) -> dict[str, float]:
    """Share of each language across paragraphs (multilingual publications)."""
    counts: dict[str, int] = {}
    for para in re.split(r"\n\s*\n", text):
        if len(para.strip()) < 20:
            continue
        lang = detect(para)
        if lang:
            counts[lang] = counts.get(lang, 0) + len(para)
    total = sum(counts.values()) or 1
    return {k: round(v / total, 3) for k, v in sorted(counts.items(), key=lambda kv: -kv[1])}
