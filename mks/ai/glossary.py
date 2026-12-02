"""Olim terms in the residents' languages → the Hebrew words the sources use.

The knowledge base is almost all Hebrew. Vector search finds Hebrew passages for questions in other languages, but less
reliably, and full-text search cannot match at all. Adding the Hebrew terms a question mentions to the search query
(not to what the model sees as the question) fixes both, with no model call and no delay.
"""
from __future__ import annotations

import re

# pattern (lower-case, any of the five languages) → Hebrew search terms
_TERMS: list[tuple[str, str]] = [
    (r"absorption basket|sal klita|sal k'lita|panier d.int[ée]gration|panier d.absorption|canasta de absorci[óo]n|"
     r"корзин\w* абсорбции|корзин\w* абсорбци|сал клит|የመምጠጫ ቅርጫት|ሳል ክሊታ", "סל קליטה"),
    (r"\brent\b|renting|rental|loyer|alquiler|аренд|съ[её]м|квартплат|ኪራይ", "סיוע בשכר דירה שכר דירה"),
    (r"health fund|health insurance|kupat|caisse (de )?maladie|caja de salud|seguro m[ée]dico|больничн\w* касс|купат|"
     r"медицинск\w* страхов|ጤና ፈንድ|ጤና መድን|ኩፓት", "קופת חולים ביטוח בריאות"),
    (r"national insurance|bituach|assurance nationale|seguro nacional|битуах|национальн\w* страхов|ብሔራዊ መድን", "ביטוח לאומי"),
    (r"ulpan|oulpan|ulp[áa]n|hebrew (course|class|lessons?)|cours d.h[ée]breu|clases? de hebreo|ульпан|иврит|ኡልፓን|ዕብራይስጥ",
     "אולפן לימוד עברית"),
    (r"tax credit|credit points?|points? de cr[ée]dit|cr[ée]dit d.imp[ôo]t|puntos? de cr[ée]dito|налогов\w* (льгот|балл|кредит)|"
     r"некудот|የግብር ቅናሽ", "נקודות זיכוי מס הכנסה"),
    (r"school|[ée]cole|escuela|colegio|школ|ትምህርት ቤት", "בית ספר תלמידים עולים"),
    (r"kindergarten|preschool|jardin d.enfants|maternelle|jard[íi]n (de infantes|infantil)|детск\w* сад|гане|መዋዕለ ሕፃናት", "גן ילדים"),
    (r"child|kids?|enfants?|ni[ñn]os?|hij[oa]s|дет|ребен|ልጅ", "ילדים"),
    (r"student|[ée]tudiant|estudiante|студент|ተማሪ", "סטודנטים"),
    (r"soldier|army|idf|soldat|arm[ée]e|soldado|ej[ée]rcito|солдат|арми|ወታደር", "חיילים בודדים צבא"),
    (r"pension|elderly|senior|retrait[ée]|jubilad|пенси|пожил|ጡረታ", "קצבת זקנה אזרח ותיק"),
    (r"job|work|employ|emploi|travail|trabajo|empleo|работ|трудоустр|ሥራ", "תעסוקה עבודה"),
    (r"mortgage|hypoth[èe]que|hipoteca|ипотек|ሞርጌጅ", "משכנתא"),
    (r"public housing|logement social|vivienda p[úu]blica|социальн\w* жиль|амидар|ዐሚዳር", "דיור ציבורי"),
    (r"housing|apartment|logement|appartement|vivienda|apartamento|жиль|квартир|ቤት", "דיור"),
    (r"arnona|property tax|taxe d.habitation|impuesto municipal|арнон|муниципальн\w* налог|አርኖና", "ארנונה הנחה"),
    (r"municipal|municipality|mairie|municipalit[ée]|municipalidad|ayuntamiento|мэри|муниципал|ማዘጋጃ", "עירייה עיריית נתניה"),
    (r"netanya|n[ée]tanya|нетани|ናታንያ", "נתניה"),
    (r"immigrant|oleh|olim|aliyah|alyah|ali[áa]|nouvel immigr|inmigrante|репатриант|иммигрант|олим|\bоле\b|алия|алии|"
     r"ስደተኛ|አሊያ|መጤ|ኦሊም|ኦሌ", "עולה חדש עולים"),
    (r"returning resident|r[ée]sident de retour|residente que regresa|вернувш\w* (жител|резидент)|ቶሻቭ חוזר", "תושב חוזר"),
    (r"advis[eo]r|consult|conseill|asesor|консульт|советник|አማካሪ", "יועץ קליטה ייעוץ"),
    (r"document|papers|pi[èe]ces|documentos|документ|ሰነድ", "מסמכים"),
    (r"driv(ing|er'?s) licen[cs]e|permis de conduire|licencia de conducir|водительск\w* (прав|удостовер)|መንጃ ፈቃድ", "רישיון נהיגה"),
    (r"bank|banque|banco|банк|ባንክ", "חשבון בנק"),
    (r"grant|allowance|subsist|allocation|subvention|subsidio|ayuda econ[óo]mica|пособи|выплат|денежн\w* помощ|ድጎማ|ክፍያ",
     "מענק דמי קיום קצבה סיוע כספי"),
    (r"enrichment|after.?school|activit[ée]s?|actividades|кружк|досуг|продленк|እንቅስቃሴ", "חוגים העשרה"),
]
_COMPILED = [(re.compile(p, re.I), he) for p, he in _TERMS]


def hebrew_terms(question: str) -> str:
    """The Hebrew search terms for the olim topics a question mentions ('' when none, or when it is Hebrew already)."""
    if re.search(r"[֐-׿]{3,}", question):
        return ""
    out: list[str] = []
    for pat, he in _COMPILED:
        if pat.search(question) and he not in out:
            out.append(he)
    return " ".join(out)
