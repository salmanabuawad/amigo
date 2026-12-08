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


_HE_MONTHS = ["", "בינואר", "בפברואר", "במרץ", "באפריל", "במאי", "ביוני", "ביולי", "באוגוסט", "בספטמבר", "באוקטובר",
              "בנובמבר", "בדצמבר"]
# Hebrew abbreviations a voice reads letter by letter or skips: written out (gershayim ״, two apostrophes or a quote)
_HE_ABBR = {"מ״ר": "מטר רבוע", "ש״ח": "שקלים", "ת״ז": "תעודת זהות", "בי״ס": "בית ספר", "ביה״ס": "בית הספר",
            "עו״ד": "עורך דין", "חו״ל": "חוץ לארץ", "ע״י": "על ידי", "ק״מ": "קילומטר", "ס״מ": "סנטימטר",
            "ד״ר": "דוקטור", "רו״ח": "רואה חשבון", "מע״מ": "מעמ", "ת״א": "תל אביב", "ב״ש": "באר שבע", "פ״ת": "פתח תקווה",
            "מס׳": "מספר", "וכו׳": "וכולי", "ר״ח": "ראש חודש", "יו״ר": "יושב ראש", "צה״ל": "צהל", "ש״ש": "שעות שבועיות",
            # olim terms (2026-12-04): read as words, not letter by letter
            "מלש״ב": "מיועד לשירות ביטחון", "מלש״בים": "מיועדים לשירות ביטחון", "נעל״ה": "נעלה",
            "שכ״ד": "שכר דירה", "ב״ל": "ביטוח לאומי", "קופ״ח": "קופת חולים", "משה״ב": "משרד הביטחון",
            "חו״ד": "חוות דעת", "אח״כ": "אחר כך", "בע״מ": "בעמ", "סה״כ": "סך הכול", "מס״ב": "מסב",
            "עמ׳": "עמוד", "ד׳": "דקות", "ת״ד": "תא דואר"}
_HE_ABBR_RE = re.compile("|".join(re.escape(k).replace("״", "(?:״|''|\"|”)").replace("׳", "(?:׳|'|’)")
                                  for k in sorted(_HE_ABBR, key=len, reverse=True)))
_HE_ABBR_KEY = {re.sub(r"[״׳'\"”’]", "", k): v for k, v in _HE_ABBR.items()}
_DATE = re.compile(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4}|\d{2})\b")
_RANGE = re.compile(r"\b(\d{1,4})\s*[-–]\s*(\d{1,4})\b(?![-/.]\d)")
_DECIMAL = re.compile(r"\b(\d+)\.(\d+)\b")


_HE_DAY = {"א": "ראשון", "ב": "שני", "ג": "שלישי", "ד": "רביעי", "ה": "חמישי", "ו": "שישי"}
_DAY_RANGE_HE = re.compile(r"(?<![\u0590-\u05FF])([א-ו])['׳]\s*[–\-]\s*([א-ו])['׳]")
_DAY_ONE_HE = re.compile(r"(?<=יום )([א-ו])['׳]|(?<=ימי )([א-ו])['׳]")
_TIME = re.compile(r"\b([01]?\d|2[0-3]):([0-5]\d)\b")
_CITE = re.compile(r"\s*\[\d+(?:\s*,\s*\d+)*\]")


def _time(m: re.Match) -> str:
    """10:00 -> "10", 10:30 -> "10 ושלושים" (the numbers become words afterwards)."""
    h, mi = int(m.group(1)), int(m.group(2))
    return f"{h}" if mi == 0 else (f"{h} וחצי" if mi == 30 else f"{h} ו{mi}")


_CONSTRUCT_NEXT = r"(?!\s+ה?(ספר|חולים|כנסת|משפט|אבות|תמחוי|קפה|מרקחת|דין|עלמין|מלאכה|ספרות|כלא|הארחה|מגורים|עסק)(?![\u0590-\u05FF]))"


def _hebrew(t: str) -> str:
    """Hebrew a voice reads well: dates with month names, ranges with "עד", "אחוז", decimals and abbreviations in words,
    times ("10:00" -> עשר), day ranges ("א'–ה'" -> ראשון עד חמישי), no source references ("[1]")."""
    t = _CITE.sub("", t)
    t = _DAY_RANGE_HE.sub(lambda m: f"{_HE_DAY[m.group(1)]} עד {_HE_DAY[m.group(2)]}", t)
    t = _DAY_ONE_HE.sub(lambda m: _HE_DAY[m.group(1) or m.group(2)], t)
    t = re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)\s*[–\-]\s*([01]?\d|2[0-3]):([0-5]\d)\b",
               lambda m: f"{_time(re.match(_TIME, m.group(1) + ':' + m.group(2)))} עד {_time(re.match(_TIME, m.group(3) + ':' + m.group(4)))}", t)
    t = _TIME.sub(_time, t)
    def date(m: re.Match) -> str:
        d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
        if not (1 <= d <= 31 and 1 <= mo <= 12):
            return m.group(0)
        return f"{d} {_HE_MONTHS[mo]} {('20' + y) if len(y) == 2 else y}"
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)                 # 1,500 → 1500
    t = re.sub(r"(?<![\u0590-\u05FF])([לבמשוכ])[-־](?=\d)", r"\1", t)   # ל-63 → ל63 (read "לשישים ושלוש")
    t = re.sub(r"(?<![\u0590-\u05FF])ה[-־](?=\d)", "", t)          # ה-7 (an ordinal) → 7
    t = _DATE.sub(date, t)
    t = _RANGE.sub(lambda m: f"{m.group(1)} עד {m.group(2)}", t)
    t = _DECIMAL.sub(lambda m: f"{m.group(1)} נקודה {m.group(2)}", t)
    t = re.sub(r"(\d)\s*%", r"\1 אחוז", t)
    t = _HE_ABBR_RE.sub(lambda m: _HE_ABBR_KEY.get(re.sub(r"[״׳'\"”’]", "", m.group(0)), m.group(0)), t)
    # "עולה" without vowels is read "olah" (a woman, or "rises"): an immigrant is "oleh" (עוֹלֶה); "עולה חדשה" is a
    # woman (עוֹלָה חֲדָשָׁה). Vowel marks only in what the voice says; the screen keeps the plain text.
    t = re.sub(r"(?<![\u0590-\u05FF])([והבלמשכ]{0,2})עולה(?=\s+חדשה)", r"\1עוֹלָה", t)
    t = re.sub(r"(?<![\u0590-\u05FF])([והבלמשכ]{0,2})עולה(?![\u0590-\u05FF])", r"\1עוֹלֶה", t)
    # "בית" (a home, "bayit") is read "bit": vowel marks where it stands on its own — before punctuation, the end, or a
    # definite adjective ("הבית החדש"); "בית ספר", "בית חולים" (construct, "beit") are left as they are
    t = _BAYIT.sub(lambda m: _BAYIT_FORMS.get(m.group(1), m.group(0)), t)
    return t


_BAYIT_FORMS = {"": "בַּיִת", "ב": "בַּבַּיִת", "כ": "כְּבַיִת", "ל": "לַבַּיִת", "ה": "הַבַּיִת", "מה": "מֵהַבַּיִת", "ו": "וּבַיִת",
                "וב": "וּבַבַּיִת", "בה": "בַּבַּיִת", "לה": "לַבַּיִת", "וה": "וְהַבַּיִת"}
# not before a definite construct noun: "בבית החולים", "בבית הכנסת" are "be-veit" (only "הבית החדש" is "bayit")
_BAYIT = re.compile(r"(?<![\u0590-\u05FF])(מה|וב|בה|לה|וה|[בכלהו]?)בית(?=\s*[.,!?;:)]|\s*$|\s+ה[\u05D0-\u05EA]|"
                    r"\s+של(י|ך|ו|ה|נו|כם|כן|הם|הן)(?![\u0590-\u05FF]))" + _CONSTRUCT_NEXT)


def speakable(text: str, lang: str) -> str:
    """What the voice says: no links or markup; numbers in words, phone and reference numbers digit by digit."""
    t = _CITE.sub("", _URL.sub(" ", text or ""))
    if lang == "he":
        t = _hebrew(t)
    t = _MARKUP.sub(" ", t)

    def num(m: re.Match) -> str:
        raw = m.group(0)
        digits = re.sub(r"\D", "", raw)
        if raw != digits or len(digits) > 6 or (len(digits) > 1 and digits.startswith("0")):
            return " ".join(_ONES[lang][int(d)] for d in digits)  # 09-8603106, 2026/1234: one digit at a time
        return _words(int(digits), lang)

    t = _DIGITS.sub(lambda m: f" {num(m)} ", t)
    t = re.sub(r"(?<![\u0590-\u05FF])([לבמשוכ]) (?=[\u0590-\u05FF])", r"\1", t) if lang == "he" else t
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
