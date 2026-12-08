"""AMIGO's scope (owner 2026-12-08): a rights-realization assistant for new immigrants in Netanya — not a general
municipal chatbot, not an emergency or medical service.

Two checks, both before any search or model call:

  * emergency(): an obvious emergency (someone not breathing, a fire, violence, a suicide threat…) gets the verified
    national emergency numbers at once — 101 ambulance (MDA), 100 police, 102 fire and rescue, 118 welfare hotline —
    and never a referral to the immigrant integration department, never a diagnosis;
  * out_of_scope(): a general municipal service request (a broken streetlight, garbage, parking, water bills…) that
    names no immigrant right gets a short, polite answer: what AMIGO is for, and the municipal hotline 106.

Keyword patterns in the six languages, deliberately narrow: a missed out-of-scope question still gets the ordinary
answer path; a false emergency costs one extra sentence of numbers.
"""
from __future__ import annotations

import re

_EMERGENCY = re.compile(
    r"\b(emergency|ambulance|heart attack|not breathing|can'?t breathe|unconscious|bleeding (badly|a lot)|overdose|"
    r"stroke|seizure|suicid\w*|kill (myself|himself|herself)|want to die|fire in|on fire|house is burning|"
    r"someone (is )?(attacking|hitting|threatening)|domestic violence|being (beaten|attacked)|gun|stabbed)\b|"
    r"(?<![א-ת])(חירום|אמבולנס|התקף לב|לא נוש(ם|מ\w*)|לא מגיב\w*|מחוסר הכרה|מאבד(ת)? הכרה|דימום|שריפה|בוער\w*|"
    r"מתאבד\w*|להתאבד|רוצה למות|אלימות במשפחה|מכה אותי|מאיים עלי|פיגוע|נדקר\w*)(?![א-ת])|"
    r"\b(urgence|ambulance|crise cardiaque|ne respire (pas|plus)|inconscient\w*|incendie|au feu|suicid\w*|"
    r"violence conjugale|on me frappe)\b|"
    r"\b(emergencia|ambulancia|ataque al coraz[oó]n|no respira|inconsciente|incendio|fuego|suicid\w*|"
    r"violencia dom[eé]stica|me (est[aá]n )?pegando)\b|"
    r"(скор\w+ помощ\w*|неотложн\w*|сердечн\w+ приступ|не дышит|без сознания|пожар|горит|самоубийств\w*|"
    r"покончить с собой|домашн\w+ насили\w*|меня бьют|угрожают)|"
    r"(አምቡላንስ|ድንገተኛ|አደጋ ደርሶ|እሳት|አይተነፍስም|ራሱን ስቶ|ራሴን ማጥፋት|ጥቃት)", re.I)

EMERGENCY_REPLY = {
    "he": "אם יש סכנה מיידית, התקשרו עכשיו: מד\"א 101, משטרה 100, כבאות והצלה 102. לסיוע רווחה: 118. "
          "אמיגו אינו שירות חירום ואינו נותן ייעוץ רפואי.",
    "en": "If anyone is in immediate danger, call now: ambulance (MDA) 101, police 100, fire and rescue 102. "
          "For welfare help: 118. AMIGO is not an emergency service and does not give medical advice.",
    "fr": "En cas de danger immédiat, appelez maintenant : ambulance (MDA) 101, police 100, pompiers et secours 102. "
          "Aide sociale : 118. AMIGO n'est pas un service d'urgence et ne donne pas de conseil médical.",
    "es": "Si alguien está en peligro inmediato, llame ahora: ambulancia (MDA) 101, policía 100, bomberos y rescate 102. "
          "Ayuda social: 118. AMIGO no es un servicio de emergencias ni da consejos médicos.",
    "ru": "Если есть непосредственная опасность, звоните сейчас: скорая помощь (МАДА) 101, полиция 100, пожарные и "
          "спасатели 102. Социальная помощь: 118. AMIGO не является экстренной службой и не даёт медицинских советов.",
    "am": "አስቸኳይ አደጋ ካለ አሁኑኑ ይደውሉ፦ አምቡላንስ (ማዳ) 101፣ ፖሊስ 100፣ የእሳት አደጋ እና ነፍስ አድን 102። "
          "ለማኅበራዊ ድጋፍ፦ 118። አሚጎ የድንገተኛ አገልግሎት አይደለም፤ የሕክምና ምክርም አይሰጥም።",
}

# general municipal services (not an immigrant right): street, sanitation, parking, utilities, permits for building…
_MUNICIPAL_SERVICE = re.compile(
    r"\b(street ?light|lamp ?post|pothole|garbage|trash|rubbish|recycling bin|sewage|sewer|water (bill|leak|meter)|"
    r"parking (ticket|fine|lot)|tow(ed|ing)|noise complaint|stray (dog|cat)|pest|graffiti|tree (fell|branch)|"
    r"building permit|sidewalk|pavement|road works|bus (line|schedule|stop))\b|"
    r"(?<![א-ת])(פנס|תאורת רחוב|בור בכביש|פסולת|זבל|אשפה|פח(י)? (מחזור|אשפה)|ביוב|חשבון מים|נזילת מים|"
    r"דו\"?ח חניה|קנס חניה|גרירה|רעש|כלב משוטט|מפגע|גרפיטי|עץ (נפל|שבור)|היתר בנייה|מדרכה|"
    r"עבודות בכביש|קו אוטובוס)(?![א-ת])|"
    r"\b(lampadaire|nid[- ]de[- ]poule|ordures|poubelles?|égouts?|facture d'eau|amende de stationnement|"
    r"permis de construire|trottoir)\b|"
    r"\b(farola|bache|basura|alcantarillado|factura del agua|multa de (estacionamiento|aparcamiento)|"
    r"permiso de construcci[oó]n|acera)\b|"
    r"(фонар\w*|яма на дороге|мусор\w*|канализац\w*|сч[её]т за воду|штраф за парковк\w*|парковк\w*|"
    r"разрешение на строительство|тротуар\w*)", re.I)

OUT_OF_SCOPE_REPLY = {
    "he": "אמיגו מתמחה בעזרה לעולים חדשים להכיר ולממש את זכויותיהם בנתניה. השאלה שלכם עוסקת בשירות עירוני כללי: "
          "אפשר לפנות למוקד העירוני 106.",
    "en": "AMIGO specializes in helping new immigrants understand and exercise their rights in Netanya. Your question "
          "concerns a general municipal service: please contact the municipal hotline 106.",
    "fr": "AMIGO aide les nouveaux immigrants à connaître et faire valoir leurs droits à Netanya. Votre question concerne "
          "un service municipal général : contactez le centre d'appels municipal 106.",
    "es": "AMIGO ayuda a los nuevos inmigrantes a conocer y ejercer sus derechos en Netanya. Su pregunta trata de un "
          "servicio municipal general: comuníquese con la línea municipal 106.",
    "ru": "AMIGO помогает новым репатриантам узнать о своих правах в Нетании и воспользоваться ими. Ваш вопрос касается "
          "общей городской услуги: обратитесь в городской call-центр 106.",
    "am": "አሚጎ አዲስ ስደተኞች በናታንያ መብቶቻቸውን እንዲያውቁና እንዲጠቀሙ ይረዳል። ጥያቄዎ አጠቃላይ የማዘጋጃ ቤት አገልግሎትን "
          "ይመለከታል፦ እባክዎ የማዘጋጃ ቤቱን የጥሪ ማዕከል 106 ያግኙ።",
}


def emergency(question: str) -> bool:
    return bool(_EMERGENCY.search(question or ""))


def municipal_service(question: str) -> bool:
    return bool(_MUNICIPAL_SERVICE.search(question or ""))


def reply(table: dict, language: str | None) -> str:
    return table.get(language or "en", table["en"])
