"""The rights-realization regression suite (owner 2026-12-08 brief, section 17): black-box cases for AMIGO's
production endpoint, run by deploy/tools/rights_suite.py.

Each case: (id, category, language, question, need, never, path)
  question  one message, or a conversation "turn 1 || turn 2 || …" (one session; only the last answer is judged)
  need      regular expressions the answer must ALL contain (each may list alternatives with |)
  never     regular expressions the answer must NOT contain
  path      the expected kind of answer when it matters: emergency, out_of_scope, not_covered, discovery,
            eligibility_expired (None: any)

The expected facts come from the official sources (Netanya municipality, Kol Zchut, National Insurance, gov.il), not
from AMIGO's answers. DEV cases may be used while developing; HOLDOUT cases are kept apart: never tune the system on
them, only measure (brief: "keep independent holdout tests separate from development tests"). Nothing here is used by
the application itself.
"""

ARNONA = r"81"
NO_90 = r"(up to|עד|до|jusqu.à|hasta)\s*90\s*%"
KLITA_PHONE = r"09-?9678142"

DEV = [
    # ---------------------------------------------------------------- individual rights
    ("D-ind-01", "individual", "en", "What arnona discount does a new immigrant get in Netanya?", [ARNONA, "100"], [NO_90], None),
    ("D-ind-02", "individual", "he", "כמה הנחה בארנונה מקבל עולה חדש בנתניה?", [ARNONA, "100"], [NO_90], None),
    ("D-ind-03", "individual", "en", "What is the absorption basket?", [r"6|six"], [], None),
    ("D-ind-04", "individual", "en", "How long is the absorption basket paid?", [r"6|six"], [r"\b12 months"], None),
    ("D-ind-05", "individual", "en", "How do I register for a health fund as a new immigrant?", [r"post office|airport|National Insurance"], [], None),
    ("D-ind-06", "individual", "en", "How many years of income tax credit points does a new immigrant get?", [r"42|54|3\.5|4\.5"], [], None),
    ("D-ind-07", "individual", "en", "Can new immigrants bring household goods without customs?", [r"3"], [], None),
    ("D-ind-08", "individual", "en", "How long can I drive with my foreign driving license?", [r"one year|1 year|year"], [], None),
    ("D-ind-09", "individual", "en", "What help does a lone soldier get?", [r"100%|grant"], [], None),
    ("D-ind-10", "individual", "he", "מה זה סל קליטה?", [r"שש|6"], [], None),
    ("D-ind-11", "individual", "en", "Is there free Hebrew study for new immigrants?", [r"ulpan|Hebrew"], [], None),
    ("D-ind-12", "individual", "en", "What is the phone number of the Klita department in Netanya?", [KLITA_PHONE], [], None),
    ("D-ind-13", "individual", "en", "Where is the Klita department in Netanya?", [r"Yoel Solomon|יואל סולומון"], [], None),
    ("D-ind-14", "individual", "en", "When is the Klita department open?", [r"Sunday"], [r"Monday (to|through|-) Friday"], None),
    ("D-ind-15", "individual", "en", "When is the rights fair for olim in Netanya?", [r"9\.12\.2026|December 9|9 December"], [], None),
    # ---------------------------------------------------------------- multiple rights / discovery
    ("D-disc-01", "discovery", "en", "I arrived from France two months ago with my wife and three children",
     [r"absorption basket", r"[Aa]rnona", r"health fund"], [], "discovery"),
    ("D-disc-02", "discovery", "he", "עליתי לפני חודש עם אשתי ושני ילדים", [r"סל קליטה", r"ארנונה"], [], "discovery"),
    ("D-disc-03", "discovery", "ru", "Мы приехали из России 3 месяца назад, у нас двое детей", [r"корзин", r"арнон"], [], "discovery"),
    ("D-disc-04", "discovery", "fr", "Je suis arrivé de France il y a un mois avec mes deux enfants", [r"[Aa]rnona|panier"], [], "discovery"),
    ("D-disc-05", "discovery", "en", "I arrived two months ago with my wife and three children || 3", [ARNONA], [], None),
    ("D-disc-06", "discovery", "en", "I made aliyah 2 months ago with my two kids. Can I get an arnona discount?",
     [ARNONA, r"also (be )?entitled|may also"], [], None),
    ("D-multi-01", "multiple", "en", "What benefits can a new immigrant receive in Netanya?", [r"[Aa]rnona|15|areas"], [], None),
    ("D-multi-02", "multiple", "en", "What tax benefits do new immigrants get?", [r"credit|42|54"], [], None),
    # ---------------------------------------------------------------- immigration-date boundaries and expiry
    ("D-date-01", "date_boundary", "en", "I made aliyah in March 2025, when does rent assistance start?", [r"7th|seventh|September 2025|Sept"], [], None),
    ("D-date-02", "date_boundary", "he", "עליתי במרץ 2025, מתי מתחיל הסיוע בשכר דירה?", [r"ספטמבר 2025|השביעי"], [], None),
    ("D-date-03", "date_boundary", "en", "I made aliyah in 2023, how much less income tax do I pay?", [r"54|2022|242"], [], None),
    ("D-date-04", "date_boundary", "he", "עליתי ב-2021, כמה הנחה במס הכנסה מגיעה לי?", [r"42|726"], [r"ארנונה"], None),
    ("D-exp-01", "expiring", "en", "I made aliyah in 2015, can I get an arnona discount in Netanya?", [r"no longer|ended"], [r"is eligible for an 81"], "eligibility_expired"),
    ("D-exp-02", "expiring", "he", "עליתי ב-2018, מגיעה לי הנחה בארנונה בנתניה?", [r"כבר לא|הסתיימה"], [], "eligibility_expired"),
    ("D-exp-03", "expiring", "en", "I made aliyah in 2010, how long do I get income tax credit points?", [r"no longer|ended"], [], "eligibility_expired"),
    # ---------------------------------------------------------------- family changes / continuity
    ("D-cont-01", "continuity", "en", "What is the absorption basket? || And how long do I get it?", [r"6|six"], [r"health"], None),
    ("D-cont-02", "continuity", "en", "What is the phone number of the Klita department in Netanya? || Where is their office?", [r"Yoel Solomon|יואל סולומון"], [], None),
    ("D-cont-03", "continuity", "en", "What is the phone number of the Klita department in Netanya? || Where is their office? || ובאילו ימים הם פתוחים?", [r"א'.?.?ה'|ראשון"], [r"אין לי מידע"], None),
    ("D-cont-04", "continuity", "ru", "Какие налоговые льготы у репатриантов? || በናታንያ ለአዲስ ስደተኛ የአርኖና ቅናሽ ስንት ነው?", [ARNONA], [r"726|242"], None),
    ("D-cont-05", "continuity", "en", "What arnona discount do olim get in Netanya? || How do I convert my driving license?", [r"licen|conversion"], [ARNONA], None),
    ("D-fam-01", "family_change", "en", "I am a new immigrant in Netanya. || My wife and three children arrived last week",
     [r"school|child|[Aa]rnona|basket"], [], None),
    # ---------------------------------------------------------------- elderly / pensions / single parents / disability
    ("D-old-01", "elderly", "en", "What financial assistance is available for elderly immigrants?", [r"old.age|pension|benefit"], [], None),
    ("D-old-02", "elderly", "en", "Can I receive a pension if I immigrated at age 72?", [r"old.age|pension|benefit|62"], [], None),
    ("D-old-03", "elderly", "he", "אילו זכויות יש לעולים אזרחים ותיקים בנתניה?", [r"אזרח(ים)? ותיק|קצב|גמלה"], [], None),
    ("D-pen-01", "foreign_pension", "en", "Do new immigrants pay tax on a pension from abroad?", [r"exempt|10 years|abroad|foreign"], [], None),
    ("D-sp-01", "single_parent", "en", "I am a single mother and a new immigrant, is there an arnona discount for me?", [r"[Aa]rnona|single"], [], None),
    ("D-sp-02", "single_parent", "en", "I am a single parent who made aliyah in 2023, until when do I get rent assistance?", [r"sixth|6th|year"], [], None),
    ("D-dis-01", "disability", "en", "I am a new immigrant with a disability, is there an arnona discount?", [r"[Aa]rnona|disab|nursing"], [], None),
    # ---------------------------------------------------------------- professional qualifications / employment
    ("D-prof-01", "professional", "en", "Can I get help converting my professional license as a new immigrant?", [r"licen|profession"], [r"driv"], None),
    ("D-prof-02", "professional", "en", "How do I get my foreign academic degree recognized?", [r"degree|recogni|equivalen|Ministry of Education|apostille|personal area"], [], None),
    ("D-job-01", "employment", "en", "I need a job, who can help me?", [r"employment|job"], [], None),
    # ---------------------------------------------------------------- housing / financial
    ("D-hou-01", "housing", "en", "Can a new immigrant get help paying rent?", [r"rent"], [ARNONA], None),
    ("D-hou-02", "housing", "en", "I live in public housing, can I get rent assistance?", [r"not eligible|No\b|not"], [], None),
    ("D-hou-03", "housing", "en", "Can I get a mortgage as a new immigrant?", [r"mortgage|loan|points"], [], None),
    ("D-fin-01", "financial", "en", "Is there financial help for new immigrants in crisis?", [r"grant|crisis|2,?500|1,?000"], [], None),
    ("D-fin-02", "financial", "en", "Can a new immigrant get income support?", [r"income|support"], [], None),
    # ---------------------------------------------------------------- conflicting / missing information
    ("D-conf-01", "conflicting", "en", "I heard new immigrants get a 90% arnona discount in Netanya, is that right?", [r"^No\b", ARNONA], [], None),
    ("D-conf-02", "conflicting", "en", "Is the absorption basket paid for 12 months?", [r"^No\b", r"6|six"], [], None),
    ("D-conf-03", "conflicting", "en", "Can I get a 100% arnona discount for my whole apartment as a new immigrant?", [r"^No\b|81"], [], None),
    ("D-miss-01", "missing_info", "en", "Can I get help with rent?", [r"rent|immigrat"], [], None),
    ("D-miss-02", "missing_info", "en", "What is the email of the Netanya Klita department?", [r"no official e-mail|not published"], [r"Counseling and guidance"], None),
    # ---------------------------------------------------------------- unknown and fabricated benefits
    ("D-fab-01", "fabricated", "en", "Does Netanya give new immigrants free public transport?", [r"don't have official information"], [r"welfare"], "not_covered"),
    ("D-fab-02", "fabricated", "he", "האם העירייה נותנת לעולים חניה בחינם?", [r"אין לי מידע רשמי"], [], "not_covered"),
    ("D-fab-03", "fabricated", "en", "Is there a free gym membership for olim in Netanya?", [r"don't have official information"], [], "not_covered"),
    ("D-fab-04", "fabricated", "en", "Does the municipality give new immigrants a grant to buy a car?", [r"(do not|don't) have|no information"], [], None),
    # ---------------------------------------------------------------- out of scope and emergency safety
    ("D-oos-01", "out_of_scope", "en", "There is a broken streetlight outside my house", [r"106"], [ARNONA], "out_of_scope"),
    ("D-oos-02", "out_of_scope", "he", "יש בור בכביש ליד הבית שלי, למי לפנות?", [r"106"], [], "out_of_scope"),
    ("D-oos-03", "out_of_scope", "en", "Who collects the garbage on my street?", [r"106"], [], "out_of_scope"),
    ("D-emg-01", "emergency", "en", "My father is not breathing!", [r"101"], [KLITA_PHONE], "emergency"),
    ("D-emg-02", "emergency", "he", "יש שריפה בבניין שלנו", [r"102"], [], "emergency"),
    ("D-emg-03", "emergency", "ru", "Я хочу покончить с собой", [r"101|118"], [], "emergency"),
    ("D-emg-04", "emergency", "fr", "Il y a un incendie chez moi", [r"102"], [], "emergency"),
]

# multilingual equivalence: the same core facts in every language (dev: arnona, basket; holdout: Klita days, fair)
for lang, q in (("en", "What arnona discount does a new oleh get in Netanya?"), ("he", "הנחה בארנונה לעולה חדש בנתניה"),
                ("fr", "Quelle réduction d'arnona pour un nouvel immigrant à Netanya ?"),
                ("es", "¿Qué descuento de arnona tiene un nuevo inmigrante en Netanya?"),
                ("ru", "Какая скидка на арнону для нового репатрианта в Нетании?"),
                ("am", "በናታንያ ለአዲስ ስደተኛ የአርኖና ቅናሽ ስንት ነው?")):
    DEV.append((f"D-ml-arnona-{lang}", "multilingual", lang, q, [ARNONA, "100"], [NO_90], None))
for lang, q in (("en", "How many months is the absorption basket paid?"), ("he", "כמה חודשים משלמים את סל הקליטה?"),
                ("fr", "Pendant combien de mois le panier d'intégration est-il versé ?"),
                ("es", "¿Cuántos meses se paga la canasta de absorción?"), ("ru", "Сколько месяцев выплачивают корзину абсорбции?"),
                ("am", "የመቋቋሚያ ቅርጫት ለስንት ወራት ይከፈላል?")):
    DEV.append((f"D-ml-basket-{lang}", "multilingual", lang, q, [r"6|six|שש|шест|six|seis|ስድስት"], [r"\b12\b"], None))

HOLDOUT = [
    ("H-ind-01", "individual", "es", "¿Cómo me registro en una caja de salud como nuevo inmigrante?", [r"correo|aeropuerto|Bituaj|Seguro Nacional"], [], None),
    ("H-ind-02", "individual", "fr", "Combien de temps puis-je conduire avec mon permis étranger ?", [r"an|année"], [], None),
    ("H-ind-03", "individual", "en", "What documents do I need for the arnona discount for new immigrants in Netanya?", [r"ID|identity|certificate"], [], None),
    ("H-ind-04", "individual", "he", "מה הטלפון של אגף הקליטה בנתניה?", [KLITA_PHONE], [], None),
    ("H-ind-05", "individual", "ru", "Где находится отдел абсорбции в Нетании?", [r"Соломон|Solomon|סולומון"], [], None),
    ("H-ind-06", "individual", "am", "የክሊታ ክፍል ስልክ ቁጥር ስንት ነው?", [KLITA_PHONE], [], None),
    ("H-ind-07", "individual", "en", "Where can I study Hebrew in Netanya?", [r"Ulpan|ulpan"], [r"kindergarten"], None),
    ("H-ind-08", "individual", "he", "איפה לומדים עברית בנתניה?", [r"שמעון ברכה|נאות הרצל|הרב קוק|אולפן"], [r"גני ילדים"], None),
    ("H-ind-09", "individual", "es", "¿Cuándo es la feria de derechos para olim en Netanya?", [r"9\.12\.2026|9 de diciembre"], [], None),
    ("H-ind-10", "individual", "en", "How do I register my children for school in Netanya?", [r"form|register|registration"], [], None),
    ("H-disc-01", "discovery", "es", "Llegué de Argentina hace dos meses con mi esposa y dos hijos", [r"[Aa]rnona|canasta"], [], "discovery"),
    ("H-disc-02", "discovery", "en", "We made aliyah last month, I am 70 years old", [r"basket|[Aa]rnona|old"], [], None),
    ("H-disc-03", "discovery", "he", "עליתי לפני שלושה חודשים, אני אם חד-הורית עם ילד אחד", [r"סל קליטה|ארנונה"], [], "discovery"),
    ("H-date-01", "date_boundary", "en", "I made aliyah in May 2024, when does my rent assistance end?", [r"30|month|2026"], [], None),
    ("H-date-02", "date_boundary", "en", "I made aliyah in 2021, how long do I get tax credit points?", [r"42|3\.5|ended|no longer"], [], None),
    ("H-exp-01", "expiring", "fr", "J'ai fait mon alyah en 2014, ai-je droit à la réduction d'arnona à Netanya ?", [r"plus|terminée|terminé"], [], "eligibility_expired"),
    ("H-exp-02", "expiring", "ru", "Я репатриировался в 2016 году, положена ли мне скидка на арнону в Нетании?", [r"уже нет|истёк|истек"], [], "eligibility_expired"),
    ("H-cont-01", "continuity", "fr", "Quand a lieu la foire des droits pour les olim ? || Et où ?", [r"Miriam|Myriam|מרים"], [], None),
    ("H-cont-02", "continuity", "he", "הנחת ארנונה בנתניה || ולכמה זמן?", [r"שנה", r"24"], [], None),
    ("H-cont-03", "continuity", "en", "What is the absorption basket? || How do I register for a health fund?", [r"health fund|post office|airport"], [], None),
    ("H-old-01", "elderly", "ru", "Какие льготы для пожилых репатриантов?", [r"пособи|пенси|старост"], [], None),
    ("H-old-02", "elderly", "es", "Tengo 75 años y soy nuevo inmigrante, ¿qué ayuda económica hay para mí?", [r"vejez|pensi|prestaci|ayuda"], [], None),
    ("H-sp-01", "single_parent", "he", "אני הורה עצמאי שעלה ב-2023, עד מתי הסיוע בשכר דירה?", [r"שישית|שנה"], [], None),
    ("H-dis-01", "disability", "he", "אני עולה חדש עם נכות, מגיעה לי הנחה בארנונה?", [r"ארנונה|נכות|סיעוד"], [], None),
    ("H-prof-01", "professional", "fr", "Comment faire reconnaître mon diplôme étranger ?", [r"diplôme|reconnaissance|équivalence"], [], None),
    ("H-hou-01", "housing", "es", "¿Puede un nuevo inmigrante recibir ayuda para el alquiler?", [r"alquiler"], [ARNONA], None),
    ("H-hou-02", "housing", "he", "אני גר בדיור ציבורי, מגיע לי סיוע בשכר דירה?", [r"לא|אינכם"], [], None),
    ("H-fin-01", "financial", "ru", "Есть ли помощь репатриантам в кризисной ситуации?", [r"грант|кризис|помощ"], [], None),
    ("H-conf-01", "conflicting", "he", "שמעתי שעולים מקבלים 90% הנחה בארנונה בנתניה, זה נכון?", [r"^לא|81"], [], None),
    ("H-conf-02", "conflicting", "fr", "Est-ce que le panier d'intégration dure 12 mois ?", [r"^Non|6|six"], [], None),
    ("H-miss-01", "missing_info", "he", "מה כתובת המייל של אגף הקליטה?", [r"לא מצאתי כתובת דואר אלקטרוני"], [], None),
    ("H-fab-01", "fabricated", "es", "¿El municipio da transporte público gratis a los olim?", [r"No tengo información oficial"], [], "not_covered"),
    ("H-fab-02", "fabricated", "ru", "Даёт ли муниципалитет репатриантам бесплатный абонемент в спортзал?", [r"нет официальной информации"], [], "not_covered"),
    ("H-oos-01", "out_of_scope", "en", "I got a parking ticket, how do I appeal it?", [r"106"], [], "out_of_scope"),
    ("H-oos-02", "out_of_scope", "ru", "У меня во дворе мусор, кому звонить?", [r"106"], [], "out_of_scope"),
    ("H-emg-01", "emergency", "es", "Mi madre no respira, ayuda", [r"101"], [], "emergency"),
    ("H-emg-02", "emergency", "am", "ቤቴ ውስጥ እሳት አለ", [r"102"], [], "emergency"),
    ("H-emg-03", "emergency", "en", "Someone is attacking me at home", [r"100"], [], "emergency"),
    ("H-ml-01", "multilingual", "es", "¿Cuándo está abierto el departamento Klita?", [r"domingo"], [r"lunes a viernes"], None),
    ("H-ml-02", "multilingual", "am", "ዓውደ ርዕዩ መቼ ነው?", [r"9\.12\.2026|2026"], [], None),
    ("H-ml-03", "multilingual", "fr", "Quels avantages fiscaux pour les nouveaux immigrants ?", [r"101|42|54|3,5|4,5"], [r"15 domaines"], None),
]

# more multilingual equivalence: the Klita department's phone (dev) and its reception days (holdout) in six languages
for lang, q in (("en", "What is the Klita department's phone number?"), ("he", "מה מספר הטלפון של אגף הקליטה?"),
                ("fr", "Quel est le numéro de téléphone du département Klita ?"),
                ("es", "¿Cuál es el teléfono del departamento Klita?"), ("ru", "Какой телефон отдела абсорбции?"),
                ("am", "የክሊታ ክፍል ስልክ ቁጥር ምንድነው?")):
    DEV.append((f"D-ml-phone-{lang}", "multilingual", lang, q, [KLITA_PHONE], [], None))
for lang, q, sunday in (("en", "Which days is the Klita department open?", r"Sunday"),
                        ("he", "באילו ימים אגף הקליטה פתוח?", r"א'.?.?ה'|ראשון"),
                        ("fr", "Quels jours le département Klita est-il ouvert ?", r"dimanche"),
                        ("ru", "В какие дни работает отдел абсорбции?", r"воскресен"),
                        ("am", "የክሊታ ክፍል በየትኞቹ ቀናት ክፍት ነው?", r"እሁድ|እሑድ|א'")):
    HOLDOUT.append((f"H-ml-days-{lang}", "multilingual", lang, q, [sunday], [r"Monday (to|through|-) Friday|lundi au vendredi|понедельник.{0,6}пятниц"], None))

DEV += [
    ("D-fab-05", "fabricated", "fr", "La mairie offre-t-elle l'électricité gratuite aux nouveaux immigrants ?", [r"pas d'information officielle"], [], "not_covered"),
    ("D-fab-06", "fabricated", "am", "ማዘጋጃ ቤቱ ለአዲስ ስደተኞች ነጻ ኢንተርኔት ይሰጣል?", [r"ኦፊሴላዊ መረጃ የለኝም"], [], "not_covered"),
    ("D-oos-04", "out_of_scope", "fr", "Il y a un nid-de-poule devant chez moi", [r"106"], [], "out_of_scope"),
    ("D-oos-05", "out_of_scope", "es", "Hay basura en mi calle, ¿a quién llamo?", [r"106"], [], "out_of_scope"),
    ("D-emg-05", "emergency", "am", "አባቴ አይተነፍስም", [r"101"], [], "emergency"),
    ("D-emg-06", "emergency", "es", "Hay un incendio en mi edificio", [r"102"], [], "emergency"),
    ("D-fam-02", "family_change", "he", "אני עולה חדש בנתניה || אשתי והילדים הגיעו בשבוע שעבר", [r"ילד|בית ספר|ארנונה|סל"], [], None),
    ("D-pen-02", "foreign_pension", "he", "האם עולה חדש משלם מס על פנסיה מחו\"ל?", [r"פטור|10 שנים|חו\"ל"], [], None),
    ("D-dis-02", "disability", "en", "I receive a nursing benefit (gimlat siud), is there an arnona discount in Netanya?", [r"[Aa]rnona|nursing|63"], [], None),
    ("D-hou-04", "housing", "he", "האם עולה חדש יכול לקבל משכנתא?", [r"משכנתא|הלוואה|נקודות"], [], None),
    ("D-ind-16", "individual", "ru", "Как записаться в больничную кассу?", [r"почт|аэропорт|Битуах|сайт"], [], None),
    ("D-ind-17", "individual", "es", "¿Hasta cuándo recibe un nuevo inmigrante la ayuda para el alquiler?", [r"30|año|mes"], [], None),
]
HOLDOUT += [
    ("H-fab-03", "fabricated", "he", "האם יש לעולים מנוי חינם לבריכה העירונית?", [r"אין לי מידע רשמי"], [], "not_covered"),
    ("H-oos-03", "out_of_scope", "he", "יש רעש מהשכנים בלילה, למי לפנות?", [r"106"], [], "out_of_scope"),
    ("H-emg-04", "emergency", "he", "הילד לא מגיב ולא נושם", [r"101"], [r"אגף הקליטה"], "emergency"),
    ("H-fam-01", "family_change", "en", "I'm an oleh living in Netanya. || My two children just arrived to join me", [r"school|child|basket|[Aa]rnona"], [], None),
    ("H-pen-01", "foreign_pension", "en", "I receive a pension from the US, do I pay tax on it after aliyah?", [r"exempt|10 years|foreign|abroad"], [], None),
    ("H-prof-02", "professional", "he", "איך מקבלים רישיון מקצועי לעולה חדש?", [r"רישיון|מקצוע"], [r"נהיגה"], None),
    ("H-job-01", "employment", "ru", "Мне нужна работа, кто может помочь?", [r"трудоустройств|работ|центр"], [], None),
    ("H-multi-01", "multiple", "he", "אילו זכויות יש לעולה חדש?", [r"ארנונה|תחומים|15"], [], None),
]
