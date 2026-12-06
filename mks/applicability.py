"""Applicability filtering between structured retrieval and answer rendering (external QA, 37aa86f — d10-08: a 2025
oleh buying their only apartment was shown the pre-2024 scheme and the business-property rates).

For each eligibility variant of a right, from its own verified words:
  * aliyah window — "שעלו החל מ-1.3.2024", "עד 29.2.2024", "לפני 15.08.2024", "בין 05.11.2025 ל-10.02.2027";
  * validity — "מדרגות לרכישה מ-16.01.2024 עד 15.01.2028", "תקופת הרישום …", "בקשה לשנת 2026 – עד 31/10/2026":
    a scheme whose validity ended before today is historical and not rendered;
  * property type — a home ("דירת מגורים") or a business ("מבנה לעסק"), against what the resident is buying / asking.
Resident status (oleh / returning), special groups, origin, family status and stated exclusions are applied by the
existing filters (rights_records.for_audience, resident_group_variant, _exception_variant, excluded_variants).
Only applicable variants reach the answer; when none fits, the answer says so (DATE_NO_MATCH).
"""
from __future__ import annotations

import re
from datetime import date, timedelta

_D = r"(\d{1,2})[./](\d{1,2})[./](\d{4})"
_ALIYAH = re.compile(r"עלו|עלה|עולים|עולה|הפכו לתושבי|חזרו|שחזר|לעלות")
_CHOICE = re.compile(r"יכול(ים)? לבחור|לבחירת|ובחר|בחרו")
_VALIDITY = re.compile(r"רכיש|רישום|בקשה|לשנת|שנת הלימודים|שנת המס|תקופת|עסקאות|בתוקף|מדרגות")
_RESIDENTIAL_V = re.compile(r"דירת מגורים|דירה יחידה|למגורים|מגורים")
_BUSINESS_V = re.compile(r"לעסק|עסקי|מבנה לעסק|מסחרי|לא למגורים")
_RESIDENTIAL_Q = re.compile(
    r"דיר[הת]|מגורים|בית\b|квартир|жиль|жилой|\bдом\b|apartment|\bflat\b|\bhome\b|\bhouse\b|logement|appartement|maison|"
    r"vivienda|\bpiso\b|\bcasa\b|departamento|ቤት|ቤታ|ቤቴ|ቤቱ|ቤቶች|መኖሪያ|አፓርታማ", re.I)
_BUSINESS_Q = re.compile(r"עסק|מסחרי|חנות|business|commercial|\boffice\b|\bshop\b|entreprise|commerc|bureau|negocio|"
                         r"comercial|\blocal\b|бизнес|коммерч|офис|магазин|ንግድ", re.I)


def _date(m, i=1) -> date | None:
    try:
        return date(int(m.group(i + 2)), int(m.group(i + 1)), int(m.group(i)))
    except ValueError:
        return None


def _clauses(v: dict) -> list[tuple[str, str]]:
    out = []
    for field in ("group_he", "applicable_dates_he", "eligibility_he"):
        val = v.get(field)
        for t in (val if isinstance(val, list) else [val]):
            for c in re.split(r"[;؛]|\(|\)|\s–\s", str(t or "")):
                if re.search(_D, c):
                    out.append((field, c))
    return out


def aliyah_window(v: dict) -> tuple[date | None, date | None]:
    """The aliyah-date window a variant is for (None = open)."""
    lo = hi = None
    widened = False
    for field, c in _clauses(v):
        if _CHOICE.search(c):
            widened = True                             # "who arrived earlier may choose these terms": no lower limit
            continue
        if _VALIDITY.search(c) and not _ALIYAH.search(c):
            continue                                   # a purchase / registration / tax-year period, not an aliyah date
        if not _ALIYAH.search(c) and field != "group_he":
            continue
        if m := re.search(r"בין\s*(?:ה-?)?" + _D + r"\s*(?:ל-?|לבין\s*|עד\s*)" + _D, c):
            lo, hi = _date(m, 1), _date(m, 4)
            continue
        if m := re.search(r"לפני\s*(?:ה-?)?" + _D, c):
            d = _date(m)
            hi = d - timedelta(days=1) if d else hi
        if m := re.search(r"(?:עד|until|up to)\s*(?:תאריך\s*)?(?:ה-?)?" + _D, c):
            hi = _date(m) or hi
        if m := re.search(r"(?:החל\s*מ-?|מ-|מתאריך|ב-|from)\s*(?:ה-?)?" + _D + r"(?!\s*(?:עד|ל-))", c):
            lo = _date(m) or lo
    if widened or any(_CHOICE.search(str(v.get(f) or "")) for f in ("group_he", "applicable_dates_he")):
        lo = None
    return lo, hi


def validity_end(v: dict) -> date | None:
    """The end of the period a variant's rule is valid for (purchase brackets, registration, tax year), if stated."""
    end = None
    for _, c in _clauses(v):
        if not _VALIDITY.search(c):
            continue
        for m in re.finditer(r"(?:עד|ל-)\s*(?:ה-?)?" + _D, c):
            d = _date(m)
            if d and (end is None or d > end):
                end = d
    return end


def property_kind(v: dict) -> str | None:
    g = str(v.get("group_he") or "")
    if _BUSINESS_V.search(g):
        return "business"
    if _RESIDENTIAL_V.search(g):
        return "residential"
    return None


def asked_property(texts: list[str]) -> str | None:
    t = " ".join(texts)
    res, bus = bool(_RESIDENTIAL_Q.search(t)), bool(_BUSINESS_Q.search(t))
    return "residential" if res and not bus else "business" if bus and not res else None


_MONEY = re.compile(r"(\d{1,3}(?:[,.\s]\d{3})+|\d+(?:[.,]\d+)?)\s*(מיליון|million|millions|mill[oó]n|millones|миллион\w*|млн|ሚሊዮን)?\s*(?:de\s+)?"
                    r"(₪|ש\"ח|שקל\w*|NIS|ILS|shekel\w*|sh[ée]kel\w*|шекел\w*|ሸቀል)", re.I)
_MILLION_BEFORE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(מיליון|million|millions|mill[oó]n|millones|миллион\w*|млн|ሚሊዮን)", re.I)


def stated_price(texts: list[str]) -> int | None:
    """An amount in shekels the resident stated ("דירה ב-21 מיליון ₪", "a 3,500,000 NIS apartment"), or None."""
    t = " ".join(texts)
    m = _MONEY.search(t)
    if m:
        raw = m.group(1).strip()
        if re.fullmatch(r"\d{1,3}(?:[,.\s]\d{3})+", raw):
            n = float(re.sub(r"[,.\s]", "", raw))
        else:
            n = float(raw.replace(",", "."))
        return int(n * 1_000_000) if m.group(2) else int(n)
    m = _MILLION_BEFORE.search(t)
    return int(float(m.group(1).replace(",", ".")) * 1_000_000) if m else None


def filter_record(rec: dict, told: list[str], aliyah: tuple[date, date] | None, today: date | None = None) -> dict:
    """The record with only its applicable variants (unchanged when nothing can be decided). Records
    `_filtered` = the reasons, for the log and the QA."""
    variants = rec.get("variants") or []
    if not variants:
        return rec
    today = today or date.today()
    keep, why = [], []
    prop = asked_property(told)
    price = stated_price(told)
    capped: list[tuple[dict, str]] = []
    from .rights_records import caps
    for v in variants:
        lo, hi = aliyah_window(v)
        if aliyah and ((lo and aliyah[1] < lo) or (hi and aliyah[0] > hi)):
            why.append("aliyah date")
            continue
        end = validity_end(v)
        if end and end < today:
            why.append("expired")
            continue
        kind = property_kind(v)
        if prop and kind and kind != prop:
            why.append("property type")
            continue
        over = [text for text, cap in caps(v) if price is not None and price > cap]
        if over:
            why.append("price above the cap")
            capped.append((v, over[0]))
            continue
        keep.append(v)
    if not keep and capped:
        # the resident's stated price is above the right's cap: the direct answer is that it does not apply, and why
        return {**rec, "variants": [capped[0][0]], "_exclusion": capped[0][1], "_filtered": why}
    if len(keep) == len(variants):
        return rec
    if not keep:
        return {**rec, "variants": [], "_date_no_match": "aliyah date" in why, "_filtered": why}
    return {**rec, "variants": keep, "_filtered": why}
