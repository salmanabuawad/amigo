"""Local language detection for Hebrew, Amharic, English, French and Spanish (script + stop-word statistics).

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


def detect(text: str) -> str | None:
    sample = text[:20000]
    heb = len(re.findall(r"[֐-׿]", sample))
    eth = len(re.findall(r"[ሀ-፿]", sample))
    lat = len(re.findall(r"[A-Za-zÀ-ÿ]", sample))
    cyr = len(re.findall(r"[\u0400-\u04FF]", sample))
    total = heb + eth + lat + cyr
    if total < 3:
        return None
    if heb / total > 0.3 and heb >= eth:
        return "he"
    if eth / total > 0.3:
        return "am"
    if cyr / total > 0.3:
        return "ru"
    words = re.findall(r"[a-zà-ÿñ]+", sample.lower())
    if not words:
        return None
    scores = {lang: sum(1 for w in words if w in stop) for lang, stop in _STOP.items()}
    for lang, acc in _ACCENTS.items():
        scores[lang] += sum(1 for ch in sample.lower() if ch in acc) * 0.3
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "en"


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
