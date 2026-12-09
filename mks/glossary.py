"""Olim terms in the residents' languages → the Hebrew words the sources use.

The knowledge base is almost all Hebrew. Vector search finds Hebrew passages for questions in other languages, but less
reliably, and full-text search cannot match at all. Adding the Hebrew terms a question mentions to the search query
(not to what the model sees as the question) fixes both, with no model call and no delay.
"""
from __future__ import annotations

import re

# pattern (lower-case, any of the five languages) → Hebrew search terms
_TERMS: list[tuple[str, str]] = [
    # added 2026-12-05 from the production QA: Hebrew terms residents type in Latin / Cyrillic letters
    (r"havta[ck]?h?[ae]t ha[ck]?h?nas|havtajat hajnas|авахтахат|хавтахат", "הבטחת הכנסה"),
    (r"bitu[ae]?[hj] le[uo]?um|bitouah|битуах|ביטוח לאומי|national insurance|s[ée]curit[ée] sociale|seguro nacional", "ביטוח לאומי"),
    (r"kupat [hj]olim|koupat|купат", "קופת חולים"),
    (r"ma'?of\b|маоф", "מעוף"),
    (r"toshav [hj]oz[ei]r|тошав|returning resident|r[ée]sident de retour|residente (que regresa|retornante)|возвращающ", "תושב חוזר"),
    (r"teudat ol[eé]|теудат оле|immigrant certificate|certificat d.immigr|certificado de (olé|inmigrante)", "תעודת עולה"),
    (r"old[- ]age|vieillesse|vejez|старост|ጡረታ", "קצבת זקנה"),
    (r"customs|douane|aduana|таможн|ጉምሩክ", "מכס"),
    (r"(bring|ship|import|traer|enviar|importar|ramener|envoyer|importer|привез\w*|ввез\w*|перевез\w*)\W+(\w+\W+){0,3}"
     r"(things|belongings|household|furniture|cosas|pertenencias|muebles|affaires|meubles|вещ\w*|мебел\w*|имуществ\w*)",
     "חפצי בית יבוא אישי מכס פטור"),
    (r"lone soldier|soldat (seul|isol)|soldado solitario|одинок\w* солдат|ብቸኛ ወታደር", "חייל בודד"),
    (r"mashkanta|mortgage|pr[êe]t immobilier|hipoteca|ипотек", "משכנתא"),
    # buying a home (owner 2026-12-09: "subsidios … para compra de vivienda" got no answer on the kiosk)
    (r"\b(buy(ing)?|purchas\w*)\W+(\w+\W+){0,3}(apartment|home|house|flat|property)|home ?buy|"
     r"achat (d.un |du )?(appartement|logement|maison)|acheter (un |une )?(appartement|logement|maison)|"
     r"compra (de |del |una )?(vivienda|casa|piso|departamento|apartamento)|comprar (una |un )?(vivienda|casa|piso|"
     r"departamento|apartamento)|"
     r"куп\w* (квартир|жиль|дом)|покупк\w* (квартир|жиль|дом)|приобрет\w* (квартир|жиль)|ቤት (መግዛት|ለመግዛት|ግዢ)",
     "רכישת דירה משכנתא מס רכישה"),
    # added 2026-12-04 from the knowledge-base check (deploy/tools/kb_eval.py)
    (r"opening hours|office hours|\bhours\b|reception (hours|days)|when .{0,20}open|horaires?|heures d.ouverture|horario|"
     r"часы (работы|при[её]ма)|дни при[её]ма|когда принимает|принимает|የሥራ ሰዓት|ክፍት", "קבלת קהל שעות פתיחה ימים"),
    (r"klita department|absorption department|integration department|d[ée]partement (de l.)?(int[ée]gration|klita)|"
     r"departamento de (absorci[óo]n|integraci[óo]n|klita)|отдел\w* абсорбци|отдел\w* клит|ክሊታ ክፍል", "אגף הקליטה"),
    (r"\bfair\b|foire|salon des droits|feria|ярмарк|ዓውደ\s*ርዕ[ይዩዪያዬእዮ]|ኤግዚቢሽን", "יריד מיצוי זכויות"),
    (r"municipality|city hall|mairie|municipalit[ée]|ayuntamiento|municipio|муниципалитет|мэри|ማዘጋጃ", "עיריית נתניה"),
    # added 2026-12-03 from the Smart FAQ multilingual check (terms that left non-Hebrew questions without Hebrew keys)
    # the Population Authority (where the ID card is issued; owner 2026-12-09: "I'm talking about the population
    # authority" got the Ministry of Aliyah's office)
    (r"population (and immigration )?authority|interior ministry|ministry of (the )?interior|misrad ha ?pnim|"
     r"autorit[ée] de la population|minist[èe]re de l.int[ée]rieur|autoridad de poblaci[óo]n|ministerio del interior|"
     r"мвд|министерств\w* внутренних дел|управлени\w* (по делам )?населени|የሕዝብ (ምዝገባ|ባለሥልጣን)", "רשות האוכלוסין משרד הפנים"),
    (r"\bid card|identity card|teudat zehut|carte d.identit|tarjeta de identidad|documento de identidad|удостоверени\w* личност|"
     r"теудат|паспорт гражданин|መታወቂያ", "תעודת זהות רשות האוכלוסין"),
    (r"klita m[ea]?itiva|klita metiva|клита ме\w*тив|ክሊታ መይቲቫ|ክሊታ", "קליטה מיטיבה"),
    # seeing a doctor is health care (a health fund); only a doctor's own licence/diploma is professional licensing
    # (owner 2026-12-09: "how can I meet a doctor?" was answered with medical licensing)
    (r"^(?!.*(licen|dipl|recogni|reconn|reconoc|лиценз|диплом|признан|ፈቃ|\bi am an? (doctor|physician)|\bi'?m an? "
     r"(doctor|physician)|je suis m[ée]decin|soy m[ée]dico|я врач|work(ing)? as an? (doctor|physician))).*"
     r"(doctor|physician|p(a)?ediatrician|m[ée]decin|m[ée]dico|pediatra|p[ée]diatre|врач|педиатр|ሐኪም|ዶክተር)",
     "רופא רופא משפחה רופא ילדים קופת חולים"),
    (r"(\bi am|\bi'?m|work(ing)? as|je suis|travailler comme|soy|trabajar como|я|работать)\W+(a\W+|un\W+|une\W+)?"
     r"(doctor|physician|m[ée]decin|m[ée]dico|врач\w*)|"
     r"(doctor|physician|m[ée]decin|m[ée]dico|врач\w*).{0,40}(licen|diploma|dipl[ôo]me|recogni|reconn|reconoc|лиценз|диплом|признан)|"
     r"(licen|diploma|dipl[ôo]me|recogni|reconn|reconoc|лиценз|диплом|признан).{0,40}(doctor|physician|m[ée]decin|m[ée]dico|врач\w*)|ሐኪም.{0,20}ፈቃ",
     "רופאים רישיון לעסוק ברפואה"),
    (r"medical licen[cs]e|licen[cs]e (to practi[cs]e|m[ée]dicale)|licencia m[ée]dica|лицензи\w* врач|የሕክምና ፈቃ|(?<!በጎ )ፈቃ[ድዴ]", "רישיון רישוי"),   # "በጎ ፈቃድ" is volunteering, not a license
    (r"permiso de conducir|licencia de conducir|carn[ée]t? de conducir|መንጃ ፈቃድ", "רישיון נהיגה"),
    (r"job seeker|demandeur d.emploi|demandante de empleo|соискател|ሥራ ፈላጊ", "דורשי עבודה רישום שירות התעסוקה"),
    # looking for work (owner 2026-12-09: "trabajo en entidades educativas … bibliotecas" got no answer)
    (r"(looking for|find|finding|search(ing)? for|need|want|get)\W+(a\W+|an\W+|some\W+)?(new\W+)?(job|work|employment)|"
     r"job ?(search|hunt\w*)|work (in|at|as) |"
     r"cherch\w* (un |du )?(emploi|travail)|trouver (un |du )?(emploi|travail)|travailler (dans|comme|à)|"
     r"busc\w* (un )?(trabajo|empleo)|encontrar (un )?(trabajo|empleo)|trabajar (en|como)|trabajo en|"
     r"ищу работу|найти работу|поиск\w* работ|устро\w* на работу|работать (в|кем)|"
     r"ሥራ (እፈልጋለሁ|ፍለጋ|ማግኘት)|ስራ (እፈልጋለሁ|ፍለጋ)",
     "חיפוש עבודה מרכז תעסוקה לעולים"),
    (r"የመቀበያ ድጋፍ|የመቀበያ ገንዘብ|የመቋቋሚያ", "סל קליטה"),
    (r"ማኅበራዊ አገልግሎት|ማህበራዊ አገልግሎት|ማኅበራዊ ጉዳይ", "רווחה לשכת הרווחה"),
    (r"ጤና ድርጅት|የጤና ድርጅት|የጤና መድን", "קופת חולים ביטוח בריאות"),
    (r"የትምህርት ድጋፍ|ስኮላርሺፕ|የትምህርት ዕድ", "מלגה מלגות"),   # ዕድል / ዕድሌ (my ...)
    # added 2026-12-04 from the answer benchmark (Amharic questions that found no record)
    (r"በጎ ፈቃ", "התנדבות שעות התנדבות"),
    (r"የሙያ ፈቃ|የሥራ ፈቃ", "רישיון מקצועי רישוי מקצועות רישיון בתוקף"),
    (r"ዲግሪ|በርቀት|ርቀት ትምህርት", "תואר לימודים אקדמיים לימודים מרחוק"),
    (r"ሊመዘገብ|ሊቀጠር|ወታደር|ሠራዊት|የጦር ሠራዊት", "גיוס צה\"ל חייל בודד"),
    (r"absorption basket|sal klita|sal k'lita|panier d.int[ée]gration|panier d.absorption|canasta de absorci[óo]n|"
     r"корзин\w* абсорбции|корзин\w* абсорбци|сал клит|የመምጠጫ ቅርጫት|ሳል ክሊታ", "סל קליטה"),
    (r"\brent\b|renting|rental|loyer|alquiler|аренд|съ[её]м|квартплат|ኪራይ", "סיוע בשכר דירה שכר דירה"),
    # a general health question: the health fund comes first (owner 2026-12-09, "שירותים רפואיים" on the kiosk)
    (r"health ?care|health services|medical (services|care|treatment)|soins|services (de sant[ée]|m[ée]dicaux)|"
     r"servicios (de salud|m[ée]dicos)|atenci[óo]n m[ée]dica|медицинск\w* (услуг|помощ|обслуживан)|медицин[аы]\b|"
     r"የጤና አገልግሎት|ሕክምና", "שירותי בריאות קופת חולים"),
    (r"health fund|health insurance|kupat|caisse (de )?maladie|caja de salud|seguro m[ée]dico|больничн\w* касс|купат|"
     r"медицинск\w* страхов|ጤና ፈንድ|ጤና መድን|ኩፓት", "קופת חולים ביטוח בריאות"),
    (r"national insurance|bituach|assurance nationale|seguro nacional|битуах|национальн\w* страхов|ብሔራዊ መድን", "ביטוח לאומי"),
    (r"ulpan|oulpan|ulp[áa]n|\bhebrew\b|h[ée]breu|hebreo|ульпан|иврит|ኡልፓን|ዕብራይስጥ",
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
    (r"returning resident|r[ée]sidents? de retour|residentes? que regresan?|вернувш\w* (жител|резидент)|ቶሻቭ חוזר|"
     r"የተመለሱ ነዋሪ|ተመላሽ ነዋሪ", "תושב חוזר"),
    (r"advis[eo]r|consult|conseill|asesor|консульт|советник|አማካሪ", "יועץ קליטה ייעוץ"),
    (r"document|papers|pi[èe]ces|documentos|документ|ሰነድ", "מסמכים"),
    (r"driv(ing|er'?s) licen[cs]e|permis de conduire|licencia de conducir|водительск\w* (прав|удостовер)|መንጃ ፈቃድ", "רישיון נהיגה"),
    (r"bank|banque|banco|банк|ባንክ", "חשבון בנק"),
    (r"\bgrants?\b|allowance|subsist|allocation|subvention|subsidio|ayuda econ[óo]mica|пособи|выплат|денежн\w* помощ|ድጎማ|ክፍያ",
     "מענק דמי קיום קצבה סיוע כספי"),
    (r"enrichment|after.?school|activit[ée]s?|actividades|кружк|досуг|продленк|እንቅስቃሴ", "חוגים העשרה"),
]
_TERMS += [
    (r"የመቀበያ ቅርጫ|ቅርጫ", "סל קליטה"),
    (r"фонд\w* здоровья|fondo de salud|fonds? de sant[ée]|ጤና ፈንድ", "קופת חולים"),
    (r"медстрахов|страховк|ኢንሹራንስ", "ביטוח"),
    (r"ብሔራዊ ኢንሹራንስ|national insurance", "ביטוח לאומי"),
    (r"የግብር ክሬዲት|ክሬዲት ነጥብ|beneficios? fiscal(es)?|avantages? fisca(l|ux)|r[ée]duction d.imp[ôo]t|"
     r"imp[ôo]ts? sur le revenu|impuestos? sobre la renta|descuento(s)? (en|de) impuestos?|налогов\w* льгот|"
     r"подоходн\w* налог|tax (benefits?|breaks?|discounts?|reliefs?)|income tax|ግብር", "נקודות זיכוי מס הכנסה"),
    (r"መንጃ", "רישיון נהיגה"),
    (r"sheltered housing|assisted living|r[ée]sidence (pour )?(personnes )?[âa]g[ée]|residencia de ancianos|"
     r"жиль\w* под крыш|дом\w* престарел|መጠለያ ቤት", "דיור מוגן"),
    (r"elderly|aged|[âa]g[ée]s|ancian|пожил|አረጋውያን", "אזרח ותיק קשישים"),
    (r"daycare|day care|cr[èe]che|guarder[íi]a|ясл|детск\w* сад|субсиди\w* на детск", "מעון יום סבסוד מעונות"),
    (r"subsid|субсиди|ድጎማ", "סבסוד השתתפות"),
    (r"scholarship|bourse|\bbecas?\b|стипенди|ስኮላርሺፕ", "מלגה מלגות"),
    (r"universit|tuition|universidad|университет|универ|ዩኒቨርሲቲ", "לימודים אקדמיים שכר לימוד סטודנטים"),
    (r"degree|diploma|dipl[ôo]me|t[íi]tulo profesional|квалификац|диплом|ዲግሪ|recogni[sz]|reconna[iî]|reconoc|призна",
     "הכרה בתואר הכרה בתעודות מקצוע"),
    (r"business|entrepreneur|entreprise|negocio|emprend|бизнес|предпринимат|ንግድ", "עסק יזמות עצמאי"),
    (r"disabilit|handicap|discapacidad|инвалид|አካል ጉዳ", "נכות מוגבלות"),
    (r"customs|duty.free|import|douan|aduan|тамож|ввез|ጉምሩክ", "מכס פטור ממכס ייבוא"),
    (r"\bcar\b|voiture|coche|auto(m[óo]vil)?\b|машин|автомобил|መኪና", "רכב"),
    (r"purchase tax|taxe d.achat|impuesto de compra|налог на покупк", "מס רכישה"),
    (r"\bdogs?\b|\bchien|\bperros?\b|собак|ውሻ", "כלב רישום כלבים וטרינר"),
    (r"food|nourriture|alimentaire|comida|aliment|питани|продукт|ምግብ", "סיוע במזון"),
    (r"summer camp|colonie|camp d.[ée]t[ée]|campamento|лагер|ካምፕ", "קייטנה קייטנות"),
    (r"social (services|worker)|welfare|services sociaux|servicios sociales|asistente social|социальн\w* (служб|работ)|"
     r"ማህበራዊ", "רווחה לשכת הרווחה"),
    (r"appart|louer|location|alquil|аренд|снять", "שכירות דירה"),
    (r"online|en ligne|en l[íi]nea|онлайн|ኦንላይን", "מקוון אונליין"),
    (r"нетун|нетули", "נתניה"),
    (r"\bоль\b|\bолем\b|ololim", "עולה חדש עולים"),
]

_COMPILED = [(re.compile(p, re.I), he) for p, he in _TERMS]


def hebrew_terms(question: str) -> str:
    """The Hebrew search terms for the olim topics a question mentions ('' when none, or when it is Hebrew already)."""
    out: list[str] = []
    for pat, he in _COMPILED:
        if pat.search(question) and he not in out:
            out.append(he)
    return " ".join(out)
