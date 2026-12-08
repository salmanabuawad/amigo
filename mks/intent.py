"""What a resident's question asks for — deterministic (word patterns in the six languages and the rights-domain
registry's keywords), no model call:

  overview      "what rights do new immigrants have?" → the 15 rights domains, from the registry
  procedure     how to apply, which documents, where, which form
  personal      the resident's own eligibility ("am I eligible", "I immigrated in 2023, …")
  municipal     Netanya's own services (domain 15)
  specific      a right or a rights domain
  unknown       none of these (the search decides; may be out of scope)

and the rights domains it is about (the registry's keyword router first, the question bank second).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_PROCEDURE = re.compile(
    r"איך (מגיש|להגיש|מקבל|לקבל|נרשמ|להירשם|רושמ|לרשום|פונ|ממיר|מבקש|לבקש|עושים)|הגשת בקשה|אילו מסמכים|איזה מסמכים|מה צריך להביא|"
    r"טופס|לאן (פונים|לפנות|הולכים)|איפה (מגישים|נרשמים|פונים|מבקשים)|מסמכים|"
    r"how (do|can|to|should) (i|we|you|one)? ?(apply|register|get|claim|request|sign up|convert|enrol)|"
    r"\bapply\b|application|which documents|what documents|documents? (do|are|needed|required)|\bform\b|where (do|can) (i|we) (apply|go|register)|"
    r"comment (faire|demander|obtenir|s'inscrire|m'inscrire|postuler)|quels documents|formulaire|demande|où (faire|s'adresser|déposer)|"
    r"cómo (solicit|pido|pedir|me inscribo|inscribirme|obtengo|obtener|tramit|aplico)|qué documentos|que documentos|formulario|solicitud|dónde (solicit|me inscribo|tramit)|"
    r"как (подать|получить|оформить|зарегистр|записаться|обратиться)|какие документы|документ|заявлени|куда (обращаться|идти|подавать)|"
    r"እንዴት (ማመልከት|ማግኘት|መመዝገብ)|ምን ሰነዶች|ሰነድ|ማመልከቻ|ቅጽ|የት (ማመልከት|መመዝገብ)", re.I)

_PERSONAL = re.compile(
    r"מגיע לי|מגיעה לי|אני זכאי|אני זכאית|האם אני|האם אנחנו|זכאי\?|עליתי|עלינו|אני (גר|גרה|עובד|עובדת|סטודנט|חייל|הורה|בן|בת|נשוי|גרוש|אלמנ)|יש לי|לי ול|"
    r"am i|are we|can i (get|receive|claim)|do i (get|qualify|have the right)|i (immigrated|arrived|made aliyah|live|am|have|own|rent|work)|i'm|my (wife|husband|kids|children|son|daughter)|"
    r"ai-je droit|est-ce que j'ai|puis-je (avoir|recevoir|obtenir)|je suis|j'ai|nous sommes|"
    r"tengo derecho|puedo (recibir|obtener)|soy |tengo |estoy |llegué|"
    r"имею ли я|могу ли я|положено ли мне|мне положен|я (репатриир|приехал|живу|работаю|студент|пенсионер)|у меня|"
    r"ይገባኛል|እችላለሁ|አለኝ|ነኝ", re.I)

_MUNICIPAL = re.compile(r"עיריי?ת|העירייה|אגף הקליטה|נתניה|netanya|municipal|mairie|municipalidad|муниципалитет|нетани|ናታንያ|ማዘጋጃ", re.I)

# a short message that only makes sense with the earlier conversation
_REFERS_BACK = re.compile(r"^(ו|and\b|et\b|y\b|и\b|а\b|also|aussi|también|тоже|ደግሞ)|\b(it|they|them|their|there|that one|"
                          r"אותו|אותה|אותם|שלהם|שלו|שלה|il|elle|leur|ils|lo|la|ellos|su|он|она|они|их|там|ይህ|እነሱ)\b", re.I)


# words that ask for help without saying about what: a question made only of these is ambiguous
_GENERIC_WORDS = set("""
עזרה סיוע כסף מסמכים מסמך טפסים טופס זכאות זכאי הטבה הטבות מידע שאלה בבקשה צריך צריכה אני אנחנו רוצה איפה איך כמה מתי
למי לאן מה עם ו
help money documents document forms form how much many where when who what eligibility eligible benefit benefits info
information question please need i we want can get do go to the a is it
aide argent documents formulaire formulaires combien où quand qui quoi besoin je nous droit droits info
ayuda dinero documentos formulario formularios cuánto cuanto dónde donde cuándo quién qué necesito yo
помощь деньги документы документ формы форма сколько где когда кто что нужно мне я информация
እርዳታ ገንዘብ ሰነዶች ሰነድ ቅጽ ስንት የት መቼ ማን ምን እፈልጋለሁ
""".split())

# a general rights question in other words than the registry's phrases ("what do olim in Israel get?", "rigths")
_GENERAL = re.compile(
    r"(מה|אילו|איזה)\s+(זכויות|הטבות)|מה מגיע ל|זכויות (של |ה)?עולי?ם|זכויות ל?עולה|"
    r"\b(what|which)\s+(rights?|rigths?|benefits?)\b|\b(rights?|rigths?|benefits?)\s+(of|for)\s+(new\s+)?(olim|oleh|imm?igrants?)|"
    r"(new\s+)?imm?igrants?'?\s+(rights?|rigths?)|entitled to as|"
    r"quels? (sont les )?droits|droits des (olim|nouveaux)|à quoi (ai-je|avons-nous) droit|"
    r"qu[ée] derechos|derechos de los (nuevos )?inmigrantes|"
    r"какие (у меня )?права|права (новых )?репатриант|что (мне|нам) положено|"
    r"ምን መብቶች|መብቶች አሉ", re.I)
_CITY_WORDS = re.compile(r"\b(in|à|en|в)\s+(netanya|israel|israël|нетании|израиле)\b|בנתניה|בישראל|לעולים חדשים בנתניה|"
                         r"נתניה|ישראל|netanya|israel|нетани|израил|ናታንያ|እስራኤል", re.I)


def ambiguous(question: str) -> bool:
    """A question made only of generic words ("help", "documents?", "כסף", "how much?"): which right is not said."""
    words = re.findall(r"\w+", question.lower())
    return bool(words) and len(words) <= 4 and all(w in _GENERIC_WORDS or w.isdigit() for w in words)


@dataclass
class Intent:
    kind: str                      # overview | procedure | personal | municipal | specific | unknown
    domains: list[str] = field(default_factory=list)
    followup: bool = False
    loose: bool = False            # overview by a broad pattern, not the registry's own general phrases
    own_subject: bool = False      # names its own rights subject: not searched together with the earlier question

    def as_dict(self) -> dict:
        return {"intent": self.kind, "domains": self.domains, "followup": self.followup}


def classify(db, question: str, history: list[dict] | None = None) -> Intent:
    from . import rights as R
    hist = history or []
    followup = bool(hist) and (len(question.split()) <= 6 or bool(_REFERS_BACK.search(question.strip())))
    if not hist and ambiguous(question):
        return Intent("ambiguous", [], False)
    router = R.router_for(db)
    own_subject = False
    if hist and not _REFERS_BACK.search(question.strip()):
        # a question that names its own subject ("what arnona discount does a new oleh in Netanya get?", six words)
        # starts that subject: the earlier question is not searched with it (2026-12-08: an Amharic arnona question
        # after a Russian tax question was answered with the tax record)
        from .glossary import hebrew_terms
        if router.route(f"{question} {hebrew_terms(question)}").get("domains"):
            own_subject, followup = True, False
    routed = router.route(question)
    domains = list(routed.get("domains") or [])
    if routed.get("kind") == "general" and not domains:
        # "quels avantages fiscaux pour les nouveaux immigrants?" reads as general, but its Hebrew terms name a domain
        from .glossary import hebrew_terms
        named = router.route(f"{question} {hebrew_terms(question)}").get("domains") or []
        if not named:
            return Intent("overview", [], followup)
        domains = list(named)
    # "what do new olim get in Netanya / in Israel?": a general question; the city's name alone is not a domain
    if _GENERAL.search(question):
        from .glossary import hebrew_terms
        q = _CITY_WORDS.sub(" ", question)
        rest = router.route(f"{q} {hebrew_terms(q)}")       # "special old-age benefit" names a domain
        if not rest.get("domains"):
            return Intent("overview", [], followup, loose=True)
    if not domains:
        try:
            domains = list(R.route_question(db, question).get("domains") or [])
        except Exception:  # noqa: BLE001 - the bank is a hint
            db.rollback()
    if _PROCEDURE.search(question):
        kind = "procedure"
    elif _PERSONAL.search(question):
        kind = "personal"
    elif "15" in domains or (not domains and _MUNICIPAL.search(question)):
        kind = "municipal"
    elif domains:
        kind = "specific"
    else:
        kind = "unknown"
    return Intent(kind, domains, followup, own_subject=own_subject)


# "1" … "15" (or "number 3", "домен 3") after the overview: the resident picked a domain from the list
_PICK = re.compile(r"^\D{0,12}(\d{1,2})\D{0,3}$")


def picked_domain(question: str, history: list[dict]) -> str | None:
    """A bare number answering the overview's list selects that domain."""
    m = _PICK.match(question.strip())
    if not m or not history:
        return None
    n = int(m.group(1))
    last = next((h["content"] for h in reversed(history) if h["role"] == "assistant"), "")
    if 1 <= n <= 15 and re.search(r"(?m)^15\. ", last):
        return str(n)
    return None
