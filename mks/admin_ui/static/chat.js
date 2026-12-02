import { createOrb } from './orb.js';
// AMIGO Netanya — resident app: rights-discovery companion for new immigrants, with local voice.
// Views: home (hero, languages, category cards), chat, history, my rights, saved, settings — all functional.
// Data stays in this browser (localStorage) except the questions sent to Amigo. Server text is rendered as text only.

// ================================================================== text
const T = {
  he: {
    dir: 'rtl', name: 'עברית', tagline: 'החבר שלך בעיר החדשה',
    heroTitle: 'היי! איך אפשר לעזור?',
    heroText: 'אעזור לכם להבין את הזכויות שלכם, לגשת לשירותים ולהתמקם בנתניה.',
    placeholder: 'כתבו שאלה…', send: 'שליחה', mic: 'שאלה בקול', micStop: 'סיום הקלטה',
    tabs: { home: 'בית', history: 'היסטוריה', rights: 'הזכויות שלי', saved: 'שמורים', settings: 'הגדרות' },
    features: ['מידע רשמי', 'הדרכה צעד־אחר־צעד', 'טפסים ומסמכים'],
    chatTitle: 'אמיגו נתניה', chatSub: 'תשובות ממקורות רשמיים', newChat: 'שיחה חדשה',
    voice: 'תשובות קוליות', hands: 'דיבור חופשי', listening: 'מקשיב… דברו עכשיו', transcribing: 'מתמלל…',
    noSpeech: 'לא שמעתי כלום. נסו שוב.', micDenied: 'אין גישה למיקרופון. אפשרו אותה בהגדרות הדפדפן.',
    voiceErr: 'לא הצלחתי להבין את ההקלטה. נסו שוב.', viaVoice: 'נשאל בקול',
    official: 'מבוסס על מקורות רשמיים', uncertain: 'תלוי במצב שלכם', sources: 'מקורות', updated: 'בתוקף מ־',
    review: 'חלק מהמידע בבדיקה מול מקורות נוספים – מומלץ לוודא מול הגורם הרשמי.',
    none: 'עוד אין לי תשובה מאומתת לזה, אבל משרד העלייה והקליטה ב־‎*2994‏ ישמח לעזור לכם.',
    offline: 'העוזר החכם עמוס כרגע. זה מה שכתוב במקורות הרשמיים:',
    down: 'השירות אינו זמין כרגע. נסו שוב בעוד כמה דקות.', slow: 'יותר מדי שאלות בזמן קצר. נסו שוב בעוד כמה דקות.',
    error: 'משהו השתבש. נסו שוב.', thinking: 'מחפש במקורות הרשמיים…',
    play: 'השמעה', stop: 'עצירה', save: 'שמירה', saved: 'נשמר', copy: 'העתקה', copied: 'הועתק',
    historyTitle: 'היסטוריית שיחות', historyEmpty: 'עוד אין שיחות. שאלו את אמיגו נתניה משהו!', clearAll: 'מחיקת הכול',
    localNote: 'נשמר רק במכשיר הזה.', open: 'פתיחה', del: 'מחיקה',
    rightsTitle: 'הזכויות שלי', rightsSub: 'זכויות והטבות לעולים ממקורות רשמיים', rightsSearch: 'חיפוש זכות…',
    rightsEmpty: 'רשימת הזכויות עדיין נבנית. אפשר לשאול את אמיגו נתניה ישירות.', askAbout: (t) => `ספר לי על "${t}": מי זכאי, מה מקבלים ואיך מממשים?`,
    level: 'רמת סמכות', savedTitle: 'תשובות שמורות', savedEmpty: 'שמרו תשובות חשובות בלחיצה על "שמירה".',
    settingsTitle: 'הגדרות', language: 'שפה', voiceAnswers: 'הקראת תשובות', voiceAnswersSub: 'אמיגו נתניה מקריא את התשובות בקול',
    handsSub: 'המיקרופון נפתח שוב אחרי כל תשובה', largeText: 'טקסט גדול', clearData: 'מחיקת היסטוריה ושמורים',
    cleared: 'נמחק', privacy: 'השיחות נשמרות רק בדפדפן שלכם. אל תשתפו פרטים מזהים (ת״ז, טלפון, כתובת).',
    noVoice: 'אין קול לשפה הזאת עדיין (אפשר לדבר, התשובה תוצג בכתב).',
    about: 'אמיגו נתניה עונה רק ממקורות מאושרים: משרד העלייה והקליטה, ביטוח לאומי, כל זכות ועיריית נתניה. התשובה אינה מחליפה בדיקת זכאות אישית.',
  },
  en: {
    dir: 'ltr', name: 'English', tagline: 'Your friend in your new city',
    heroTitle: 'Hi! How can I help you?',
    heroText: "I'll help you understand your rights, access services and get settled in Netanya.",
    placeholder: 'Type a question…', send: 'Send', mic: 'Ask by voice', micStop: 'Stop recording',
    tabs: { home: 'Home', history: 'Chat History', rights: 'My Rights', saved: 'Saved', settings: 'Settings' },
    features: ['Official information', 'Step-by-step guidance', 'Forms and documents'],
    chatTitle: 'Amigo Netanya', chatSub: 'Answers from official sources', newChat: 'New chat',
    voice: 'Voice answers', hands: 'Hands-free', listening: 'Listening… speak now', transcribing: 'Transcribing…',
    noSpeech: "I didn't hear anything. Please try again.", micDenied: 'No microphone access. Allow it in your browser settings.',
    voiceErr: "I couldn't understand the recording. Please try again.", viaVoice: 'asked by voice',
    official: 'Based on official sources', uncertain: 'Depends on your situation', sources: 'Sources', updated: 'effective',
    review: 'Some of this is being checked against other sources – please confirm with the official office.',
    none: "I don't have a verified answer for that yet, but the Ministry of Aliyah at *2994 will be happy to help you.",
    offline: 'The assistant is busy right now. Here is what the official sources say:',
    down: 'The service is unavailable right now. Please try again in a few minutes.', slow: 'Too many questions in a short time. Please wait a few minutes.',
    error: 'Something went wrong. Please try again.', thinking: 'Searching official sources…',
    play: 'Listen', stop: 'Stop', save: 'Save', saved: 'Saved', copy: 'Copy', copied: 'Copied',
    historyTitle: 'Chat history', historyEmpty: 'No conversations yet. Ask Amigo Netanya something!', clearAll: 'Delete all',
    localNote: 'Stored on this device only.', open: 'Open', del: 'Delete',
    rightsTitle: 'My Rights', rightsSub: 'Rights and benefits for olim, from official sources', rightsSearch: 'Search a right…',
    rightsEmpty: 'The rights list is still being built. You can ask Amigo Netanya directly.', askAbout: (t) => `Tell me about "${t}": who is eligible, what do I get and how do I claim it?`,
    level: 'Authority', savedTitle: 'Saved answers', savedEmpty: 'Save important answers with the "Save" button.',
    settingsTitle: 'Settings', language: 'Language', voiceAnswers: 'Read answers aloud', voiceAnswersSub: 'Amigo Netanya speaks its answers',
    handsSub: 'The microphone reopens after each answer', largeText: 'Large text', clearData: 'Delete history and saved answers',
    cleared: 'Deleted', privacy: "Conversations are kept only in your browser. Please don't share identifying details (ID, phone, address).",
    noVoice: 'No voice for this language yet (you can speak; the answer is shown as text).',
    about: 'Amigo Netanya answers only from approved sources: the Ministry of Aliyah and Integration, National Insurance, Kol Zchut and the Netanya municipality. An answer is not a personal eligibility decision.',
  },
  fr: {
    dir: 'ltr', name: 'Français', tagline: 'Votre ami dans votre nouvelle ville',
    heroTitle: 'Bonjour ! Comment puis-je vous aider ?',
    heroText: 'Je vous aide à comprendre vos droits, accéder aux services et vous installer à Netanya.',
    placeholder: 'Écrivez une question…', send: 'Envoyer', mic: 'Question à voix haute', micStop: 'Arrêter',
    tabs: { home: 'Accueil', history: 'Historique', rights: 'Mes droits', saved: 'Favoris', settings: 'Réglages' },
    features: ['Informations officielles', 'Guide pas à pas', 'Formulaires et documents'],
    chatTitle: 'Amigo Netanya', chatSub: 'Réponses issues de sources officielles', newChat: 'Nouvelle conversation',
    voice: 'Réponses vocales', hands: 'Mains libres', listening: 'Je vous écoute…', transcribing: 'Transcription…',
    noSpeech: 'Je n’ai rien entendu. Réessayez.', micDenied: 'Pas d’accès au micro. Autorisez-le dans le navigateur.',
    voiceErr: 'Je n’ai pas compris l’enregistrement. Réessayez.', viaVoice: 'à voix haute',
    official: 'Basé sur des sources officielles', uncertain: 'Dépend de votre situation', sources: 'Sources', updated: 'en vigueur le',
    review: 'Une partie est en cours de vérification – confirmez auprès de l’organisme officiel.',
    none: 'Je n’ai pas encore de réponse vérifiée, mais le ministère de l’Alya au *2994 vous aidera avec plaisir.',
    offline: 'L’assistant est occupé. Voici ce que disent les sources officielles :',
    down: 'Le service est momentanément indisponible. Réessayez dans quelques minutes.', slow: 'Trop de questions en peu de temps. Patientez quelques minutes.',
    error: 'Une erreur s’est produite. Réessayez.', thinking: 'Recherche dans les sources officielles…',
    play: 'Écouter', stop: 'Arrêter', save: 'Enregistrer', saved: 'Enregistré', copy: 'Copier', copied: 'Copié',
    historyTitle: 'Historique des conversations', historyEmpty: 'Aucune conversation. Posez une question à Amigo Netanya !', clearAll: 'Tout supprimer',
    localNote: 'Conservé uniquement sur cet appareil.', open: 'Ouvrir', del: 'Supprimer',
    rightsTitle: 'Mes droits', rightsSub: 'Droits et aides pour les olim, sources officielles', rightsSearch: 'Chercher un droit…',
    rightsEmpty: 'La liste des droits est en cours de construction. Demandez directement à Amigo Netanya.', askAbout: (t) => `Parlez-moi de « ${t} » : qui y a droit, que reçoit-on et comment le demander ?`,
    level: 'Autorité', savedTitle: 'Réponses enregistrées', savedEmpty: 'Enregistrez les réponses importantes avec « Enregistrer ».',
    settingsTitle: 'Réglages', language: 'Langue', voiceAnswers: 'Lire les réponses', voiceAnswersSub: 'Amigo Netanya lit ses réponses à voix haute',
    handsSub: 'Le micro se rouvre après chaque réponse', largeText: 'Grand texte', clearData: 'Supprimer l’historique et les favoris',
    cleared: 'Supprimé', privacy: 'Les conversations restent dans votre navigateur. Ne partagez pas de données d’identification.',
    noVoice: 'Pas encore de voix pour cette langue (vous pouvez parler, la réponse s’affiche en texte).',
    about: 'Amigo Netanya répond uniquement à partir de sources approuvées : ministère de l’Alya, Bitouah Leoumi, Kol Zchut et la mairie de Netanya. Une réponse n’est pas une décision d’éligibilité.',
  },
  es: {
    dir: 'ltr', name: 'Español', tagline: 'Tu amigo en tu nueva ciudad',
    heroTitle: '¡Hola! ¿Cómo puedo ayudarte?',
    heroText: 'Te ayudo a entender tus derechos, acceder a los servicios e instalarte en Netanya.',
    placeholder: 'Escribe una pregunta…', send: 'Enviar', mic: 'Preguntar con la voz', micStop: 'Detener',
    tabs: { home: 'Inicio', history: 'Historial', rights: 'Mis derechos', saved: 'Guardados', settings: 'Ajustes' },
    features: ['Información oficial', 'Guía paso a paso', 'Formularios y documentos'],
    chatTitle: 'Amigo Netanya', chatSub: 'Respuestas de fuentes oficiales', newChat: 'Nueva conversación',
    voice: 'Respuestas habladas', hands: 'Manos libres', listening: 'Te escucho…', transcribing: 'Transcribiendo…',
    noSpeech: 'No escuché nada. Inténtalo de nuevo.', micDenied: 'Sin acceso al micrófono. Permítelo en el navegador.',
    voiceErr: 'No entendí la grabación. Inténtalo de nuevo.', viaVoice: 'por voz',
    official: 'Basado en fuentes oficiales', uncertain: 'Depende de tu situación', sources: 'Fuentes', updated: 'vigente desde',
    review: 'Parte de esto se está verificando – confírmalo con la oficina oficial.',
    none: 'Todavía no tengo una respuesta verificada, pero el Ministerio de Aliá en el *2994 te ayudará con gusto.',
    offline: 'El asistente está ocupado. Esto dicen las fuentes oficiales:',
    down: 'El servicio no está disponible ahora. Inténtalo en unos minutos.', slow: 'Demasiadas preguntas en poco tiempo. Espera unos minutos.',
    error: 'Algo salió mal. Inténtalo de nuevo.', thinking: 'Buscando en fuentes oficiales…',
    play: 'Escuchar', stop: 'Detener', save: 'Guardar', saved: 'Guardado', copy: 'Copiar', copied: 'Copiado',
    historyTitle: 'Historial de conversaciones', historyEmpty: 'Aún no hay conversaciones. ¡Pregúntale algo a Amigo Netanya!', clearAll: 'Borrar todo',
    localNote: 'Guardado solo en este dispositivo.', open: 'Abrir', del: 'Borrar',
    rightsTitle: 'Mis derechos', rightsSub: 'Derechos y beneficios para olim, de fuentes oficiales', rightsSearch: 'Buscar un derecho…',
    rightsEmpty: 'La lista de derechos aún se está construyendo. Puedes preguntarle a Amigo Netanya.', askAbout: (t) => `Háblame de «${t}»: ¿quién tiene derecho, qué se recibe y cómo se solicita?`,
    level: 'Autoridad', savedTitle: 'Respuestas guardadas', savedEmpty: 'Guarda respuestas importantes con «Guardar».',
    settingsTitle: 'Ajustes', language: 'Idioma', voiceAnswers: 'Leer respuestas en voz alta', voiceAnswersSub: 'Amigo Netanya lee sus respuestas',
    handsSub: 'El micrófono se reabre tras cada respuesta', largeText: 'Texto grande', clearData: 'Borrar historial y guardados',
    cleared: 'Borrado', privacy: 'Las conversaciones se guardan solo en tu navegador. No compartas datos identificativos.',
    noVoice: 'Todavía no hay voz en español (puedes hablar; la respuesta se muestra en texto).',
    about: 'Amigo Netanya responde solo con fuentes aprobadas: Ministerio de Aliá e Integración, Seguro Nacional, Kol Zchut y la municipalidad de Netanya. Una respuesta no es una decisión de elegibilidad.',
  },
  am: {
    dir: 'ltr', name: 'አማርኛ', tagline: 'በአዲሱ ከተማዎ ውስጥ ጓደኛዎ',
    heroTitle: 'ሰላም! እንዴት ልረዳዎት?',
    heroText: 'መብቶችዎን እንዲረዱ፣ አገልግሎቶችን እንዲያገኙና በናታንያ እንዲደላደሉ እረዳዎታለሁ።',
    placeholder: 'ጥያቄ ይጻፉ…', send: 'ላክ', mic: 'በድምፅ ይጠይቁ', micStop: 'መቅዳት አቁም',
    tabs: { home: 'መነሻ', history: 'ታሪክ', rights: 'መብቶቼ', saved: 'የተቀመጡ', settings: 'ቅንብሮች' },
    features: ['ኦፊሴላዊ መረጃ', 'ደረጃ በደረጃ መመሪያ', 'ቅጾችና ሰነዶች'],
    chatTitle: 'Amigo Netanya', chatSub: 'ከኦፊሴላዊ ምንጮች የተገኙ መልሶች', newChat: 'አዲስ ውይይት',
    voice: 'በድምፅ መልስ', hands: 'ከእጅ ነፃ', listening: 'እያዳመጥኩ ነው… ይናገሩ', transcribing: 'በመገልበጥ ላይ…',
    noSpeech: 'ምንም አልሰማሁም። እንደገና ይሞክሩ።', micDenied: 'የማይክሮፎን ፈቃድ የለም። በአሳሹ ቅንብሮች ይፍቀዱ።',
    voiceErr: 'ቀረጻውን መረዳት አልቻልኩም። እንደገና ይሞክሩ።', viaVoice: 'በድምፅ',
    official: 'በኦፊሴላዊ ምንጮች ላይ የተመሰረተ', uncertain: 'እንደ ሁኔታዎ ይወሰናል', sources: 'ምንጮች', updated: 'ከ',
    review: 'ከዚህ መረጃ የተወሰነው እየተረጋገጠ ነው – ከኦፊሴላዊው ቢሮ ጋር ያረጋግጡ።',
    none: 'ለዚህ እስካሁን የተረጋገጠ መልስ የለኝም፣ ግን የአሊያ ሚኒስቴር በ*2994 በደስታ ይረዳዎታል።',
    offline: 'ረዳቱ አሁን ሥራ በዝቶበታል። ኦፊሴላዊ ምንጮቹ የሚሉት ይህ ነው፦',
    down: 'አገልግሎቱ አሁን አይገኝም። ከጥቂት ደቂቃዎች በኋላ ይሞክሩ።', slow: 'በአጭር ጊዜ ብዙ ጥያቄዎች። ጥቂት ደቂቃዎች ይጠብቁ።',
    error: 'የሆነ ችግር ተፈጥሯል። እንደገና ይሞክሩ።', thinking: 'በኦፊሴላዊ ምንጮች ውስጥ በመፈለግ ላይ…',
    play: 'አዳምጥ', stop: 'አቁም', save: 'አስቀምጥ', saved: 'ተቀምጧል', copy: 'ቅዳ', copied: 'ተቀድቷል',
    historyTitle: 'የውይይት ታሪክ', historyEmpty: 'እስካሁን ውይይት የለም። አሚጎ ናታንያን ይጠይቁ!', clearAll: 'ሁሉንም ሰርዝ',
    localNote: 'በዚህ መሣሪያ ላይ ብቻ ይቀመጣል።', open: 'ክፈት', del: 'ሰርዝ',
    rightsTitle: 'መብቶቼ', rightsSub: 'ለአዲስ ስደተኞች መብቶችና ጥቅማጥቅሞች ከኦፊሴላዊ ምንጮች', rightsSearch: 'መብት ይፈልጉ…',
    rightsEmpty: 'የመብቶች ዝርዝር ገና እየተገነባ ነው። አሚጎ ናታንያን በቀጥታ መጠየቅ ይችላሉ።', askAbout: (t) => `ስለ «${t}» ይንገሩኝ፦ ማን ብቁ ነው፣ ምን ይገኛል፣ እንዴትስ ይጠየቃል?`,
    level: 'ሥልጣን', savedTitle: 'የተቀመጡ መልሶች', savedEmpty: 'አስፈላጊ መልሶችን «አስቀምጥ» በመጫን ያስቀምጡ።',
    settingsTitle: 'ቅንብሮች', language: 'ቋንቋ', voiceAnswers: 'መልሶችን በድምፅ አንብብ', voiceAnswersSub: 'አሚጎ ናታንያ መልሶቹን በድምፅ ያነባል',
    handsSub: 'ከእያንዳንዱ መልስ በኋላ ማይክሮፎኑ እንደገና ይከፈታል', largeText: 'ትልቅ ጽሑፍ', clearData: 'ታሪክንና የተቀመጡትን ሰርዝ',
    cleared: 'ተሰርዟል', privacy: 'ውይይቶች በአሳሽዎ ውስጥ ብቻ ይቀመጣሉ። መለያ መረጃ አያጋሩ።',
    noVoice: 'ለዚህ ቋንቋ ገና ድምፅ የለም።',
    about: 'አሚጎ ናታንያ ከተፈቀዱ ምንጮች ብቻ ይመልሳል፦ የአሊያና ውህደት ሚኒስቴር፣ ብሔራዊ ኢንሹራንስ፣ ኮል ዝኩት እና የናታንያ ማዘጋጃ ቤት። መልሱ የግል የብቁነት ውሳኔ አይደለም።',
  },
  ru: {
    dir: 'ltr', name: 'Русский', tagline: 'Ваш друг в новом городе',
    heroTitle: 'Привет! Чем могу помочь?',
    heroText: 'Я помогу разобраться в ваших правах, получить услуги и обустроиться в Нетании.',
    placeholder: 'Напишите вопрос…', send: 'Отправить', mic: 'Спросить голосом', micStop: 'Остановить запись',
    tabs: { home: 'Главная', history: 'История', rights: 'Мои права', saved: 'Избранное', settings: 'Настройки' },
    features: ['Официальная информация', 'Пошаговые инструкции', 'Формы и документы'],
    chatTitle: 'Амиго Нетания', chatSub: 'Ответы из официальных источников', newChat: 'Новый чат',
    voice: 'Голосовые ответы', hands: 'Без рук', listening: 'Слушаю… говорите', transcribing: 'Распознаю…',
    noSpeech: 'Я ничего не услышал. Попробуйте ещё раз.', micDenied: 'Нет доступа к микрофону. Разрешите его в настройках браузера.',
    voiceErr: 'Не удалось распознать запись. Попробуйте ещё раз.', viaVoice: 'голосом',
    official: 'На основе официальных источников', uncertain: 'Зависит от вашей ситуации', sources: 'Источники', updated: 'действует с',
    review: 'Часть информации проверяется по другим источникам – уточните в официальном ведомстве.',
    none: 'Проверенного ответа у меня пока нет, но Министерство алии по номеру *2994 с радостью вам поможет.',
    offline: 'Ассистент сейчас занят. Вот что говорят официальные источники:',
    down: 'Сервис сейчас недоступен. Попробуйте через несколько минут.', slow: 'Слишком много вопросов за короткое время. Подождите несколько минут.',
    error: 'Что-то пошло не так. Попробуйте ещё раз.', thinking: 'Ищу в официальных источниках…',
    play: 'Прослушать', stop: 'Стоп', save: 'Сохранить', saved: 'Сохранено', copy: 'Копировать', copied: 'Скопировано',
    historyTitle: 'История чатов', historyEmpty: 'Чатов пока нет. Спросите что-нибудь у АМИГО!', clearAll: 'Удалить всё',
    localNote: 'Хранится только на этом устройстве.', open: 'Открыть', del: 'Удалить',
    rightsTitle: 'Мои права', rightsSub: 'Права и льготы репатриантов из официальных источников', rightsSearch: 'Найти право…',
    rightsEmpty: 'Список прав ещё формируется. Можно спросить АМИГО напрямую.', askAbout: (t) => `Расскажи о «${t}»: кому положено, что получают и как оформить?`,
    level: 'Уровень', savedTitle: 'Сохранённые ответы', savedEmpty: 'Сохраняйте важные ответы кнопкой «Сохранить».',
    settingsTitle: 'Настройки', language: 'Язык', voiceAnswers: 'Читать ответы вслух', voiceAnswersSub: 'Амиго Нетания озвучивает ответы',
    handsSub: 'Микрофон снова включается после каждого ответа', largeText: 'Крупный шрифт', clearData: 'Удалить историю и избранное',
    cleared: 'Удалено', privacy: 'Переписка хранится только в вашем браузере. Не сообщайте личные данные (номер удостоверения, телефон, адрес).',
    noVoice: 'Голоса для русского пока нет (можно говорить, ответ будет текстом).',
    about: 'Амиго Нетания отвечает только по утверждённым источникам: Министерство алии и интеграции, Битуах Леуми, Коль Зхут и мэрия Нетании. Ответ не является решением о праве на льготу.',
  },
};
const LANG_ORDER = ['he', 'en', 'ru', 'fr', 'es', 'am'];

// ------------------------------------------------------------------ text for the voice-first home, Amigo's states,
// "Discover my rights" and the rights plan (merged into T)
const T2 = {
  he: {
    anyLang: 'אפשר לדבר בכל שפה – אזהה אותה',
    keepListening: 'להמשיך להקשיב אחרי כל תשובה',
    tapToTalk: 'לחצו והתחילו לדבר', orType: 'או כתבו שאלה', greet: 'שלום! אני אמיגו נתניה 👋', greetSub: 'אני כאן כדי לעזור לכם למצוא את הזכויות שלכם ולהתמקם בנתניה.',
    categoriesTitle: 'במה אפשר לעזור?', discover: 'גלו את הזכויות שלי', discoverSub: '5 שאלות קצרות · בלי פרטים מזהים',
    states: { welcoming: 'אמיגו נתניה כאן בשבילכם', listening: 'מקשיב…', thinking: 'חושב…', speaking: 'מדבר…', completed: 'מוכן', clarify: 'צריך עוד פרט' },
    stopSpeaking: 'עצירת הקראה', replay: 'השמעה חוזרת', typeMode: 'מקלדת', voiceMode: 'קול',
    step: (i, n) => `שאלה ${i} מתוך ${n}`, next: 'הבא', back: 'חזרה', skip: 'דילוג', finish: 'הצגת הזכויות שלי', multi: 'אפשר לבחור כמה',
    questions: [
      { q: 'מתי עליתם?', o: ['בשנה האחרונה', 'לפני 1–3 שנים', 'לפני 3–10 שנים', 'לפני יותר מ־10 שנים / תושב חוזר'] },
      { q: 'מה טווח הגיל שלכם?', o: ['18–26', '27–44', '45–66', '67 ומעלה'] },
      { q: 'מה המצב המשפחתי?', o: ['רווק/ה', 'זוג בלי ילדים', 'משפחה עם ילדים', 'הורה עצמאי/ת'] },
      { q: 'מה אתם עושים כרגע?', o: ['מחפש/ת עבודה', 'עובד/ת', 'לומד/ת (אולפן או לימודים)', 'בגמלאות / לא עובד/ת'] },
      { q: 'האם משהו מאלה רלוונטי?', o: ['מוגבלות או מצב בריאותי', 'היריון', 'שירות צבאי או לאומי', 'שוכרים דירה', 'קונים דירה', 'אף אחד מאלה'], multi: true },
    ],
    discoverAsk: (p) => `המצב שלי: ${p}. אילו זכויות והטבות עשויות להגיע לי? כתוב כל זכות בשורה נפרדת שמתחילה ב"- ", עם שם הזכות, נקודתיים והצעד הבא (למשל "- סיוע בשכר דירה: לפנות ליועץ הקליטה"), וציין מה תלוי בבדיקה נוספת.`,
    addPlan: 'הוספה לתוכנית הזכויות שלי', addedPlan: 'נוסף לתוכנית', planTitle: 'תוכנית הזכויות שלי', planEmpty: 'עוד אין זכויות בתוכנית. התחילו ב"גלו את הזכויות שלי".',
    progress: (d, n) => `${d} מתוך ${n} הושלמו`, status: { todo: 'לביצוע', doing: 'בטיפול', done: 'הושלם' }, ask: 'שאלו את אמיגו נתניה', browse: 'כל הזכויות במקורות',
  },
  en: {
    anyLang: "Speak in any language – I'll recognise it",
    keepListening: 'Keep listening after each answer',
    tapToTalk: 'Tap and start talking', orType: 'or type a question', greet: "Hi! I'm Amigo Netanya 👋", greetSub: "I'm here to help you find your rights and settle in Netanya.",
    categoriesTitle: 'How can I help?', discover: 'Discover my rights', discoverSub: '5 short questions · no personal details',
    states: { welcoming: 'Amigo Netanya is here for you', listening: 'Listening…', thinking: 'Thinking…', speaking: 'Speaking…', completed: 'Ready', clarify: 'Needs one more detail' },
    stopSpeaking: 'Stop speaking', replay: 'Replay', typeMode: 'Keyboard', voiceMode: 'Voice',
    step: (i, n) => `Question ${i} of ${n}`, next: 'Next', back: 'Back', skip: 'Skip', finish: 'Show my rights', multi: 'You can choose several',
    questions: [
      { q: 'When did you make Aliyah?', o: ['In the last 12 months', '1–3 years ago', '3–10 years ago', 'Over 10 years ago / returning resident'] },
      { q: 'What is your age group?', o: ['18–26', '27–44', '45–66', '67 or older'] },
      { q: 'What is your family situation?', o: ['Single', 'Couple without children', 'Family with children', 'Single parent'] },
      { q: 'What are you doing now?', o: ['Looking for work', 'Working', 'Studying (ulpan or academic)', 'Retired / not working'] },
      { q: 'Do any of these apply?', o: ['Disability or health condition', 'Pregnancy', 'Military or national service', 'Renting an apartment', 'Buying an apartment', 'None of these'], multi: true },
    ],
    discoverAsk: (p) => `My situation: ${p}. Which rights and benefits may apply to me? Put each right on its own line starting with "- ", then the name of the right, a colon and the next step (e.g. "- Rent assistance: contact your absorption advisor"), and say what depends on further checks.`,
    addPlan: 'Add to my rights plan', addedPlan: 'Added to your plan', planTitle: 'My rights plan', planEmpty: 'No rights in your plan yet. Start with "Discover my rights".',
    progress: (d, n) => `${d} of ${n} done`, status: { todo: 'To do', doing: 'In progress', done: 'Done' }, ask: 'Ask Amigo Netanya', browse: 'All rights in the sources',
  },
  ru: {
    anyLang: 'Говорите на любом языке – я его узнаю',
    keepListening: 'Слушать после каждого ответа',
    tapToTalk: 'Нажмите и говорите', orType: 'или напишите вопрос', greet: 'Привет! Я Амиго Нетания 👋', greetSub: 'Я помогу найти ваши права и обустроиться в Нетании.',
    categoriesTitle: 'Чем помочь?', discover: 'Узнать мои права', discoverSub: '5 коротких вопросов · без личных данных',
    states: { welcoming: 'Амиго Нетания рядом', listening: 'Слушаю…', thinking: 'Думаю…', speaking: 'Говорю…', completed: 'Готово', clarify: 'Нужна ещё деталь' },
    stopSpeaking: 'Остановить озвучку', replay: 'Повторить', typeMode: 'Клавиатура', voiceMode: 'Голос',
    step: (i, n) => `Вопрос ${i} из ${n}`, next: 'Далее', back: 'Назад', skip: 'Пропустить', finish: 'Показать мои права', multi: 'Можно выбрать несколько',
    questions: [
      { q: 'Когда вы совершили алию?', o: ['За последние 12 месяцев', '1–3 года назад', '3–10 лет назад', 'Более 10 лет назад / вернувшийся житель'] },
      { q: 'Ваша возрастная группа?', o: ['18–26', '27–44', '45–66', '67 и старше'] },
      { q: 'Семейное положение?', o: ['Один/одна', 'Пара без детей', 'Семья с детьми', 'Родитель-одиночка'] },
      { q: 'Чем вы сейчас заняты?', o: ['Ищу работу', 'Работаю', 'Учусь (ульпан или вуз)', 'На пенсии / не работаю'] },
      { q: 'Что-то из этого относится к вам?', o: ['Инвалидность или проблемы со здоровьем', 'Беременность', 'Армия или национальная служба', 'Снимаю квартиру', 'Покупаю квартиру', 'Ничего из этого'], multi: true },
    ],
    discoverAsk: (p) => `Моя ситуация: ${p}. Какие права и льготы мне могут полагаться? Каждое право с новой строки, начиная с «- », затем название права, двоеточие и следующий шаг (например «- Помощь с арендой: обратиться к консультанту по абсорбции»), и укажи, что требует дополнительной проверки.`,
    addPlan: 'Добавить в мой план', addedPlan: 'Добавлено в план', planTitle: 'Мой план прав', planEmpty: 'В плане пока нет прав. Начните с «Узнать мои права».',
    progress: (d, n) => `Выполнено ${d} из ${n}`, status: { todo: 'Сделать', doing: 'В процессе', done: 'Готово' }, ask: 'Спросить Амиго Нетания', browse: 'Все права в источниках',
  },
  fr: {
    anyLang: 'Parlez dans n’importe quelle langue – je la reconnaîtrai',
    keepListening: 'Continuer à écouter après chaque réponse',
    tapToTalk: 'Touchez et parlez', orType: 'ou écrivez une question', greet: 'Bonjour ! Je suis Amigo Netanya 👋', greetSub: 'Je vous aide à trouver vos droits et à vous installer à Netanya.',
    categoriesTitle: 'Comment vous aider ?', discover: 'Découvrir mes droits', discoverSub: '5 questions courtes · sans données personnelles',
    states: { welcoming: 'Amigo Netanya est là pour vous', listening: 'J’écoute…', thinking: 'Je réfléchis…', speaking: 'Je parle…', completed: 'Prêt', clarify: 'Il me faut une précision' },
    stopSpeaking: 'Arrêter la lecture', replay: 'Réécouter', typeMode: 'Clavier', voiceMode: 'Voix',
    step: (i, n) => `Question ${i} sur ${n}`, next: 'Suivant', back: 'Retour', skip: 'Passer', finish: 'Voir mes droits', multi: 'Plusieurs choix possibles',
    questions: [
      { q: 'Quand avez-vous fait votre alya ?', o: ['Ces 12 derniers mois', 'Il y a 1 à 3 ans', 'Il y a 3 à 10 ans', 'Plus de 10 ans / résident de retour'] },
      { q: 'Votre tranche d’âge ?', o: ['18–26', '27–44', '45–66', '67 ans ou plus'] },
      { q: 'Votre situation familiale ?', o: ['Célibataire', 'Couple sans enfants', 'Famille avec enfants', 'Parent isolé'] },
      { q: 'Que faites-vous actuellement ?', o: ['Je cherche un emploi', 'Je travaille', 'J’étudie (oulpan ou études)', 'Retraité / sans emploi'] },
      { q: 'Un de ces cas vous concerne ?', o: ['Handicap ou problème de santé', 'Grossesse', 'Service militaire ou national', 'Je loue un logement', 'J’achète un logement', 'Aucun'], multi: true },
    ],
    discoverAsk: (p) => `Ma situation : ${p}. Quels droits et aides peuvent s’appliquer à moi ? Mets chaque droit sur sa ligne commençant par « - », puis le nom du droit, deux-points et la prochaine étape (ex. « - Aide au loyer : contacter le conseiller d’intégration »), et indique ce qui dépend d’une vérification.`,
    addPlan: 'Ajouter à mon plan de droits', addedPlan: 'Ajouté à votre plan', planTitle: 'Mon plan de droits', planEmpty: 'Aucun droit dans votre plan. Commencez par « Découvrir mes droits ».',
    progress: (d, n) => `${d} sur ${n} terminés`, status: { todo: 'À faire', doing: 'En cours', done: 'Fait' }, ask: 'Demander à Amigo Netanya', browse: 'Tous les droits des sources',
  },
  es: {
    anyLang: 'Habla en cualquier idioma: lo reconoceré',
    keepListening: 'Seguir escuchando después de cada respuesta',
    tapToTalk: 'Toca y empieza a hablar', orType: 'o escribe una pregunta', greet: '¡Hola! Soy Amigo Netanya 👋', greetSub: 'Estoy aquí para ayudarte a encontrar tus derechos e instalarte en Netanya.',
    categoriesTitle: '¿En qué te ayudo?', discover: 'Descubrir mis derechos', discoverSub: '5 preguntas cortas · sin datos personales',
    states: { welcoming: 'Amigo Netanya está aquí para ti', listening: 'Escuchando…', thinking: 'Pensando…', speaking: 'Hablando…', completed: 'Listo', clarify: 'Necesito un dato más' },
    stopSpeaking: 'Detener la voz', replay: 'Repetir', typeMode: 'Teclado', voiceMode: 'Voz',
    step: (i, n) => `Pregunta ${i} de ${n}`, next: 'Siguiente', back: 'Atrás', skip: 'Omitir', finish: 'Ver mis derechos', multi: 'Puedes elegir varias',
    questions: [
      { q: '¿Cuándo hiciste aliá?', o: ['En los últimos 12 meses', 'Hace 1–3 años', 'Hace 3–10 años', 'Hace más de 10 años / residente que regresa'] },
      { q: '¿Cuál es tu grupo de edad?', o: ['18–26', '27–44', '45–66', '67 o más'] },
      { q: '¿Cuál es tu situación familiar?', o: ['Soltero/a', 'Pareja sin hijos', 'Familia con hijos', 'Padre o madre solo/a'] },
      { q: '¿Qué haces ahora?', o: ['Busco trabajo', 'Trabajo', 'Estudio (ulpán o universidad)', 'Jubilado/a / sin trabajo'] },
      { q: '¿Alguno de estos aplica?', o: ['Discapacidad o problema de salud', 'Embarazo', 'Servicio militar o nacional', 'Alquilo vivienda', 'Compro vivienda', 'Ninguno'], multi: true },
    ],
    discoverAsk: (p) => `Mi situación: ${p}. ¿Qué derechos y beneficios pueden corresponderme? Pon cada derecho en su línea empezando con "- ", luego el nombre del derecho, dos puntos y el siguiente paso (p. ej. "- Ayuda de alquiler: contactar al asesor de absorción"), e indica qué depende de una verificación.`,
    addPlan: 'Agregar a mi plan de derechos', addedPlan: 'Agregado a tu plan', planTitle: 'Mi plan de derechos', planEmpty: 'Aún no hay derechos en tu plan. Empieza con "Descubrir mis derechos".',
    progress: (d, n) => `${d} de ${n} completados`, status: { todo: 'Pendiente', doing: 'En curso', done: 'Hecho' }, ask: 'Preguntar a Amigo Netanya', browse: 'Todos los derechos de las fuentes',
  },
  am: {
    anyLang: 'በማንኛውም ቋንቋ ይናገሩ – እለየዋለሁ',
    keepListening: 'ከእያንዳንዱ መልስ በኋላ ማዳመጥ ቀጥል',
    tapToTalk: 'ይንኩና መናገር ይጀምሩ', orType: 'ወይም ጥያቄ ይጻፉ', greet: 'ሰላም! እኔ አሚጎ ናታንያ ነኝ 👋', greetSub: 'መብቶችዎን እንዲያገኙና በናታንያ እንዲደላደሉ ልረዳዎ እዚህ ነኝ።',
    categoriesTitle: 'በምን ልርዳዎ?', discover: 'መብቶቼን ፈልግ', discoverSub: '5 አጭር ጥያቄዎች · የግል መረጃ የለም',
    states: { welcoming: 'አሚጎ ናታንያ ለእርስዎ እዚህ ነው', listening: 'እያዳመጥኩ ነው…', thinking: 'እያሰብኩ ነው…', speaking: 'እየተናገርኩ ነው…', completed: 'ዝግጁ', clarify: 'አንድ ተጨማሪ መረጃ ያስፈልጋል' },
    stopSpeaking: 'ንባቡን አቁም', replay: 'እንደገና አጫውት', typeMode: 'ቁልፍ ሰሌዳ', voiceMode: 'ድምፅ',
    step: (i, n) => `ጥያቄ ${i} ከ ${n}`, next: 'ቀጣይ', back: 'ተመለስ', skip: 'ዝለል', finish: 'መብቶቼን አሳይ', multi: 'ብዙ መምረጥ ይችላሉ',
    questions: [
      { q: 'መቼ ወደ እስራኤል መጡ?', o: ['ባለፉት 12 ወራት', 'ከ1–3 ዓመት በፊት', 'ከ3–10 ዓመት በፊት', 'ከ10 ዓመት በላይ / ተመላሽ ነዋሪ'] },
      { q: 'የዕድሜ ክልልዎ?', o: ['18–26', '27–44', '45–66', '67 እና ከዚያ በላይ'] },
      { q: 'የቤተሰብ ሁኔታዎ?', o: ['ያላገባ/ች', 'ልጅ የሌላቸው ባልና ሚስት', 'ልጆች ያሉት ቤተሰብ', 'ብቸኛ ወላጅ'] },
      { q: 'አሁን ምን እያደረጉ ነው?', o: ['ሥራ እየፈለግሁ ነው', 'እየሠራሁ ነው', 'እየተማርኩ ነው (ኡልፓን ወይም ዩኒቨርሲቲ)', 'ጡረተኛ / አልሠራም'] },
      { q: 'ከእነዚህ አንዱ ይመለከትዎታል?', o: ['አካል ጉዳት ወይም የጤና ችግር', 'እርግዝና', 'የወታደር ወይም ብሔራዊ አገልግሎት', 'ቤት እከራያለሁ', 'ቤት እገዛለሁ', 'አንዱም አይደለም'], multi: true },
    ],
    discoverAsk: (p) => `የእኔ ሁኔታ፦ ${p}። ምን መብቶችና ጥቅማጥቅሞች ሊገቡኝ ይችላሉ? እያንዳንዱን መብት በ"- " በሚጀምር በተለየ መስመር ጻፍ፣ የመብቱን ስም፣ ሁለት ነጥብና ቀጣዩን እርምጃ (ለምሳሌ "- የኪራይ እርዳታ፦ የመቀበያ አማካሪን ማነጋገር")፣ ተጨማሪ ማጣራት የሚፈልገውንም ግለጽ።`,
    addPlan: 'ወደ የመብቶቼ ዕቅድ ጨምር', addedPlan: 'ወደ ዕቅድዎ ተጨምሯል', planTitle: 'የመብቶቼ ዕቅድ', planEmpty: 'በዕቅድዎ ውስጥ ገና መብት የለም። በ"መብቶቼን ፈልግ" ይጀምሩ።',
    progress: (d, n) => `ከ${n} ${d} ተጠናቀዋል`, status: { todo: 'የሚሠራ', doing: 'በሂደት ላይ', done: 'ተጠናቋል' }, ask: 'አሚጎ ናታንያን ይጠይቁ', browse: 'በምንጮች ያሉ ሁሉም መብቶች',
  },
};
for (const k of Object.keys(T2)) Object.assign(T[k], T2[k]);


// ================================================================== icons (inline SVG, original)
const P = {
  play: 'M8 5v14l11-7z',
  mute: 'M3 9v6h4l5 5V4L7 9H3zm16.6 3 2.1-2.1-1.4-1.4-2.1 2.1-2.1-2.1-1.4 1.4 2.1 2.1-2.1 2.1 1.4 1.4 2.1-2.1 2.1 2.1 1.4-1.4z',
  skip: 'M4 6v12l8.5-6L4 6zm9 0v12l8.5-6L13 6z',
  airplane: 'M21 16v-2l-8-5V3.5a1.5 1.5 0 0 0-3 0V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5l8 2.5z',
  idcard: 'M3 5h18a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zm5 3.2a2.3 2.3 0 1 0 0 4.6 2.3 2.3 0 0 0 0-4.6zM4.5 16.5h7c0-1.9-1.6-3-3.5-3s-3.5 1.1-3.5 3zM13.5 9h6v1.6h-6zm0 3h6v1.6h-6zm0 3h4v1.6h-4z',
  house: 'M12 3 2 11.5h3V21h5.5v-6h3v6H19v-9.5h3L12 3zm0 2.7 5 4.3V19h-2v-6H9v6H7v-9l5-4.3z',
  graduation: 'M12 3 1 9l11 6 9-4.9V17h2V9L12 3zM5 13.2V17c0 1.7 3.1 3.5 7 3.5s7-1.8 7-3.5v-3.8l-7 3.8-7-3.8z',
  briefcase: 'M9 3h6a2 2 0 0 1 2 2v2h3a2 2 0 0 1 2 2v4H2V9a2 2 0 0 1 2-2h3V5a2 2 0 0 1 2-2zm0 4h6V5H9v2zM2 14.5h8V16h4v-1.5h8V19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-4.5z',
  handshake: 'M12.2 5.3 9.6 7.9a1.6 1.6 0 0 0 2.3 2.3l1.2-1.2 5.7 5.7 1.5-1.5a3 3 0 0 0 0-4.2l-3.9-3.9a3 3 0 0 0-4.2 0zM3.3 9.2l4-4 2 .1-3.1 3.1a3.1 3.1 0 0 0 4.4 4.4l1.9-1.9 5 5-1.3 1.3-1.6-1.6-1 1 1.6 1.6-1.2 1.2-1.6-1.6-1 1 1.6 1.6-1.2 1.2-6.5-6.5a3 3 0 0 1 0-4.2z',
  health: 'M12 21s-7.5-4.6-9.5-9.3C1 8 3.2 4 7 4c2 0 3.6 1.1 5 3 1.4-1.9 3-3 5-3 3.8 0 6 4 4.5 7.7C19.5 16.4 12 21 12 21zm-1-12v2.5H8.5v2H11V16h2v-2.5h2.5v-2H13V9h-2z',
  family: 'M7 4a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5zm10 0a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5zM4 11h6l1 5H9v5H5v-5H3l1-5zm10 0h6l1 10h-3v-4h-2v4h-3l1-10z',
  bus: 'M5 3h14a2 2 0 0 1 2 2v11a2 2 0 0 1-1 1.7V20a1 1 0 0 1-1 1h-1.5a1 1 0 0 1-1-1v-1.5h-9V20a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1v-2.3A2 2 0 0 1 3 16V5a2 2 0 0 1 2-2zm0 3v5h14V6H5zm2 8.5a1.3 1.3 0 1 0 0 2.6 1.3 1.3 0 0 0 0-2.6zm10 0a1.3 1.3 0 1 0 0 2.6 1.3 1.3 0 0 0 0-2.6z',
  shield: 'M12 2 4 5v6c0 5 3.4 9.6 8 11 4.6-1.4 8-6 8-11V5l-8-3zm-1.2 13.6-3.4-3.4 1.4-1.4 2 2 4.6-4.6 1.4 1.4-6 6z',
  document: 'M6 2h8l6 6v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2zm7 1.5V9h5.5L13 3.5zM8 12v1.6h8V12H8zm0 3.5v1.6h8v-1.6H8z',
  calendar: 'M7 2h2v2h6V2h2v2h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2V2zM5 9v11h14V9H5zm2 2h3v3H7v-3z',
  coins: 'M12 3c-4.4 0-8 1.3-8 3v2c0 1.7 3.6 3 8 3s8-1.3 8-3V6c0-1.7-3.6-3-8-3zm-8 7.5V13c0 1.7 3.6 3 8 3s8-1.3 8-3v-2.5c-1.5 1.1-4.6 1.8-8 1.8s-6.5-.7-8-1.8zm0 5V18c0 1.7 3.6 3 8 3s8-1.3 8-3v-2.5c-1.5 1.1-4.6 1.8-8 1.8s-6.5-.7-8-1.8z',
  building: 'M4 21V5l8-3 8 3v16h-6v-4h-4v4H4zm4-14v2h2V7H8zm6 0v2h2V7h-2zm-6 4v2h2v-2H8zm6 0v2h2v-2h-2z',
  heart: 'M12 21s-8-4.9-9.6-10.1C1.3 7.3 3.6 4 7 4c2 0 3.6 1 5 2.8C13.4 5 15 4 17 4c3.4 0 5.7 3.3 4.6 6.9C20 16.1 12 21 12 21z',
  sparkle: 'M12 2l2.2 6.3L20.5 10l-6.3 2.2L12 18.5l-2.2-6.3L3.5 10l6.3-1.7L12 2zm7 13l1 2.6 2.6 1-2.6 1L19 22l-1-2.4-2.6-1 2.6-1L19 15z',
  keyboard: 'M3 6h18a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1zm2 3v2h2V9H5zm3 0v2h2V9H8zm3 0v2h2V9h-2zm3 0v2h2V9h-2zm3 0v2h2V9h-2zM5 12v2h2v-2H5zm3 0v2h2v-2H8zm3 0v2h2v-2h-2zm3 0v2h2v-2h-2zm3 0v2h2v-2h-2zM7 15v1.5h10V15H7z',
  replay: 'M12 5V2L7 6l5 4V7a6 6 0 1 1-6 6H4a8 8 0 1 0 8-8z',
  // UI
  home: 'M12 3 2 12h3v8h5v-6h4v6h5v-8h3L12 3z',
  chat: 'M4 4h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H8l-5 4V6a2 2 0 0 1 1-2zm1 2v11.2L7.3 16H20V6H5z',
  layers: 'M12 2 1 8l11 6 11-6-11-6zm0 13.2L3.4 10.5 1 11.8l11 6 11-6-2.4-1.3-8.6 4.7zm0 4L3.4 14.5 1 15.8l11 6 11-6-2.4-1.3-8.6 4.7z',
  bookmark: 'M6 2h12a1 1 0 0 1 1 1v19l-7-4-7 4V3a1 1 0 0 1 1-1zm1 2v14.5l5-2.8 5 2.8V4H7z',
  bookmarkFill: 'M6 2h12a1 1 0 0 1 1 1v19l-7-4-7 4V3a1 1 0 0 1 1-1z',
  gear: 'M19.4 13a7.5 7.5 0 0 0 0-2l2-1.6-2-3.4-2.4 1a7.6 7.6 0 0 0-1.7-1L15 3.5h-4l-.4 2.5a7.6 7.6 0 0 0-1.7 1l-2.4-1-2 3.4L6.6 11a7.5 7.5 0 0 0 0 2l-2 1.6 2 3.4 2.4-1c.5.4 1.1.7 1.7 1l.3 2.5h4l.4-2.5c.6-.3 1.2-.6 1.7-1l2.4 1 2-3.4-2.1-1.6zM13 15.5a3.5 3.5 0 1 1 0-7 3.5 3.5 0 0 1 0 7z',
  mic: 'M12 15a3.5 3.5 0 0 0 3.5-3.5v-6a3.5 3.5 0 0 0-7 0v6A3.5 3.5 0 0 0 12 15zm6-3.5a6 6 0 0 1-12 0H4a8 8 0 0 0 7 7.9V22h2v-2.6a8 8 0 0 0 7-7.9h-2z',
  stopSq: 'M7 7h10v10H7z',
  send: 'M2.5 20.5 22 12 2.5 3.5 2.5 10l13 2-13 2z',
  speaker: 'M4 9v6h4l5 5V4L8 9H4zm12.5 3a4.5 4.5 0 0 0-2.5-4v8a4.5 4.5 0 0 0 2.5-4zM14 3.2v2.1a7 7 0 0 1 0 13.4v2.1a9 9 0 0 0 0-17.6z',
  steps: 'M3 5h4v4H3V5zm6 1h12v2H9V6zM3 11h4v4H3v-4zm6 1h12v2H9v-2zm-6 5h4v4H3v-4zm6 1h12v2H9v-2z',
  copy: 'M8 3h11a2 2 0 0 1 2 2v11h-2V5H8V3zM4 7h11a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2zm0 2v11h11V9H4z',
  trash: 'M9 3h6l1 1h4v2H4V4h4l1-1zM5 8h14l-1 13H6L5 8zm4 2v9h2v-9H9zm4 0v9h2v-9h-2z',
  external: 'M14 3h7v7h-2V6.4l-8.3 8.3-1.4-1.4L17.6 5H14V3zM5 5h6v2H5v12h12v-6h2v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z',
  plus: 'M11 5h2v6h6v2h-6v6h-2v-6H5v-2h6V5z',
  chevron: 'M9 5l7 7-7 7-1.5-1.5L13 12 7.5 6.5z',
  warn: 'M12 2 1 21h22L12 2zm-1 7h2v6h-2V9zm0 8h2v2h-2v-2z',
  check: 'M9 16.2 4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z',
  search: 'M10 3a7 7 0 0 1 5.6 11.2l5.6 5.6-1.4 1.4-5.6-5.6A7 7 0 1 1 10 3zm0 2a5 5 0 1 0 0 10 5 5 0 0 0 0-10z',
};
const NS = 'http://www.w3.org/2000/svg';
function icon(name, size = 22, cls = '') {
  const s = document.createElementNS(NS, 'svg');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('width', size); s.setAttribute('height', size);
  s.setAttribute('aria-hidden', 'true'); if (cls) s.setAttribute('class', cls);
  const p = document.createElementNS(NS, 'path'); p.setAttribute('d', P[name] || P.document); p.setAttribute('fill', 'currentColor');
  s.append(p); return s;
}
function svgFrom(markup) { // trusted, static markup authored here (mascot, scene)
  const doc = new DOMParser().parseFromString(markup, 'image/svg+xml');
  return document.importNode(doc.documentElement, true);
}

// AMIGO mascot: a friendly robot with headphones (original artwork). Parts are animated by its state:
// welcoming (waves) · listening (headphones glow) · thinking (looks up, dots) · speaking (mouth moves) ·
// completed (check badge) · clarify (question badge). The SVG is static markup authored here.
const MASCOT = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 134" role="img" aria-label="AMIGO" class="amigo" data-state="welcoming">
<g class="rings" fill="none" stroke="#00B8D4" stroke-width="2.5"><circle cx="58" cy="48" r="46"/><circle cx="58" cy="48" r="54"/></g>
<g class="whole">
<g class="body" stroke="#9DB5D6" stroke-width="1.2" fill="#F4F8FD">
<path d="M28 96c-6 2-14 12-10 18 3 5 10 2 14-4"/>
<rect x="30" y="80" width="56" height="46" rx="18" fill="#FFFFFF"/>
<text x="58" y="117" text-anchor="middle" font-family="Arial, sans-serif" font-weight="900" font-size="26" fill="#0078D4" stroke="none">A</text></g>
<g class="arm" stroke="#9DB5D6" stroke-width="1.2" fill="#F4F8FD"><path d="M86 92c8-6 13-16 18-24 2-4 7-3 7 1 0 7-9 22-19 30"/>
<g transform="translate(104 58) rotate(-15)"><rect x="-7" y="-10" width="14" height="16" rx="6"/>
<rect x="-6" y="-17" width="3.5" height="9" rx="1.7"/><rect x="-2" y="-19" width="3.5" height="10" rx="1.7"/><rect x="2" y="-17" width="3.5" height="9" rx="1.7"/></g></g>
<g class="head">
<ellipse cx="58" cy="46" rx="40" ry="36" fill="#FFFFFF" stroke="#9DB5D6" stroke-width="1.2"/>
<g class="phones"><path d="M18 42a40 40 0 0 1 80 0" fill="none" stroke="#0078D4" stroke-width="7" stroke-linecap="round"/>
<rect x="9" y="36" width="15" height="26" rx="7" fill="#0078D4"/><rect x="92" y="36" width="15" height="26" rx="7" fill="#0078D4"/></g>
<rect x="28" y="28" width="60" height="38" rx="19" fill="#13254A"/>
<g class="eyes"><path d="M39 46c2-5 9-5 11 0" fill="none" stroke="#3DF2FF" stroke-width="4" stroke-linecap="round"/>
<path d="M66 46c2-5 9-5 11 0" fill="none" stroke="#3DF2FF" stroke-width="4" stroke-linecap="round"/></g>
<path class="mouth" d="M50 55c4 4 12 4 16 0" fill="none" stroke="#3DF2FF" stroke-width="3.5" stroke-linecap="round"/>
<ellipse class="mouth-open" cx="58" cy="57" rx="6" ry="3.5" fill="#3DF2FF"/></g>
</g>
<g class="dots" fill="#0078D4"><circle cx="96" cy="14" r="3.5"/><circle cx="106" cy="8" r="3.5"/><circle cx="116" cy="4" r="3.5"/></g>
<g class="badge-ok"><circle cx="102" cy="16" r="12" fill="#22C55E"/><path d="M96 16l4 4 8-8" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></g>
<g class="badge-q"><circle cx="102" cy="16" r="12" fill="#FFC107"/><text x="102" y="22" text-anchor="middle" font-family="Arial, sans-serif" font-weight="900" font-size="17" fill="#102039">?</text></g>
</svg>`;

// Netanya coast: sky, sun, sea, cliffs, skyline, promenade palms and bougainvillea, colorful waves (static SVG)
const SCENE = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300" preserveAspectRatio="xMidYMin slice" aria-hidden="true">
<defs><linearGradient id="sk" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#D7ECFF"/><stop offset=".55" stop-color="#EAF5FF"/><stop offset="1" stop-color="#F7FAFF"/></linearGradient>
<linearGradient id="se" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#1E88E5"/><stop offset=".6" stop-color="#00B8D4"/><stop offset="1" stop-color="#22D3EE"/></linearGradient>
<linearGradient id="cl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#E9C88E"/><stop offset="1" stop-color="#D9A960"/></linearGradient>
<linearGradient id="w1" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#FFC107"/><stop offset="1" stop-color="#FF9F43"/></linearGradient>
<linearGradient id="w2" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#00B8D4"/><stop offset="1" stop-color="#0078D4"/></linearGradient></defs>
<rect width="400" height="300" fill="url(#sk)"/>
<path d="M0 120 L400 104 L400 175 L0 190 Z" fill="url(#se)" opacity=".95"/>
<path d="M0 140 Q60 134 120 140 T240 136 T400 128" stroke="#fff" stroke-width="1.5" fill="none" opacity=".5"/>
<path d="M0 158 Q80 152 160 158 T320 152 T400 150" stroke="#fff" stroke-width="1.2" fill="none" opacity=".35"/>
<g fill="#F4F1EA" stroke="#D3CCBF" stroke-width=".6">
<rect x="232" y="58" width="16" height="52"/><rect x="250" y="44" width="18" height="66"/><rect x="270" y="64" width="14" height="46"/>
<rect x="288" y="36" width="20" height="74"/><rect x="310" y="54" width="15" height="56"/><rect x="328" y="30" width="22" height="80"/>
<rect x="352" y="48" width="16" height="62"/><rect x="370" y="26" width="24" height="84"/></g>
<g fill="#B9D3EE" opacity=".8"><rect x="292" y="42" width="3" height="60"/><rect x="300" y="42" width="3" height="60"/>
<rect x="333" y="36" width="3" height="66"/><rect x="342" y="36" width="3" height="66"/><rect x="376" y="32" width="3" height="70"/><rect x="385" y="32" width="3" height="70"/></g>
<path d="M200 112 C240 100 300 102 400 96 L400 196 L230 196 C215 170 205 140 200 112 Z" fill="url(#cl)"/>
<path d="M215 118 C260 110 330 108 400 104 L400 118 C330 122 262 124 222 130 Z" fill="#7CB342" opacity=".85"/>
<g transform="translate(352 128)"><path d="M0 0 C2 -22 4 -38 2 -52" stroke="#8D6E63" stroke-width="3" fill="none"/>
<g fill="#2E9E57"><path d="M2 -52 C-14 -58 -24 -50 -30 -42 C-18 -50 -8 -50 2 -52Z"/><path d="M2 -52 C18 -60 30 -52 34 -44 C22 -52 12 -52 2 -52Z"/>
<path d="M2 -52 C-8 -66 -20 -66 -26 -62 C-14 -60 -6 -58 2 -52Z"/><path d="M2 -52 C12 -68 26 -68 30 -62 C18 -60 10 -58 2 -52Z"/></g></g>
<g transform="translate(384 134)"><path d="M0 0 C1 -18 3 -30 1 -42" stroke="#8D6E63" stroke-width="2.6" fill="none"/>
<g fill="#38B26B"><path d="M1 -42 C-12 -47 -20 -40 -24 -34 C-14 -40 -6 -40 1 -42Z"/><path d="M1 -42 C14 -48 24 -42 26 -36 C17 -42 9 -42 1 -42Z"/>
<path d="M1 -42 C-6 -53 -16 -53 -20 -50 C-11 -48 -5 -47 1 -42Z"/></g></g>
<g fill="#E91E8C" opacity=".9"><circle cx="318" cy="150" r="9"/><circle cx="332" cy="146" r="8"/><circle cx="345" cy="152" r="9"/>
<circle cx="360" cy="148" r="8"/><circle cx="375" cy="154" r="9"/><circle cx="390" cy="149" r="8"/></g>
<g fill="#F06BB4" opacity=".85"><circle cx="325" cy="156" r="6"/><circle cx="352" cy="158" r="6"/><circle cx="382" cy="160" r="6"/></g>
<path d="M0 212 C70 196 130 226 210 210 C280 196 340 214 400 202 L400 300 L0 300 Z" fill="url(#w1)" opacity=".55"/>
<path d="M0 226 C80 208 150 238 230 222 C300 208 350 228 400 216 L400 300 L0 300 Z" fill="url(#w2)" opacity=".45"/>
<path d="M0 240 C90 226 160 252 250 238 C320 228 360 244 400 236 L400 300 L0 300 Z" fill="#F7FAFF"/>
</svg>`;

// ================================================================== helpers
const $ = (id) => document.getElementById(id);
function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const c of kids.flat()) if (c != null && c !== false) el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return el;
}
const store = {
  get(k, d) { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode / full */ } },
  del(k) { try { localStorage.removeItem(k); } catch { /* */ } },
};
function safeUrl(u) { try { const x = new URL(u); return (x.protocol === 'https:' || x.protocol === 'http:') ? x.href : null; } catch { return null; } }
function toast(msg) { const t = h('div', { class: 'toast', role: 'status' }, msg); document.body.append(t); setTimeout(() => t.remove(), 1800); }
function fmtDate(ts) { try { return new Intl.DateTimeFormat(lang, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(ts)); } catch { return ''; } }
const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);

// ================================================================== state
let lang = 'he';
let cfg = { categories: [], voice_answers_default: false };
let voiceCfg = null;
let tab = 'home';
let conv = null;                  // current conversation {id, title, lang, updated, messages:[]}
let busy = false;
let voiceOn = false, handsFree = false, usedWaiting = false;
const settings = store.get('amigo.settings', {});
const t = () => T[lang];

function conversations() { return store.get('amigo.conversations', []); }
function saveConv() {
  if (!conv || !conv.messages.length) return;
  conv.updated = Date.now();
  const all = conversations().filter((c) => c.id !== conv.id);
  all.unshift(JSON.parse(JSON.stringify(conv)));
  store.set('amigo.conversations', all.slice(0, 50));
  store.set('amigo.current', conv.id);
}
function savedAnswers() { return store.get('amigo.saved', []); }

// ================================================================== audio playback (one queue, never two sounds)
class Player {
  constructor() {
    this.el = new Audio(); this.el.preload = 'auto'; this.el.setAttribute('playsinline', ''); this.el.volume = 1;
    this.queue = []; this.playing = false; this.gen = 0; this.onIdle = () => {};
    try { if (navigator.audioSession) navigator.audioSession.type = 'playback'; } catch { /* Safari 17+: loudspeaker */ }
    this.el.addEventListener('ended', () => { lips.stop(); this.next(); });
    this.el.addEventListener('timeupdate', () => {   // the caption line follows the audio phrase by phrase
      const it = this.current; const d = this.el.duration;
      if (!it || !it.phrases?.length || !d || !isFinite(d)) return;
      caption(it.phrases[Math.min(it.phrases.length - 1, Math.floor((this.el.currentTime / d) * it.phrases.length))]);
    });
    this.el.addEventListener('error', () => { diag('media-error', this.el.error && this.el.error.code); this.next(); });
  }
  enqueue(loader, text = '') { const g = this.gen; const p = loader().catch(() => null); this.queue.push({ p, g, text }); if (!this.playing) this.next(); }
  async next() {
    const item = this.queue.shift();
    if (!item) { this.playing = false; this.onIdle(); return; }
    this.playing = true;
    const got = await item.p;
    if (item.g !== this.gen) return;
    const url = got && typeof got === 'object' ? got.url : got;
    item.env = got && typeof got === 'object' ? got.env : ''; item.fps = (got && got.fps) || 25;
    this.current = item; item.phrases = phrasesOf(item.text);
    if (!url) {                                   // no voice for this language: show the sentence as captions only
      if (item.text) { setAmigo('speaking'); await captionsOnly(item.phrases, item.g, this); }
      if (item.g === this.gen) this.next();
      return;
    }
    this.el.src = url;
    caption(item.phrases[0] || '');
    try { await this.el.play(); this.blocked = false; setAmigo('speaking'); paintTalk(); diag('play', 'ok'); lips.start(this.el, item); } catch (e) {
      diag('play-fail', `${e && e.name}: ${e && e.message}`);
      if (e && e.name === 'NotAllowedError') {   // blocked by the browser's autoplay rule: ask for one tap
        this.blocked = true; this.queue.unshift({ p: Promise.resolve(got), g: this.gen, text: item.text }); this.playing = false;
        this.onBlocked?.(); return;
      }
      this.next();
    }
  }
  resume() { this.blocked = false; this.unlocked = false; if (!this.playing) this.next(); }
  stop() { lips.stop(); this.gen++; this.queue = []; this.current = null; this.el.pause(); this.el.removeAttribute('src'); this.el.load(); this.playing = false; }
  get busy() { return this.playing || this.queue.length > 0; }
  unlock() { // iPhone (Safari and Chrome): sound may only start after a tap — play a real silent clip during the tap
    if (this.unlocked || this.playing) return;
    this.el.src = isApple ? '/static/silence.mp3' : SILENCE;
    const p = this.el.play();
    if (p && p.then) p.then(() => { this.unlocked = true; diag('unlock', 'ok'); }).catch((e) => { this.unlocked = false; diag('unlock-fail', e && e.name); });
    else this.unlocked = true;
  }
}
function silentWav(ms = 300) {
  const rate = 22050, n = Math.round(rate * ms / 1000), bytes = n * 2;
  const buf = new ArrayBuffer(44 + bytes), v = new DataView(buf);
  const w = (o, x) => [...x].forEach((c, k) => v.setUint8(o + k, c.charCodeAt(0)));
  w(0, 'RIFF'); v.setUint32(4, 36 + bytes, true); w(8, 'WAVE'); w(12, 'fmt '); v.setUint32(16, 16, true);
  v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true);
  v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, 'data'); v.setUint32(40, bytes, true);   // samples stay 0 = silence
  return URL.createObjectURL(new Blob([buf], { type: 'audio/wav' }));
}
const SILENCE = silentWav();
const diag = (() => {
  const q = []; let timer = 0;
  return (event, detail) => {
    q.push({ e: event, d: String(detail || '').slice(0, 120), t: Math.round(performance.now()) });
    clearTimeout(timer);
    timer = setTimeout(() => {
      const body = JSON.stringify({ events: q.splice(0, 40), fmt: typeof audioFmt === 'string' ? audioFmt : '', ua: navigator.userAgent.slice(0, 160) });
      try { navigator.sendBeacon('/api/public/voice/diag', new Blob([body], { type: 'application/json' })); } catch { /* */ }
    }, 1500);
  };
})();
// ------------------------------------------------------------------ one-line captions
function phrasesOf(text) {
  const words = String(text || '').replace(/\s+/g, ' ').trim().split(' ').filter(Boolean);
  const out = []; let cur = '';
  for (const w of words) {
    if ((cur + ' ' + w).trim().length > 38 && cur) { out.push(cur); cur = w; } else cur = cur ? `${cur} ${w}` : w;
    if (/[.!?።,;:]$/.test(w) && cur.length > 18) { out.push(cur); cur = ''; }
  }
  if (cur) out.push(cur);
  return out;
}
function caption(text, muted) {
  const el = document.getElementById('caption'); if (!el) return;
  if (el.textContent !== text) { el.textContent = text || ''; el.classList.toggle('muted', !!muted); }
}
async function captionsOnly(phrases, gen, pl) {
  for (const ph of phrases) {
    if (pl.gen !== gen) return;
    caption(ph);
    await new Promise((r) => setTimeout(r, Math.max(900, ph.length * 75)));
  }
}
const player = new Player();
const UA = navigator.userAgent;
// iPhone / iPad (Safari, Chrome = CriOS, Firefox = FxiOS: all WebKit) and Mac Safari get AAC (M4A); others Ogg/Opus
const isApple = /iPhone|iPad|iPod/.test(UA) || (/Macintosh/.test(UA) && navigator.maxTouchPoints > 1)
  || (/Safari/.test(UA) && !/Chrome|Chromium|Android|Edg/.test(UA));
// Apple devices get MP3: their players rejected our AAC/M4A (NotSupportedError, seen in the diagnostics)
const audioFmt = (() => { const a = new Audio(); return !isApple && a.canPlayType('audio/ogg; codecs="opus"') ? 'ogg' : 'mp3'; })();
const canSpeak = () => !!voiceCfg?.tts?.[lang];
const canListen = () => !!voiceCfg?.stt?.[lang] && MicRecorder.supported();

// The server synthesizes the sentence and answers with a real HTTPS address for it: iPhone browsers refuse to play
// blob: addresses (diagnostics showed NotSupportedError for every file, whatever the format).
async function ttsUrl(text) {
  const r = await fetch('/api/public/voice/speak', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, language: lang, format: audioFmt, as_url: true }) });
  if (!r.ok) { diag('speak-http', r.status); return null; }
  const { url, env, fps } = await r.json();
  diag('speak-url', url && url.slice(-8));
  return url ? { url, env: env || '', fps: fps || 25 } : null;
}
function speakableChunks(text) {
  if (lang !== 'he') text = text.replace(/\(?[\u0590-\u05FF][\u0590-\u05FF\s"'׳״-]*\)?/g, ' ');   // a non-Hebrew voice cannot read Hebrew letters
  const clean = text.replace(/\[\d+(?:,\s*\d+)*\]/g, '').replace(/\[([^\]]+)\]\((https?:[^)]+)\)/g, '$1')
    .replace(/https?:\/\/\S+/g, '').replace(/[*_#`>⚠️✅]/gu, '').replace(/^\s*(?:[-•]|\d+[.)])\s*/gm, '');
  const parts = clean.split(/(?<=[.!?።:])\s+|\n+/).map((s) => s.trim()).filter((s) => /[\p{L}\p{N}]/u.test(s));
  const out = []; let cur = '';
  for (const p of parts) { if ((cur + ' ' + p).length > 260 && cur) { out.push(cur); cur = p; } else cur = cur ? `${cur} ${p}` : p; }
  if (cur) out.push(cur);
  return out.flatMap((c) => (c.length > 580 ? c.match(/.{1,560}(\s|$)/gs) : [c]));
}
function speakText(text) { for (const c of speakableChunks(text)) player.enqueue(() => (canSpeak() ? ttsUrl(c) : Promise.resolve(null)), c); }
class StreamSpeaker { // speaks completed sentences while the answer is still being written
  constructor() { this.buf = ''; }
  push(d) {
    this.buf += d;
    const m = this.buf.match(/^([\s\S]*[.!?።\n])\s+/);
    if (m && m[1].replace(/\s+/g, ' ').length >= 60) { speakText(m[1]); this.buf = this.buf.slice(m[0].length); }
  }
  flush() { if (this.buf.trim()) speakText(this.buf); this.buf = ''; }
}

// ================================================================== microphone with voice activity detection
class MicRecorder {
  // iPhone notes: while a page holds the microphone, iOS routes sound to the quiet earpiece, and after audio playback
  // it may suspend the AudioContext. So the microphone is opened per recording and released right after it (except in
  // hands-free mode), the AudioContext is resumed before listening, and if the level meter stays silent the recording
  // is not cut short: it runs until the resident taps stop (or the time limit) and is sent as is.
  static supported() { return typeof navigator.mediaDevices?.getUserMedia === 'function' && !!window.MediaRecorder; }
  async open() {
    if (this.stream && this.stream.getAudioTracks().some((t) => t.readyState === 'live')) return;
    this.close();
    try { if (navigator.audioSession) navigator.audioSession.type = 'play-and-record'; } catch { /* */ }
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    this.ctx = new (window.AudioContext || window.webkitAudioContext)();
  }
  close() {
    cancelAnimationFrame(this.raf);
    if (this.rec?.state === 'recording') { try { this.rec.stop(); } catch { /* */ } }
    this.stream?.getTracks().forEach((t) => t.stop());
    this.ctx?.close().catch(() => {});
    this.stream = null; this.ctx = null; this.rec = null;
    try { if (navigator.audioSession) navigator.audioSession.type = 'playback'; } catch { /* back to the loudspeaker */ }
  }
  analyser() { const an = this.ctx.createAnalyser(); an.fftSize = 1024; this.ctx.createMediaStreamSource(this.stream).connect(an); return an; }
  rms(an) { const b = new Float32Array(an.fftSize); an.getFloatTimeDomainData(b); let s = 0; for (const v of b) s += v * v; return Math.sqrt(s / b.length); }
  watch(onSpeech, threshold = 0.06, holdMs = 300) { // barge-in while an answer plays (hands-free)
    if (!this.stream) return () => {};
    const an = this.analyser(); let since = 0, stopped = false;
    const tick = () => {
      if (stopped) return;
      if (this.rms(an) > threshold) { since = since || performance.now(); if (performance.now() - since > holdMs) { stopped = true; onSpeech(); return; } }
      else since = 0;
      this.raf = requestAnimationFrame(tick);
    };
    tick();
    return () => { stopped = true; cancelAnimationFrame(this.raf); };
  }
  async record({ maxSeconds = 45, silenceMs = 1300, threshold = 0.02, onLevel } = {}) {
    if (!this.stream) return null;
    try { if (this.ctx.state !== 'running') await this.ctx.resume(); } catch { /* */ }
    const an = this.analyser();
    const mime = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus'].find((m) => MediaRecorder.isTypeSupported?.(m)) || '';
    const rec = new MediaRecorder(this.stream, mime ? { mimeType: mime } : undefined);
    this.rec = rec;
    const chunks = []; let heard = false, quietSince = 0, maxLvl = 0; const t0 = performance.now();
    return new Promise((resolve) => {
      rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
      rec.onstop = () => {
        cancelAnimationFrame(this.raf); clearInterval(this.timer); onLevel?.(0);
        const meterDead = maxLvl < 0.002;            // no level readings at all (iOS): keep what was recorded
        const long = performance.now() - t0 > 900;
        resolve((heard || (meterDead && long)) && chunks.length ? new Blob(chunks, { type: rec.mimeType || mime || 'audio/mp4' }) : null);
      };
      rec.start(250);
      const tick = () => {
        if (rec.state !== 'recording') return;
        const lvl = this.rms(an); maxLvl = Math.max(maxLvl, lvl); onLevel?.(lvl);
        const now = performance.now();
        if (lvl > threshold) { heard = true; quietSince = 0; } else if (heard) quietSince = quietSince || now;
        const meterDead = maxLvl < 0.002 && now - t0 > 1500;
        if ((heard && quietSince && now - quietSince > silenceMs)
            || (!heard && !meterDead && now - t0 > 8000)
            || now - t0 > (meterDead ? Math.min(maxSeconds, 20) : maxSeconds) * 1000) { rec.stop(); return; }
      };
      // a timer, not animation frames: frames pause when the page is hidden or the screen dims
      this.timer = setInterval(tick, 60);
    });
  }
  finish() { if (this.rec?.state === 'recording') this.rec.stop(); }
  get recording() { return this.rec?.state === 'recording'; }
}
const mic = new MicRecorder();
let unwatch = () => {};
let lastClarify = false;
let paused = false, idleCycles = 0;   // continuous listening on the avatar screen

function setStatus(s) {
  if (s && s === t().tapToTalk) s = '';      // no "tap and start talking" line: the big mic button says it
  $('status').textContent = s || ''; $('status').hidden = true;
  const n = document.getElementById('vnote'); if (n) n.textContent = s || '';
}

async function listen() {
  if (busy || mic.recording) return;
  player.stop(); unwatch();
  try { await mic.open(); } catch { setStatus(t().micDenied); setHands(false); toast(t().micDenied); return; }
  if (tab !== 'voice') openVoice();
  const btn = $('mic');
  btn.classList.add('on'); btn.setAttribute('aria-label', t().micStop); btn.replaceChildren(icon('stopSq', 24), h('span', { class: 'ring' }));
  setStatus(t().listening); setAmigo('listening'); paintTalk();
  const blob = await mic.record({ maxSeconds: Math.min(voiceCfg?.max_seconds || 45, 60),
    onLevel: (l) => { btn.style.setProperty('--lvl', String(1 + Math.min(l * 6, 0.35))); setLevel(l); } });
  btn.classList.remove('on'); btn.setAttribute('aria-label', t().mic); btn.replaceChildren(icon('mic', 26), h('span', { class: 'ring' }));
  const continuing = handsFree && !paused && tab === 'voice';
  if (blob) { if (isApple || !handsFree) mic.close(); idleCycles = 0; }
  if (!blob) {
    if (continuing && ++idleCycles < 15) {      // nobody spoke yet: keep listening (about 2 minutes), no button needed
      setStatus(''); setTimeout(() => { if (handsFree && !paused && tab === 'voice' && !busy && !player.busy) listen(); }, 150);
      return;
    }
    mic.close(); idleCycles = 0;
    setStatus(t().tapToTalk); setAmigo('welcoming'); paintTalk(); return;
  }
  setStatus(t().transcribing); setAmigo('thinking'); paintTalk();
  try {
    const fd = new FormData();
    fd.append('audio', blob, 'speech' + (String(blob.type).includes('mp4') ? '.m4a' : '.webm'));
    // the first question of a conversation is detected (Amigo answers in the language the person spoke); after that the
    // conversation's language is kept - or the one the resident chose with a flag - so Whisper listens once, not twice
    const detectNow = !langLocked && !(conv && conv.messages && conv.messages.length);
    fd.append('language', detectNow ? `auto:${lang}` : lang);
    const r = await fetch('/api/public/voice/transcribe', { method: 'POST', body: fd });
    if (!r.ok) throw new Error(String(r.status));
    const { text, language } = await r.json();
    setStatus('');
    if (!langLocked && language && T[language] && language !== lang) switchTo(language);
    if (text && text.trim()) ask(text.trim(), { via: 'voice' });
    else { setStatus(t().noSpeech); if (handsFree) setHands(false); }
  } catch { setStatus(t().voiceErr); if (handsFree) setHands(false); }
}
// the browser refused to play without a recent tap: no button for it, the next tap anywhere plays the answer
player.onBlocked = () => {
  const resume = () => { removeEventListener('pointerdown', resume, true); player.resume(); };
  removeEventListener('pointerdown', resume, true);
  addEventListener('pointerdown', resume, { capture: true, once: true });
};
player.onIdle = () => { if (amigoState === 'speaking') setAmigo(busy ? 'thinking' : (lastClarify ? 'clarify' : 'completed')); paintTalk(); if (busy) return; unwatch(); if (handsFree && !paused && tab === 'voice') setTimeout(() => { if (handsFree && !paused && tab === 'voice' && !busy && !player.busy) listen(); }, 350); };
function watchBargeIn() { if (!handsFree || !mic.stream || isApple) return; unwatch(); unwatch = mic.watch(() => { player.stop(); listen(); }); }

function setVoice(on) { voiceOn = !!on && canSpeak(); settings.voice = voiceOn; store.set('amigo.settings', settings); if (!voiceOn) player.stop(); paintVoicebar(); }
function setHands(on) {
  handsFree = !!on && canListen(); paintVoicebar();
  if (handsFree) { setVoice(true); if (!busy && !player.busy) listen(); } else { unwatch(); mic.finish(); mic.close(); }
}
function paintVoicebar() {
  const hv = $('hv'), hh = $('hh');
  if (hv) hv.setAttribute('aria-pressed', String(voiceOn));
  if (hh) hh.setAttribute('aria-pressed', String(handsFree));
}

// ================================================================== answer rendering
function inline(text) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|\[[^\]]+\]\(https?:[^)\s]+\)|https?:\/\/[^\s)\]]+)/g;
  for (const part of text.split(re)) {
    if (!part) continue;
    let m;
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) out.push(h('strong', {}, part.slice(2, -2)));
    else if (/^\*[^*\s][^*]*\*$/.test(part)) out.push(h('em', {}, part.slice(1, -1)));
    else if ((m = part.match(/^\[([^\]]+)\]\((https?:[^)\s]+)\)$/)) && safeUrl(m[2])) out.push(h('a', { href: safeUrl(m[2]), target: '_blank', rel: 'noopener noreferrer' }, m[1]));
    else if (/^https?:\/\//.test(part) && safeUrl(part)) out.push(h('a', { href: safeUrl(part), target: '_blank', rel: 'noopener noreferrer' }, part.replace(/^https?:\/\//, '').slice(0, 48)));
    else out.push(part);
  }
  return out;
}
function formatAnswer(text) {
  const frag = document.createDocumentFragment();
  let list = null, listType = '';
  for (const raw of text.split('\n')) {
    const line = raw.trim();
    if (/^⚠️?\s*/u.test(line) && line.startsWith('⚠')) {
      list = null;
      frag.append(h('div', { class: 'callout uncertain', dir: 'auto' }, icon('warn', 18),
        h('div', {}, h('strong', {}, t().uncertain), inline(line.replace(/^⚠️?\s*/u, '')))));
      continue;
    }
    if (!line) continue;  // blank lines between list items keep the list going
    const num = line.match(/^(\d+)[.)]\s+(.*)$/), bul = line.match(/^[-*•]\s+(.*)$/);
    if (num || bul) {
      const type = num ? 'ol' : 'ul';
      if (!list || listType !== type) { list = h(type); listType = type; frag.append(list); }
      list.append(h('li', { dir: 'auto', value: num ? num[1] : null }, inline(num ? num[2] : bul[1])));
      continue;
    }
    if (/^-{3,}$/.test(line)) { list = null; continue; }
    list = null;
    frag.append(h('p', { dir: 'auto' }, inline(line.replace(/^#+\s*/, ''))));
  }
  return frag;
}
function sourcesBlock(sources, open) {
  if (!sources?.length) return null;
  const items = sources.map((s) => {
    const url = safeUrl(s.url);
    const title = url ? h('a', { href: url, target: '_blank', rel: 'noopener noreferrer', dir: 'auto' }, s.title || url, ' ', icon('external', 13))
      : h('span', { dir: 'auto' }, s.title || '');
    const meta = [s.authority, s.effective_date ? `${t().updated} ${s.effective_date}` : null].filter(Boolean).join(' · ');
    return h('li', {}, title, meta ? h('div', { class: 'src-meta' }, meta) : null, open && s.excerpt ? h('div', { class: 'src-excerpt', dir: 'auto' }, s.excerpt) : null);
  });
  return h('details', { class: 'sources', open: open || null }, h('summary', {}, icon('shield', 16), `${t().sources} (${sources.length})`), h('ol', {}, items));
}
const AVATAR = () => { const s = svgFrom(MASCOT); s.setAttribute('class', 'avatar'); return s; };

function renderUser(m, thread) {
  thread.append(h('div', { class: 'msg me' }, h('div', { class: 'bub', dir: 'auto' }, m.content),
    m.via === 'voice' ? h('div', { class: 'via' }, '🎤 ', t().viaVoice) : null));
}
function botShell(thread) {
  const bub = h('div', { class: 'bub' });
  const col = h('div', { class: 'col' }, bub);
  thread.append(h('div', { class: 'msg bot' }, AVATAR(), col));
  return { bub, col };
}
function fillBot(bub, col, m, question, isDiscover) {
  bub.replaceChildren(); col.querySelectorAll('.msg-actions,.followups').forEach((x) => x.remove());
  if (m.status === 'answered' || m.status === 'smalltalk') {
    if (m.status === 'answered' && m.sources?.length) bub.append(h('div', { class: 'badge-official' }, icon('check', 14), t().official));
    bub.append(formatAnswer(m.content));
    if (m.under_review) bub.append(h('div', { class: 'callout review' }, icon('warn', 18), h('div', {}, t().review)));
    bub.append(sourcesBlock(m.sources, false) || '');
    col.append(actions(m, question));
    if (isDiscover || m.discover) { m.discover = true; const items = planItemsFrom(m); if (items.length) col.append(planButton(items, m)); }
    if (m.followups?.length) col.append(h('div', { class: 'followups' }, m.followups.map((q) => h('button', { type: 'button', class: 'fu', dir: 'auto', onclick: () => { player.unlock(); ask(q); } }, q))));
  } else if (m.status === 'ai_offline' && m.sources?.length) {
    bub.append(h('p', {}, t().offline), sourcesBlock(m.sources, true));
  } else if (m.status === 'no_knowledge') {
    bub.append(h('p', {}, t().none));
  } else {
    bub.append(h('p', {}, m.content || t().error));
  }
}
function actions(m, question) {
  const bar = h('div', { class: 'msg-actions' });
  if (canSpeak()) {
    const b = h('button', { type: 'button', class: 'act', 'aria-pressed': 'false' }, icon('speaker', 15), t().play);
    b.addEventListener('click', () => {
      player.unlock();
      if (b.getAttribute('aria-pressed') === 'true') { player.stop(); b.setAttribute('aria-pressed', 'false'); b.lastChild.textContent = t().play; return; }
      player.stop(); speakText(m.content); b.setAttribute('aria-pressed', 'true'); b.lastChild.textContent = t().stop;
      const prev = player.onIdle;
      player.onIdle = () => { b.setAttribute('aria-pressed', 'false'); b.lastChild.textContent = t().play; player.onIdle = prev; prev(); };
    });
    bar.append(b);
  }
  const isSaved = () => savedAnswers().some((s) => s.answer === m.content);
  const sv = h('button', { type: 'button', class: 'act', 'aria-pressed': String(isSaved()) }, icon(isSaved() ? 'bookmarkFill' : 'bookmark', 15), isSaved() ? t().saved : t().save);
  sv.addEventListener('click', () => {
    const all = savedAnswers();
    if (isSaved()) store.set('amigo.saved', all.filter((s) => s.answer !== m.content));
    else { all.unshift({ id: uid(), q: question || '', answer: m.content, sources: m.sources || [], lang, at: Date.now() }); store.set('amigo.saved', all.slice(0, 100)); }
    const on = isSaved(); sv.setAttribute('aria-pressed', String(on)); sv.replaceChildren(icon(on ? 'bookmarkFill' : 'bookmark', 15), on ? t().saved : t().save);
  });
  bar.append(sv);
  const cp = h('button', { type: 'button', class: 'act' }, icon('copy', 15), t().copy);
  cp.addEventListener('click', async () => {
    const src = (m.sources || []).map((s) => `- ${s.title}${s.url ? ` ${s.url}` : ''}`).join('\n');
    try { await navigator.clipboard.writeText(m.content + (src ? `\n\n${t().sources}:\n${src}` : '')); toast(t().copied); } catch { /* */ }
  });
  bar.append(cp);
  return bar;
}

// ================================================================== Amigo's state
let amigoState = 'welcoming', settleTimer = 0;
function setAmigo(state) {
  amigoState = state;
  clearTimeout(settleTimer);
  for (const el of document.querySelectorAll('.amigo')) el.setAttribute('data-state', state);
  for (const el of document.querySelectorAll('.amigo-video')) { el.setAttribute('data-state', state); paintVideoAvatar(el); }
  for (const el of document.querySelectorAll('.wave')) el.setAttribute('data-state', state);
  for (const el of document.querySelectorAll('.amigo-orb')) el.orb?.setState(ORB_STATE[state] || null);
  for (const el of document.querySelectorAll('.amigo-status')) el.textContent = t().states[state] || '';
  const stop = $('stop-speaking'); if (stop) stop.hidden = state !== 'speaking';
  if (state === 'completed') settleTimer = setTimeout(() => setAmigo('welcoming'), 5000);
}
function waveEl() { return h('div', { class: 'wave', 'data-state': amigoState, 'aria-hidden': 'true' }, [0, 1, 2, 3, 4, 5, 6].map(() => h('span'))); }
function setLevel(l) { for (const w of document.querySelectorAll('.wave')) w.style.setProperty('--lvl', String(Math.min(1, l * 9))); for (const o of document.querySelectorAll('.amigo-orb')) o.orb?.setInput(l); }
// the realistic avatar (ElevenLabs video clips, set in the admin portal): one muted looping video per state
let avatarCfg = { mode: 'orb' };
const clipFor = (state) => {
  const c = avatarCfg.clips || {};
  return state === 'speaking' ? 'talking' : (state === 'listening' || state === 'thinking') && c[state] ? state : 'idle';
};
function paintVideoAvatar(box) {
  const want = clipFor(box.dataset.state);
  for (const v of box.querySelectorAll('video')) {
    const on = v.dataset.clip === want;
    v.classList.toggle('on', on);
    if (on) { const p = v.play(); if (p && p.catch) p.catch(() => {}); } else v.pause();
  }
}
const lips = (() => {
  let raf = 0, el = null, item = null, sheet = null, lastLvl = -1, smooth = 0;
  const load = () => {
    const v = avatarCfg.visemes;
    if (!v || sheet) return sheet;
    sheet = new Image(); sheet.decoding = 'async'; sheet.src = v.url;
    return sheet;
  };
  const boxes = () => document.querySelectorAll('.amigo-video');
  function draw(lvl) {
    const v = avatarCfg.visemes, img = sheet;
    if (!v || !img || !img.complete || !img.naturalWidth) return false;
    const tile = Math.max(0, Math.min(v.levels - 1, lvl));
    const sx = (tile % v.cols) * v.tile_w, sy = Math.floor(tile / v.cols) * v.tile_h;
    for (const b of boxes()) {
      if (!b.classList.contains('avatar-big')) continue;          // the face area is placed exactly only in the full view
      let c = b.querySelector('canvas.lips');
      if (!c) {
        const [bx, by, bw, bh] = v.box || [0, 0, 1, 1];
        c = document.createElement('canvas'); c.className = 'lips'; c.width = v.tile_w; c.height = v.tile_h;
        Object.assign(c.style, { left: `${bx * 100}%`, top: `${by * 100}%`, width: `${bw * 100}%`, height: `${bh * 100}%` });
        b.append(c);
      }
      c.getContext('2d').drawImage(img, sx, sy, v.tile_w, v.tile_h, 0, 0, v.tile_w, v.tile_h);
      b.dataset.lips = 'on';
    }
    return true;
  }
  function svgMouth(level) {       // the illustrated robot: its mouth opens with the voice
    for (const m of document.querySelectorAll('svg.amigo')) { m.dataset.lips = 'on'; m.style.setProperty('--mouth', level.toFixed(3)); }
  }
  function tick() {               // a 40 ms timer (25 a second, the loudness track's rate); keeps running where
    if (!el || !item || el.paused) return;   // animation frames are paused (background panes, low-power modes)
    const env = item.env, i = Math.floor((el.currentTime + 0.04) * item.fps);   // a frame ahead: the eye sees the mouth late
    const raw = i < env.length ? parseInt(env[i], 16) / 15 : 0;
    smooth = raw > smooth ? smooth * 0.35 + raw * 0.65 : smooth * 0.55 + raw * 0.45;   // open fast, close a bit slower
    if (avatarCfg.mode !== 'video') { svgMouth(smooth); return; }
    const lvl = Math.round(smooth * ((avatarCfg.visemes?.levels || 16) - 1));
    if (lvl !== lastLvl) { if (draw(lvl)) lastLvl = lvl; }
  }
  return {
    start(audioEl, it) {
      if (!it?.env || (avatarCfg.mode === 'video' && !avatarCfg.visemes)) return;
      if (avatarCfg.mode === 'video') load();
      el = audioEl; item = it; smooth = 0; lastLvl = -1;
      clearInterval(raf); raf = setInterval(tick, 40);
    },
    stop() {
      clearInterval(raf); raf = 0; el = null; item = null; lastLvl = -1;
      for (const b of boxes()) delete b.dataset.lips;
      for (const m of document.querySelectorAll('svg.amigo')) { delete m.dataset.lips; m.style.removeProperty('--mouth'); }
    },
    preload: load,
  };
})();

function videoAvatar(cls) {
  lips.preload();
  const box = h('div', { class: `amigo-video ${cls}`, 'data-state': amigoState, role: 'img', 'aria-label': 'AMIGO',
    style: `--av-aspect: ${avatarCfg.aspect || 1}` },
    Object.entries(avatarCfg.clips || {}).map(([clip, url]) => {
      const v = h('video', { 'data-clip': clip, src: url, preload: clip === 'idle' || clip === 'talking' ? 'auto' : 'metadata', 'aria-hidden': 'true' });
      v.muted = true; v.loop = true; v.playsInline = true; v.setAttribute('playsinline', ''); v.setAttribute('muted', '');
      v.addEventListener('loadeddata', () => { if (v.classList.contains('on')) { const p = v.play(); if (p && p.catch) p.catch(() => {}); } });
      return v;
    }));
  paintVideoAvatar(box);
  return box;
}
const ORB_STATE = { listening: 'listening', thinking: 'thinking', speaking: 'talking' };
function mascotEl(cls) {
  if (avatarCfg.mode === 'video' && avatarCfg.clips?.idle) return videoAvatar(cls);
  if (avatarCfg.mode === 'orb' && cls === 'avatar-big') {
    const o = createOrb({ colors: ['#0F3A66', '#6FA8DC'], cls: `amigo-orb ${cls}` });
    if (o) { o.orb.setState(ORB_STATE[amigoState] || null); return o; }
  }
  const m = svgFrom(MASCOT); m.setAttribute('class', `amigo ${cls}`); m.setAttribute('data-state', amigoState); return m;
}
const endsWithQuestion = (txt) => /[?？]\s*$/.test((txt || '').trim().split('\n').filter((x) => x.trim()).pop() || '');

// ================================================================== views
const view = $('view');
function setTab(name) {
  tab = name;
  const active = name === 'voice' ? 'home' : name === 'discover' ? 'rights' : name;
  for (const b of $('tabbar').querySelectorAll('.tab')) if (b.dataset.tab === active) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
  $('composer').hidden = true;                  // voice only: no text input
  $('tabbar').hidden = name === 'voice';
  paintVoicebar();
  if (name === 'discover' && !discoverState) name = tab = 'rights';
  if (name === 'chat' || name === 'history' || name === 'saved') name = tab = 'voice';   // text views are retired
  ({ home: renderHome, voice: renderVoice, rights: renderRights, settings: renderSettings, discover: renderDiscover, welcome: renderWelcomeLangs })[name]();
  view.scrollTop = name === 'chat' ? view.scrollHeight : 0;
}

function renderTabbar() {
  const items = [['home', 'home'], ['rights', 'layers'], ['settings', 'gear']];
  $('tabbar').replaceChildren(...items.map(([k, ic]) => h('button', { type: 'button', class: 'tab', 'data-tab': k,
    'aria-current': (tab === k || (k === 'home' && tab === 'chat')) ? 'page' : null, onclick: () => setTab(k) }, icon(ic, 24), h('span', {}, t().tabs[k]))));
  $('tabbar').setAttribute('aria-label', t().tabs.home);
}

function renderHome() {
  const tt = t();
  const scene = svgFrom(SCENE); scene.setAttribute('class', 'scene');
  const logo = h('img', { class: 'logo-img', src: '/static/logo.png', alt: 'AMIGO NETANYA', hidden: true });
  const wordmark = h('div', { class: 'wordmark', 'aria-label': 'AMIGO NETANYA' }, h('span', {}, 'AMIGO'), h('i', { 'aria-hidden': 'true' }), h('span', {}, 'NETANYA'));
  logo.addEventListener('load', () => { logo.hidden = false; wordmark.hidden = true; });
  logo.addEventListener('error', () => logo.remove());
  const langs = h('div', { class: 'langs', role: 'group', 'aria-label': tt.language }, LANG_ORDER.map((code) =>
    h('button', { type: 'button', class: 'lang-pill', lang: code, 'aria-pressed': String(code === lang), onclick: () => applyLang(code) }, T[code].name)));
  const hero = h('section', { class: 'hero' }, scene,
    h('div', { class: 'hero-top' }, h('div', { class: 'brand' }, logo, wordmark, h('div', { class: 'tagline', dir: 'auto' }, tt.tagline))),
    h('div', { class: 'hero-body' }, mascotEl('mascot'),
      h('div', { class: 'bubble-hero', dir: 'auto' }, h('h1', {}, tt.greet), h('p', {}, tt.greetSub))));
  const bigMic = canListen()
    ? h('div', { class: 'talk' },
        h('button', { type: 'button', class: 'big-mic', 'aria-label': tt.tapToTalk, onclick: () => { player.unlock(); newConversation(); lastAnswer = ''; openVoice(); } }, icon('mic', 40), h('span', { class: 'ring' })),
        h('div', { class: 'talk-label' }, tt.tapToTalk),
        waveEl())
    : null;
  const discover = h('button', { type: 'button', class: 'discover', onclick: () => startDiscover() },
    h('span', { class: 'd-ico' }, icon('sparkle', 26)), h('span', { class: 'd-text' }, h('strong', {}, tt.discover), h('small', {}, tt.discoverSub)), icon('chevron', 20, 'chev'));
  const cards = h('div', { class: 'cards' }, (cfg.categories || []).map((c) => {
    const label = c.labels?.[lang] || c.labels?.en || c.labels?.he || c.id;
    const prompt = c.prompts?.[lang] || c.prompts?.en || c.prompts?.he || label;
    return h('button', { type: 'button', class: `card c-${c.color}`, onclick: () => { player.unlock(); newConversation(); openVoice(); ask(prompt, { label }); } },
      h('span', { class: 'ico' }, icon(c.icon, 28)), h('span', { class: 'label', dir: 'auto' }, label));
  }));
  const resume = conv?.messages?.length ? h('button', { type: 'button', class: 'resume', onclick: () => openChat() },
    icon('chat', 18), h('span', { dir: 'auto' }, conv.title.slice(0, 60)), icon('chevron', 16, 'flip')) : null;
  view.replaceChildren(hero, langs, bigMic || '', discover, resume || '', h('h3', { class: 'section-title' }, tt.categoriesTitle), cards);
  $('composer').hidden = true;
}

// ================================================================== the avatar (voice conversation)
function openVoice() {
  if (!conv) newConversation(); tab = 'voice'; setTab('voice');
  paused = false;
  if (handsFree && canListen()) setTimeout(() => { if (tab === 'voice' && !busy && !player.busy && !mic.recording) listen(); }, 300);
}
let lastAnswer = '';
function paintTalk() {
  const b = document.getElementById('talk'); if (!b) return;
  const tt = t();
  const rec = mic.recording, speaking = player.busy;
  b.classList.toggle('on', rec); b.classList.toggle('speaking', speaking && !rec);
  b.replaceChildren(icon(rec || speaking ? 'stopSq' : 'mic', 38), h('span', { class: 'ring' }));
  b.setAttribute('aria-label', rec ? tt.micStop : speaking ? tt.stopSpeaking : tt.tapToTalk);
  const l = document.getElementById('talk-label'); if (l) l.textContent = rec ? tt.micStop : speaking ? tt.stopSpeaking : busy ? tt.states.thinking : tt.tapToTalk;
  const r = document.getElementById('replay'); if (r) r.hidden = !lastAnswer || rec || speaking || busy;
}
// language icons (a row along the bottom of the welcome and talking screens)
// a flag tapped by the resident = the answer language from now on (this visit); speech detection no longer switches it
let langLocked = (() => { try { return sessionStorage.getItem('amigo.langLocked') === '1'; } catch { return false; } })();
function lockLang() { langLocked = true; try { sessionStorage.setItem('amigo.langLocked', '1'); } catch { /* */ } }
// round flags as inline SVG (flag emoji are not drawn on Windows); the language name is written under each one
const FLAG_SVG = {
  he: '<rect width="30" height="30" fill="#fff"/><rect y="4" width="30" height="3.4" fill="#0038B8"/><rect y="22.6" width="30" height="3.4" fill="#0038B8"/><path d="M15 9.6l4.7 8.1h-9.4zM15 20.4l-4.7-8.1h9.4z" fill="none" stroke="#0038B8" stroke-width="1.3"/>',
  en: '<rect width="30" height="30" fill="#012169"/><path d="M0 0L30 30M30 0L0 30" stroke="#fff" stroke-width="6"/><path d="M0 0L30 30M30 0L0 30" stroke="#C8102E" stroke-width="2"/><path d="M15 0v30M0 15h30" stroke="#fff" stroke-width="10"/><path d="M15 0v30M0 15h30" stroke="#C8102E" stroke-width="6"/>',
  ru: '<rect width="30" height="10" fill="#fff"/><rect y="10" width="30" height="10" fill="#0039A6"/><rect y="20" width="30" height="10" fill="#D52B1E"/>',
  fr: '<rect width="10" height="30" fill="#002395"/><rect x="10" width="10" height="30" fill="#fff"/><rect x="20" width="10" height="30" fill="#ED2939"/>',
  es: '<rect width="30" height="30" fill="#AA151B"/><rect y="7.5" width="30" height="15" fill="#F1BF00"/>',
  am: '<rect width="30" height="10" fill="#078930"/><rect y="10" width="30" height="10" fill="#FCDD09"/><rect y="20" width="30" height="10" fill="#DA121A"/><circle cx="15" cy="15" r="6" fill="#0F47AF"/><path d="M15 10.4l1.1 3.4h3.5l-2.8 2.1 1.1 3.4-2.9-2.1-2.9 2.1 1.1-3.4-2.8-2.1h3.5z" fill="none" stroke="#FCDD09" stroke-width=".9"/>',
};
const flagEl = (code) => svgFrom(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 30 30" aria-hidden="true">${FLAG_SVG[code]}</svg>`);
function langIcons(cls, onPick) {
  return h('nav', { class: `lang-icons ${cls}`, 'aria-label': T[lang].language || 'Language' }, LANG_ORDER.map((code) =>
    h('button', { type: 'button', class: 'wl-lang-ico', lang: code, dir: T[code].dir, title: T[code].name, 'aria-label': T[code].name,
      'aria-pressed': String(code === lang), onclick: () => onPick(code) },
      h('b', {}, flagEl(code)), h('span', {}, T[code].name))));
}

function renderVoice() {
  const tt = t();
  const talk = h('button', { type: 'button', class: 'talk-btn', id: 'talk', disabled: canListen() ? null : true });
  talk.addEventListener('click', () => {
    player.unlock();
    if (player.busy) { player.stop(); setAmigo(lastClarify ? 'clarify' : 'completed'); paintTalk(); return; }
    if (mic.recording) { paused = true; mic.finish(); mic.close(); setStatus(t().tapToTalk); setAmigo('welcoming'); paintTalk(); return; }
    paused = false; idleCycles = 0;
    if (!busy) listen();
  });
  const replay = h('button', { type: 'button', class: 'replay', id: 'replay', hidden: true, 'aria-label': tt.replay, title: tt.replay,
    onclick: () => { player.unlock(); player.stop(); speakText(lastAnswer); paintTalk(); } }, icon('replay', 22));
  const more = h('button', { type: 'button', class: 'hbtn', 'aria-label': tt.newChat, title: tt.newChat,
    onclick: () => { player.stop(); mic.finish(); newConversation(); lastAnswer = ''; caption(''); setStatus(t().anyLang); setAmigo('welcoming'); paintTalk(); } }, icon('plus', 20));
  view.replaceChildren(
    h('header', { class: 'page-head voice-head' },
      h('span', { class: 'hbtn-space', 'aria-hidden': 'true' }),
      h('h2', {}, 'AMIGO NETANYA', h('span', { class: 'sub' }, T[lang].name)), more),
    h('section', { class: 'stage' },
      mascotEl('avatar-big'),
      h('div', { class: 'stage-state' }, waveEl(), h('span', { class: 'amigo-status', 'aria-live': 'polite' }, tt.states[amigoState])),
      h('p', { class: 'caption', id: 'caption', dir: 'auto', 'aria-live': 'polite' }),
      h('div', { class: 'vnote', id: 'vnote', 'aria-live': 'polite' }, conv && conv.messages.length ? '' : tt.anyLang),
      h('div', { class: 'voice-extra', id: 'voice-extra' }),
      h('div', { class: 'talk-row' }, h('span', { class: 'spacer' }), talk, replay),
      canSpeak() ? null : h('p', { class: 'note center' }, tt.noVoice)),
    langIcons('voice-langbar', (code) => {
      // choosing a language is also the tap that turns the microphone on: Amigo starts listening right away
      lockLang();
      player.unlock(); player.stop(); try { mic.finish(); } catch { /* */ }
      if (code !== lang) { switchTo(code); renderVoice(); }
      paused = false; idleCycles = 0; handsFree = canListen();
      setAmigo('welcoming'); setStatus('');
      const go = () => { if (tab !== 'voice' || busy || player.busy) return; if (mic.recording) { setTimeout(go, 80); return; } listen(); };
      go();
    }));
  paintTalk();
}

// ================================================================== discover my rights (guided, no identifying details)
let discoverState = null;
function startDiscover() { discoverState = { i: 0, answers: [] }; tab = 'discover'; renderDiscover(); }
function renderDiscover() {
  const tt = t(); const qs = tt.questions; const st = discoverState;
  $('composer').hidden = true; $('tabbar').hidden = false;
  const q = qs[st.i];
  const chosen = new Set(st.answers[st.i] || []);
  const opts = h('div', { class: 'opts' }, q.o.map((o, k) => {
    const b = h('button', { type: 'button', class: 'opt', 'aria-pressed': String(chosen.has(k)), dir: 'auto' }, o);
    b.addEventListener('click', () => {
      if (q.multi) { chosen.has(k) ? chosen.delete(k) : chosen.add(k); if (k === q.o.length - 1) { chosen.clear(); chosen.add(k); } else chosen.delete(q.o.length - 1); }
      else { chosen.clear(); chosen.add(k); }
      st.answers[st.i] = [...chosen];
      if (!q.multi) { go(1); return; }
      renderDiscover();
    });
    return b;
  }));
  const go = (d) => { st.i += d; if (st.i >= qs.length) finishDiscover(); else renderDiscover(); };
  const pct = Math.round((st.i / qs.length) * 100);
  view.replaceChildren(
    h('header', { class: 'page-head' }, h('button', { type: 'button', class: 'hbtn', 'aria-label': tt.tabs.home, onclick: () => setTab('home') }, icon('home', 20)),
      h('h2', {}, tt.discover, h('span', { class: 'sub' }, tt.step(st.i + 1, qs.length)))),
    h('div', { class: 'discover-wrap' },
      h('div', { class: 'progress', role: 'progressbar', 'aria-valuenow': String(pct), 'aria-valuemin': '0', 'aria-valuemax': '100' }, h('span', { style: `width:${pct}%` })),
      h('div', { class: 'q-row' }, mascotEl('q-amigo'), h('h3', { class: 'q', dir: 'auto' }, q.q)),
      q.multi ? h('p', { class: 'note' }, tt.multi) : null,
      opts,
      h('div', { class: 'q-nav' },
        st.i > 0 ? h('button', { type: 'button', class: 'btn-line', onclick: () => go(-1) }, tt.back) : h('span'),
        h('button', { type: 'button', class: 'btn-line', onclick: () => go(1) }, tt.skip),
        q.multi || st.i === qs.length - 1 ? h('button', { type: 'button', class: 'btn-primary', onclick: () => go(1) }, st.i === qs.length - 1 ? tt.finish : tt.next) : null)));
  setAmigo('clarify');
}
function finishDiscover() {
  const tt = t(); const qs = tt.questions; const st = discoverState;
  const parts = qs.map((q, i) => (st.answers[i] || []).map((k) => q.o[k]).join(', ')).filter(Boolean);
  discoverState = null;
  newConversation();
  openVoice();
  player.unlock();
  ask(tt.discoverAsk(parts.join('; ') || '—'), { label: tt.discover, discover: true });
}

// ================================================================== rights plan (local, with progress)
const PLAN_KEY = 'amigo.plan';
const plan = () => store.get(PLAN_KEY, []);
function planItemsFrom(m) {
  // list lines ("- name: next step"), or lines the model started with a generic word ("Right: name – next step")
  const generic = /^(?:זכות|right|droit|derecho|право|መብት)\s*[:：፦]\s*/i;
  const out = [];
  for (const raw of (m.content || '').split('\n')) {
    let line = raw.trim();
    const listed = /^(?:[-*•]|\d+[.)])\s+/.test(line);
    line = line.replace(/^(?:[-*•]|\d+[.)])\s+/, '');
    const gen = generic.test(line.replace(/\*\*/g, ''));
    if (!listed && !gen) continue;
    const clean = line.replace(/\*\*/g, '').replace(generic, '').replace(/\(?\[\d+(?:\],?\s*\[\d+)*(?:,\s*\d+)*\]\)?/g, '').trim();
    const m2 = clean.match(/^(.{3,90}?)\s*(?:[:：፦]|\s[–—-]\s)\s*(.+)$/);
    if (clean.length < 3) continue;
    const tidy = (x) => x.replace(/⚠️?/gu, '').replace(/(^|\s)\*+(?=\s|$)/g, ' ').replace(/\s{2,}/g, ' ').trim();
    out.push({ title: tidy(m2 ? m2[1] : clean).slice(0, 120), step: m2 ? tidy(m2[2]).slice(0, 300) : '' });
  }
  return out.slice(0, 15);
}
function planButton(items, m) {
  const tt = t();
  const b = h('button', { type: 'button', class: 'btn-primary plan-add' }, icon('plus', 16), tt.addPlan);
  b.addEventListener('click', () => {
    const cur = plan(); const have = new Set(cur.map((x) => x.title));
    for (const it of items) if (!have.has(it.title)) cur.push({ id: uid(), ...it, status: 'todo', lang, sources: (m.sources || []).slice(0, 3), at: Date.now() });
    store.set(PLAN_KEY, cur); b.disabled = true; b.replaceChildren(icon('check', 16), tt.addedPlan); toast(tt.addedPlan);
  });
  return b;
}
function planSection() {
  const tt = t(); const items = plan();
  const done = items.filter((x) => x.status === 'done').length;
  const wrap = h('section', { class: 'plan' }, h('div', { class: 'plan-head' }, h('h3', {}, tt.planTitle),
    items.length ? h('span', { class: 'plan-count' }, tt.progress(done, items.length)) : null));
  if (items.length) wrap.append(h('div', { class: 'progress' }, h('span', { style: `width:${Math.round(done / items.length * 100)}%` })));
  if (!items.length) wrap.append(h('p', { class: 'note' }, tt.planEmpty));
  const order = ['todo', 'doing', 'done'];
  for (const it of items) {
    const st = h('button', { type: 'button', class: `status s-${it.status}` }, tt.status[it.status]);
    st.addEventListener('click', () => { const all = plan(); const x = all.find((y) => y.id === it.id); x.status = order[(order.indexOf(x.status) + 1) % 3]; store.set(PLAN_KEY, all); renderRights(); });
    wrap.append(h('div', { class: `item plan-item ${it.status === 'done' ? 'is-done' : ''}` },
      h('div', { class: 'grow' }, h('div', { class: 't', dir: 'auto' }, it.title), it.step ? h('div', { class: 'm', dir: 'auto' }, it.step) : null),
      st,
      h('button', { type: 'button', class: 'icon-only', 'aria-label': tt.ask, title: tt.ask, onclick: () => { newConversation(); ask(tt.askAbout(it.title)); } }, icon('chat', 18)),
      h('button', { type: 'button', class: 'icon-only del', 'aria-label': tt.del, onclick: () => { store.set(PLAN_KEY, plan().filter((y) => y.id !== it.id)); renderRights(); } }, icon('trash', 18))));
  }
  wrap.append(h('button', { type: 'button', class: 'discover small', onclick: () => startDiscover() },
    h('span', { class: 'd-ico' }, icon('sparkle', 20)), h('span', { class: 'd-text' }, h('strong', {}, tt.discover)), icon('chevron', 18, 'chev')));
  return wrap;
}
function openChat() { openVoice(); }
function newConversation() { player.stop(); usedWaiting = false; lastAnswer = ''; lastClarify = false; conv = { id: uid(), title: '', lang, updated: Date.now(), messages: [] }; store.set('amigo.current', conv.id); }

function chatHeader() {
  const tt = t();
  const btn = (ic, label, onclick, pressed, id) => h('button', { type: 'button', class: 'hbtn', id, 'aria-label': label, title: label,
    'aria-pressed': pressed == null ? null : String(pressed), onclick }, icon(ic, 20));
  const stop = h('button', { type: 'button', class: 'stop-pill', id: 'stop-speaking', hidden: amigoState !== 'speaking',
    onclick: () => { player.stop(); setAmigo(lastClarify ? 'clarify' : 'completed'); } }, icon('stopSq', 14), tt.stopSpeaking);
  return h('header', { class: 'page-head chat-head' },
    btn('home', tt.tabs.home, () => setTab('home')),
    mascotEl('mini'),
    h('div', { class: 'who' }, h('h2', {}, tt.chatTitle), h('div', { class: 'state-line' }, waveEl(), h('span', { class: 'amigo-status', 'aria-live': 'polite' }, tt.states[amigoState]))),
    stop,
    canSpeak() ? btn('speaker', tt.voice, () => { player.unlock(); setVoice(!voiceOn); }, voiceOn, 'hv') : null,
    canListen() ? btn('mic', tt.hands, () => { player.unlock(); setHands(!handsFree); }, handsFree, 'hh') : null,
    btn('plus', tt.newChat, () => { newConversation(); setTab('home'); }));
}
let threadEl = null;
function renderChat() {
  threadEl = h('div', { class: 'thread', 'aria-live': 'polite' });
  const msgs = conv?.messages || [];
  for (let i = 0; i < msgs.length; i++) {
    const m = msgs[i];
    if (m.role === 'user') renderUser(m, threadEl);
    else { const { bub, col } = botShell(threadEl); fillBot(bub, col, m, msgs[i - 1]?.content); }
  }
  view.replaceChildren(chatHeader(), threadEl);
}

function pageHead(title, sub, extra) {
  return h('header', { class: 'page-head' }, h('h2', {}, title, sub ? h('span', { class: 'sub' }, sub) : null), extra || null);
}
function empty(ic, text) { return h('div', { class: 'empty' }, icon(ic, 48), h('p', {}, text)); }

function renderHistory() {
  const tt = t(); const all = conversations();
  const list = h('div', { class: 'list' });
  if (!all.length) list.append(empty('chat', tt.historyEmpty));
  for (const c of all) {
    list.append(h('div', { class: 'item' },
      h('button', { type: 'button', class: 'open', onclick: () => { conv = c; store.set('amigo.current', c.id); if (c.lang && c.lang !== lang) applyLang(c.lang, true); openChat(); } },
        h('div', { class: 't', dir: 'auto' }, c.title || '…'), h('div', { class: 'm' }, `${fmtDate(c.updated)} · ${T[c.lang]?.name || ''} · ${Math.ceil(c.messages.length / 2)}`)),
      h('button', { type: 'button', class: 'icon-only del', 'aria-label': tt.del, onclick: () => { store.set('amigo.conversations', conversations().filter((x) => x.id !== c.id)); if (conv?.id === c.id) conv = null; renderHistory(); } }, icon('trash', 18))));
  }
  const clear = all.length ? h('button', { type: 'button', class: 'head-btn', onclick: () => { store.del('amigo.conversations'); conv = null; renderHistory(); toast(tt.cleared); } }, icon('trash', 16), tt.clearAll) : null;
  view.replaceChildren(pageHead(tt.historyTitle, tt.localNote, clear), list);
}

let rightsCache = null;
async function renderRights() {
  const tt = t();
  const list = h('div', { class: 'list' }, h('div', { class: 'typing' }, h('span'), h('span'), h('span')));
  const search = h('input', { class: 'search', type: 'search', placeholder: tt.rightsSearch, 'aria-label': tt.rightsSearch, dir: 'auto' });
  view.replaceChildren(pageHead(tt.rightsTitle, tt.rightsSub), planSection(), h('h3', { class: 'section-title' }, tt.browse), h('div', { class: 'list' }, search), list);
  try { rightsCache = rightsCache || await (await fetch('/api/public/rights')).json(); } catch { rightsCache = { groups: [] }; }
  const paint = () => {
    const q = search.value.trim().toLowerCase();
    list.replaceChildren();
    let n = 0;
    for (const g of rightsCache.groups || []) {
      const items = g.items.filter((i) => !q || i.title.toLowerCase().includes(q));
      if (!items.length) continue;
      list.append(h('div', { class: 'group-title' }, icon('shield', 16), h('span', { dir: 'auto' }, g.source), h('span', { class: 'lvl' }, `${tt.level} ${g.authority_level}`)));
      for (const it of items.slice(0, 60)) {
        n++;
        const url = safeUrl(it.url);
        list.append(h('div', { class: 'item' },
          h('button', { type: 'button', class: 'open', onclick: () => { player.unlock(); newConversation(); ask(tt.askAbout(it.title)); } },
            h('div', { class: 't', dir: 'auto' }, it.title)),
          url ? h('a', { class: 'icon-only', href: url, target: '_blank', rel: 'noopener noreferrer', 'aria-label': tt.sources }, icon('external', 18)) : null));
      }
    }
    if (!n) list.append(empty('layers', tt.rightsEmpty));
  };
  search.addEventListener('input', paint);
  paint();
}

function renderSaved() {
  const tt = t(); const all = savedAnswers();
  const list = h('div', { class: 'list' });
  if (!all.length) list.append(empty('bookmark', tt.savedEmpty));
  for (const s of all) {
    const body = h('div', { class: 'saved-body bub', hidden: true }, formatAnswer(s.answer), sourcesBlock(s.sources, false) || '');
    list.append(h('div', { class: 'item', style: 'flex-direction:column;align-items:stretch' },
      h('div', { style: 'display:flex;gap:12px;align-items:center' },
        h('button', { type: 'button', class: 'open', onclick: () => { body.hidden = !body.hidden; } },
          h('div', { class: 't', dir: 'auto' }, s.q || s.answer.slice(0, 80)), h('div', { class: 'm' }, fmtDate(s.at))),
        canSpeak() ? h('button', { type: 'button', class: 'icon-only', 'aria-label': tt.play, onclick: () => { player.unlock(); player.stop(); speakText(s.answer); } }, icon('speaker', 18)) : null,
        h('button', { type: 'button', class: 'icon-only del', 'aria-label': tt.del, onclick: () => { store.set('amigo.saved', savedAnswers().filter((x) => x.id !== s.id)); renderSaved(); } }, icon('trash', 18))),
      body));
  }
  view.replaceChildren(pageHead(tt.savedTitle, tt.localNote), list);
}

function renderSettings() {
  const tt = t();
  const sw = (on, label, sub, fn, disabled) => {
    const b = h('button', { type: 'button', class: 'switch', role: 'switch', 'aria-checked': String(!!on), 'aria-label': label, disabled: disabled || null });
    b.addEventListener('click', () => { fn(b.getAttribute('aria-checked') !== 'true'); renderSettings(); });
    return h('div', { class: 'setting' }, h('div', {}, h('div', { class: 't' }, label), sub ? h('div', { class: 'm' }, sub) : null), b);
  };
  const langs = h('div', { class: 'langs', style: 'justify-content:flex-start;padding:0' }, LANG_ORDER.map((code) =>
    h('button', { type: 'button', class: 'lang-pill', lang: code, 'aria-pressed': String(code === lang), onclick: () => { applyLang(code); renderSettings(); } },
      code === lang ? icon('check', 16) : null, T[code].name)));
  view.replaceChildren(pageHead(tt.settingsTitle), h('div', { class: 'list' },
    h('div', { class: 'setting', style: 'flex-direction:column;align-items:stretch' }, h('div', { class: 't' }, tt.language), langs),
    canListen() ? sw(handsFree, tt.keepListening, tt.handsSub, (on) => { handsFree = on; settings.keep = on; store.set('amigo.settings', settings); }) : null,
    sw(settings.large, tt.largeText, null, (on) => { settings.large = on; store.set('amigo.settings', settings); document.documentElement.dataset.size = on ? 'large' : ''; }),
    h('div', { class: 'setting' }, h('div', {}, h('div', { class: 't' }, tt.clearData), h('div', { class: 'm' }, tt.localNote)),
      h('button', { type: 'button', class: 'btn-line danger', onclick: () => { store.del('amigo.conversations'); store.del('amigo.saved'); store.del('amigo.current'); conv = null; toast(tt.cleared); } }, tt.del)),
    welcomeCfg?.enabled ? h('div', { class: 'setting' }, h('div', {}, h('div', { class: 't' }, tw().again)),
      h('button', { type: 'button', class: 'btn-line', onclick: () => renderWelcomeLangs() }, icon('play', 16), ' ', tw().replay)) : null,
    h('p', { class: 'note' }, tt.privacy), h('p', { class: 'note' }, tt.about)));
}

// ================================================================== the mayor's welcome (first visit)
const TW = {
  he: { listen: 'הקשיבו לברכה', spokenHe: '', animated: 'תמונה מונפשת בבינה מלאכותית, בהסכמת ראש העיר', hello: 'ברוכים הבאים', choose: 'בחרו שפה', synthetic: 'הוקרא בקול סינתטי — לא קולו של ראש העיר', clone: 'קולו של ראש העיר, שנוצר בבינה מלאכותית בהסכמתו', translated: 'תורגם בבינה מלאכותית', replay: 'השמעה חוזרת', mute: 'השתקה', unmute: 'ביטול השתקה', skip: 'דילוג', go: 'מדברים עם אמיגו נתניה', again: 'ברכת ראש העיר', tap: 'הקישו להשמעה', credit: 'צילום' },
  en: { listen: 'Play the welcome', spokenHe: 'The mayor speaks Hebrew · subtitles in English', animated: "AI-animated photo, with the mayor's consent", hello: 'Welcome', choose: 'Choose your language', synthetic: "Read by a synthetic voice — not the mayor's own voice", clone: "The mayor's voice, generated by AI with his consent", translated: 'Translated with AI', replay: 'Replay', mute: 'Mute', unmute: 'Unmute', skip: 'Skip', go: 'Talk to Amigo Netanya', again: "The mayor's welcome", tap: 'Tap to play', credit: 'Photo' },
  fr: { listen: 'Écouter le message', spokenHe: 'Le maire parle hébreu · sous-titres en français', animated: "Photo animée par IA, avec l'accord du maire", hello: 'Bienvenue', choose: 'Choisissez votre langue', synthetic: 'Lu par une voix de synthèse — pas la voix du maire', clone: "La voix du maire, générée par IA avec son accord", translated: "Traduit par l'IA", replay: 'Réécouter', mute: 'Couper le son', unmute: 'Activer le son', skip: 'Passer', go: 'Parler avec Amigo Netanya', again: 'Le mot du maire', tap: 'Touchez pour écouter', credit: 'Photo' },
  es: { listen: 'Escuchar la bienvenida', spokenHe: 'El alcalde habla en hebreo · subtítulos en español', animated: 'Foto animada con IA, con el consentimiento del alcalde', hello: 'Bienvenidos', choose: 'Elija su idioma', synthetic: 'Leído por una voz sintética — no es la voz del alcalde', clone: 'La voz del alcalde, generada por IA con su consentimiento', translated: 'Traducido con IA', replay: 'Repetir', mute: 'Silenciar', unmute: 'Activar sonido', skip: 'Saltar', go: 'Hablar con Amigo Netanya', again: 'La bienvenida del alcalde', tap: 'Toque para escuchar', credit: 'Foto' },
  ru: { listen: 'Прослушать приветствие', spokenHe: 'Мэр говорит на иврите · субтитры на русском', animated: 'Фото, анимированное ИИ, с согласия мэра', hello: 'Добро пожаловать', choose: 'Выберите язык', synthetic: 'Озвучено синтетическим голосом — это не голос мэра', clone: 'Голос мэра, созданный ИИ с его согласия', translated: 'Переведено с помощью ИИ', replay: 'Повторить', mute: 'Без звука', unmute: 'Включить звук', skip: 'Пропустить', go: 'Поговорить с Амиго Нетания', again: 'Приветствие мэра', tap: 'Нажмите, чтобы прослушать', credit: 'Фото' },
  am: { listen: 'መልእክቱን ያዳምጡ', spokenHe: 'ከንቲባው በዕብራይስጥ ይናገራሉ · ንዑስ ጽሑፍ በአማርኛ', animated: 'በከንቲባው ፈቃድ በሰው ሰራሽ አስተውሎት የተንቀሳቀሰ ፎቶ', hello: 'እንኳን ደህና መጡ', choose: 'ቋንቋ ይምረጡ', synthetic: 'በሰው ሰራሽ ድምፅ የተነበበ — የከንቲባው ድምፅ አይደለም', clone: 'በፈቃዳቸው በሰው ሰራሽ አስተውሎት የተፈጠረ የከንቲባው ድምፅ', translated: 'በሰው ሰራሽ አስተውሎት የተተረጎመ', replay: 'እንደገና', mute: 'ድምፅ አጥፋ', unmute: 'ድምፅ አብራ', skip: 'ዝለል', go: 'ከአሚጎ ናታንያ ጋር ይነጋገሩ', again: 'የከንቲባው መልእክት', tap: 'ለማዳመጥ ይንኩ', credit: 'ፎቶ' },
};
let welcomeCfg = null;
const tw = () => TW[lang] || TW.en;

function renderWelcomeLangs() {
  tab = 'welcome';
  $('tabbar').hidden = true; $('composer').hidden = true;
  const avail = new Set(welcomeCfg?.languages || []);
  const tiles = LANG_ORDER.map((code, i) => h('button', { type: 'button', class: `wl-tile wl-${i}`, lang: code, dir: T[code].dir,
    onclick: () => { applyLang(code, true); if (avail.has(code)) renderWelcomeMessage(); else finishWelcome(); } },
    h('span', { class: 'wl-hello' }, TW[code].hello), h('span', { class: 'wl-name' }, T[code].name)));
  const hellos = h('div', { class: 'wl-hellos', 'aria-hidden': 'true' }, LANG_ORDER.map((c) => h('span', { lang: c }, TW[c].hello)));
  view.replaceChildren(h('section', { class: 'welcome wl-langs' }, hellos,
    h('div', { class: 'wl-brand' }, mascotEl('wl-mascot'), h('div', { class: 'wordmark' }, h('span', {}, 'AMIGO'), h('i', { 'aria-hidden': 'true' }), h('span', {}, 'NETANYA'))),
    h('h1', { class: 'wl-choose' }, LANG_ORDER.map((c) => h('span', { lang: c, dir: T[c].dir }, TW[c].choose))),
    h('div', { class: 'wl-grid', role: 'group' }, tiles)));
}

async function renderWelcomeMessage({ autoplay = true } = {}) {
  player.stop();
  tab = 'welcome'; $('tabbar').hidden = true; $('composer').hidden = true;
  const avail = welcomeCfg?.languages || [];
  if (avail.length && !avail.includes(lang)) applyLang(avail.includes('he') ? 'he' : avail[0], true);
  const w = tw();
  let msg;
  try { msg = await fetch(`/api/public/welcome/${lang}`).then((r) => (r.ok ? r.json() : null)); } catch { msg = null; }
  if (!msg) { finishWelcome(); return; }
  const talking = !!msg.video;
  const audio = talking ? h('video', { class: 'wl-video', playsinline: true, preload: 'auto', 'aria-label': msg.title }) : new Audio();
  audio.preload = 'auto'; audio.setAttribute('playsinline', '');
  audio.src = talking ? msg.video : (audioFmt === 'ogg' ? msg.audio.ogg : msg.audio.mp3);
  const line = h('p', { class: 'wl-line', dir: 'auto', 'aria-live': 'polite' }, msg.cues?.[0]?.text || '');
  const bar = h('div', { class: 'wl-bar' }, h('i'));
  const portrait = talking
    ? h('div', { class: 'wl-portrait talking' }, audio, h('span', { class: 'wl-ring' }), h('span', { class: 'wl-ring r2' }))
    : welcomeCfg?.photo
    ? h('div', { class: 'wl-portrait' }, h('img', { src: welcomeCfg.photo, alt: msg.title }), h('span', { class: 'wl-ring' }), h('span', { class: 'wl-ring r2' }))
    : h('div', { class: 'wl-portrait no-photo' }, mascotEl('wl-mascot-big'));
  const labels = h('div', { class: 'wl-labels' },
    msg.kind === 'synthetic' ? h('span', { class: 'wl-label' }, '🤖 ', w.synthetic) : msg.kind === 'mayor_clone' ? h('span', { class: 'wl-label' }, '🤖 ', w.clone) : null,
    msg.spoken && msg.spoken !== lang && w.spokenHe ? h('span', { class: 'wl-label' }, '🗣️ ', w.spokenHe) : null,
    talking ? h('span', { class: 'wl-label' }, '🎬 ', w.animated) : null,
    msg.ai_translated ? h('span', { class: 'wl-label' }, '🌐 ', w.translated) : null);
  const playBtn = h('button', { type: 'button', class: 'wl-ctl', 'aria-label': w.replay, title: w.replay }, icon('replay', 22));
  const muteBtn = h('button', { type: 'button', class: 'wl-ctl', 'aria-label': w.mute, title: w.mute, 'aria-pressed': 'false' }, icon('speaker', 22));
  // language icons along the bottom: one tap replays the welcome in that language (or goes on to Amigo Netanya)
  const langBar = langIcons('wl-langbar', (code) => { lockLang(); audio.pause(); applyLang(code, true); if (avail.includes(code)) renderWelcomeMessage(); else finishWelcome(); });
  // a festive layer behind everything: drifting confetti, balloons and sparkles (decoration only)
  const CONF = ['#FFC107', '#FF6584', '#22C55E', '#00E5FF', '#FFFFFF', '#F97316', '#A78BFA'];
  const party = h('div', { class: 'wl-party', 'aria-hidden': 'true' },
    ...Array.from({ length: 22 }, (_, i) => h('i', { class: `cf cf${i % 3}`, style: `left:${(i * 37) % 100}%;background:${CONF[i % CONF.length]};animation-delay:${-((i * 1.7) % 9).toFixed(1)}s;animation-duration:${7 + (i % 5)}s` })),
    ...['🎈', '🎉', '✨', '🎈', '⭐'].map((e, i) => h('span', { class: `bl bl${i}` }, e)));
  const sec = h('section', { class: 'welcome wl-msg', 'data-playing': 'false' },
    party,
    portrait,
    h('h1', { class: 'wl-title', dir: 'auto' }, msg.title),
    labels, line, bar,
    h('div', { class: 'wl-ctls' }, playBtn, muteBtn),
    welcomeCfg?.photo && welcomeCfg.photo_credit ? h('p', { class: 'wl-credit' }, `${w.credit}: ${welcomeCfg.photo_credit}`) : null,
    langBar);
  view.replaceChildren(sec);
  const cueAt = (t) => (msg.cues || []).find((c) => t >= c.start - 0.05 && t <= c.end + 0.45);
  audio.addEventListener('timeupdate', () => {
    const c = cueAt(audio.currentTime); if (c && line.textContent !== c.text) line.textContent = c.text;
    const d = (isFinite(audio.duration) && audio.duration > 0) ? audio.duration : (msg.duration_s || 1);   // Ogg streams report Infinity
    bar.firstChild.style.width = `${Math.min(100, (audio.currentTime / d) * 100)}%`;
  });
  // the ring around the photo follows the loudness of the voice (no change to the face itself)
  let pulse = 0, glow = 0;
  const env = msg.env || '', fps = msg.fps || 25;
  const ringTick = () => {
    const i = Math.floor((audio.currentTime + 0.04) * fps);
    const raw = !audio.paused && i < env.length ? parseInt(env[i], 16) / 15 : 0;
    glow = raw > glow ? glow * 0.3 + raw * 0.7 : glow * 0.75 + raw * 0.25;
    portrait.style.setProperty('--lvl', glow.toFixed(3));
  };
  if (env) sec.classList.add('voice-ring');
  audio.addEventListener('play', () => { sec.dataset.playing = 'true'; if (env) { clearInterval(pulse); pulse = setInterval(ringTick, 40); } });
  audio.addEventListener('ended', () => { clearInterval(pulse); portrait.style.setProperty('--lvl', '0'); });
  audio.addEventListener('pause', () => { clearInterval(pulse); portrait.style.setProperty('--lvl', '0'); });
  audio.addEventListener('pause', () => { sec.dataset.playing = 'false'; });
  // when the mayor finishes: a short pause (the progress bar fills again), then Amigo Netanya takes over by itself.
  // Any tap on the screen (replay, mute, a flag, home…) cancels the automatic move.
  const AUTO_NEXT_MS = 3500;
  let autoNext = 0;
  const cancelAuto = () => { clearTimeout(autoNext); autoNext = 0; bar.classList.remove('auto'); };
  audio.addEventListener('ended', () => {
    sec.dataset.playing = 'false'; sec.classList.add('done');
    cancelAuto(); bar.style.setProperty('--auto-ms', `${AUTO_NEXT_MS}ms`); void bar.offsetWidth; bar.classList.add('auto');
    autoNext = setTimeout(() => { autoNext = 0; if (tab === 'welcome' && sec.isConnected) finishWelcome(); }, AUTO_NEXT_MS);
  });
  sec.addEventListener('pointerdown', () => { if (autoNext) cancelAuto(); });
  const start = () => { player.unlock(); cancelAuto(); audio.currentTime = 0; sec.classList.remove('done'); audio.play().catch(() => { line.textContent = w.tap; }); };
  playBtn.addEventListener('click', start);
  muteBtn.addEventListener('click', () => {
    audio.muted = !audio.muted; muteBtn.setAttribute('aria-pressed', String(audio.muted));
    muteBtn.replaceChildren(icon(audio.muted ? 'mute' : 'speaker', 22)); muteBtn.setAttribute('aria-label', audio.muted ? w.unmute : w.mute); muteBtn.title = muteBtn.getAttribute('aria-label');
  });
  let started = false;
  audio.addEventListener('play', () => { started = true; }, { once: true });
  portrait.style.cursor = 'pointer';
  portrait.addEventListener('click', () => {
    if (!started) { start(); return; }                         // first tap on the photo: the mayor speaks
    cancelAuto(); audio.pause(); finishWelcome();              // tap again (while he speaks or after): on to Amigo Netanya
  });
  if (autoplay) { start(); return; }   // a language tile tap is the gesture that allows sound
  // landing page: sound may only start after a tap — the play control below the line (shown as ▶ until the first
  // playback, then ↻), or a tap on the photo itself
  playBtn.replaceChildren(icon('play', 22)); playBtn.setAttribute('aria-label', w.listen); playBtn.title = w.listen;
  portrait.classList.add('tap-to-play');
  audio.addEventListener('play', () => {
    playBtn.replaceChildren(icon('replay', 22)); playBtn.setAttribute('aria-label', w.replay); playBtn.title = w.replay;
    portrait.classList.remove('tap-to-play');
  }, { once: true });
}

function finishWelcome() {
  store.set('amigo.welcomed', 1);
  applyLang(lang, true); renderTabbar();
  if (canListen()) { player.unlock(); newConversation(); openVoice(); } else setTab('home');
}

// ================================================================== asking
async function ask(text, { via, label, discover } = {}) {
  const discoverRun = !!discover;
  text = (text || '').trim();
  if (!text || busy) return;
  const tt = t();
  if (!conv) newConversation();
  const voiceUi = true;   // the resident app is voice-only: the avatar answers aloud with a one-line caption
  if (tab !== 'voice') openVoice();
  busy = true; $('send').disabled = true; $('mic').disabled = true;
  player.stop(); unwatch();
  if (!conv.title) conv.title = (label || text).slice(0, 80);
  const history = conv.messages.slice(-12).map(({ role, content }) => ({ role, content: String(content || '').slice(0, 1500) }));
  const userMsg = { role: 'user', content: text, via };
  conv.messages.push(userMsg);
  const speak = true;   // spoken (or captioned, where the language has no voice yet)
  const bub = h('div'), col = h('div');
  caption(`🎤 ${text}`, true);
  document.getElementById('voice-extra')?.replaceChildren();
  setAmigo('thinking'); paintTalk();
  let started = false;
  const waitTimer = speak && !usedWaiting ? setTimeout(() => {
    if (!started) { usedWaiting = true; player.enqueue(async () => `/api/public/voice/waiting?lang=${lang}&fmt=${audioFmt}`); }
  }, 900) : null;
  const result = { role: 'assistant', content: '', sources: [], status: 'error', under_review: false, followups: [] };
  const speaker = speak ? new StreamSpeaker() : null;
  if (speak) watchBargeIn();
  let textNode = null, paintPending = false;
  try {
    const r = await fetch('/api/public/chat/stream', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: text, language: via === 'voice' || history.length ? lang : null, history, mode: voiceUi ? 'voice' : 'chat' }) });
    if (r.status === 429) result.content = tt.slow;
    else if (!r.ok || !r.body) result.content = r.status === 503 ? tt.down : tt.error;
    else {
      const reader = r.body.getReader(); const dec = new TextDecoder(); let buf = '';
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        let i;
        while ((i = buf.indexOf('\n\n')) >= 0) {
          const line = buf.slice(0, i).trim(); buf = buf.slice(i + 2);
          if (!line.startsWith('data:')) continue;
          let ev; try { ev = JSON.parse(line.slice(5)); } catch { continue; }
          if (ev.type === 'sources') {
            result.sources = ev.sources || []; result.under_review = !!ev.under_review;
            if (!langLocked && !history.length && ev.language && T[ev.language] && ev.language !== lang) switchTo(ev.language);
          }
          else if (ev.type === 'delta') {
            started = true;
            result.content += ev.text; speaker?.push(ev.text);
            if (view.scrollHeight - view.scrollTop - view.clientHeight < 160) view.scrollTop = view.scrollHeight;
          } else if (ev.type === 'done') { result.status = ev.status; if (ev.answer) result.content = ev.answer; result.followups = ev.followups || []; }
        }
      }
    }
  } catch { result.content = tt.down; }
  clearTimeout(waitTimer);
  started = true;
  if (discoverRun && result.status === 'answered') {   // the rights found can still go into the plan
    result.discover = true;
    const items = planItemsFrom({ content: result.content.split(/(?<=[.!?።])\s+/).map((x) => `- ${x}`).join('\n') });
    if (items.length) document.getElementById('voice-extra')?.replaceChildren(planButton(items, result));
  }
  lastClarify = result.status === 'answered' && endsWithQuestion(result.content);
  if (!player.busy) setAmigo(result.status === 'answered' || result.status === 'smalltalk' ? (lastClarify ? 'clarify' : 'completed') : 'welcoming');
  if (speaker) {
    if (result.status === 'answered' || result.status === 'smalltalk') { speaker.flush(); lastAnswer = result.content; }
    else if (result.status === 'no_knowledge') { speakText(tt.none); lastAnswer = tt.none; }
    else { const msg = result.status === 'ai_offline' ? tt.down : (result.content || tt.error); speakText(msg); lastAnswer = msg; }
  }
  conv.messages.push(result);
  saveConv();
  busy = false; $('send').disabled = false; $('mic').disabled = false; paintTalk();
  if (!player.busy && handsFree) player.onIdle();
}

// ================================================================== language, composer, boot
function autosize() { const q = $('q'); q.style.height = 'auto'; q.style.height = Math.min(q.scrollHeight, 150) + 'px'; }

function switchTo(code) {
  applyLang(code, true);
  if (conv) conv.lang = code;
  if (tab === 'chat') {                       // re-label the open conversation without losing it
    const head = view.querySelector('.chat-head'); if (head) head.replaceWith(chatHeader());
  }
  toast(`🌐 ${T[code].name}`);
}

function applyLang(code, keepView) {
  const changed = code !== lang;
  lang = T[code] ? code : 'he';
  if (changed && !keepView && conv?.messages?.length && conv.lang !== lang) newConversation();  // answers follow the language
  const tt = t();
  document.documentElement.lang = lang; document.documentElement.dir = tt.dir;
  store.set('amigo.lang', lang);
  const q = $('q'); q.placeholder = tt.placeholder; q.setAttribute('aria-label', tt.placeholder);
  $('send').setAttribute('aria-label', tt.send); $('send').replaceChildren(icon('send', 24));
  const m = $('mic'); m.setAttribute('aria-label', tt.mic); m.title = tt.mic; m.hidden = !canListen(); m.replaceChildren(icon('mic', 26), h('span', { class: 'ring' }));
  if (!canSpeak()) { voiceOn = false; player.stop(); } else voiceOn = !!settings.voice;
  if (!canListen() && handsFree) setHands(false);
  renderTabbar(); paintVoicebar();
  if (!keepView) setTab(tab);
}

$('composer').addEventListener('submit', (e) => { e.preventDefault(); player.unlock(); ask($('q').value); });
$('q').addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); player.unlock(); ask($('q').value); } });
$('q').addEventListener('input', autosize);
$('q').addEventListener('focus', () => { if (matchMedia('(max-width: 700px)').matches) document.body.classList.add('typing-mode'); });
$('q').addEventListener('blur', () => setTimeout(() => document.body.classList.remove('typing-mode'), 120));
$('mic').addEventListener('click', () => { player.unlock(); if (mic.recording) mic.finish(); else listen(); });
$('voice-toggle').addEventListener('click', () => { player.unlock(); setVoice(!voiceOn); });
$('hands-toggle').addEventListener('click', () => { player.unlock(); setHands(!handsFree); });

diag('boot', `ogg=${new Audio().canPlayType('audio/ogg; codecs="opus"')} mp4=${new Audio().canPlayType('audio/mp4')} fmt=${audioFmt}`);
(async function boot() {
  if (settings.large) document.documentElement.dataset.size = 'large';
  const urlLang = new URLSearchParams(location.search).get('lang');
  const browserLang = (navigator.language || '').slice(0, 2);
  lang = T[urlLang] ? urlLang : (store.get('amigo.lang', null) || (T[browserLang] ? browserLang : 'he'));
  const currentId = store.get('amigo.current', null);
  conv = conversations().find((c) => c.id === currentId) || null;
  $('composer').hidden = false;
  applyLang(lang);
  const [c, v, av] = await Promise.all([
    fetch('/api/public/config').then((r) => (r.ok ? r.json() : null)).catch(() => null),
    fetch('/api/public/voice/info').then((r) => (r.ok ? r.json() : null)).catch(() => null),
    fetch('/api/public/avatar').then((r) => (r.ok ? r.json() : null)).catch(() => null),
  ]);
  if (av) avatarCfg = av;
  if (c) cfg = c;
  voiceCfg = v;
  if (settings.voice == null && cfg.voice_answers_default) settings.voice = true;
  handsFree = settings.keep !== false && canListen();   // listen continuously on the avatar screen   // a voice conversation: listen again after each answer
  applyLang(lang);
  welcomeCfg = await fetch('/api/public/welcome').then((r) => (r.ok ? r.json() : null)).catch(() => null);
  const forced = new URLSearchParams(location.search).has('welcome');
  // the landing page is the mayor's welcome (every visit); ?home opens Amigo's home directly
  if (welcomeCfg?.enabled && !new URLSearchParams(location.search).has('home')) {
    if (forced && !store.get('amigo.lang', null)) renderWelcomeLangs(); else renderWelcomeMessage({ autoplay: false });
  }
})();
