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
    """A cardinal number in words (0..999,999,999): MMS voices read letters only, a digit would be silent."""
    o = _ONES[lang]
    if lang == "he":
        return _he_words(n)
    if n >= 1_000_000:
        m, rest = n // 1_000_000, n % 1_000_000
        head = {"en": f"{_words(m, lang)} million",
                "fr": "un million" if m == 1 else f"{_words(m, lang)} millions",
                "es": "un millón" if m == 1 else f"{_words(m, lang)} millones",
                "ru": f"{_words(m, lang)} {_ru_plural(m, 'миллион', 'миллиона', 'миллионов')}",
                "am": f"{_words(m, lang)} ሚሊዮን"}[lang]
        return head + (f" {_words(rest, lang)}" if rest else "")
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
    if 11 <= n <= 19:
        return f"አስራ {o[n % 10]}"                     # 15 = አስራ አምስት (not አስር አምስት)
    if n >= 10:
        return tens[n // 10] + (f" {o[n % 10]}" if n % 10 else "")
    return o[n]


_HE_M_ONES = "אפס אחד שניים שלושה ארבעה חמישה שישה שבעה שמונה תשעה".split()
_HE_F_TEENS = "עשר אחת-עשרה שתים-עשרה שלוש-עשרה ארבע-עשרה חמש-עשרה שש-עשרה שבע-עשרה שמונה-עשרה תשע-עשרה".split()
_HE_M_TEENS = "עשרה אחד-עשר שנים-עשר שלושה-עשר ארבעה-עשר חמישה-עשר שישה-עשר שבעה-עשר שמונה-עשר תשעה-עשר".split()


def _he_words(n: int, masc: bool = False) -> str:
    """A Hebrew cardinal: feminine (the counting form) or masculine (before a masculine noun: "שישה חודשים",
    "שמונים ואחד אחוז", a day of the month "עשרה בינואר"). Thousands and millions are counted in the masculine."""
    o = _HE_M_ONES if masc else _ONES["he"]
    teens = _HE_M_TEENS if masc else _HE_F_TEENS
    tens = ["", "", "עשרים", "שלושים", "ארבעים", "חמישים", "שישים", "שבעים", "שמונים", "תשעים"]
    hundreds = ["", "מאה", "מאתיים"] + [f"{_ONES['he'][i]} מאות" for i in range(3, 10)]
    thousands = ["", "אלף", "אלפיים"] + [f"{w}ת אלפים" for w in
                                        ("שלוש", "ארבע", "חמש", "שש", "שבע", "שמונ", "תשע")] + ["עשרת אלפים"]
    parts = []
    if n >= 1_000_000:
        m = n // 1_000_000
        parts.append("מיליון" if m == 1 else "שני מיליון" if m == 2 else f"{_he_words(m, True)} מיליון")
        n %= 1_000_000
    if n >= 1000:
        k = n // 1000
        parts.append(thousands[k] if k <= 10 else f"{_he_words(k, True)} אלף")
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


def _ru_plural(n: int, one: str, few: str, many: str) -> str:
    n100, n10 = n % 100, n % 10
    return many if 11 <= n100 <= 14 else one if n10 == 1 else few if 2 <= n10 <= 4 else many


# ------------------------------------------------------------------ dates, amounts and times in en / fr / es / ru / am
_MONTH_NAMES = {
    "en": "January February March April May June July August September October November December".split(),
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(),
    "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(),
    "ru": "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split(),
    "am": "ጃንዋሪ ፌብሩዋሪ ማርች ኤፕሪል ሜይ ጁን ጁላይ ኦገስት ሴፕቴምበር ኦክቶበር ኖቬምበር ዲሴምበር".split(),
}
_EN_ORD = ("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth "
           "fifteenth sixteenth seventeenth eighteenth nineteenth twentieth").split()
_RU_ORD_N = ("первое второе третье четвёртое пятое шестое седьмое восьмое девятое десятое одиннадцатое двенадцатое "
             "тринадцатое четырнадцатое пятнадцатое шестнадцатое семнадцатое восемнадцатое девятнадцатое").split()
_RU_ORD_G = ("первого второго третьего четвёртого пятого шестого седьмого восьмого девятого десятого одиннадцатого "
             "двенадцатого тринадцатого четырнадцатого пятнадцатого шестнадцатого семнадцатого восемнадцатого "
             "девятнадцатого").split()
_RU_TENS_ORD = {2: ("двадцатое", "двадцатого"), 3: ("тридцатое", "тридцатого"), 4: ("сороковое", "сорокового"),
                5: ("пятидесятое", "пятидесятого"), 6: ("шестидесятое", "шестидесятого"),
                7: ("семидесятое", "семидесятого"), 8: ("восьмидесятое", "восьмидесятого"),
                9: ("девяностое", "девяностого")}


def _en_ordinal(n: int) -> str:
    if n <= 20:
        return _EN_ORD[n - 1]
    tens = {2: "twenty", 3: "thirty"}[n // 10]
    return f"{tens}-{_EN_ORD[n % 10 - 1]}" if n % 10 else tens[:-1] + "ieth"


def _ru_ordinal(n: int, genitive: bool) -> str:
    """1..99 as a Russian ordinal: neuter nominative (a day: "первое") or genitive (a year's end: "четвёртого")."""
    k = 1 if genitive else 0
    if n < 20:
        return (_RU_ORD_G if genitive else _RU_ORD_N)[n - 1]
    if n % 10 == 0:
        return _RU_TENS_ORD[n // 10][k]
    return f"{_words(n // 10 * 10, 'ru')} {(_RU_ORD_G if genitive else _RU_ORD_N)[n % 10 - 1]}"


def _ru_year(y: int) -> str:
    """2024 → "две тысячи двадцать четвёртого года"."""
    last = y % 100
    if last == 0:
        head = {2000: "двухтысячного", 1900: "тысяча девятисотого"}.get(y)
        return f"{head or _words(y, 'ru')} года"
    return f"{_words(y - last, 'ru').removeprefix('одна ')} {_ru_ordinal(last, True)} года"


def _ru_year_word(y: int, case: str) -> str:
    """A year before "год / года / году": "две тысячи двадцать шестой год", "в … шестом году"."""
    g = _ru_year(y)[:-len(" года")]
    last = g.split()[-1]
    if case == "года":
        return g
    if case == "году":
        new = last[:-3] + "ем" if last.endswith("его") else last[:-3] + "ом"
    else:
        new = (last[:-3] + "ий" if last.endswith("его")
               else last[:-3] + "ой" if re.search(r"(втор|шест|седьм|восьм|сороков)ого$", last) else last[:-3] + "ый")
    return g[:-len(last)] + new


_RU_GEN_ONES = "ноля одного двух трёх четырёх пяти шести семи восьми девяти".split()
_RU_GEN_TEENS = ("десяти одиннадцати двенадцати тринадцати четырнадцати пятнадцати шестнадцати семнадцати "
                 "восемнадцати девятнадцати").split()
_RU_GEN_TENS = {2: "двадцати", 3: "тридцати", 4: "сорока", 5: "пятидесяти"}
_RU_GEN_BEFORE = re.compile(r"(?:^|\s)(?:[сС]|[дД]о|[оО]т|[пП]осле|[нН]ачиная с)\s*$")


def _ru_gen(n: int) -> str:
    """0..59 in the genitive ("с восьми тридцати до тринадцати")."""
    if n < 10:
        return _RU_GEN_ONES[n]
    if n < 20:
        return _RU_GEN_TEENS[n - 10]
    return _RU_GEN_TENS[n // 10] + (f" {_RU_GEN_ONES[n % 10]}" if n % 10 else "")


def _date_words(d: int, mo: int, y: int, lang: str, genitive: bool = False) -> str:
    month = _MONTH_NAMES[lang][mo - 1]
    if lang == "en":
        return f"{month} {_en_ordinal(d)}, {_words(y, lang)}"
    if lang == "fr":
        return f"{'premier' if d == 1 else _words(d, lang)} {month} {_words(y, lang)}"
    if lang == "es":
        return f"{_words(d, lang)} de {month} de {_words(y, lang)}"
    if lang == "ru":
        return f"{_ru_ordinal(d, genitive)} {month} {_ru_year(y)}"
    return f"{month} {_words(d, lang)} ቀን {_words(y, lang)}"


_GROUP_SEP = {"en": ",", "am": ",", "fr": r"[   ]", "ru": r"[   ]", "es": r"\."}
_DEC_SEP = {"en": r"\.", "am": r"\.", "fr": ",", "ru": ",", "es": ","}
_CURRENCY = r"₪|NIS\b|ILS\b|ש[״\"”']{1,2}ח|shekels?\b|шекел\w*|séquel\w*|shéquel\w*|siclos?\b|ሼቀል|ሰቅል"
_PERCENT_SAID = {"en": "percent", "fr": "pour cent", "es": "por ciento", "am": "በመቶ"}
_POINT = {"en": "point", "fr": "virgule", "es": "coma", "ru": "запятая", "am": "ነጥብ"}
_HALF = {"en": "and a half", "fr": "et demi", "es": "y medio", "ru": "с половиной", "am": "ተኩል"}


def _shekels(n: int, lang: str) -> str:
    if lang == "ru":
        return _ru_plural(n, "шекель", "шекеля", "шекелей")
    return {"en": "shekel" if n == 1 else "shekels", "fr": "shekel" if n == 1 else "shekels",
            "es": "séquel" if n == 1 else "séqueles", "am": "ሼቀል"}[lang]


def _numbers_said(t: str, lang: str) -> str:
    """Dates, amounts, percentages and clock times as the voice of `lang` says them (other numbers: the general
    pass in speakable — phone numbers digit by digit, counts in words)."""
    def date(m: re.Match) -> str:
        d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
        if not (1 <= d <= 31 and 1 <= mo <= 12):
            return m.group(0)
        gen = lang == "ru" and bool(_RU_GEN_BEFORE.search(m.string[:m.start()]))
        return _date_words(d, mo, int(("20" + y) if len(y) == 2 else y), lang, gen)
    t = re.sub(r"(?<![\d.])(\d{1,2})[./](\d{1,2})[./](\d{4}|\d{2})(?!\d|\.\d)", date, t)
    if lang == "ru":
        t = re.sub(r"(?<![\d.,])(1[89]\d\d|20\d\d)\s+(году|года|год)\b",
                   lambda m: f"{_ru_year_word(int(m.group(1)), m.group(2))} {m.group(2)}", t)
    if lang in ("en", "am"):
        t = re.sub(r"(?<![\d.])(\d{4})-(\d{2})-(\d{2})(?!\d)", lambda m: date(re.match(
            r"(\d+)\.(\d+)\.(\d+)", f"{m.group(3)}.{m.group(2)}.{m.group(1)}")), t)

    # a clock time ("8:30", "8 h 30") and a range of them
    def clock(h: int, mi: int, gen: bool = False) -> str:
        if lang == "en":
            h12, pm = (h - 12, " p.m.") if h > 12 else (h, "")
            return _words(h12, lang) + ("" if mi == 0 and pm else " o'clock" if mi == 0
                                        else f" oh {_words(mi, lang)}" if mi < 10 else f" {_words(mi, lang)}") + pm
        if lang == "fr":
            return ("une heure" if h == 1 else f"{_words(h, lang)} heures") + (f" {_words(mi, lang)}" if mi else "")
        if lang == "es":
            return ("la una" if h == 1 else f"las {_words(h, lang)}") + (" y media" if mi == 30 else f" y {_words(mi, lang)}" if mi else "")
        if lang == "ru":
            if gen:
                return _ru_gen(h) + (f" {_ru_gen(mi)}" if mi else "")
            return _words(h, lang) + (f" {_words(mi, lang)}" if mi else f" {_ru_plural(h, 'час', 'часа', 'часов')}")
        return _words(h, lang) + (f" ከ{_words(mi, lang)}" if mi else "")
    tm = r"\b([01]?\d|2[0-3])(?::|\s?h\s?)([0-5]\d)\b"
    to = {"en": "to", "fr": "à", "es": "a", "ru": "до", "am": "እስከ"}[lang]
    def span(m: re.Match) -> str:
        ru = lang == "ru"
        lead = "с " if ru and not re.search(r"(?:^|\s)(?:[сС]|[оО]т)\s*$", m.string[:m.start()]) else ""
        return (f"{lead}{clock(int(m.group(1)), int(m.group(2)), ru)} {to} "
                f"{clock(int(m.group(3)), int(m.group(4)), ru)}")
    t = re.sub(tm + r"\s*[–\-]\s*" + tm, span, t)
    t = re.sub(tm, lambda m: clock(int(m.group(1)), int(m.group(2)),
                                   lang == "ru" and bool(_RU_GEN_BEFORE.search(m.string[:m.start()]))), t)

    # amounts: a number with thousands separators and/or decimals, then shekels or a percent sign
    sep, dec = _GROUP_SEP[lang], _DEC_SEP[lang]
    num = rf"(?<![\d.,])([1-9]\d{{0,2}}(?:{sep}\d{{3}})+|\d+)(?:{dec}(\d{{1,2}}))?(?![\d])"

    def amount(m: re.Match) -> str:
        whole = int(re.sub(r"\D", "", m.group(1)))
        frac, unit = m.group(2), m.group(3) or ""
        if not unit and not frac and m.group(1).isdigit():
            return m.group(0)                          # a plain number: the general pass (phone numbers digit by digit)
        if unit and re.match(_CURRENCY, unit, re.I):
            said = f"{_words(whole, lang)} {_shekels(whole, lang)}"
            if frac and int(frac):
                ag = int(frac) * (10 if len(frac) == 1 else 1)
                said += {"en": " and ", "fr": " et ", "es": " con ", "ru": " ", "am": " ከ"}[lang] + f"{_words(ag, lang)} " + {"ru": "агорот", "am": "አጎሮት"}.get(lang, "agorot")
            return said
        if frac:
            if frac.rstrip("0") == "5":
                n = "" if whole == 0 else _words(whole, lang)
                head = ({"en": "half a", "fr": "un demi", "es": "medio", "ru": "половина", "am": "ግማሽ"}[lang]
                        if whole == 0 else f"{n} {_HALF[lang]}")
            else:
                head = f"{_words(whole, lang)} {_POINT[lang]} " + " ".join(_ONES[lang][int(c)] for c in frac)
        else:
            head = _words(whole, lang)
        if unit == "%":
            if lang == "ru":
                return f"{head} " + ("процента" if frac else _ru_plural(whole, "процент", "процента", "процентов"))
            return f"{head} {_PERCENT_SAID[lang]}"
        return head + (f" {unit}" if unit else "")
    def sqm(m: re.Match) -> str:
        n = int(re.sub(r"\D", "", m.group(1)))
        unit = {"en": "square metres" if n != 1 else "square metre", "fr": "mètres carrés",
                "es": "metros cuadrados", "am": "ካሬ ሜትር",
                "ru": _ru_plural(n, "квадратный метр", "квадратных метра", "квадратных метров")}[lang]
        return f"{_words(n, lang)} {unit}"
    t = re.sub(rf"(?<![\d.,])([1-9]\d{{0,2}}(?:{sep}\d{{3}})+|\d+)\s*(?:m²|м²|m2\b|sq\.?\s?m\b|кв\.\s?м\b|ካሬ ሜትር)",
               sqm, t)
    t = re.sub(rf"(?:₪|NIS)\s*{num}", lambda m: f"{m.group(0)[m.start(1) - m.start(0):]} ₪", t)   # ₪500 → 500 ₪
    t = re.sub(num + rf"(?:\s*(%|{_CURRENCY}))?", amount, t, flags=re.I)
    return t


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
            "עמ׳": "עמוד", "ת״ד": "תא דואר",
            # 2026-12-08 (owner: "דוא״ל is not pronounced right")
            "דוא״ל": "דואר אלקטרוני", "רח׳": "רחוב", "שד׳": "שדרות", "מתנ״ס": "מתנס", "טל׳": "טלפון"}
_HE_ABBR_RE = re.compile("|".join(re.escape(k).replace("״", "(?:״|''|\"|”)").replace("׳", "(?:׳|'|’)")
                                  for k in sorted(_HE_ABBR, key=len, reverse=True)))
_HE_ABBR_KEY = {re.sub(r"[״׳'\"”’]", "", k): v for k, v in _HE_ABBR.items()}
_DATE = re.compile(r"(?<![\d.])(\d{1,2})[./](\d{1,2})[./](\d{4}|\d{2})(?!\d|\.\d)")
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


# Spoken contact details (owner 2026-12-08: "e-mail and reception hours are not pronounced right"): an e-mail address
# is not read letter by letter (it is on the screen); a star code ("*8583", "2994*") is "star" and its digits one by
# one; "24/7" is said in words.
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_EMAIL_SAID = {"he": "(הכתובת מופיעה על המסך)", "en": "(the address is on the screen)", "fr": "(l'adresse est à l'écran)",
               "es": "(la dirección está en la pantalla)", "ru": "(адрес на экране)", "am": "(አድራሻው በማያ ገጹ ላይ ነው)"}
_STAR = re.compile(r"\*\s*(\d{3,5})\b|\b(\d{3,5})\s*\*")
_STAR_SAID = {"he": "כוכבית", "en": "star", "fr": "étoile", "es": "asterisco", "ru": "звёздочка", "am": "ኮከብ"}
_ALWAYS = re.compile(r"\b24\s*/\s*7\b")
_ALWAYS_SAID = {"he": "עשרים וארבע שעות ביממה, שבעה ימים בשבוע", "en": "twenty-four hours a day, seven days a week",
                "fr": "vingt-quatre heures sur vingt-quatre, sept jours sur sept", "es": "las veinticuatro horas, los siete días",
                "ru": "круглосуточно, без выходных", "am": "በቀን ሃያ አራት ሰዓት፣ በሳምንት ሰባት ቀን"}
# Hebrew day letters: a list ("א',ב',ד',ה'") or one day before hours or "סגור" ("ד' 16:30", "ג' סגור") are day names
_DAY_LIST_HE = re.compile(r"(?<![\u0590-\u05FF\d])([א-ו])['׳](?:\s*,\s*([א-ו])['׳])+")
_DAY_BEFORE_HE = re.compile(r"(?<![\u0590-\u05FF\d])(?<!\d\s)([א-ו])['׳](?=\s*(?:\d|סגור|,|;|\)|$))")


def _day_list(m: re.Match) -> str:
    names = [_HE_DAY[x] for x in re.findall(r"([א-ו])['׳]", m.group(0))]
    return ", ".join(names[:-1]) + " ו" + names[-1]


_CONSTRUCT_NEXT = r"(?!\s+ה?(ספר|חולים|כנסת|משפט|אבות|תמחוי|קפה|מרקחת|דין|עלמין|מלאכה|ספרות|כלא|הארחה|מגורים|עסק)(?![\u0590-\u05FF]))"


# masculine nouns counted after a number: the number is said in the masculine ("שישה חודשים", "חמישה עשר תחומים")
_HE_MASC = (r"אחוז(?:ים)?|מטר(?:ים)?|קילומטר(?:ים)?|סנטימטר(?:ים)?|חודש(?:ים)?|ימים|יום|שקל(?:ים)?|דולר(?:ים)?|אירו|"
            r"תחומים|ילדים|אנשים|הורים|נכדים|בנים|שבועות|תשלומים|מקרים|מוקדים|סניפים|גנים|שלבים|מסמכים|טפסים|"
            r"מקומות|חדרים|שירותים|מענקים|זוגות|"
            r"ב(?:ינואר|פברואר|מרץ|מרס|אפריל|מאי|יוני|יולי|אוגוסט|ספטמבר|אוקטובר|נובמבר|דצמבר)")   # a day of the month
_HE_DUAL = {"חודשים": "חודשיים", "ימים": "יומיים", "שנים": "שנתיים", "שבועות": "שבועיים", "שעות": "שעתיים"}
_HE_COUNTED = re.compile(r"(?<![\d.:/])(\d+)(?:\.(\d+))?(?![\d.:/])(\s+)(ה?)(" + _HE_MASC + r"|שנים|שעות|" +
                         r"[\u05D0-\u05EA]+)(?![\u0590-\u05FF])")


def _he_counted(t: str) -> str:
    """A number before a noun: masculine before a masculine noun, the dual form for two of a period ("2 חודשים" →
    "חודשיים"), "וחצי" for .5 ("0.5 אחוז" → "חצי אחוז")."""
    def say(m: re.Match) -> str:
        whole, frac, sp, the, noun = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
        masc = re.fullmatch(_HE_MASC, noun) is not None
        if len(whole) > 9 or (len(whole) > 1 and whole.startswith("0")):
            return m.group(0)
        n = int(whole)
        if frac is None and n == 2 and not the and noun in _HE_DUAL:
            return _HE_DUAL[noun]
        if frac is not None:
            if noun in ("שקלים", "שקל") and len(frac) == 2:      # 2,145.50 ₪: shekels and agorot
                ag = int(frac)
                return (f"{_he_words(n, True)}{sp}שקלים" + (f" ו{_he_words(ag)} אגורות" if ag else ""))
            if frac.rstrip("0") != "5":
                return m.group(0)                      # other decimals: "נקודה" in the general pass
            head = "חצי" if n == 0 else f"{_he_words(n, masc)} וחצי"
            return f"{head}{sp}{the}{noun}"
        if not masc:
            return m.group(0)
        if n == 2 and not noun.startswith("ב"):
            return f"שני{sp}{the}{noun}"               # "שני ילדים" (construct), not "שניים ילדים"
        return f"{_he_words(n, True)}{sp}{the}{noun}"
    return _HE_COUNTED.sub(say, t)


def _hebrew(t: str) -> str:
    """Hebrew a voice reads well: dates with month names, ranges with "עד", "אחוז", decimals and abbreviations in words,
    times ("10:00" -> עשר), day ranges ("א'–ה'" -> ראשון עד חמישי), no source references ("[1]")."""
    t = _CITE.sub("", t)
    t = _DAY_RANGE_HE.sub(lambda m: f"{_HE_DAY[m.group(1)]} עד {_HE_DAY[m.group(2)]}", t)
    t = _DAY_LIST_HE.sub(_day_list, t)
    t = _DAY_ONE_HE.sub(lambda m: _HE_DAY[m.group(1) or m.group(2)], t)
    t = re.sub(r"(\d)\s*ד['׳](?![\u0590-\u05FF])", r"\1 דקות", t)       # "10 ד'" = minutes
    t = _DAY_BEFORE_HE.sub(lambda m: "יום " + _HE_DAY[m.group(1)], t)
    # "בין השעות 8:30-13:00" is "between … and …" ("ל"), otherwise a range is "… עד …"
    t = re.sub(r"(בין(?:\s+השעות)?\s+)?\b([01]?\d|2[0-3]):([0-5]\d)\s*[–\-]\s*([01]?\d|2[0-3]):([0-5]\d)\b",
               lambda m: f"{m.group(1) or ''}{_time(re.match(_TIME, m.group(2) + ':' + m.group(3)))} "
                         f"{'ל' if m.group(1) else 'עד '}{_time(re.match(_TIME, m.group(4) + ':' + m.group(5)))}", t)
    t = _TIME.sub(_time, t)
    def date(m: re.Match) -> str:
        d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
        if not (1 <= d <= 31 and 1 <= mo <= 12):
            return m.group(0)
        return f"{_he_words(d, True)} {_HE_MONTHS[mo]} {_he_words(int(('20' + y) if len(y) == 2 else y))}"
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)                 # 1,500 → 1500
    t = re.sub(r"₪\s*(\d+(?:\.\d+)?)", r"\1 ₪", t)                 # ₪500 → 500 ₪
    t = re.sub(r"(?<![\u0590-\u05FF])([לבמשוכ])[-־](?=\d)", r"\1", t)   # ל-63 → ל63 (read "לשישים ושלוש")
    t = re.sub(r"(?<![\u0590-\u05FF])ה[-־](?=\d)", "", t)          # ה-7 (an ordinal) → 7
    t = _DATE.sub(date, t)
    t = _RANGE.sub(lambda m: f"{m.group(1)} עד {m.group(2)}", t)
    t = re.sub(r"(\d)\s*(?:₪|ש[״\"”']{1,2}ח|שקלים חדשים)(?![\u0590-\u05FF])", r"\1 שקלים", t)
    t = re.sub(r"(\d)\s*%", r"\1 אחוז", t)
    t = _HE_ABBR_RE.sub(lambda m: _HE_ABBR_KEY.get(re.sub(r"[״׳'\"”’]", "", m.group(0)), m.group(0)), t)
    t = _he_counted(t)
    t = _DECIMAL.sub(lambda m: f"{m.group(1)} נקודה {m.group(2)}", t)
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
    t = re.sub(r"(דוא[״\"”']{1,2}ל|e-?mail|courriel|correo(?: electrónico)?|почт\w*)\s*:\s*(?=[\w.+-]+@)", r"\1 ", t, flags=re.I)
    t = _EMAIL.sub(_EMAIL_SAID.get(lang, _EMAIL_SAID["en"]), t)
    t = _ALWAYS.sub(_ALWAYS_SAID.get(lang, _ALWAYS_SAID["en"]), t)
    if lang in _ONES:
        t = _STAR.sub(lambda m: f"{_STAR_SAID.get(lang, 'star')} " + " ".join(_ONES[lang][int(d)] for d in (m.group(1) or m.group(2))), t)
    t = re.sub(r"\+\s*(?=\d)|(?<=\d)\s*\+", " ", t)                        # "972-3-5117115+": the plus is not read
    if lang == "he":
        t = _hebrew(t)
    elif lang in _MONTH_NAMES:
        t = _numbers_said(t, lang)
    if lang != "he" and lang in _ONES and re.search(r"[\u05D0-\u05EA]", t):
        # another language's voice cannot read Hebrew: a Hebrew name with its reading in brackets is said by its
        # reading ("יואל סולומון 4 (Yoel Solomon 4)" → "Yoel Solomon 4"); other Hebrew words are left out
        t = re.sub(r"[\u05D0-\u05EA][\u05D0-\u05EA\d\s,.\"'׳״\-]*\(([^()\u05D0-\u05EA]+)\)", r"\1", t)
        t = re.sub(r"[\u05D0-\u05EA][\u05D0-\u05EA\"'׳״\-]*", "", t)
        t = re.sub(r"\s+(?=[,.;:])", "", re.sub(r"\(\s*\)", "", t))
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
