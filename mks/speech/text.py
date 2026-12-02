"""What a voice says: no links or markup, numbers in words (no voice model here reads digits), and which language's
voice says a reply."""
from __future__ import annotations

import re

_URL = re.compile(r"https?://\S+|www\.\S+")
_MARKUP = re.compile(r"[*_#`>|\[\]{}]|[\U0001F000-\U0001FAFF☀-➿️]")
_DIGITS = re.compile(r"\d+(?:[-/.\s]\d+)*")
_SENTENCE = re.compile(r"(?<=[.!?።\n])\s+")
_MAX_CHARS = 1500  # a voice reply is a few sentences: the full text is in the message above it

_ONES = {
    "he": "אפס אחת שתיים שלוש ארבע חמש שש שבע שמונה תשע".split(),
    "en": "zero one two three four five six seven eight nine".split(),
    "fr": "zéro un deux trois quatre cinq six sept huit neuf".split(),
    "am": "ዜሮ አንድ ሁለት ሶስት አራት አምስት ስድስት ሰባት ስምንት ዘጠኝ".split(),
    "es": "cero uno dos tres cuatro cinco seis siete ocho nueve".split(),
    "ru": "ноль один два три четыре пять шесть семь восемь девять".split(),
}


def _words(n: int, lang: str) -> str:
    """A cardinal number in words (0..999,999): MMS voices read letters only, a digit would be silent."""
    o = _ONES[lang]
    if lang == "he":
        teens = "עשר אחת-עשרה שתים-עשרה שלוש-עשרה ארבע-עשרה חמש-עשרה שש-עשרה שבע-עשרה שמונה-עשרה תשע-עשרה".split()
        tens = ["", "", "עשרים", "שלושים", "ארבעים", "חמישים", "שישים", "שבעים", "שמונים", "תשעים"]
        hundreds = ["", "מאה", "מאתיים"] + [f"{o[i]} מאות" for i in range(3, 10)]
        thousands = ["", "אלף", "אלפיים"] + [f"{w}ת אלפים" for w in
                                            ("שלוש", "ארבע", "חמש", "שש", "שבע", "שמונ", "תשע")] + ["עשרת אלפים"]
        parts = []
        if n >= 1000:
            parts.append(thousands[n // 1000] if n // 1000 <= 10 else f"{_words(n // 1000, lang)} אלף")
            n %= 1000
        if n >= 100:
            parts.append(hundreds[n // 100])
            n %= 100
        if n >= 20:
            parts.append(tens[n // 10] + (f" ו{o[n % 10]}" if n % 10 else ""))
        elif n >= 10:
            parts.append(teens[n - 10].replace("-", " "))
        elif n or not parts:
            parts.append(o[n])
        if len(parts) > 1 and " ו" not in parts[-1]:
            parts[-1] = "ו" + parts[-1]
        return " ".join(parts)
    if lang == "es":
        if n >= 1000:
            th = "mil" if n // 1000 == 1 else f"{_words(n // 1000, lang)} mil"
            return th + (f" {_words(n % 1000, lang)}" if n % 1000 else "")
        if n >= 100:
            if n == 100:
                return "cien"
            h = {1: "ciento", 5: "quinientos", 7: "setecientos", 9: "novecientos"}.get(n // 100, f"{o[n // 100]}cientos")
            return h + (f" {_words(n % 100, lang)}" if n % 100 else "")
        if n >= 30:
            tens = ["", "", "", "treinta", "cuarenta", "cincuenta", "sesenta", "setenta", "ochenta", "noventa"]
            return tens[n // 10] + (f" y {o[n % 10]}" if n % 10 else "")
        if n >= 10:
            return ("diez once doce trece catorce quince dieciséis diecisiete dieciocho diecinueve veinte veintiuno "
                    "veintidós veintitrés veinticuatro veinticinco veintiséis veintisiete veintiocho veintinueve").split()[n - 10]
        return o[n]
    if lang == "ru":
        if n >= 1000:
            k, rest = n // 1000, n % 1000
            last2, last = k % 100, k % 10
            word = "тысяч" if 11 <= last2 <= 14 else {1: "тысяча", 2: "тысячи", 3: "тысячи", 4: "тысячи"}.get(last, "тысяч")
            head = _words(k, lang)
            head = head[:-len("один")] + "одна" if head.endswith("один") else head[:-len("два")] + "две" if head.endswith("два") else head
            return f"{head} {word}" + (f" {_words(rest, lang)}" if rest else "")
        if n >= 100:
            h = ["", "сто", "двести", "триста", "четыреста", "пятьсот", "шестьсот", "семьсот", "восемьсот", "девятьсот"][n // 100]
            return h + (f" {_words(n % 100, lang)}" if n % 100 else "")
        if n >= 20:
            tens = ["", "", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят", "семьдесят", "восемьдесят", "девяносто"]
            return tens[n // 10] + (f" {o[n % 10]}" if n % 10 else "")
        if n >= 10:
            return ("десять одиннадцать двенадцать тринадцать четырнадцать пятнадцать шестнадцать семнадцать "
                    "восемнадцать девятнадцать").split()[n - 10]
        return o[n]
    if lang == "en":
        teens = "ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
        tens = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
        if n >= 1000:
            return f"{_words(n // 1000, lang)} thousand" + (f" {_words(n % 1000, lang)}" if n % 1000 else "")
        if n >= 100:
            return f"{o[n // 100]} hundred" + (f" {_words(n % 100, lang)}" if n % 100 else "")
        if n >= 20:
            return tens[n // 10] + (f" {o[n % 10]}" if n % 10 else "")
        return teens[n - 10] if n >= 10 else o[n]
    if lang == "fr":
        teens = "dix onze douze treize quatorze quinze seize dix-sept dix-huit dix-neuf".split()
        tens = ["", "", "vingt", "trente", "quarante", "cinquante", "soixante"]
        if n >= 1000:
            head = "mille" if n // 1000 == 1 else f"{_words(n // 1000, lang)} mille"
            return head + (f" {_words(n % 1000, lang)}" if n % 1000 else "")
        if n >= 100:
            head = "cent" if n // 100 == 1 else f"{o[n // 100]} cent"
            return head + (f" {_words(n % 100, lang)}" if n % 100 else ("s" if n // 100 > 1 else ""))
        if n >= 80:
            return "quatre-vingt" + (f"-{_words(n - 80, lang)}" if n > 80 else "s")
        if n >= 60:
            rest = n - 60
            return "soixante" + (" et " + _words(rest, lang) if rest in (1, 11) else f"-{_words(rest, lang)}" if rest else "")
        if n >= 20:
            u = n % 10
            return tens[n // 10] + (" et un" if u == 1 else f"-{o[u]}" if u else "")
        return teens[n - 10] if n >= 10 else o[n]
    # Amharic
    tens = ["", "አስር", "ሃያ", "ሰላሳ", "አርባ", "ሃምሳ", "ስልሳ", "ሰባ", "ሰማንያ", "ዘጠና"]
    if n >= 1000:
        return f"{_words(n // 1000, lang)} ሺህ" + (f" {_words(n % 1000, lang)}" if n % 1000 else "")
    if n >= 100:
        return f"{o[n // 100]} መቶ" + (f" {_words(n % 100, lang)}" if n % 100 else "")
    if n >= 10:
        return tens[n // 10] + (f" {o[n % 10]}" if n % 10 else "")
    return o[n]


def speakable(text: str, lang: str) -> str:
    """What the voice says: no links or markup; numbers in words, phone and reference numbers digit by digit."""
    t = _MARKUP.sub(" ", _URL.sub(" ", text or ""))

    def num(m: re.Match) -> str:
        raw = m.group(0)
        digits = re.sub(r"\D", "", raw)
        if raw != digits or len(digits) > 6 or (len(digits) > 1 and digits.startswith("0")):
            return " ".join(_ONES[lang][int(d)] for d in digits)  # 09-8603106, 2026/1234: one digit at a time
        return _words(int(digits), lang)

    t = _DIGITS.sub(lambda m: f" {num(m)} ", t)
    return " ".join(t.split())[:_MAX_CHARS]


def voice_language(text: str, spoken: str | None) -> str | None:
    """The language of a reply's voice: its script, and for Latin text the language the resident spoke."""
    if re.search(r"[ሀ-፿]", text or ""):
        return "am"
    if re.search(r"[֐-׿]", text or ""):
        return "he"
    if re.search(r"[A-Za-z]", text or ""):
        return spoken if spoken in ("en", "fr") else "en"
    return None


def sentences(text: str) -> list[str]:
    """The spoken text in sentences (a long reply is synthesized one sentence at a time)."""
    return [s for s in _SENTENCE.split(text) if s.strip()]
