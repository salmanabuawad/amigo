"""Pure multilingual numeric and contact evidence validation."""
import re
_FACT = re.compile(r"\*?\d[\d\- ]{2,}\d|[\w.+-]+@[\w-]+\.[\w.]+|https?://\S+|www\.\S+")

# figures with a unit, by kind, in any of the six languages (and the Hebrew sources' own spellings)
_UNITS = {
    "pct": r"%|percent|per cent|pour ?cent|por ?ciento|процент\w*|אחוז\w*",
    "month": r"months?|mois|mes(?:es)?\b|месяц\w*|חודש\w*|ወር\w*",
    "year": r"years?|ans?\b|années?|años?|лет\b|год\w*|שנ(?:ה|ים|ות)\b|ዓመት\w*",
    "day": r"days?|jours?|días?|дн(?:я|ей)\b|ימים|יום|ቀን\w*",
    "week": r"weeks?|semaines?|semanas?|недел\w*|שבוע\w*|ሳምንት\w*",
    "area": r"m²|m2\b|sq\.? ?m|square met\w*|mètres? carr\w*|metros? cuadrad\w*|кв\.? ?м\w*|квадратн\w*|"
            r"מ[\"״']{1,2}ר|מטר\w*|ካሬ",
    "money": r"₪|nis\b|shekel\w*|шекел\w*|שקל\w*|ש[\"״]ח|ብር",
}
_FIG = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(?:(" + "|".join(f"(?P<{k}>{v})" for k, v in _UNITS.items()) + "))", re.I)
# a period the Hebrew sources state in words, said with a number in another language
_EQUIV = {("month", "12"): ("שנה", "year"), ("month", "24"): ("שנתיים",), ("month", "6"): ("חצי שנה",),
          ("year", "1"): ("שנה אחת", "שנה", "one year"), ("year", "2"): ("שנתיים",)}


def _figures(text: str) -> set[tuple[str, str]]:
    out = set()
    for m in _FIG.finditer(text):
        kind = next((k for k in _UNITS if m.group(k)), None)
        if kind:
            out.add((kind, m.group(1).replace(",", "").rstrip(".")))
    return out


def _figures_grounded(sentence: str, context: str) -> bool:
    """Every figure with a unit in a spoken sentence (81%, 24 months, 100 m², 3,507 ₪) must appear in the sources
    with the same kind of unit: the small model sometimes turns '6 people' into '6 months' or '15 days' into
    '15 years'."""
    said = _figures(sentence)
    if not said:
        return True
    known = _figures(context)
    for kind, n in said:
        if kind == "year" and n.isdigit() and 1900 <= int(n) <= 2100:
            # a calendar year ("the Law of Return, 1950"), not a period: it only has to appear in the source
            if n in re.findall(r"\d{4}", context):
                continue
            return False
        if (kind, n) in known or any(w in context for w in _EQUIV.get((kind, n), ())):
            continue
        return False
    return True


def _grounded(sentence: str, context: str) -> bool:
    """Every phone number, hotline, e-mail or link in a spoken sentence must appear in the sources it came from, and
    every figure (percent, period, area, amount) too."""
    if not _figures_grounded(sentence, context):
        return False
    digit_groups = {re.sub(r"\D", "", x) for x in _FACT.findall(context)}
    for fact in _FACT.findall(sentence):
        if "@" in fact or "http" in fact or fact.startswith("www"):
            if fact.lower().rstrip(".,") not in context.lower():
                return False
            continue
        d = re.sub(r"\D", "", fact)
        if len(d) >= 3 and d not in digit_groups and not any(d == n for _, n in _figures(context)):
            return False
    return True


def _link_list(text: str, url: str = "") -> bool:
    """A web passage that is a menu / list of page titles (e.g. Kol Zchut's olim portal): short lines and almost no
    sentence punctuation. It only says that topics exist, so it should not outrank a passage that explains one. PDFs are
    excluded: their extracted text breaks lines anywhere and often loses the punctuation."""
    if url.lower().split("?")[0].endswith(".pdf"):
        return False
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    if len(lines) < 5:
        return False
    punct = len(re.findall(r"[.!?]", text)) / max(1, len(text)) * 100
    return punct < 0.3 and sum(len(ln) for ln in lines) / len(lines) < 50

