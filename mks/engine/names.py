"""Official names in the records (Hebrew) -> how an answer names them in each resident language.

The model translates the Hebrew records itself; without this list it guesses official names (it rendered
"הביטוח הלאומי" as "Leumit Navi", which is a health fund). Only the names that occur in the records sent with a
question go into the prompt. The Hebrew name in parentheses is what residents hear and see on signs and forms.
"""
from __future__ import annotations

import re

# Hebrew pattern -> {language: rendering}
NAMES: list[tuple[str, dict[str, str]]] = [
    (r"ביטוח לאומי|הביטוח הלאומי|לביטוח הלאומי", {
        "en": "National Insurance Institute (Bituach Leumi)", "fr": "Institut national d'assurance (Bitouah Leumi)",
        "es": "Instituto Nacional de Seguros (Bituaj Leumí)", "ru": "Служба национального страхования (Битуах Леуми)",
        "am": "ብሔራዊ መድን ተቋም (ቢቱዋህ ሌኡሚ)"}),
    (r"משרד העלייה והקליטה|משרד העליה והקליטה", {
        "en": "Ministry of Aliyah and Integration", "fr": "Ministère de l'Alya et de l'Intégration",
        "es": "Ministerio de Aliá e Integración", "ru": "Министерство алии и интеграции",
        "am": "የአሊያ እና ውህደት ሚኒስቴር"}),
    (r"קופת חולים|קופות החולים|קופות חולים", {
        "en": "health fund (kupat holim)", "fr": "caisse maladie (koupat holim)", "es": "caja de salud (kupat jolim)",
        "ru": "больничная касса (купат холим)", "am": "የጤና ፈንድ (ኩፓት ሖሊም)"}),
    (r"ארנונה", {
        "en": "arnona (municipal property tax)", "fr": "arnona (taxe d'habitation municipale)",
        "es": "arnona (impuesto municipal)", "ru": "арнона (муниципальный налог)", "am": "አርኖና (የማዘጋጃ ቤት ግብር)"}),
    (r"סל קליטה|סל הקליטה", {
        "en": "absorption basket (sal klita)", "fr": "panier d'intégration (sal klita)",
        "es": "canasta de absorción (sal klitá)", "ru": "корзина абсорбции (сал клита)", "am": "የመቀበያ ድጋፍ (ሳል ክሊታ)"}),
    (r"משרד התחבורה", {
        "en": "Ministry of Transport", "fr": "Ministère des Transports", "es": "Ministerio de Transporte",
        "ru": "Министерство транспорта", "am": "የትራንስፖርት ሚኒስቴር"}),
    (r"רשות המסים|מס הכנסה", {
        "en": "Israel Tax Authority (income tax)", "fr": "Autorité fiscale (impôt sur le revenu)",
        "es": "Autoridad Tributaria (impuesto sobre la renta)", "ru": "Налоговое управление (подоходный налог)",
        "am": "የግብር ባለስልጣን (የገቢ ግብር)"}),
    (r"רשות האוכלוסין", {
        "en": "Population and Immigration Authority", "fr": "Autorité de la population et de l'immigration",
        "es": "Autoridad de Población e Inmigración", "ru": "Управление народонаселения и иммиграции",
        "am": "የሕዝብ እና ኢሚግሬሽን ባለስልጣን"}),
    (r"שירות התעסוקה", {
        "en": "Israeli Employment Service", "fr": "Service de l'emploi israélien", "es": "Servicio de Empleo de Israel",
        "ru": "Служба занятости Израиля", "am": "የእስራኤል የቅጥር አገልግሎት"}),
    (r"משרד הבריאות", {
        "en": "Ministry of Health", "fr": "Ministère de la Santé", "es": "Ministerio de Salud",
        "ru": "Министерство здравоохранения", "am": "የጤና ሚኒስቴር"}),
    (r"משרד החינוך", {
        "en": "Ministry of Education", "fr": "Ministère de l'Éducation", "es": "Ministerio de Educación",
        "ru": "Министерство образования", "am": "የትምህርት ሚኒስቴር"}),
    (r"אגף הקליטה העירוני|אגף קליטה עירוני", {
        "en": "Netanya Municipality's Absorption Department", "fr": "Département municipal d'intégration de Netanya",
        "es": "Departamento Municipal de Absorción de Netanya", "ru": "муниципальный отдел абсорбции Нетании",
        "am": "የናታንያ ማዘጋጃ ቤት የመቀበያ ክፍል"}),
    (r"תעודת עולה", {
        "en": "immigrant certificate (teudat oleh)", "fr": "certificat d'immigrant (teoudat olé)",
        "es": "certificado de inmigrante (teudat olé)", "ru": "удостоверение репатрианта (теудат оле)",
        "am": "የአዲስ ስደተኛ ሰርተፊኬት (ቴዑዳት ኦሌ)"}),
    (r"תעודת זהות", {
        "en": "Israeli ID card (teudat zehut)", "fr": "carte d'identité israélienne (teoudat zehout)",
        "es": "documento de identidad israelí (teudat zehut)", "ru": "удостоверение личности (теудат зеут)",
        "am": "የእስራኤል መታወቂያ (ቴዑዳት ዜሁት)"}),
    (r"אולפן", {"en": "ulpan (Hebrew school)", "fr": "oulpan (école d'hébreu)", "es": "ulpán (escuela de hebreo)",
                "ru": "ульпан (школа иврита)", "am": "ኡልፓን (የዕብራይስጥ ትምህርት ቤት)"}),
    (r"דיור ציבורי", {"en": "public housing", "fr": "logement public", "es": "vivienda pública",
                      "ru": "государственное (общественное) жильё", "am": "የሕዝብ መኖሪያ ቤት"}),
    (r"שכר דירה", {"en": "rent assistance", "fr": "aide au loyer", "es": "ayuda para el alquiler",
                   "ru": "помощь в оплате съёмного жилья", "am": "የቤት ኪራይ ድጋፍ"}),
    (r"השלמת הכנסה", {"en": "income supplement", "fr": "complément de revenu", "es": "complemento de ingresos",
                      "ru": "пособие по обеспечению дохода (надбавка)", "am": "የገቢ ማሟያ"}),
    (r"קצבת זקנה|קצבת אזרח ותיק", {"en": "old-age pension", "fr": "pension de vieillesse",
                                   "es": "pensión de vejez", "ru": "пенсия по старости", "am": "የእርጅና አበል"}),
    (r"שי[״\"]ל", {"en": "Shil (citizens' advice service)", "fr": "Shil (service de conseil aux citoyens)",
                   "es": "Shil (servicio de asesoría ciudadana)", "ru": "Шиль (служба консультаций для граждан)",
                   "am": "ሺል (የዜጎች የምክር አገልግሎት)"}),
    (r"נתניה", {"en": "Netanya", "fr": "Netanya", "es": "Netanya", "ru": "Нетания", "am": "ናታንያ"}),
]
_COMPILED = [(re.compile(p), r) for p, r in NAMES]


# Hebrew weekday letters: the Israeli week starts on Sunday, so "א'-ה'" is Sunday to Thursday (the model rendered it as
# "Monday to Friday")
_DAYS_RX = re.compile(r"(?<![֐-׿])[אבגדהו]['׳](?![֐-׿])")
DAYS = {"en": "Sunday, Monday, Tuesday, Wednesday, Thursday, Friday",
        "fr": "dimanche, lundi, mardi, mercredi, jeudi, vendredi",
        "es": "domingo, lunes, martes, miércoles, jueves, viernes",
        "ru": "воскресенье, понедельник, вторник, среда, четверг, пятница",
        "am": "እሑድ፣ ሰኞ፣ ማክሰኞ፣ ረቡዕ፣ ሐሙስ፣ ዓርብ"}


def days_line(language: str) -> str:
    names = DAYS[language].replace("፣", ",").split(", ")
    pairs = ", ".join(f"{h}' = {n}" for h, n in zip("אבגדהו", names))
    return f"Hebrew weekdays (the week starts on Sunday): {pairs}; so א'-ה' = {names[0]} to {names[4]}"


def names_for(context: str, language: str, limit: int = 12) -> str:
    """The official names that occur in `context`, as 'Hebrew = rendering' lines for the prompt ('' for Hebrew), and
    the Hebrew weekday letters when the records use them."""
    if language == "he":
        return ""
    out = []
    for rx, renderings in _COMPILED:
        m = rx.search(context)
        if m and language in renderings:
            out.append(f"{m.group(0)} = {renderings[language]}")
    out = out[:limit]
    if language in DAYS and _DAYS_RX.search(context):
        out.append(days_line(language))
    return "\n".join(out)


_DAY_SPAN = re.compile(r"((?:ב|ל)?(?:ימים|יום)\s+)((?:[אבגדהו]['׳](?:\s*[-–]\s*[אבגדהו]['׳])?(?:\s*(?:,|ו-?)\s*(?=[אבגדהו]['׳]))?)+)")
_DAY_LETTER = re.compile(r"([אבגדהו])['׳]")


def localize_days(text: str, language: str) -> str:
    """Hebrew weekday letters after "יום/ימים" in the resident's language, done in code so the model only copies them:
    "בימים א'-ה'" -> "בימים Sunday-Thursday". Letters elsewhere ("רמה א'", level A; "כיתה ב'", grade 2) stay."""
    if language not in DAYS:
        return text
    names = DAYS[language].replace("፣", ",").split(", ")
    to_name = lambda m: names["אבגדהו".index(m.group(1))]   # noqa: E731
    return _DAY_SPAN.sub(lambda m: m.group(1) + _DAY_LETTER.sub(to_name, m.group(2)), text)
