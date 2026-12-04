"""General questions ("what are my rights?", "what can you help me with?"): the 15 approved rights domains in the
resident's language, at once and without the model, so the resident can pick one by voice or text."""
from __future__ import annotations

import re

NAMES = {  # domain id -> name; the Hebrew names are those of mks/data/rights_domains.json
    "he": ["סל קליטה וסיוע כלכלי", "דיור וסיוע בשכר דירה", "הנחות בארנונה", "תעסוקה והכשרה מקצועית",
           "חינוך ורישום ילדים", "השכלה גבוהה", "לימוד עברית ואולפנים", "בריאות וביטוח רפואי", "ביטוח לאומי וקצבאות",
           "מיסוי", "מכס ויבוא אישי", "רווחה ושירותים חברתיים", "יזמות והקמת עסק", "שירות צבאי",
           "שירותים עירוניים בנתניה"],
    "en": ["Absorption basket and financial assistance", "Housing and rent assistance", "Arnona discounts",
           "Employment and vocational training", "Education and registering children", "Higher education",
           "Hebrew studies and ulpan", "Health care and health insurance", "National Insurance and benefits", "Taxes",
           "Customs and personal imports", "Welfare and social services", "Starting a business", "Military service",
           "Netanya municipal services"],
    "fr": ["Panier d'intégration et aide financière", "Logement et aide au loyer", "Réductions d'arnona",
           "Emploi et formation professionnelle", "Éducation et inscription des enfants", "Études supérieures",
           "Hébreu et oulpan", "Santé et assurance maladie", "Bitouah Leumi (assurance nationale) et prestations",
           "Impôts", "Douane et importations personnelles", "Aide sociale et services sociaux", "Créer une entreprise",
           "Service militaire", "Services municipaux de Netanya"],
    "es": ["Canasta de absorción y ayuda económica", "Vivienda y ayuda para el alquiler", "Descuentos de arnona",
           "Empleo y formación profesional", "Educación e inscripción de los niños", "Educación superior",
           "Hebreo y ulpán", "Salud y seguro médico", "Bituaj Leumí (seguro nacional) y prestaciones", "Impuestos",
           "Aduana e importaciones personales", "Bienestar y servicios sociales", "Emprender un negocio",
           "Servicio militar", "Servicios municipales de Netanya"],
    "ru": ["Корзина абсорбции и финансовая помощь", "Жильё и помощь в оплате съёма", "Скидки на арнону",
           "Работа и профессиональное обучение", "Образование и запись детей", "Высшее образование",
           "Иврит и ульпан", "Здравоохранение и медицинская страховка", "Битуах Леуми и пособия", "Налоги",
           "Таможня и личный ввоз", "Социальная помощь и социальные службы", "Открытие бизнеса", "Военная служба",
           "Муниципальные услуги Нетании"],
    "am": ["የመቀበያ ድጋፍ (ሳል ክሊታ) እና የገንዘብ እርዳታ", "መኖሪያ ቤት እና የቤት ኪራይ ድጋፍ", "የአርኖና ቅናሾች",
           "ሥራ እና የሙያ ስልጠና", "ትምህርት እና የልጆች ምዝገባ", "ከፍተኛ ትምህርት", "ዕብራይስጥ እና ኡልፓን",
           "ጤና እና የጤና መድን", "ቢቱዋህ ሌኡሚ (ብሔራዊ መድን) እና አበሎች", "ግብር", "ጉምሩክ እና የግል ዕቃዎች ማስገባት",
           "ማኅበራዊ ደህንነት እና ማኅበራዊ አገልግሎቶች", "ንግድ መጀመር", "የውትድርና አገልግሎት", "የናታንያ ማዘጋጃ ቤት አገልግሎቶች"],
}
INTRO = {
    "he": "אני יכולה לעזור לך בזכויות ובשירותים בתחומים האלה:",
    "en": "I can help you with rights and services in these areas:",
    "fr": "Je peux vous aider pour vos droits et services dans ces domaines :",
    "es": "Puedo ayudarle con derechos y servicios en estas áreas:",
    "ru": "Я могу помочь с правами и услугами в этих областях:",
    "am": "በእነዚህ ዘርፎች ስለ መብቶች እና አገልግሎቶች ልረዳዎ እችላለሁ፦",
}
OUTRO = {
    "he": "על איזה תחום תרצה לשמוע? אפשר לשאול בקול או בכתב.",
    "en": "Which area would you like to hear about? You can ask by voice or in writing.",
    "fr": "Quel domaine vous intéresse ? Vous pouvez demander à voix haute ou par écrit.",
    "es": "¿Sobre qué área quiere saber más? Puede preguntar por voz o por escrito.",
    "ru": "О какой области рассказать подробнее? Можно спросить голосом или написать.",
    "am": "ስለ የትኛው ዘርፍ መስማት ይፈልጋሉ? በድምፅ ወይም በጽሑፍ መጠየቅ ይችላሉ።",
}

# whole-question patterns only: "what are my rights?" is general, "what are my rights as a soldier?" is not
_GENERAL = re.compile(
    r"^\W*(?:"
    r"מה (?:ה)?זכויות(?: שלי| שמגיעות לי| שלנו)?|אילו זכויות (?:יש לי|מגיעות לי)|מה מגיע לי|במה (?:את|אתה|אפשר) (?:יכולה |יכול )?לעזור(?: לי)?|"
    r"(?:במה|איך) (?:את|אתה) עוזר(?:ת)?|על מה אפשר לשאול|"
    r"what (?:are )?my rights|what rights do i have|what am i entitled to|what can you (?:help (?:me )?with|do)|"
    r"how can you help(?: me)?|what can i ask(?: you)?(?: about)?|"
    r"quels sont mes droits|quels droits ai-je|en quoi pouvez-vous m'aider|que pouvez-vous faire|"
    r"cu[aá]les son mis derechos|qu[eé] derechos tengo|en qu[eé] me puede(?:s)? ayudar|qu[eé] puede(?:s)? hacer|"
    r"какие (?:у меня )?(?:есть )?права|какие у меня права|на что я имею право|чем (?:вы )?(?:можете|можешь) помочь|"
    r"что (?:вы )?(?:умеете|умеешь)|"
    r"መብቶቼ ምንድን ናቸው|ምን መብቶች አሉኝ|በምን (?:ልትረዳኝ|ልትረጂኝ|ሊረዱኝ) ይችላሉ|ምን (?:ልትረዳኝ|ሊረዱኝ) ይችላሉ"
    r")\W*$", re.IGNORECASE)


def is_general(question: str) -> bool:
    return bool(_GENERAL.match((question or "").strip()))


def domain_menu(language: str) -> str:
    lang = language if language in NAMES else "en"
    items = "\n".join(f"{i}. {n}" for i, n in enumerate(NAMES[lang], 1))
    return f"{INTRO[lang]}\n{items}\n{OUTRO[lang]}"
