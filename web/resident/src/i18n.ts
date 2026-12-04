// All resident-facing strings, in the six languages. Ported from static/chat.js (T, T2 and TW), keeping only the strings the
// mayor's welcome and the text chat use.

export type Lang = 'he' | 'en' | 'ru' | 'fr' | 'es' | 'am';
export type AmigoState = 'welcoming' | 'listening' | 'thinking' | 'speaking' | 'completed' | 'clarify';

export const LANG_ORDER: Lang[] = ['he', 'en', 'ru', 'fr', 'es', 'am'];

export interface Strings {
  dir: 'rtl' | 'ltr';
  name: string;
  newChat: string;
  none: string;
  /** no verified answer, but the map routed the question: the bodies that handle it ({orgs}) */
  noneProviders: string;
  and: string;
  down: string;
  slow: string;
  error: string;
  language: string;
  anyLang: string;
  /** Amigo's opening, shown at the top of a new conversation */
  intro: string;
  /** the question box and its send button */
  placeholder: string;
  send: string;
  /** the official sources under an answer */
  sources: string;
  underReview: string;
  /** shown while the answer is being looked up */
  searching: string;
  /** the state line under Amigo: nothing asked / the answer is being written (searching: above) */
  idle: string;
  answering: string;
}

export const T: Record<Lang, Strings> = {
  he: {
    dir: 'rtl', name: 'עברית', newChat: 'שיחה חדשה',
    none: 'לא מצאתי תשובה מדויקת. תוכלו לחדד את השאלה? למשל, באיזה תחום מדובר ומה המצב שלכם.',
    noneProviders: "לא מצאתי תשובה מדויקת, אבל הנושא הזה בטיפול {orgs}. תוכלו לחדד את השאלה?", and: " ו",
    down: 'השירות אינו זמין כרגע. נסו שוב בעוד כמה דקות.', slow: 'יותר מדי שאלות בזמן קצר. נסו שוב בעוד כמה דקות.',
    error: 'משהו השתבש. נסו שוב.', language: 'שפה',
    anyLang: 'אפשר לכתוב בכל שפה – אזהה אותה',
    intro: "אני אמיגו נתניה, העוזרת החכמה של עיריית נתניה למיצוי זכויות עולים. אני כאן כדי להסביר לכם על הזכויות וההטבות המגיעות לכם, החל מסל קליטה, דיור והנחות בארנונה ועד לתעסוקה, חינוך, בריאות, מיסוי ושירותים עירוניים – והכול בשפה שלכם.\n\nעל מה תרצו לדעת יותר?",
    placeholder: 'כתבו את השאלה שלכם…', send: 'שליחה', sources: 'מקורות', underReview: 'בבדיקה', searching: 'מחפשת במקורות הרשמיים…', idle: 'אמיגו נתניה כאן בשבילכם', answering: 'כותבת את התשובה…',
  },
  en: {
    dir: 'ltr', name: 'English', newChat: 'New chat',
    none: "I couldn't find an exact answer. Could you make your question more specific? For example, which topic it is about and what your situation is.",
    noneProviders: "I couldn't find an exact answer, but this is handled by {orgs}. Could you make your question more specific?", and: " and ",
    down: 'The service is unavailable right now. Please try again in a few minutes.', slow: 'Too many questions in a short time. Please wait a few minutes.',
    error: 'Something went wrong. Please try again.', language: 'Language',
    anyLang: "Write in any language – I'll recognise it",
    intro: "I'm Amigo Netanya, Netanya Municipality's smart assistant for helping new immigrants claim their rights. I'm here to explain the rights and benefits you are entitled to – from the absorption basket, housing and arnona (property tax) discounts to employment, education, health, taxes and municipal services – all in your language.\n\nWhat would you like to know more about?",
    placeholder: 'Type your question…', send: 'Send', sources: 'Sources', underReview: 'under review', searching: 'Searching the official sources…', idle: 'Amigo Netanya is here for you', answering: 'Writing the answer…',
  },
  fr: {
    dir: 'ltr', name: 'Français', newChat: 'Nouvelle conversation',
    none: 'Je n’ai pas trouvé de réponse précise. Pouvez-vous préciser votre question ? Par exemple, le domaine concerné et votre situation.',
    noneProviders: "Je n’ai pas trouvé de réponse précise, mais ce sujet relève de {orgs}. Pouvez-vous préciser votre question ?", and: " et ",
    down: 'Le service est momentanément indisponible. Réessayez dans quelques minutes.', slow: 'Trop de questions en peu de temps. Patientez quelques minutes.',
    error: 'Une erreur s’est produite. Réessayez.', language: 'Langue',
    anyLang: 'Écrivez dans n’importe quelle langue – je la reconnaîtrai',
    intro: "Je suis Amigo Netanya, l'assistante intelligente de la mairie de Netanya pour aider les nouveaux immigrants à faire valoir leurs droits. Je suis là pour vous expliquer les droits et avantages auxquels vous avez droit – du panier d'intégration, du logement et des réductions d'arnona (taxe d'habitation) jusqu'à l'emploi, l'éducation, la santé, la fiscalité et les services municipaux – le tout dans votre langue.\n\nSur quel sujet souhaitez-vous en savoir plus ?",
    placeholder: 'Écrivez votre question…', send: 'Envoyer', sources: 'Sources', underReview: 'en cours de vérification', searching: 'Recherche dans les sources officielles…', idle: 'Amigo Netanya est là pour vous', answering: 'Je rédige la réponse…',
  },
  es: {
    dir: 'ltr', name: 'Español', newChat: 'Nueva conversación',
    none: 'No encontré una respuesta precisa. ¿Puede precisar su pregunta? Por ejemplo, de qué tema se trata y cuál es su situación.',
    noneProviders: "No encontré una respuesta precisa, pero de este tema se ocupa {orgs}. ¿Puede precisar su pregunta?", and: " y ",
    down: 'El servicio no está disponible ahora. Inténtalo en unos minutos.', slow: 'Demasiadas preguntas en poco tiempo. Espera unos minutos.',
    error: 'Algo salió mal. Inténtalo de nuevo.', language: 'Idioma',
    anyLang: 'Escriba en cualquier idioma: lo reconoceré',
    intro: "Soy Amigo Netanya, la asistente inteligente de la Municipalidad de Netanya para ayudar a los nuevos inmigrantes a ejercer sus derechos. Estoy aquí para explicarles los derechos y beneficios que les corresponden: desde la canasta de absorción, la vivienda y los descuentos en la arnona (impuesto municipal) hasta el empleo, la educación, la salud, los impuestos y los servicios municipales, todo en su idioma.\n\n¿Sobre qué les gustaría saber más?",
    placeholder: 'Escriba su pregunta…', send: 'Enviar', sources: 'Fuentes', underReview: 'en revisión', searching: 'Buscando en las fuentes oficiales…', idle: 'Amigo Netanya está aquí para ti', answering: 'Escribiendo la respuesta…',
  },
  am: {
    dir: 'ltr', name: 'አማርኛ', newChat: 'አዲስ ውይይት',
    none: 'ትክክለኛ መልስ አላገኘሁም። ጥያቄዎን ትንሽ ማብራራት ይችላሉ? ለምሳሌ ስለ የትኛው ጉዳይ እንደሆነና ሁኔታዎ ምን እንደሆነ።',
    noneProviders: "ትክክለኛ መልስ አላገኘሁም፤ ይህን ጉዳይ የሚመለከተው {orgs} ነው። ጥያቄዎን ማብራራት ይችላሉ?", and: " እና ",
    down: 'አገልግሎቱ አሁን አይገኝም። ከጥቂት ደቂቃዎች በኋላ ይሞክሩ።', slow: 'በአጭር ጊዜ ብዙ ጥያቄዎች። ጥቂት ደቂቃዎች ይጠብቁ።',
    error: 'የሆነ ችግር ተፈጥሯል። እንደገና ይሞክሩ።', language: 'ቋንቋ',
    anyLang: 'በማንኛውም ቋንቋ ይጻፉ – እለየዋለሁ',
    intro: "እኔ አሚጎ ናታንያ ነኝ፣ አዲስ ገቢዎች መብቶቻቸውን እንዲያገኙ የሚረዳ የናታንያ ማዘጋጃ ቤት ብልህ ረዳት። ከመቋቋሚያ ድጋፍ (ሳል ክሊታ)፣ ከመኖሪያ ቤትና ከአርኖና ቅናሽ ጀምሮ እስከ ሥራ፣ ትምህርት፣ ጤና፣ ግብርና የማዘጋጃ ቤት አገልግሎቶች ድረስ ስለሚገቡዎት መብቶችና ጥቅሞች ለማብራራት እዚህ ነኝ – ሁሉንም በቋንቋዎ።\n\nስለ ምን የበለጠ ማወቅ ይፈልጋሉ?",
    placeholder: 'ጥያቄዎን ይጻፉ…', send: 'ላክ', sources: 'ምንጮች', underReview: 'በግምገማ ላይ', searching: 'በይፋዊ ምንጮች ውስጥ በመፈለግ ላይ…', idle: 'አሚጎ ናታንያ ለእርስዎ እዚህ ነው', answering: 'መልሱን በመጻፍ ላይ…',
  },
  ru: {
    dir: 'ltr', name: 'Русский', newChat: 'Новый чат',
    none: 'Я не нашла точного ответа. Можете уточнить вопрос? Например, о какой теме речь и какова ваша ситуация.',
    noneProviders: "Я не нашла точного ответа, но этим занимается {orgs}. Можете уточнить вопрос?", and: " и ",
    down: 'Сервис сейчас недоступен. Попробуйте через несколько минут.', slow: 'Слишком много вопросов за короткое время. Подождите несколько минут.',
    error: 'Что-то пошло не так. Попробуйте ещё раз.', language: 'Язык',
    anyLang: 'Пишите на любом языке – я его узнаю',
    intro: "Я Амиго Нетания, умная помощница мэрии Нетании, которая помогает репатриантам получить положенные им права. Я расскажу вам о правах и льготах, которые вам положены, – от корзины абсорбции, жилья и скидок на арнону (муниципальный налог) до работы, образования, здравоохранения, налогов и городских услуг – и всё это на вашем языке.\n\nО чём вы хотели бы узнать подробнее?",
    placeholder: 'Напишите ваш вопрос…', send: 'Отправить', sources: 'Источники', underReview: 'на проверке', searching: 'Ищу в официальных источниках…', idle: 'Амиго Нетания рядом', answering: 'Пишу ответ…',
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
