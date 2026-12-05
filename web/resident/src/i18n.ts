// All resident-facing strings, in the six languages. Ported from static/chat.js (T, T2 and TW), keeping only the strings
// the welcome and the voice conversation use (the retired text views — home, chat, history, rights, saved, settings,
// discover — are not part of this app).

export type Lang = 'he' | 'en' | 'ru' | 'fr' | 'es' | 'am';
export type AmigoState = 'welcoming' | 'listening' | 'thinking' | 'speaking' | 'completed' | 'clarify';

export const LANG_ORDER: Lang[] = ['he', 'en', 'ru', 'fr', 'es', 'am'];

export interface Strings {
  dir: 'rtl' | 'ltr';
  name: string;
  mic: string;
  micStop: string;
  newChat: string;
  noSpeech: string;
  unclear: string;
  micDenied: string;
  listening: string;
  transcribing: string;
  voiceErr: string;
  none: string;
  /** no verified answer, but the map routed the question: the bodies that handle it ({orgs}) */
  noneProviders: string;
  and: string;
  down: string;
  slow: string;
  error: string;
  language: string;
  noVoice: string;
  anyLang: string;
  tapToTalk: string;
  states: Record<AmigoState, string>;
  stopSpeaking: string;
  replay: string;
  /** Amigo's official opening, spoken when the mayor's welcome ends */
  intro: string;
}

export const T: Record<Lang, Strings> = {
  he: {
    dir: 'rtl', name: 'עברית', mic: 'שאלה בקול', micStop: 'סיום הקלטה', newChat: 'שיחה חדשה',
    noSpeech: 'לא שמעתי כלום. נסו שוב.', unclear: 'לא שמעתי את השאלה בבירור. אפשר לחזור עליה, במקום שקט יותר?', listening: 'מקשיבה… דברו עכשיו', transcribing: 'מתמללת…', micDenied: 'אין גישה למיקרופון. אפשרו אותה בהגדרות הדפדפן.',
    voiceErr: 'לא הצלחתי להבין את ההקלטה. נסו שוב.',
    none: 'לא מצאתי תשובה מדויקת. תוכלו לחדד את השאלה? למשל, באיזה תחום מדובר ומה המצב שלכם.',
    noneProviders: "לא מצאתי תשובה מדויקת, אבל הנושא הזה בטיפול {orgs}. תוכלו לחדד את השאלה?", and: " ו",
    down: 'השירות אינו זמין כרגע. נסו שוב בעוד כמה דקות.', slow: 'יותר מדי שאלות בזמן קצר. נסו שוב בעוד כמה דקות.',
    error: 'משהו השתבש. נסו שוב.', language: 'שפה',
    noVoice: 'אין קול לשפה הזאת עדיין (אפשר לדבר, התשובה תוצג בכתב).',
    anyLang: 'אפשר לדבר בכל שפה – אזהה אותה', tapToTalk: 'לחצו והתחילו לדבר',
    states: { welcoming: 'אמיגו נתניה כאן בשבילכם', listening: 'מקשיבה…', thinking: 'חושבת…', speaking: 'מדברת…', completed: 'מוכנה', clarify: 'צריך עוד פרט' },
    stopSpeaking: 'עצירת הקראה', replay: 'השמעה חוזרת',
    intro: "אני אמיגו נתניה, העוזרת הדיגיטלית של עיריית נתניה למיצוי זכויות עולים. אני כאן כדי להסביר לכם על הזכויות וההטבות המגיעות לכם, החל מסל קליטה, דיור והנחות בארנונה ועד לתעסוקה, חינוך, בריאות, מיסוי ושירותים עירוניים – והכול בשפה שלכם.\n\nעל מה תרצו לדעת יותר?",
  },
  en: {
    dir: 'ltr', name: 'English', mic: 'Ask by voice', micStop: 'Stop recording', newChat: 'New chat',
    noSpeech: "I didn't hear anything. Please try again.", unclear: "I didn't hear the question clearly. Could you repeat it, somewhere quieter?", listening: 'Listening… speak now', transcribing: 'Transcribing…', micDenied: 'No microphone access. Allow it in your browser settings.',
    voiceErr: "I couldn't understand the recording. Please try again.",
    none: "I couldn't find an exact answer. Could you make your question more specific? For example, which topic it is about and what your situation is.",
    noneProviders: "I couldn't find an exact answer, but this is handled by {orgs}. Could you make your question more specific?", and: " and ",
    down: 'The service is unavailable right now. Please try again in a few minutes.', slow: 'Too many questions in a short time. Please wait a few minutes.',
    error: 'Something went wrong. Please try again.', language: 'Language',
    noVoice: 'No voice for this language yet (you can speak; the answer is shown as text).',
    anyLang: "Speak in any language – I'll recognise it", tapToTalk: 'Tap and start talking',
    states: { welcoming: 'Amigo Netanya is here for you', listening: 'Listening…', thinking: 'Thinking…', speaking: 'Speaking…', completed: 'Ready', clarify: 'Needs one more detail' },
    stopSpeaking: 'Stop speaking', replay: 'Replay',
    intro: "I'm Amigo Netanya, Netanya Municipality's digital assistant for helping new immigrants claim their rights. I'm here to explain the rights and benefits you are entitled to – from the absorption basket, housing and arnona (property tax) discounts to employment, education, health, taxes and municipal services – all in your language.\n\nWhat would you like to know more about?",
  },
  fr: {
    dir: 'ltr', name: 'Français', mic: 'Question à voix haute', micStop: 'Arrêter', newChat: 'Nouvelle conversation',
    noSpeech: 'Je n’ai rien entendu. Réessayez.', unclear: 'Je n’ai pas bien entendu la question. Pouvez-vous la répéter, dans un endroit plus calme ?', listening: 'Je vous écoute…', transcribing: 'Transcription…', micDenied: 'Pas d’accès au micro. Autorisez-le dans le navigateur.',
    voiceErr: 'Je n’ai pas compris l’enregistrement. Réessayez.',
    none: 'Je n’ai pas trouvé de réponse précise. Pouvez-vous préciser votre question ? Par exemple, le domaine concerné et votre situation.',
    noneProviders: "Je n’ai pas trouvé de réponse précise, mais ce sujet relève de {orgs}. Pouvez-vous préciser votre question ?", and: " et ",
    down: 'Le service est momentanément indisponible. Réessayez dans quelques minutes.', slow: 'Trop de questions en peu de temps. Patientez quelques minutes.',
    error: 'Une erreur s’est produite. Réessayez.', language: 'Langue',
    noVoice: 'Pas encore de voix pour cette langue (vous pouvez parler, la réponse s’affiche en texte).',
    anyLang: 'Parlez dans n’importe quelle langue – je la reconnaîtrai', tapToTalk: 'Touchez et parlez',
    states: { welcoming: 'Amigo Netanya est là pour vous', listening: 'J’écoute…', thinking: 'Je réfléchis…', speaking: 'Je parle…', completed: 'Prête', clarify: 'Il me faut une précision' },
    stopSpeaking: 'Arrêter la lecture', replay: 'Réécouter',
    intro: "Je suis Amigo Netanya, l'assistante numérique de la mairie de Netanya pour aider les nouveaux immigrants à faire valoir leurs droits. Je suis là pour vous expliquer les droits et avantages auxquels vous avez droit – du panier d'intégration, du logement et des réductions d'arnona (taxe d'habitation) jusqu'à l'emploi, l'éducation, la santé, la fiscalité et les services municipaux – le tout dans votre langue.\n\nSur quel sujet souhaitez-vous en savoir plus ?",
  },
  es: {
    dir: 'ltr', name: 'Español', mic: 'Preguntar con la voz', micStop: 'Detener', newChat: 'Nueva conversación',
    noSpeech: 'No escuché nada. Inténtalo de nuevo.', unclear: 'No escuché bien la pregunta. ¿Puede repetirla en un lugar más tranquilo?', listening: 'Te escucho…', transcribing: 'Transcribiendo…', micDenied: 'Sin acceso al micrófono. Permítelo en el navegador.',
    voiceErr: 'No entendí la grabación. Inténtalo de nuevo.',
    none: 'No encontré una respuesta precisa. ¿Puede precisar su pregunta? Por ejemplo, de qué tema se trata y cuál es su situación.',
    noneProviders: "No encontré una respuesta precisa, pero de este tema se ocupa {orgs}. ¿Puede precisar su pregunta?", and: " y ",
    down: 'El servicio no está disponible ahora. Inténtalo en unos minutos.', slow: 'Demasiadas preguntas en poco tiempo. Espera unos minutos.',
    error: 'Algo salió mal. Inténtalo de nuevo.', language: 'Idioma',
    noVoice: 'Todavía no hay voz en español (puedes hablar; la respuesta se muestra en texto).',
    anyLang: 'Habla en cualquier idioma: lo reconoceré', tapToTalk: 'Toca y empieza a hablar',
    states: { welcoming: 'Amigo Netanya está aquí para ti', listening: 'Escuchando…', thinking: 'Pensando…', speaking: 'Hablando…', completed: 'Lista', clarify: 'Necesito un dato más' },
    stopSpeaking: 'Detener la voz', replay: 'Repetir',
    intro: "Soy Amigo Netanya, la asistente digital de la Municipalidad de Netanya para ayudar a los nuevos inmigrantes a ejercer sus derechos. Estoy aquí para explicarles los derechos y beneficios que les corresponden: desde la canasta de absorción, la vivienda y los descuentos en la arnona (impuesto municipal) hasta el empleo, la educación, la salud, los impuestos y los servicios municipales, todo en su idioma.\n\n¿Sobre qué les gustaría saber más?",
  },
  am: {
    dir: 'ltr', name: 'አማርኛ', mic: 'በድምፅ ይጠይቁ', micStop: 'መቅዳት አቁም', newChat: 'አዲስ ውይይት',
    noSpeech: 'ምንም አልሰማሁም። እንደገና ይሞክሩ።', unclear: 'ጥያቄውን በግልጽ አልሰማሁም። በጸጥታ ቦታ ሊደግሙት ይችላሉ?', listening: 'እያዳመጥኩ ነው… ይናገሩ', transcribing: 'በመገልበጥ ላይ…', micDenied: 'የማይክሮፎን ፈቃድ የለም። በአሳሹ ቅንብሮች ይፍቀዱ።',
    voiceErr: 'ቀረጻውን መረዳት አልቻልኩም። እንደገና ይሞክሩ።',
    none: 'ትክክለኛ መልስ አላገኘሁም። ጥያቄዎን ትንሽ ማብራራት ይችላሉ? ለምሳሌ ስለ የትኛው ጉዳይ እንደሆነና ሁኔታዎ ምን እንደሆነ።',
    noneProviders: "ትክክለኛ መልስ አላገኘሁም፤ ይህን ጉዳይ የሚመለከተው {orgs} ነው። ጥያቄዎን ማብራራት ይችላሉ?", and: " እና ",
    down: 'አገልግሎቱ አሁን አይገኝም። ከጥቂት ደቂቃዎች በኋላ ይሞክሩ።', slow: 'በአጭር ጊዜ ብዙ ጥያቄዎች። ጥቂት ደቂቃዎች ይጠብቁ።',
    error: 'የሆነ ችግር ተፈጥሯል። እንደገና ይሞክሩ።', language: 'ቋንቋ',
    noVoice: 'ለዚህ ቋንቋ ገና ድምፅ የለም።',
    anyLang: 'በማንኛውም ቋንቋ ይናገሩ – እለየዋለሁ', tapToTalk: 'ይንኩና መናገር ይጀምሩ',
    states: { welcoming: 'አሚጎ ናታንያ ለእርስዎ እዚህ ነው', listening: 'እያዳመጥኩ ነው…', thinking: 'እያሰብኩ ነው…', speaking: 'እየተናገርኩ ነው…', completed: 'ዝግጁ', clarify: 'አንድ ተጨማሪ መረጃ ያስፈልጋል' },
    stopSpeaking: 'ንባቡን አቁም', replay: 'እንደገና አጫውት',
    intro: "እኔ አሚጎ ናታንያ ነኝ፣ አዲስ ገቢዎች መብቶቻቸውን እንዲያገኙ የሚረዳ የናታንያ ማዘጋጃ ቤት ዲጂታል ረዳት። ከመቋቋሚያ ድጋፍ (ሳል ክሊታ)፣ ከመኖሪያ ቤትና ከአርኖና ቅናሽ ጀምሮ እስከ ሥራ፣ ትምህርት፣ ጤና፣ ግብርና የማዘጋጃ ቤት አገልግሎቶች ድረስ ስለሚገቡዎት መብቶችና ጥቅሞች ለማብራራት እዚህ ነኝ – ሁሉንም በቋንቋዎ።\n\nስለ ምን የበለጠ ማወቅ ይፈልጋሉ?",
  },
  ru: {
    dir: 'ltr', name: 'Русский', mic: 'Спросить голосом', micStop: 'Остановить запись', newChat: 'Новый чат',
    noSpeech: 'Я ничего не услышал. Попробуйте ещё раз.', unclear: 'Я не расслышала вопрос. Повторите его, пожалуйста, в более тихом месте.', listening: 'Слушаю… говорите', transcribing: 'Распознаю…', micDenied: 'Нет доступа к микрофону. Разрешите его в настройках браузера.',
    voiceErr: 'Не удалось распознать запись. Попробуйте ещё раз.',
    none: 'Я не нашла точного ответа. Можете уточнить вопрос? Например, о какой теме речь и какова ваша ситуация.',
    noneProviders: "Я не нашла точного ответа, но этим занимается {orgs}. Можете уточнить вопрос?", and: " и ",
    down: 'Сервис сейчас недоступен. Попробуйте через несколько минут.', slow: 'Слишком много вопросов за короткое время. Подождите несколько минут.',
    error: 'Что-то пошло не так. Попробуйте ещё раз.', language: 'Язык',
    noVoice: 'Голоса для русского пока нет (можно говорить, ответ будет текстом).',
    anyLang: 'Говорите на любом языке – я его узнаю', tapToTalk: 'Нажмите и говорите',
    states: { welcoming: 'Амиго Нетания рядом', listening: 'Слушаю…', thinking: 'Думаю…', speaking: 'Говорю…', completed: 'Готово', clarify: 'Нужна ещё деталь' },
    stopSpeaking: 'Остановить озвучку', replay: 'Повторить',
    intro: "Я Амиго Нетания, цифровая помощница мэрии Нетании, которая помогает репатриантам получить положенные им права. Я расскажу вам о правах и льготах, которые вам положены, – от корзины абсорбции, жилья и скидок на арнону (муниципальный налог) до работы, образования, здравоохранения, налогов и городских услуг – и всё это на вашем языке.\n\nО чём вы хотели бы узнать подробнее?",
  },
};

// the mayor's welcome
export interface WelcomeStrings {
  listen: string; spokenHe: string; animated: string; hello: string; choose: string; synthetic: string; clone: string;
  translated: string; replay: string; mute: string; unmute: string; tap: string; credit: string;
}
export const TW: Record<Lang, WelcomeStrings> = {
  he: { listen: 'הקשיבו לברכה', spokenHe: '', animated: 'תמונה מונפשת בבינה מלאכותית, בהסכמת ראש העיר', hello: 'ברוכים הבאים', choose: 'בחרו שפה', synthetic: 'הוקרא בקול סינתטי — לא קולו של ראש העיר', clone: 'קולו של ראש העיר, שנוצר בבינה מלאכותית בהסכמתו', translated: 'תורגם בבינה מלאכותית', replay: 'השמעה חוזרת', mute: 'השתקה', unmute: 'ביטול השתקה', tap: 'הקישו להשמעה', credit: 'צילום' },
  en: { listen: 'Play the welcome', spokenHe: 'The mayor speaks Hebrew · subtitles in English', animated: "AI-animated photo, with the mayor's consent", hello: 'Welcome', choose: 'Choose your language', synthetic: "Read by a synthetic voice — not the mayor's own voice", clone: "The mayor's voice, generated by AI with his consent", translated: 'Translated with AI', replay: 'Replay', mute: 'Mute', unmute: 'Unmute', tap: 'Tap to play', credit: 'Photo' },
  fr: { listen: 'Écouter le message', spokenHe: 'Le maire parle hébreu · sous-titres en français', animated: "Photo animée par IA, avec l'accord du maire", hello: 'Bienvenue', choose: 'Choisissez votre langue', synthetic: 'Lu par une voix de synthèse — pas la voix du maire', clone: "La voix du maire, générée par IA avec son accord", translated: "Traduit par l'IA", replay: 'Réécouter', mute: 'Couper le son', unmute: 'Activer le son', tap: 'Touchez pour écouter', credit: 'Photo' },
  es: { listen: 'Escuchar la bienvenida', spokenHe: 'El alcalde habla en hebreo · subtítulos en español', animated: 'Foto animada con IA, con el consentimiento del alcalde', hello: 'Bienvenidos', choose: 'Elija su idioma', synthetic: 'Leído por una voz sintética — no es la voz del alcalde', clone: 'La voz del alcalde, generada por IA con su consentimiento', translated: 'Traducido con IA', replay: 'Repetir', mute: 'Silenciar', unmute: 'Activar sonido', tap: 'Toque para escuchar', credit: 'Foto' },
  ru: { listen: 'Прослушать приветствие', spokenHe: 'Мэр говорит на иврите · субтитры на русском', animated: 'Фото, анимированное ИИ, с согласия мэра', hello: 'Добро пожаловать', choose: 'Выберите язык', synthetic: 'Озвучено синтетическим голосом — это не голос мэра', clone: 'Голос мэра, созданный ИИ с его согласия', translated: 'Переведено с помощью ИИ', replay: 'Повторить', mute: 'Без звука', unmute: 'Включить звук', tap: 'Нажмите, чтобы прослушать', credit: 'Фото' },
  am: { listen: 'መልእክቱን ያዳምጡ', spokenHe: 'ከንቲባው በዕብራይስጥ ይናገራሉ · ንዑስ ጽሑፍ በአማርኛ', animated: 'በከንቲባው ፈቃድ በሰው ሰራሽ አስተውሎት የተንቀሳቀሰ ፎቶ', hello: 'እንኳን ደህና መጡ', choose: 'ቋንቋ ይምረጡ', synthetic: 'በሰው ሰራሽ ድምፅ የተነበበ — የከንቲባው ድምፅ አይደለም', clone: 'በፈቃዳቸው በሰው ሰራሽ አስተውሎት የተፈጠረ የከንቲባው ድምፅ', translated: 'በሰው ሰራሽ አስተውሎት የተተረጎመ', replay: 'እንደገና', mute: 'ድምፅ አጥፋ', unmute: 'ድምፅ አብራ', tap: 'ለማዳመጥ ይንኩ', credit: 'ፎቶ' },
};

export const isLang = (x: unknown): x is Lang => typeof x === 'string' && Object.prototype.hasOwnProperty.call(T, x);
