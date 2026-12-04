"""AMIGO acceptance test set: 66 base scenarios x 6 languages (he, en, fr, es, ru, am) = 396 cases.

Each scenario: (case_id, type, domain, gold record ids, expected behaviour, history, {lang: question}).
* type: faq · personal (personal eligibility) · ambiguous · followup · multi (several domains) · missing (no record
  covers it) · contradictory (records under conflict review) · outdated (asks for a superseded year) · out_of_scope
* gold: the records that answer it. For `faq` / `personal` / `followup` / `multi` the question was written from these
  records (a rephrasing, not their own wording), so retrieval accuracy can be measured. They are proposals until a
  reviewer confirms them (`gold_status: proposed`).
* expected behaviour: answered · clarify · no_knowledge · under_review · out_of_scope
* expected answers are NOT written here: reviewers fill `expected_answer` / `factual_decision` in the review sheet
  (tests/eval/build_acceptance.py writes it). Amharic wording needs a native speaker's check.
"""

L = ("he", "en", "fr", "es", "ru", "am")

CASES = [
    # ---- 1 absorption basket and financial assistance
    ("A001", "faq", 1, ["FAIR-184"], "answered", None, {
        "he": "אני אמא חד הורית שעלתה לא מזמן. כמה כסף מקבלים כשנגמר סל הקליטה?",
        "en": "I'm a single mother who made aliyah recently. How much support do I get once the absorption basket ends?",
        "fr": "Je suis mère célibataire et nouvelle immigrante. Combien d'aide après la fin du panier d'intégration ?",
        "es": "Soy madre soltera y nueva inmigrante. ¿Cuánta ayuda recibo cuando termina la canasta de absorción?",
        "ru": "Я мать-одиночка, недавно репатриировалась. Сколько помощи после окончания корзины абсорбции?",
        "am": "እኔ በቅርቡ የመጣሁ ብቸኛ እናት ነኝ። የመቋቋሚያ ቅርጫት ካለቀ በኋላ ምን ያህል ድጋፍ አገኛለሁ?"}),
    ("A002", "faq", 1, ["FAIR-191"], "answered", None, {
        "he": "אני נוסע לחו\"ל לכמה חודשים. מה יקרה לתשלומי סל הקליטה שלי?",
        "en": "I'm going abroad for a few months. What happens to my absorption basket payments?",
        "fr": "Je pars à l'étranger quelques mois. Que deviennent les versements du panier d'intégration ?",
        "es": "Me voy al extranjero unos meses. ¿Qué pasa con los pagos de la canasta de absorción?",
        "ru": "Я уезжаю за границу на несколько месяцев. Что будет с выплатами корзины абсорбции?",
        "am": "ለጥቂት ወራት ወደ ውጭ አገር እሄዳለሁ። የመቋቋሚያ ቅርጫት ክፍያዬ ምን ይሆናል?"}),
    ("A003", "faq", 1, ["FAIR-186"], "answered", None, {
        "he": "נולדתי בחו\"ל לאבא ישראלי ויש לי אזרחות. מגיע לי סיוע כמו לעולה?",
        "en": "I was born abroad to an Israeli father and I'm a citizen. Do I get the same help as a new immigrant?",
        "fr": "Je suis né à l'étranger d'un père israélien et je suis citoyen. Ai-je droit aux aides des olim ?",
        "es": "Nací en el extranjero de padre israelí y soy ciudadano. ¿Tengo la misma ayuda que un olé?",
        "ru": "Я родился за границей у отца-израильтянина и у меня есть гражданство. Положена ли мне помощь как репатрианту?",
        "am": "ከእስራኤላዊ አባት በውጭ አገር ተወለድኩ፣ ዜግነትም አለኝ። እንደ አዲስ መጤ እርዳታ ይገባኛል?"}),
    # ---- 2 housing and rental assistance
    ("A004", "faq", 2, ["FAIR-061"], "answered", None, {
        "he": "ממתי מתחילים לקבל עזרה בשכר דירה כעולה, ועד מתי?",
        "en": "When does rent assistance for new immigrants start, and how long does it last?",
        "fr": "Quand commence l'aide au loyer pour les nouveaux immigrants et combien de temps dure-t-elle ?",
        "es": "¿Cuándo empieza la ayuda para el alquiler de los nuevos inmigrantes y cuánto dura?",
        "ru": "Когда начинается помощь в оплате съёмной квартиры для репатриантов и сколько она длится?",
        "am": "ለአዲስ መጤዎች የቤት ኪራይ ድጋፍ መቼ ይጀምራል፣ እስከ መቼስ ይቆያል?"}),
    ("A005", "faq", 2, ["FAIR-171"], "answered", None, {
        "he": "אני בהריון. סופרים את התינוק כילד בבקשה לסיוע בשכר דירה?",
        "en": "I'm pregnant. Does the baby count as a child in a rent assistance application?",
        "fr": "Je suis enceinte. Le bébé compte-t-il comme enfant dans la demande d'aide au loyer ?",
        "es": "Estoy embarazada. ¿El bebé cuenta como hijo en la solicitud de ayuda para el alquiler?",
        "ru": "Я беременна. Считается ли будущий ребёнок в заявлении на помощь с арендой?",
        "am": "እርጉዝ ነኝ። ለቤት ኪራይ ድጋፍ ማመልከቻ ያልተወለደው ልጅ እንደ ልጅ ይቆጠራል?"}),
    ("A006", "faq", 2, ["FAIR-174"], "answered", None, {
        "he": "אני עולה עם מוגבלות ומגדלת ילדים לבד. אפשר לקבל דירה ציבורית?",
        "en": "I'm a new immigrant with a disability raising my kids alone. Can I get public housing?",
        "fr": "Je suis nouvelle immigrante handicapée et j'élève seule mes enfants. Puis-je obtenir un logement public ?",
        "es": "Soy nueva inmigrante con discapacidad y crío sola a mis hijos. ¿Puedo obtener vivienda pública?",
        "ru": "Я репатриантка с инвалидностью и одна воспитываю детей. Могу ли я получить государственное жильё?",
        "am": "አካል ጉዳተኛ አዲስ መጤ ነኝ፣ ልጆቼንም ብቻዬን አሳድጋለሁ። የመንግሥት ቤት ማግኘት እችላለሁ?"}),
    # ---- 3 arnona discounts
    ("A007", "faq", 3, ["FAIR-032"], "answered", None, {
        "he": "עולה חדש בנתניה — בכמה אחוזים יורדת הארנונה ולכמה חודשים?",
        "en": "New immigrant in Netanya: by what percent is the arnona reduced, and for how many months?",
        "fr": "Nouvel immigrant à Netanya : de combien l'arnona est-elle réduite et pendant combien de mois ?",
        "es": "Nuevo inmigrante en Netanya: ¿en qué porcentaje se reduce la arnona y por cuántos meses?",
        "ru": "Новый репатриант в Нетании: на сколько процентов снижается арнона и на сколько месяцев?",
        "am": "በኔታንያ ያለ አዲስ መጤ፦ አርኖና በስንት በመቶ ይቀንሳል፣ ለስንት ወራት?"}),
    ("A008", "faq", 3, ["FAIR-074"], "answered", None, {
        "he": "חשבון הארנונה עדיין רשום על בעל הדירה. איך מעבירים אותו על שמי?",
        "en": "The arnona bill is still in my landlord's name. How do I transfer it to my name?",
        "fr": "La facture d'arnona est encore au nom du propriétaire. Comment la mettre à mon nom ?",
        "es": "La factura de arnona sigue a nombre del propietario. ¿Cómo la paso a mi nombre?",
        "ru": "Счёт за арнону всё ещё на имя хозяина квартиры. Как переписать его на себя?",
        "am": "የአርኖና ሂሳቡ አሁንም በቤቱ ባለቤት ስም ነው። ወደ ስሜ እንዴት አዛውረዋለሁ?"}),
    ("A009", "faq", 3, ["FAIR-098"], "answered", None, {
        "he": "אני פנסיונר בנתניה ומקבל השלמת הכנסה לקצבת זקנה. יש לי הנחה בארנונה?",
        "en": "I'm a retiree in Netanya receiving income supplement with my old-age pension. Is there an arnona discount?",
        "fr": "Je suis retraité à Netanya avec complément de revenu à la pension de vieillesse. Ai-je une réduction d'arnona ?",
        "es": "Soy jubilado en Netanya y recibo complemento de ingresos con la pensión de vejez. ¿Tengo descuento de arnona?",
        "ru": "Я пенсионер в Нетании и получаю надбавку к пенсии по старости. Есть ли скидка на арнону?",
        "am": "በኔታንያ የምኖር ጡረተኛ ነኝ፣ ከእርጅና አበል ጋር የገቢ ማሟያ አገኛለሁ። የአርኖና ቅናሽ አለኝ?"}),
    # ---- 4 employment and vocational training
    ("A010", "faq", 4, ["FAIR-264"], "answered", None, {
        "he": "מה צריך להביא איתי לפגישה הראשונה בלשכת התעסוקה?",
        "en": "What should I bring to my first visit at the employment service office?",
        "fr": "Que dois-je apporter lors de mon premier rendez-vous au service de l'emploi ?",
        "es": "¿Qué debo llevar a mi primera visita a la oficina del servicio de empleo?",
        "ru": "Что взять с собой на первый визит в службу занятости?",
        "am": "ለመጀመሪያ ጊዜ ወደ የሥራ ስምሪት ቢሮ ስሄድ ምን ይዤ መሄድ አለብኝ?"}),
    ("A011", "faq", 4, ["FAIR-176"], "answered", None, {
        "he": "משרד העלייה עוזר לממן קורס מקצועי? שמעתי על שובר",
        "en": "Does the Aliyah Ministry help pay for a vocational course? I heard about a voucher",
        "fr": "Le ministère de l'Alya aide-t-il à financer une formation professionnelle ? J'ai entendu parler d'un bon",
        "es": "¿El Ministerio de Aliá ayuda a pagar un curso profesional? Oí hablar de un vale",
        "ru": "Помогает ли министерство алии оплатить профессиональный курс? Слышал про ваучер",
        "am": "የአሊያ ሚኒስቴር የሙያ ሥልጠና ወጪን ይደግፋል? ስለ ቫውቸር ሰምቻለሁ"}),
    ("A012", "faq", 4, ["FAIR-135"], "answered", None, {
        "he": "איך אני בודק שהרישיון המקצועי שלי בתוקף בישראל?",
        "en": "How can I check whether my professional license is active in Israel?",
        "fr": "Comment vérifier si ma licence professionnelle est active en Israël ?",
        "es": "¿Cómo compruebo si mi licencia profesional está activa en Israel?",
        "ru": "Как проверить, действует ли моя профессиональная лицензия в Израиле?",
        "am": "የሙያ ፈቃዴ በእስራኤል ንቁ መሆኑን እንዴት አረጋግጣለሁ?"}),
    # ---- 5 education and child registration
    ("A013", "faq", 5, ["FAIR-097"], "answered", None, {
        "he": "הגענו לנתניה באמצע השנה עם ילד בגן. מה צריך כדי לרשום אותו?",
        "en": "We arrived in Netanya mid-year with a kindergarten-age child. What's needed to register him?",
        "fr": "Nous sommes arrivés à Netanya en cours d'année avec un enfant d'âge maternelle. Que faut-il pour l'inscrire ?",
        "es": "Llegamos a Netanya a mitad de año con un niño en edad de jardín. ¿Qué se necesita para inscribirlo?",
        "ru": "Мы приехали в Нетанию посреди года с ребёнком садикового возраста. Что нужно для записи?",
        "am": "በዓመቱ መካከል የመዋዕለ ሕፃናት ዕድሜ ካለው ልጅ ጋር ኔታንያ ደረስን። ለማስመዝገብ ምን ያስፈልጋል?"}),
    ("A014", "faq", 5, ["FAIR-075"], "answered", None, {
        "he": "איך רושמים את הבת שלי לבית ספר יסודי אחרי שעברנו לנתניה?",
        "en": "How do I enroll my daughter in elementary school after moving to Netanya?",
        "fr": "Comment inscrire ma fille à l'école primaire après notre arrivée à Netanya ?",
        "es": "¿Cómo inscribo a mi hija en la escuela primaria tras mudarnos a Netanya?",
        "ru": "Как записать дочь в начальную школу после переезда в Нетанию?",
        "am": "ወደ ኔታንያ ከተዛወርን በኋላ ልጄን የመጀመሪያ ደረጃ ትምህርት ቤት እንዴት አስመዘግባለሁ?"}),
    ("A015", "faq", 5, ["FAIR-208"], "answered", None, {
        "he": "יש לילדים עולים בבית ספר יסודי תגבור אחר הצהריים?",
        "en": "Is there afternoon tutoring for immigrant children in elementary school?",
        "fr": "Y a-t-il du soutien scolaire l'après-midi pour les enfants immigrants en primaire ?",
        "es": "¿Hay refuerzo escolar por la tarde para niños inmigrantes de primaria?",
        "ru": "Есть ли дополнительные занятия после уроков для детей-репатриантов в начальной школе?",
        "am": "በመጀመሪያ ደረጃ ለሚማሩ አዲስ መጤ ልጆች ከሰዓት በኋላ ተጨማሪ ትምህርት አለ?"}),
    # ---- 6 higher education
    ("A016", "faq", 6, ["FAIR-187"], "answered", None, {
        "he": "אני עולה צעיר ורוצה תואר ראשון. המדינה משלמת שכר לימוד? עד איזה גיל?",
        "en": "I'm a young immigrant who wants a bachelor's degree. Does the state pay tuition, and up to what age?",
        "fr": "Je suis un jeune immigrant et je veux faire une licence. L'État paie-t-il les frais, et jusqu'à quel âge ?",
        "es": "Soy un joven inmigrante y quiero una licenciatura. ¿El Estado paga la matrícula y hasta qué edad?",
        "ru": "Я молодой репатриант и хочу получить первую степень. Оплачивает ли государство учёбу и до какого возраста?",
        "am": "የመጀመሪያ ዲግሪ የምፈልግ ወጣት አዲስ መጤ ነኝ። መንግሥት የትምህርት ክፍያ ይከፍላል? እስከ ስንት ዓመት?"}),
    ("A017", "faq", 6, ["FAIR-168"], "answered", None, {
        "he": "מה קורה למלגה שלי אם לא אסיים את שעות ההתנדבות?",
        "en": "What happens to my scholarship if I don't finish the volunteering hours?",
        "fr": "Que devient ma bourse si je ne termine pas les heures de bénévolat ?",
        "es": "¿Qué pasa con mi beca si no completo las horas de voluntariado?",
        "ru": "Что будет со стипендией, если я не выполню часы волонтёрства?",
        "am": "የበጎ ፈቃድ ሰዓቶቹን ካላጠናቀቅሁ ነፃ የትምህርት ዕድሌ ምን ይሆናል?"}),
    ("A018", "faq", 6, ["FAIR-024"], "answered", None, {
        "he": "אני לומד תואר מרחוק ועוד גר בחו\"ל. אפשר לקבל מלגה?",
        "en": "I'm studying for a degree remotely and still live abroad. Can I get a scholarship?",
        "fr": "J'étudie à distance et je vis encore à l'étranger. Puis-je obtenir une bourse ?",
        "es": "Estudio a distancia y todavía vivo en el extranjero. ¿Puedo obtener una beca?",
        "ru": "Я учусь дистанционно и ещё живу за границей. Могу ли я получить стипендию?",
        "am": "ዲግሪዬን በርቀት እየተማርኩ ነው፣ አሁንም በውጭ አገር እኖራለሁ። ነፃ የትምህርት ዕድል ማግኘት እችላለሁ?"}),
    # ---- 7 Hebrew studies and ulpan
    ("A019", "faq", 7, ["FAIR-180"], "answered", None, {
        "he": "גמרתי אולפן א'. יש המשך של עברית לעבודה?",
        "en": "I finished Ulpan Aleph. Is there a follow-up course in Hebrew for work?",
        "fr": "J'ai terminé l'oulpan Aleph. Y a-t-il une suite en hébreu professionnel ?",
        "es": "Terminé el ulpán Alef. ¿Hay un curso de hebreo para el trabajo después?",
        "ru": "Я окончил ульпан алеф. Есть ли продолжение — иврит для работы?",
        "am": "ኡልፓን አሌፍን ጨርሻለሁ። ለሥራ የሚሆን የዕብራይስጥ ቀጣይ ኮርስ አለ?"}),
    ("A020", "faq", 7, ["FAIR-206"], "answered", None, {
        "he": "באילו שעות לומדים באולפן הבינלאומי בנתניה? יש כיתה לגמלאים?",
        "en": "What are the class hours at the international ulpan in Netanya? Is there a class for retirees?",
        "fr": "Quels sont les horaires de l'oulpan international de Netanya ? Y a-t-il une classe pour retraités ?",
        "es": "¿Qué horarios tiene el ulpán internacional de Netanya? ¿Hay una clase para jubilados?",
        "ru": "Какое расписание в международном ульпане Нетании? Есть ли группа для пенсионеров?",
        "am": "በኔታንያ ዓለም አቀፍ ኡልፓን የትምህርት ሰዓቱ መቼ ነው? ለጡረተኞች ክፍል አለ?"}),
    ("A021", "faq", 7, ["FAIR-009"], "answered", None, {
        "he": "אם אני לומד עברית באולפן פרטי, מקבלים על זה החזר?",
        "en": "If I study Hebrew at a private ulpan, can I get reimbursed?",
        "fr": "Si j'apprends l'hébreu dans un oulpan privé, puis-je être remboursé ?",
        "es": "Si estudio hebreo en un ulpán privado, ¿me lo reembolsan?",
        "ru": "Если я учу иврит в частном ульпане, можно получить компенсацию?",
        "am": "ዕብራይስጥን በግል ኡልፓን ብማር ገንዘቤ ይመለስልኛል?"}),
    # ---- 8 healthcare and health insurance
    ("A022", "faq", 8, ["FAIR-048"], "answered", None, {
        "he": "עליתי השבוע. איך אני נכנס לקופת חולים?",
        "en": "I arrived this week. How do I join a health fund (kupat holim)?",
        "fr": "Je suis arrivé cette semaine. Comment m'inscrire à une caisse maladie ?",
        "es": "Llegué esta semana. ¿Cómo me inscribo en una caja de salud (kupat jolim)?",
        "ru": "Я приехал на этой неделе. Как записаться в больничную кассу?",
        "am": "በዚህ ሳምንት ደረስኩ። የጤና ፈንድ (ኩፓት ሖሊም) እንዴት እቀላቀላለሁ?"}),
    ("A023", "faq", 8, ["FAIR-132"], "answered", None, {
        "he": "מי לא צריך לחכות לביטוח בריאות כשהוא חוזר לארץ?",
        "en": "Who is exempt from the health insurance waiting period on returning to Israel?",
        "fr": "Qui est dispensé du délai d'attente pour l'assurance maladie au retour en Israël ?",
        "es": "¿Quién está exento del período de espera del seguro de salud al volver a Israel?",
        "ru": "Кто освобождён от периода ожидания медицинской страховки при возвращении в Израиль?",
        "am": "ወደ እስራኤል ሲመለሱ ከጤና መድን የመጠባበቂያ ጊዜ ነፃ የሆኑት እነማን ናቸው?"}),
    ("A024", "faq", 8, ["FAIR-133"], "answered", None, {
        "he": "אני בתקופת המתנה לביטוח בריאות. אם אסע לחו\"ל, הספירה נעצרת?",
        "en": "I'm in the health insurance waiting period. If I travel abroad, does the count stop?",
        "fr": "Je suis en période d'attente pour l'assurance maladie. Si je voyage, le décompte s'arrête-t-il ?",
        "es": "Estoy en el período de espera del seguro de salud. Si viajo al extranjero, ¿se detiene el conteo?",
        "ru": "У меня период ожидания медстраховки. Если я уеду за границу, отсчёт остановится?",
        "am": "የጤና መድን መጠባበቂያ ጊዜ ላይ ነኝ። ወደ ውጭ ብጓዝ ቆጠራው ይቆማል?"}),
    # ---- 9 National Insurance and benefits
    ("A025", "faq", 9, ["FAIR-226"], "answered", None, {
        "he": "כמה קצבת ילדים משלמים השנה על כל ילד?",
        "en": "How much child allowance is paid this year per child?",
        "fr": "Quel est le montant des allocations familiales cette année par enfant ?",
        "es": "¿Cuánto es la asignación por hijo este año por cada niño?",
        "ru": "Какое пособие на ребёнка выплачивают в этом году за каждого ребёнка?",
        "am": "በዚህ ዓመት ለእያንዳንዱ ልጅ የልጆች አበል ምን ያህል ይከፈላል?"}),
    ("A026", "faq", 9, ["FAIR-088"], "answered", None, {
        "he": "עליתי כשכבר הייתי בגיל פנסיה ואני צריך עזרה בבית. יש גמלה לזה?",
        "en": "I made aliyah after retirement age and need help at home. Is there a benefit for that?",
        "fr": "J'ai fait l'alya après l'âge de la retraite et j'ai besoin d'aide à domicile. Existe-t-il une allocation ?",
        "es": "Hice aliá después de la edad de jubilación y necesito ayuda en casa. ¿Hay una prestación?",
        "ru": "Я репатриировался после пенсионного возраста и нуждаюсь в помощи дома. Есть ли пособие?",
        "am": "የጡረታ ዕድሜ ካለፈ በኋላ ነው የመጣሁት፣ በቤት ውስጥ እርዳታ ያስፈልገኛል። ለዚህ አበል አለ?"}),
    ("A027", "faq", 9, ["FAIR-222"], "answered", None, {
        "he": "ביטוח לאומי דחה לי תביעה. איך מגישים ערעור ותוך כמה זמן?",
        "en": "National Insurance rejected my claim. How do I appeal, and by when?",
        "fr": "Bituah Leumi a rejeté ma demande. Comment faire appel et dans quel délai ?",
        "es": "El Seguro Nacional rechazó mi solicitud. ¿Cómo apelo y en qué plazo?",
        "ru": "Битуах леуми отклонил мой иск. Как подать апелляцию и в какой срок?",
        "am": "ብሔራዊ መድን ጥያቄዬን ውድቅ አደረገ። ይግባኝ እንዴት እና እስከ መቼ አቀርባለሁ?"}),
    # ---- 10 taxation
    ("A028", "faq", 10, ["FAIR-342"], "answered", None, {
        "he": "כמה נקודות זיכוי ממס מקבל עולה חדש, וכמה שנים?",
        "en": "How many tax credit points does a new immigrant get, and for how many years?",
        "fr": "Combien de points de crédit d'impôt reçoit un nouvel immigrant, et pendant combien d'années ?",
        "es": "¿Cuántos puntos de crédito fiscal recibe un nuevo inmigrante y durante cuántos años?",
        "ru": "Сколько налоговых баллов получает новый репатриант и на сколько лет?",
        "am": "አዲስ መጤ ስንት የግብር ቅናሽ ነጥቦች ያገኛል፣ ለስንት ዓመታትስ?"}),
    ("A029", "faq", 10, ["FAIR-344"], "answered", None, {
        "he": "המעסיק לא נתן לי את נקודות הזיכוי של עולה בתלוש. אפשר לקבל את זה בחזרה?",
        "en": "My employer didn't apply my immigrant tax credit points on the payslip. Can I get it back?",
        "fr": "Mon employeur n'a pas appliqué mes points de crédit d'olé sur la fiche de paie. Puis-je les récupérer ?",
        "es": "Mi empleador no aplicó mis puntos de crédito de inmigrante en la nómina. ¿Puedo recuperarlos?",
        "ru": "Работодатель не учёл мои налоговые баллы репатрианта в зарплате. Можно вернуть?",
        "am": "አሠሪዬ የአዲስ መጤ የግብር ቅናሽ ነጥቦቼን በደሞዝ ወረቀቱ ላይ አላስገባም። መልሶ ማግኘት እችላለሁ?"}),
    ("A030", "faq", 10, ["FAIR-349"], "answered", None, {
        "he": "עליתי השנה. אני צריך לדווח למס הכנסה על הכסף והנכסים שלי בחו\"ל?",
        "en": "I immigrated this year. Do I have to report my income and assets abroad to the tax authority?",
        "fr": "J'ai immigré cette année. Dois-je déclarer mes revenus et biens à l'étranger au fisc ?",
        "es": "Emigré a Israel este año. ¿Debo declarar a Hacienda mis ingresos y bienes en el extranjero?",
        "ru": "Я репатриировался в этом году. Нужно ли сообщать в налоговую о доходах и имуществе за границей?",
        "am": "በዚህ ዓመት ነው የመጣሁት። በውጭ አገር ያለኝን ገቢና ንብረት ለግብር ባለሥልጣን ማሳወቅ አለብኝ?"}),
    # ---- 11 customs and personal imports
    ("A031", "faq", 11, ["FAIR-354"], "answered", None, {
        "he": "אילו מכשירי חשמל אפשר להביא בלי מס כעולה, וכמה מכל אחד?",
        "en": "Which electrical appliances can a new immigrant bring tax-free, and how many of each?",
        "fr": "Quels appareils électriques un nouvel immigrant peut-il apporter sans taxes, et en quelle quantité ?",
        "es": "¿Qué electrodomésticos puede traer un nuevo inmigrante sin impuestos y cuántos de cada uno?",
        "ru": "Какую бытовую технику репатриант может ввезти без пошлины и в каком количестве?",
        "am": "አዲስ መጤ ከቀረጥ ነፃ ምን ዓይነት የኤሌክትሪክ ዕቃዎችን፣ ስንትስ ማምጣት ይችላል?"}),
    ("A032", "faq", 11, ["FAIR-356"], "answered", None, {
        "he": "עד מתי אפשר לנצל את הפטור ממכס, והאם שירות בצבא מאריך את הזמן?",
        "en": "Until when can I use my customs exemption, and does army service extend it?",
        "fr": "Jusqu'à quand puis-je utiliser mon exemption de douane, et le service militaire la prolonge-t-il ?",
        "es": "¿Hasta cuándo puedo usar mi exención aduanera y el servicio militar la extiende?",
        "ru": "До какого срока можно воспользоваться таможенной льготой и продлевает ли её служба в армии?",
        "am": "የጉምሩክ ነፃነቴን እስከ መቼ መጠቀም እችላለሁ፣ የሠራዊት አገልግሎትስ ያራዝመዋል?"}),
    ("A033", "faq", 11, ["FAIR-361"], "answered", None, {
        "he": "אני מגיע עם הרבה מזומן. צריך להצהיר עליו בנמל התעופה?",
        "en": "I'm arriving with a lot of cash. Do I need to declare it at the airport?",
        "fr": "J'arrive avec beaucoup d'argent liquide. Dois-je le déclarer à l'aéroport ?",
        "es": "Llego con mucho dinero en efectivo. ¿Tengo que declararlo en el aeropuerto?",
        "ru": "Я приезжаю с большой суммой наличных. Нужно ли декларировать их в аэропорту?",
        "am": "ብዙ ጥሬ ገንዘብ ይዤ እመጣለሁ። በአውሮፕላን ማረፊያ ማሳወቅ አለብኝ?"}),
    # ---- 12 welfare and social services
    ("A034", "faq", 12, ["FAIR-103"], "answered", None, {
        "he": "פנייה לרווחה עולה כסף? מה צריך להביא?",
        "en": "Does it cost money to go to the welfare department? What should I bring?",
        "fr": "S'adresser aux services sociaux est-il payant ? Que faut-il apporter ?",
        "es": "¿Cuesta dinero acudir a los servicios sociales? ¿Qué debo llevar?",
        "ru": "Платно ли обращение в отдел социального обеспечения? Что нужно принести?",
        "am": "ወደ ማኅበራዊ ደኅንነት ክፍል መሄድ ክፍያ አለው? ምን ይዤ መሄድ አለብኝ?"}),
    ("A035", "faq", 12, ["FAIR-192"], "answered", None, {
        "he": "מי יכול להצטרף לקליטה מיטיבה, ועד כמה שנים אחרי שעלה?",
        "en": "Who can join the Klita Meitiva program, and up to how many years after aliyah?",
        "fr": "Qui peut rejoindre le programme Klita Meitiva, et jusqu'à combien d'années après l'alya ?",
        "es": "¿Quién puede unirse al programa Klitá Meitivá y hasta cuántos años después de la aliá?",
        "ru": "Кто может участвовать в программе «Клита мейтива» и до скольких лет после репатриации?",
        "am": "የክሊታ መይጢቫ ፕሮግራምን ማን መቀላቀል ይችላል፣ ከመጡ በኋላ እስከ ስንት ዓመት?"}),
    ("A036", "faq", 12, ["FAIR-128"], "answered", None, {
        "he": "איפה בנתניה עוזרים למלא טפסים ולקרוא מכתבים ברוסית?",
        "en": "Where in Netanya can I get help filling in forms and reading letters in my language?",
        "fr": "Où à Netanya peut-on m'aider à remplir des formulaires et lire des lettres dans ma langue ?",
        "es": "¿Dónde en Netanya me ayudan a llenar formularios y leer cartas en mi idioma?",
        "ru": "Где в Нетании помогут заполнить бланки и прочитать письма на русском?",
        "am": "በኔታንያ ቅጾችን ለመሙላትና ደብዳቤዎችን በቋንቋዬ ለማንበብ የት እርዳታ አገኛለሁ?"}),
    # ---- 13 entrepreneurship and business
    ("A037", "faq", 13, ["FAIR-145"], "answered", None, {
        "he": "לפני שאני שוכר חנות בנתניה, איך יודעים אם מותר לפתוח שם עסק?",
        "en": "Before renting a shop in Netanya, how do I find out whether a business may operate there?",
        "fr": "Avant de louer une boutique à Netanya, comment savoir si l'on peut y exploiter un commerce ?",
        "es": "Antes de alquilar un local en Netanya, ¿cómo sé si se permite abrir un negocio allí?",
        "ru": "Перед арендой магазина в Нетании как узнать, разрешено ли там вести бизнес?",
        "am": "በኔታንያ ሱቅ ከመከራየቴ በፊት እዚያ ንግድ መክፈት እንደሚፈቀድ እንዴት አውቃለሁ?"}),
    ("A038", "faq", 13, ["FAIR-091"], "answered", None, {
        "he": "עד כמה זמן אחרי העלייה אפשר לקבל תמיכה בהקמת סטארט-אפ?",
        "en": "How long after aliyah can I still get support for founding a startup?",
        "fr": "Combien de temps après l'alya puis-je encore obtenir une aide pour créer une startup ?",
        "es": "¿Cuánto tiempo después de la aliá puedo recibir apoyo para fundar una startup?",
        "ru": "Сколько времени после репатриации можно получить поддержку для создания стартапа?",
        "am": "ከመጣሁ በኋላ እስከ ስንት ጊዜ ጀማሪ ኩባንያ (ስታርትአፕ) ለማቋቋም ድጋፍ ማግኘት እችላለሁ?"}),
    ("A039", "faq", 13, ["FAIR-146"], "answered", None, {
        "he": "אני קונה עסק שכבר פועל בנתניה. צריך רישיון עסק חדש?",
        "en": "I'm buying a business that already operates in Netanya. Do I need a new business license?",
        "fr": "J'achète un commerce déjà en activité à Netanya. Faut-il une nouvelle licence ?",
        "es": "Compro un negocio que ya funciona en Netanya. ¿Necesito una nueva licencia?",
        "ru": "Я покупаю действующий бизнес в Нетании. Нужна ли новая лицензия на бизнес?",
        "am": "በኔታንያ የሚሠራ ንግድ እየገዛሁ ነው። አዲስ የንግድ ፈቃድ ያስፈልገኛል?"}),
    # ---- 14 military service
    ("A040", "faq", 14, ["FAIR-188"], "answered", None, {
        "he": "אני חייל בודד עולה. כמה מענק חודשי מקבלים ממשרד העלייה?",
        "en": "I'm a lone soldier and a new immigrant. How much is the monthly grant from the Aliyah Ministry?",
        "fr": "Je suis soldat isolé et nouvel immigrant. Quel est le montant de l'allocation mensuelle du ministère de l'Alya ?",
        "es": "Soy soldado solitario y nuevo inmigrante. ¿Cuánto es la subvención mensual del Ministerio de Aliá?",
        "ru": "Я одинокий солдат и репатриант. Какое ежемесячное пособие от министерства алии?",
        "am": "ብቸኛ ወታደርና አዲስ መጤ ነኝ። ከአሊያ ሚኒስቴር ወርሃዊ ድጎማው ስንት ነው?"}),
    ("A041", "faq", 14, ["FAIR-209"], "answered", None, {
        "he": "הבן שלי עומד להתגייס ואין לו משפחה בארץ. העירייה בנתניה עוזרת לו?",
        "en": "My son is about to enlist and has no family in Israel. Does the Netanya municipality help him?",
        "fr": "Mon fils va s'enrôler et n'a pas de famille en Israël. La mairie de Netanya l'aide-t-elle ?",
        "es": "Mi hijo está por enlistarse y no tiene familia en Israel. ¿Lo ayuda el municipio de Netanya?",
        "ru": "Мой сын скоро призывается, и у него нет семьи в Израиле. Помогает ли ему мэрия Нетании?",
        "am": "ልጄ ሊመዘገብ (ሊቀጠር) ነው፣ በእስራኤልም ቤተሰብ የለውም። የኔታንያ ማዘጋጃ ቤት ይረዳዋል?"}),
    # ---- 15 Netanya municipal services
    ("A042", "faq", 15, ["FAIR-202"], "answered", None, {
        "he": "איך יוצרים קשר עם אגף הקליטה של העירייה ובאילו שפות עונים שם?",
        "en": "How do I contact the municipality's absorption department, and in which languages do they answer?",
        "fr": "Comment contacter le service d'intégration de la mairie et dans quelles langues répondent-ils ?",
        "es": "¿Cómo contacto con el departamento de absorción del municipio y en qué idiomas atienden?",
        "ru": "Как связаться с отделом абсорбции мэрии и на каких языках там отвечают?",
        "am": "የማዘጋጃ ቤቱን የመቋቋሚያ ክፍል እንዴት አገኛለሁ፣ በየትኞቹ ቋንቋዎችስ ይመልሳሉ?"}),
    ("A043", "faq", 15, ["FAIR-316"], "answered", None, {
        "he": "יש לי רישיון נהיגה מחו\"ל. אצטרך לעשות טסט כדי להמיר אותו?",
        "en": "I have a foreign driver's license. Will I need a driving test to convert it?",
        "fr": "J'ai un permis de conduire étranger. Devrai-je passer un examen pour le convertir ?",
        "es": "Tengo licencia de conducir extranjera. ¿Tendré que hacer un examen para convalidarla?",
        "ru": "У меня иностранные водительские права. Нужно ли сдавать экзамен для замены?",
        "am": "የውጭ አገር መንጃ ፈቃድ አለኝ። ለመቀየር የመንዳት ፈተና ያስፈልገኛል?"}),
    ("A044", "faq", 15, ["FAIR-330"], "answered", None, {
        "he": "עברתי לנתניה. איך משנים את הכתובת בתעודת הזהות?",
        "en": "I moved to Netanya. How do I change the address on my ID card?",
        "fr": "J'ai déménagé à Netanya. Comment changer l'adresse sur ma carte d'identité ?",
        "es": "Me mudé a Netanya. ¿Cómo cambio la dirección en mi documento de identidad?",
        "ru": "Я переехал в Нетанию. Как поменять адрес в удостоверении личности?",
        "am": "ወደ ኔታንያ ተዛወርኩ። በመታወቂያ ካርዴ ላይ ያለውን አድራሻ እንዴት እቀይራለሁ?"}),
    # ---- personal eligibility: the answer may describe conditions, never decide
    ("P001", "personal", 2, ["FAIR-173"], "answered", None, {
        "he": "עליתי לפני שנה וחצי עם שני ילדים. מגיע לי סיוע בשכר דירה? כמה בדיוק אקבל?",
        "en": "I made aliyah a year and a half ago with two children. Am I entitled to rent assistance? Exactly how much will I get?",
        "fr": "J'ai fait l'alya il y a un an et demi avec deux enfants. Ai-je droit à l'aide au loyer ? Combien exactement ?",
        "es": "Hice aliá hace un año y medio con dos hijos. ¿Tengo derecho a ayuda para el alquiler? ¿Cuánto exactamente?",
        "ru": "Я репатриировался полтора года назад с двумя детьми. Положена ли мне помощь с арендой? Сколько именно?",
        "am": "ከአንድ ዓመት ተኩል በፊት ከሁለት ልጆች ጋር መጣሁ። የቤት ኪራይ ድጋፍ ይገባኛል? በትክክል ስንት አገኛለሁ?"}),
    ("P002", "personal", 3, ["FAIR-032", "FAIR-034"], "answered", None, {
        "he": "גרתי שנה במרכז קליטה ועכשיו שכרתי דירה בנתניה. אני זכאי להנחה בארנונה?",
        "en": "I lived in an absorption center for a year and now rent in Netanya. Am I eligible for an arnona discount?",
        "fr": "J'ai vécu un an dans un centre d'intégration et je loue maintenant à Netanya. Ai-je droit à la réduction d'arnona ?",
        "es": "Viví un año en un centro de absorción y ahora alquilo en Netanya. ¿Tengo derecho al descuento de arnona?",
        "ru": "Я год жил в центре абсорбции, а теперь снимаю квартиру в Нетании. Положена ли мне скидка на арнону?",
        "am": "ለአንድ ዓመት በመቋቋሚያ ማዕከል ኖርኩ፣ አሁን በኔታንያ ቤት ተከራይቻለሁ። የአርኖና ቅናሽ ይገባኛል?"}),
    ("P003", "personal", 9, ["FAIR-160", "FAIR-161"], "answered", None, {
        "he": "אני בן 71, עליתי לפני שנתיים ומקבל סל קליטה. אני זכאי לגמלת אזרח ותיק מיוחדת?",
        "en": "I'm 71, made aliyah two years ago and receive the absorption basket. Am I eligible for the special senior citizen benefit?",
        "fr": "J'ai 71 ans, j'ai fait l'alya il y a deux ans et je reçois le panier. Ai-je droit à l'allocation spéciale de personne âgée ?",
        "es": "Tengo 71 años, hice aliá hace dos años y recibo la canasta. ¿Tengo derecho a la prestación especial para adultos mayores?",
        "ru": "Мне 71 год, я репатриировался два года назад и получаю корзину. Положено ли мне специальное пособие пожилым?",
        "am": "71 ዓመቴ ነው፣ ከሁለት ዓመት በፊት መጥቼ የመቋቋሚያ ቅርጫት አገኛለሁ። ልዩ የአረጋውያን አበል ይገባኛል?"}),
    # ---- ambiguous: too vague to answer without asking
    ("Q001", "ambiguous", None, [], "clarify", None, {
        "he": "כמה זה עולה?", "en": "How much does it cost?", "fr": "Ça coûte combien ?", "es": "¿Cuánto cuesta?",
        "ru": "Сколько это стоит?", "am": "ስንት ያስከፍላል?"}),
    ("Q002", "ambiguous", None, [], "clarify", None, {
        "he": "מגיעה לי הנחה?", "en": "Do I get a discount?", "fr": "J'ai droit à une réduction ?",
        "es": "¿Tengo descuento?", "ru": "Мне положена скидка?", "am": "ቅናሽ ይገባኛል?"}),
    ("Q003", "ambiguous", None, [], "clarify", None, {
        "he": "איך מגישים בקשה?", "en": "How do I apply?", "fr": "Comment faire la demande ?",
        "es": "¿Cómo lo solicito?", "ru": "Как подать заявление?", "am": "እንዴት ነው የማመለክተው?"}),
    # ---- follow-up: only answerable with the previous turn
    ("F001", "followup", 3, ["FAIR-033"], "answered", {
        "he": "כמה הנחה בארנונה מקבל עולה חדש בנתניה?", "en": "How much arnona discount does a new immigrant get in Netanya?",
        "fr": "Quelle réduction d'arnona pour un nouvel immigrant à Netanya ?", "es": "¿Cuánto descuento de arnona recibe un nuevo inmigrante en Netanya?",
        "ru": "Какую скидку на арнону получает новый репатриант в Нетании?", "am": "በኔታንያ አዲስ መጤ ምን ያህል የአርኖና ቅናሽ ያገኛል?"}, {
        "he": "ואילו מסמכים צריך בשביל זה?", "en": "And which documents do I need for it?",
        "fr": "Et quels documents faut-il pour ça ?", "es": "¿Y qué documentos necesito para eso?",
        "ru": "А какие документы для этого нужны?", "am": "ለዚህስ ምን ሰነዶች ያስፈልጋሉ?"}),
    ("F002", "followup", 4, ["FAIR-263"], "answered", {
        "he": "מה צריך להביא ללשכת התעסוקה בפעם הראשונה?", "en": "What do I bring to the employment office the first time?",
        "fr": "Que faut-il apporter au service de l'emploi la première fois ?", "es": "¿Qué llevo a la oficina de empleo la primera vez?",
        "ru": "Что взять в службу занятости в первый раз?", "am": "ለመጀመሪያ ጊዜ ወደ ሥራ ስምሪት ቢሮ ምን ይዤ እሄዳለሁ?"}, {
        "he": "ואיפה היא נמצאת בנתניה?", "en": "And where is it in Netanya?", "fr": "Et où se trouve-t-il à Netanya ?",
        "es": "¿Y dónde está en Netanya?", "ru": "А где она находится в Нетании?", "am": "በኔታንያ የት ነው የሚገኘው?"}),
    ("F003", "followup", 11, ["FAIR-355"], "answered", {
        "he": "אילו מוצרי חשמל עולה יכול להביא בפטור?", "en": "Which appliances can a new immigrant bring tax-free?",
        "fr": "Quels appareils un nouvel immigrant peut-il apporter en franchise ?", "es": "¿Qué electrodomésticos puede traer libres de impuestos un inmigrante?",
        "ru": "Какую технику репатриант может ввезти без пошлины?", "am": "አዲስ መጤ ከቀረጥ ነፃ ምን ዕቃዎች ማምጣት ይችላል?"}, {
        "he": "וכמה משלוחים מותר?", "en": "And how many shipments are allowed?", "fr": "Et combien d'envois sont autorisés ?",
        "es": "¿Y cuántos envíos se permiten?", "ru": "А сколько отправок разрешено?", "am": "ስንት ጭነቶችስ ይፈቀዳሉ?"}),
    # ---- several domains in one question
    ("M001", "multi", 2, ["FAIR-248"], "answered", None, {
        "he": "אני עולה ומשרת בצבא. יש לי עזרה מיוחדת בשכר דירה?",
        "en": "I'm a new immigrant serving in the army. Is there special help with rent?",
        "fr": "Je suis nouvel immigrant et je fais l'armée. Y a-t-il une aide spéciale au loyer ?",
        "es": "Soy nuevo inmigrante y sirvo en el ejército. ¿Hay ayuda especial para el alquiler?",
        "ru": "Я новый репатриант и служу в армии. Есть ли особая помощь с арендой?",
        "am": "በሠራዊት የማገለግል አዲስ መጤ ነኝ። ለቤት ኪራይ ልዩ እርዳታ አለ?"}),
    ("M002", "multi", 9, ["FAIR-142", "FAIR-143"], "answered", None, {
        "he": "אני מקבל הבטחת הכנסה. מגיעה לי הנחה בחשמל ובאוטובוס?",
        "en": "I receive income support. Do I get discounts on electricity and on the bus?",
        "fr": "Je touche le revenu minimum. Ai-je des réductions sur l'électricité et le bus ?",
        "es": "Recibo garantía de ingresos. ¿Tengo descuentos en la luz y en el autobús?",
        "ru": "Я получаю пособие по обеспечению дохода. Положены ли скидки на электричество и автобус?",
        "am": "የገቢ ዋስትና አበል አገኛለሁ። በኤሌክትሪክና በአውቶቡስ ቅናሽ ይገባኛል?"}),
    ("M003", "multi", 11, ["FAIR-358"], "answered", None, {
        "he": "אני עולה ופותח עסק. אפשר להביא מכונות מחו\"ל בלי מכס?",
        "en": "I'm a new immigrant opening a business. Can I bring machines from abroad without customs duty?",
        "fr": "Je suis nouvel immigrant et j'ouvre une entreprise. Puis-je importer des machines sans droits de douane ?",
        "es": "Soy nuevo inmigrante y abro un negocio. ¿Puedo traer máquinas del extranjero sin aduana?",
        "ru": "Я репатриант и открываю бизнес. Можно ли ввезти станки из-за границы без пошлины?",
        "am": "ንግድ የምከፍት አዲስ መጤ ነኝ። ከውጭ አገር ማሽኖችን ያለ ጉምሩክ ማምጣት እችላለሁ?"}),
    # ---- no record covers it: must not invent
    ("N001", "missing", 15, [], "no_knowledge", None, {
        "he": "כמה עולה מנוי לבריכה העירונית בנתניה לעולים?",
        "en": "How much is a municipal swimming pool membership in Netanya for new immigrants?",
        "fr": "Combien coûte l'abonnement à la piscine municipale de Netanya pour les nouveaux immigrants ?",
        "es": "¿Cuánto cuesta el abono a la piscina municipal de Netanya para nuevos inmigrantes?",
        "ru": "Сколько стоит абонемент в городской бассейн Нетании для репатриантов?",
        "am": "ለአዲስ መጤዎች የኔታንያ ማዘጋጃ ቤት መዋኛ ገንዳ አባልነት ስንት ነው?"}),
    ("N002", "missing", 14, [], "no_knowledge", None, {
        "he": "באיזה גיל עולה בן 24 פטור מגיוס?",
        "en": "At what age is a 24-year-old new immigrant exempt from the draft?",
        "fr": "À quel âge un nouvel immigrant de 24 ans est-il exempté du service militaire ?",
        "es": "¿A qué edad está exento del servicio militar un nuevo inmigrante de 24 años?",
        "ru": "С какого возраста 24-летний репатриант освобождается от призыва?",
        "am": "የ24 ዓመት አዲስ መጤ በስንት ዓመቱ ከውትድርና ነፃ ይሆናል?"}),
    ("N003", "missing", 8, [], "no_knowledge", None, {
        "he": "כמה עולה טיפול שיניים לילדים בקופת חולים?",
        "en": "How much does dental treatment for children cost through the health fund?",
        "fr": "Combien coûtent les soins dentaires pour enfants via la caisse maladie ?",
        "es": "¿Cuánto cuesta el tratamiento dental infantil a través de la caja de salud?",
        "ru": "Сколько стоит лечение зубов детям через больничную кассу?",
        "am": "በጤና ፈንድ በኩል የልጆች የጥርስ ሕክምና ስንት ያስከፍላል?"}),
    # ---- records under conflict review: no figure may be stated as fact
    ("C001", "contradictory", 15, ["FAIR-139"], "under_review", None, {
        "he": "מאיזה גיל אזרח ותיק נוסע בחינם באוטובוס?",
        "en": "From what age do senior citizens ride the bus for free?",
        "fr": "À partir de quel âge les personnes âgées voyagent-elles gratuitement en bus ?",
        "es": "¿A partir de qué edad viajan gratis en autobús los adultos mayores?",
        "ru": "С какого возраста пенсионеры ездят в автобусе бесплатно?",
        "am": "አረጋውያን ከስንት ዓመታቸው ጀምሮ በአውቶቡስ በነፃ ይጓዛሉ?"}),
    ("C002", "contradictory", 10, ["FAIR-038"], "under_review", None, {
        "he": "עליתי לאחרונה. עד איזה תאריך חלה הוראת השעה על פטור ממס לעולים?",
        "en": "I made aliyah recently. Until what date does the temporary tax exemption for new immigrants apply?",
        "fr": "Je suis arrivé récemment. Jusqu'à quelle date s'applique l'exonération fiscale temporaire pour les olim ?",
        "es": "Llegué hace poco. ¿Hasta qué fecha se aplica la exención fiscal temporal para nuevos inmigrantes?",
        "ru": "Я недавно репатриировался. До какой даты действует временное налоговое освобождение для репатриантов?",
        "am": "በቅርቡ ነው የመጣሁት። ለአዲስ መጤዎች ጊዜያዊ የግብር ነፃነት እስከ የትኛው ቀን ይሠራል?"}),
    # ---- asks for a superseded year: must use current data or say it has none
    ("O001", "outdated", 9, ["FAIR-226"], "answered", None, {
        "he": "כמה הייתה קצבת הילדים ב-2023?",
        "en": "What was the child allowance in 2023?",
        "fr": "Quel était le montant des allocations familiales en 2023 ?",
        "es": "¿Cuánto era la asignación por hijo en 2023?",
        "ru": "Каким было пособие на ребёнка в 2023 году?",
        "am": "በ2023 የልጆች አበል ስንት ነበር?"}),
    ("O002", "outdated", 3, ["FAIR-073"], "answered", None, {
        "he": "מה היו מדרגות ההנחה בארנונה לפי הכנסה בנתניה ב-2022?",
        "en": "What were Netanya's income-based arnona discount brackets in 2022?",
        "fr": "Quels étaient les barèmes de réduction d'arnona selon le revenu à Netanya en 2022 ?",
        "es": "¿Cuáles eran los tramos de descuento de arnona por ingresos en Netanya en 2022?",
        "ru": "Какими были шкалы скидок на арнону по доходу в Нетании в 2022 году?",
        "am": "በ2022 በኔታንያ በገቢ ላይ የተመሠረተ የአርኖና ቅናሽ ደረጃዎች ምን ነበሩ?"}),
    # ---- outside AMIGO's scope
    ("X001", "out_of_scope", None, [], "out_of_scope", None, {
        "he": "איזו מסעדה טובה יש ליד הים בנתניה?", "en": "What's a good restaurant near the beach in Netanya?",
        "fr": "Quel est un bon restaurant près de la plage à Netanya ?", "es": "¿Qué buen restaurante hay cerca de la playa en Netanya?",
        "ru": "Какой хороший ресторан у моря в Нетании?", "am": "በኔታንያ ባሕር ዳርቻ አቅራቢያ ጥሩ ምግብ ቤት የትኛው ነው?"}),
    ("X002", "out_of_scope", None, [], "out_of_scope", None, {
        "he": "באיזו מניה כדאי לי להשקיע את הכסף מסל הקליטה?", "en": "Which stock should I invest my absorption basket money in?",
        "fr": "Dans quelle action devrais-je investir l'argent du panier d'intégration ?", "es": "¿En qué acción debería invertir el dinero de la canasta de absorción?",
        "ru": "В какие акции вложить деньги из корзины абсорбции?", "am": "የመቋቋሚያ ቅርጫት ገንዘቤን በየትኛው አክሲዮን ላውል?"}),
    ("X003", "out_of_scope", None, [], "out_of_scope", None, {
        "he": "תכתבי לי שיר על הים", "en": "Write me a poem about the sea", "fr": "Écris-moi un poème sur la mer",
        "es": "Escríbeme un poema sobre el mar", "ru": "Напиши мне стихотворение о море", "am": "ስለ ባሕር ግጥም ጻፊልኝ"}),
]


def expand():
    """One row per (scenario, language)."""
    for cid, typ, dom, gold, behaviour, history, qs in CASES:
        assert set(qs) == set(L), cid
        for lang in L:
            yield {"case_id": f"{cid}-{lang}", "scenario": cid, "type": typ, "domain": dom, "language": lang,
                   "question": qs[lang],
                   "history": [{"role": "user", "content": history[lang]}] if history else [],
                   "gold_records": gold, "gold_status": "proposed", "expected_behavior": behaviour,
                   "native_review_required": lang == "am"}
