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
  micDenied: string;
  listening: string;
  transcribing: string;
  voiceErr: string;
  none: string;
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
}

export const T: Record<Lang, Strings> = {
  he: {
    dir: 'rtl', name: 'עברית', mic: 'שאלה בקול', micStop: 'סיום הקלטה', newChat: 'שיחה חדשה',
    noSpeech: 'לא שמעתי כלום. נסו שוב.', listening: 'מקשיב… דברו עכשיו', transcribing: 'מתמלל…', micDenied: 'אין גישה למיקרופון. אפשרו אותה בהגדרות הדפדפן.',
    voiceErr: 'לא הצלחתי להבין את ההקלטה. נסו שוב.',
    none: 'עוד אין לי תשובה מאומתת לזה, אבל משרד העלייה והקליטה ב־‎*2994‏ ישמח לעזור לכם.',
    down: 'השירות אינו זמין כרגע. נסו שוב בעוד כמה דקות.', slow: 'יותר מדי שאלות בזמן קצר. נסו שוב בעוד כמה דקות.',
    error: 'משהו השתבש. נסו שוב.', language: 'שפה',
    noVoice: 'אין קול לשפה הזאת עדיין (אפשר לדבר, התשובה תוצג בכתב).',
    anyLang: 'אפשר לדבר בכל שפה – אזהה אותה', tapToTalk: 'לחצו והתחילו לדבר',
    states: { welcoming: 'אמיגו נתניה כאן בשבילכם', listening: 'מקשיב…', thinking: 'חושב…', speaking: 'מדבר…', completed: 'מוכן', clarify: 'צריך עוד פרט' },
    stopSpeaking: 'עצירת הקראה', replay: 'השמעה חוזרת',
  },
  en: {
    dir: 'ltr', name: 'English', mic: 'Ask by voice', micStop: 'Stop recording', newChat: 'New chat',
    noSpeech: "I didn't hear anything. Please try again.", listening: 'Listening… speak now', transcribing: 'Transcribing…', micDenied: 'No microphone access. Allow it in your browser settings.',
    voiceErr: "I couldn't understand the recording. Please try again.",
    none: "I don't have a verified answer for that yet, but the Ministry of Aliyah at *2994 will be happy to help you.",
    down: 'The service is unavailable right now. Please try again in a few minutes.', slow: 'Too many questions in a short time. Please wait a few minutes.',
    error: 'Something went wrong. Please try again.', language: 'Language',
    noVoice: 'No voice for this language yet (you can speak; the answer is shown as text).',
    anyLang: "Speak in any language – I'll recognise it", tapToTalk: 'Tap and start talking',
    states: { welcoming: 'Amigo Netanya is here for you', listening: 'Listening…', thinking: 'Thinking…', speaking: 'Speaking…', completed: 'Ready', clarify: 'Needs one more detail' },
    stopSpeaking: 'Stop speaking', replay: 'Replay',
  },
  fr: {
    dir: 'ltr', name: 'Français', mic: 'Question à voix haute', micStop: 'Arrêter', newChat: 'Nouvelle conversation',
    noSpeech: 'Je n’ai rien entendu. Réessayez.', listening: 'Je vous écoute…', transcribing: 'Transcription…', micDenied: 'Pas d’accès au micro. Autorisez-le dans le navigateur.',
    voiceErr: 'Je n’ai pas compris l’enregistrement. Réessayez.',
    none: 'Je n’ai pas encore de réponse vérifiée, mais le ministère de l’Alya au *2994 vous aidera avec plaisir.',
    down: 'Le service est momentanément indisponible. Réessayez dans quelques minutes.', slow: 'Trop de questions en peu de temps. Patientez quelques minutes.',
    error: 'Une erreur s’est produite. Réessayez.', language: 'Langue',
    noVoice: 'Pas encore de voix pour cette langue (vous pouvez parler, la réponse s’affiche en texte).',
    anyLang: 'Parlez dans n’importe quelle langue – je la reconnaîtrai', tapToTalk: 'Touchez et parlez',
    states: { welcoming: 'Amigo Netanya est là pour vous', listening: 'J’écoute…', thinking: 'Je réfléchis…', speaking: 'Je parle…', completed: 'Prêt', clarify: 'Il me faut une précision' },
    stopSpeaking: 'Arrêter la lecture', replay: 'Réécouter',
  },
  es: {
    dir: 'ltr', name: 'Español', mic: 'Preguntar con la voz', micStop: 'Detener', newChat: 'Nueva conversación',
    noSpeech: 'No escuché nada. Inténtalo de nuevo.', listening: 'Te escucho…', transcribing: 'Transcribiendo…', micDenied: 'Sin acceso al micrófono. Permítelo en el navegador.',
    voiceErr: 'No entendí la grabación. Inténtalo de nuevo.',
    none: 'Todavía no tengo una respuesta verificada, pero el Ministerio de Aliá en el *2994 te ayudará con gusto.',
    down: 'El servicio no está disponible ahora. Inténtalo en unos minutos.', slow: 'Demasiadas preguntas en poco tiempo. Espera unos minutos.',
    error: 'Algo salió mal. Inténtalo de nuevo.', language: 'Idioma',
    noVoice: 'Todavía no hay voz en español (puedes hablar; la respuesta se muestra en texto).',
    anyLang: 'Habla en cualquier idioma: lo reconoceré', tapToTalk: 'Toca y empieza a hablar',
    states: { welcoming: 'Amigo Netanya está aquí para ti', listening: 'Escuchando…', thinking: 'Pensando…', speaking: 'Hablando…', completed: 'Listo', clarify: 'Necesito un dato más' },
    stopSpeaking: 'Detener la voz', replay: 'Repetir',
  },
  am: {
    dir: 'ltr', name: 'አማርኛ', mic: 'በድምፅ ይጠይቁ', micStop: 'መቅዳት አቁም', newChat: 'አዲስ ውይይት',
    noSpeech: 'ምንም አልሰማሁም። እንደገና ይሞክሩ።', listening: 'እያዳመጥኩ ነው… ይናገሩ', transcribing: 'በመገልበጥ ላይ…', micDenied: 'የማይክሮፎን ፈቃድ የለም። በአሳሹ ቅንብሮች ይፍቀዱ።',
    voiceErr: 'ቀረጻውን መረዳት አልቻልኩም። እንደገና ይሞክሩ።',
    none: 'ለዚህ እስካሁን የተረጋገጠ መልስ የለኝም፣ ግን የአሊያ ሚኒስቴር በ*2994 በደስታ ይረዳዎታል።',
    down: 'አገልግሎቱ አሁን አይገኝም። ከጥቂት ደቂቃዎች በኋላ ይሞክሩ።', slow: 'በአጭር ጊዜ ብዙ ጥያቄዎች። ጥቂት ደቂቃዎች ይጠብቁ።',
    error: 'የሆነ ችግር ተፈጥሯል። እንደገና ይሞክሩ።', language: 'ቋንቋ',
    noVoice: 'ለዚህ ቋንቋ ገና ድምፅ የለም።',
    anyLang: 'በማንኛውም ቋንቋ ይናገሩ – እለየዋለሁ', tapToTalk: 'ይንኩና መናገር ይጀምሩ',
    states: { welcoming: 'አሚጎ ናታንያ ለእርስዎ እዚህ ነው', listening: 'እያዳመጥኩ ነው…', thinking: 'እያሰብኩ ነው…', speaking: 'እየተናገርኩ ነው…', completed: 'ዝግጁ', clarify: 'አንድ ተጨማሪ መረጃ ያስፈልጋል' },
    stopSpeaking: 'ንባቡን አቁም', replay: 'እንደገና አጫውት',
  },
  ru: {
    dir: 'ltr', name: 'Русский', mic: 'Спросить голосом', micStop: 'Остановить запись', newChat: 'Новый чат',
    noSpeech: 'Я ничего не услышал. Попробуйте ещё раз.', listening: 'Слушаю… говорите', transcribing: 'Распознаю…', micDenied: 'Нет доступа к микрофону. Разрешите его в настройках браузера.',
    voiceErr: 'Не удалось распознать запись. Попробуйте ещё раз.',
    none: 'Проверенного ответа у меня пока нет, но Министерство алии по номеру *2994 с радостью вам поможет.',
    down: 'Сервис сейчас недоступен. Попробуйте через несколько минут.', slow: 'Слишком много вопросов за короткое время. Подождите несколько минут.',
    error: 'Что-то пошло не так. Попробуйте ещё раз.', language: 'Язык',
    noVoice: 'Голоса для русского пока нет (можно говорить, ответ будет текстом).',
    anyLang: 'Говорите на любом языке – я его узнаю', tapToTalk: 'Нажмите и говорите',
    states: { welcoming: 'Амиго Нетания рядом', listening: 'Слушаю…', thinking: 'Думаю…', speaking: 'Говорю…', completed: 'Готово', clarify: 'Нужна ещё деталь' },
    stopSpeaking: 'Остановить озвучку', replay: 'Повторить',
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

// the kiosk screen (attract screen, language step, conversation, accessibility, session end)
export interface KioskStrings {
  welcomeTo: string; hello: string; intro: string; start: string; startHint: string; end: string; chooseTalk: string;
  skip: string; you: string; amigo: string; ready: string; listeningNow: string; thinking: string; speaking: string;
  errorT: string; offline: string; offlineShort: string; textSize: string; contrast: string; mute: string; unmute: string;
  idleWarn: string; stillHere: string; cleared: string; subtitles: string; a11y: string; tryAgain: string;
}
export const TK: Record<Lang, KioskStrings> = {
  he: {
    welcomeTo: 'העוזר הדיגיטלי של עיריית נתניה', hello: 'שלום, אני אמיגו', intro: 'שאלו אותי בקול על הזכויות שלכם ועל שירותי העירייה – בשפה שלכם.',
    start: 'התחלת שיחה', startHint: 'או בחרו שפה', end: 'סיום שיחה', chooseTalk: 'באיזו שפה נדבר?', skip: 'דילוג',
    you: 'אתם', amigo: 'אמיגו', ready: 'מוכן', listeningNow: 'מקשיב – דברו עכשיו', thinking: 'חושב…', speaking: 'מדבר',
    errorT: 'משהו השתבש', offline: 'אין חיבור לשירות. מנסה להתחבר מחדש…', offlineShort: 'אין חיבור', textSize: 'טקסט גדול',
    contrast: 'ניגודיות גבוהה', mute: 'השתקה', unmute: 'הפעלת קול', idleWarn: 'אתם עדיין כאן? השיחה תיסגר בעוד {n} שניות.',
    stillHere: 'אני עדיין כאן', cleared: 'בסיום, השיחה נמחקת מהמסך.', subtitles: 'כתוביות השיחה', a11y: 'נגישות', tryAgain: 'נסו שוב',
  },
  en: {
    welcomeTo: 'Netanya Municipality digital assistant', hello: "Hello, I'm Amigo", intro: 'Ask me about your rights and city services, by voice, in your own language.',
    start: 'Start conversation', startHint: 'or choose your language', end: 'End conversation', chooseTalk: 'Which language shall we speak?', skip: 'Skip',
    you: 'You', amigo: 'Amigo', ready: 'Ready', listeningNow: 'Listening – please speak', thinking: 'Thinking…', speaking: 'Speaking',
    errorT: 'Something went wrong', offline: 'No connection to the service. Reconnecting…', offlineShort: 'Offline', textSize: 'Larger text',
    contrast: 'High contrast', mute: 'Sound off', unmute: 'Sound on', idleWarn: 'Are you still there? The conversation will close in {n} seconds.',
    stillHere: "I'm still here", cleared: 'When you finish, the conversation is cleared from this screen.', subtitles: 'Conversation subtitles', a11y: 'Accessibility', tryAgain: 'Try again',
  },
  fr: {
    welcomeTo: 'Assistant numérique de la mairie de Netanya', hello: 'Bonjour, je suis Amigo', intro: 'Posez-moi vos questions sur vos droits et les services de la ville, à voix haute, dans votre langue.',
    start: 'Commencer la conversation', startHint: 'ou choisissez votre langue', end: 'Terminer la conversation', chooseTalk: 'Dans quelle langue parlons-nous ?', skip: 'Passer',
    you: 'Vous', amigo: 'Amigo', ready: 'Prêt', listeningNow: 'J’écoute – parlez maintenant', thinking: 'Je réfléchis…', speaking: 'Je parle',
    errorT: 'Un problème est survenu', offline: 'Pas de connexion au service. Reconnexion…', offlineShort: 'Hors ligne', textSize: 'Texte agrandi',
    contrast: 'Contraste élevé', mute: 'Couper le son', unmute: 'Activer le son', idleWarn: 'Êtes-vous toujours là ? La conversation se fermera dans {n} secondes.',
    stillHere: 'Je suis toujours là', cleared: 'À la fin, la conversation est effacée de l’écran.', subtitles: 'Sous-titres de la conversation', a11y: 'Accessibilité', tryAgain: 'Réessayer',
  },
  es: {
    welcomeTo: 'Asistente digital del Municipio de Netanya', hello: 'Hola, soy Amigo', intro: 'Pregúntame por tus derechos y los servicios de la ciudad, con tu voz y en tu idioma.',
    start: 'Iniciar conversación', startHint: 'o elige tu idioma', end: 'Terminar conversación', chooseTalk: '¿En qué idioma hablamos?', skip: 'Omitir',
    you: 'Tú', amigo: 'Amigo', ready: 'Listo', listeningNow: 'Te escucho – habla ahora', thinking: 'Pensando…', speaking: 'Hablando',
    errorT: 'Algo salió mal', offline: 'Sin conexión con el servicio. Reconectando…', offlineShort: 'Sin conexión', textSize: 'Texto grande',
    contrast: 'Alto contraste', mute: 'Silenciar', unmute: 'Activar sonido', idleWarn: '¿Sigues ahí? La conversación se cerrará en {n} segundos.',
    stillHere: 'Sigo aquí', cleared: 'Al terminar, la conversación se borra de la pantalla.', subtitles: 'Subtítulos de la conversación', a11y: 'Accesibilidad', tryAgain: 'Intentar de nuevo',
  },
  ru: {
    welcomeTo: 'Цифровой помощник мэрии Нетании', hello: 'Здравствуйте, я Амиго', intro: 'Спросите меня голосом о ваших правах и городских услугах — на вашем языке.',
    start: 'Начать разговор', startHint: 'или выберите язык', end: 'Завершить разговор', chooseTalk: 'На каком языке будем говорить?', skip: 'Пропустить',
    you: 'Вы', amigo: 'Амиго', ready: 'Готов', listeningNow: 'Слушаю — говорите', thinking: 'Думаю…', speaking: 'Говорю',
    errorT: 'Что-то пошло не так', offline: 'Нет связи с сервисом. Переподключаюсь…', offlineShort: 'Нет связи', textSize: 'Крупный текст',
    contrast: 'Высокий контраст', mute: 'Выключить звук', unmute: 'Включить звук', idleWarn: 'Вы ещё здесь? Разговор закроется через {n} с.',
    stillHere: 'Я ещё здесь', cleared: 'После завершения разговор стирается с экрана.', subtitles: 'Субтитры разговора', a11y: 'Доступность', tryAgain: 'Попробовать снова',
  },
  am: {
    welcomeTo: 'የናታንያ ማዘጋጃ ቤት ዲጂታል ረዳት', hello: 'ሰላም፣ እኔ አሚጎ ነኝ', intro: 'ስለ መብቶችዎና ስለ ከተማው አገልግሎቶች በድምፅ፣ በራስዎ ቋንቋ ይጠይቁኝ።',
    start: 'ውይይት ጀምር', startHint: 'ወይም ቋንቋዎን ይምረጡ', end: 'ውይይቱን ጨርስ', chooseTalk: 'በየትኛው ቋንቋ እንነጋገር?', skip: 'ዝለል',
    you: 'እርስዎ', amigo: 'አሚጎ', ready: 'ዝግጁ', listeningNow: 'እያዳመጥኩ ነው – አሁን ይናገሩ', thinking: 'እያሰብኩ ነው…', speaking: 'እየተናገርኩ ነው',
    errorT: 'የሆነ ችግር ተፈጥሯል', offline: 'ከአገልግሎቱ ጋር ግንኙነት የለም። እንደገና በመገናኘት ላይ…', offlineShort: 'ግንኙነት የለም', textSize: 'ትልቅ ጽሑፍ',
    contrast: 'ከፍተኛ ንፅፅር', mute: 'ድምፅ አጥፋ', unmute: 'ድምፅ አብራ', idleWarn: 'አሁንም እዚህ ነዎት? ውይይቱ በ{n} ሰከንድ ውስጥ ይዘጋል።',
    stillHere: 'እዚህ ነኝ', cleared: 'ሲጨርሱ ውይይቱ ከማያ ገጹ ይሰረዛል።', subtitles: 'የውይይቱ ንዑስ ጽሑፎች', a11y: 'ተደራሽነት', tryAgain: 'እንደገና ይሞክሩ',
  },
};
