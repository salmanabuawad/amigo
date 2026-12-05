"""Conservative, source-preserving rendering for structured rights (from AMIGO_STABILIZATION_PATCH, 2026-12-05).
No entitlement decision is made here. Translation is deliberately not simulated.

Integrated with changes: an unresolved conflict does not withhold the whole right; instead a deterministic notice
names the disputed point and where to verify (conflict_notice). A stated aliyah date outside every rule window gets
its own message (DATE_NO_MATCH).
"""
from __future__ import annotations

HOLD = {
    'he': 'יש אי-התאמה בין המקורות הרשמיים לגבי הזכות. לא ניתן לקבוע את התנאי או הסכום בבטחה. יש לבדוק מול הגוף האחראי.',
    'en': 'The official sources disagree about this right. I cannot safely determine the applicable condition or amount. Please verify with the responsible authority.',
    'fr': 'Les sources officielles divergent sur ce droit. Je ne peux pas confirmer la condition ou le montant applicable. Veuillez vérifier auprès de l’organisme compétent.',
    'es': 'Las fuentes oficiales discrepan sobre este derecho. No puedo confirmar la condición o el importe aplicable. Consulte con el organismo responsable.',
    'ru': 'Официальные источники расходятся в отношении этого права. Я не могу подтвердить применимое условие или сумму. Уточните информацию в ответственном ведомстве.',
    'am': 'ኦፊሴላዊ ምንጮቹ በዚህ መብት ላይ ይለያያሉ። ተፈጻሚውን ሁኔታ ወይም መጠን ማረጋገጥ አልችልም። ከሚመለከተው ተቋም ያረጋግጡ።',
}

def unresolved(record: dict) -> bool:
    conflicts = record.get('conflicts') or []
    return any(not c.get('resolved') for c in conflicts) or (record.get('verification_status') == 'conflict' and not conflicts)


def publishable(record: dict) -> bool:
    return not unresolved(record) and (record.get('verification_status') == 'verified' or (
        record.get('verification_status') == 'conflict' and bool(record.get('conflicts'))))


def render_he(record: dict) -> str:
    """Render exact stored facts, with variant boundaries and no arithmetic or inferred eligibility."""
    if not publishable(record):
        raise ValueError('record not cleared for deterministic rendering')
    lines = [record.get('name_he') or 'מידע על הזכות', 'המידע מותנה בעמידה בתנאים ואינו אישור זכאות אישי.']
    for variant in record.get('variants') or []:
        lines.append('\nקבוצת זכאות: ' + (variant.get('group_he') or 'לפי תנאי המקור'))
        for key, label in [('eligibility_he','תנאים'),('exclusions_he','סייגים'),('benefit_he','הטבה'),('duration_he','תקופה'),('applicable_dates_he','תחולה')]:
            val = variant.get(key)
            if val:
                lines.append(label + ': ' + ('; '.join(val) if isinstance(val,list) else val))
    if not record.get('variants') and record.get('description_he'):
        lines.append(record['description_he'])
    for key,label in [('documents_he','מסמכים (לפי המקרה)'),('procedure_he','אופן המימוש'),('authority_he','גוף אחראי'),('contact_he','פרטי קשר')]:
        val = record.get(key)
        if val:
            lines.append(label + ': ' + ('; '.join(val) if isinstance(val,list) else val))
    return '\n'.join(lines)


CORE_FIELDS = ("benefit", "duration", "eligibility", "variants", "group")

CONFLICT_LEAD = {
    "he": "שימו לב: המקורות הרשמיים אינם תואמים לגבי {what}. כדאי לוודא מול:",
    "en": "Please note: the official sources differ on {what}. Please verify with:",
    "fr": "Attention : les sources officielles divergent sur {what}. Vérifiez auprès de :",
    "es": "Atención: las fuentes oficiales difieren sobre {what}. Verifique con:",
    "ru": "Обратите внимание: официальные источники расходятся в части {what}. Уточните:",
    "am": "ማሳሰቢያ፦ ኦፊሴላዊ ምንጮቹ ስለ {what} ይለያያሉ። ያረጋግጡ፦",
}
WHAT = {
    "benefit": {"he": "גובה ההטבה", "en": "the amount of the benefit", "fr": "le montant de l'aide", "es": "el importe del beneficio",
                "ru": "размера льготы", "am": "የጥቅሙ መጠን"},
    "duration": {"he": "משך הזכאות", "en": "how long it applies", "fr": "la durée du droit", "es": "la duración del derecho",
                 "ru": "срока действия права", "am": "የመብቱ ጊዜ"},
    "eligibility": {"he": "תנאי הזכאות", "en": "who is eligible", "fr": "les conditions d'éligibilité", "es": "quién tiene derecho",
                    "ru": "условий права", "am": "ማን ብቁ እንደሆነ"},
}

DATE_NO_MATCH = {
    "he": "לפי הכללים הרשמיים שבידי, אף אחד מתנאי המועד של הזכות הזו אינו מתאים לתאריך העלייה שציינתם. כדאי לוודא את הזכאות מול הגוף האחראי.",
    "en": "Under the official rules I have, none of this right's date conditions matches the aliyah date you gave. Please verify your eligibility with the responsible authority.",
    "fr": "Selon les règles officielles dont je dispose, aucune condition de date de ce droit ne correspond à la date d'alyah indiquée. Vérifiez votre éligibilité auprès de l'organisme compétent.",
    "es": "Según las reglas oficiales que tengo, ninguna condición de fecha de este derecho coincide con la fecha de aliá indicada. Verifique su derecho con el organismo responsable.",
    "ru": "По имеющимся у меня официальным правилам ни одно условие по дате этого права не подходит к указанной дате репатриации. Уточните право в ответственном ведомстве.",
    "am": "ባሉኝ ኦፊሴላዊ ደንቦች መሠረት፣ የዚህ መብት የጊዜ ሁኔታዎች አንዳቸውም ከገለጹት የስደት ቀን ጋር አይጣጣሙም። ብቁነትዎን ከሚመለከተው ተቋም ያረጋግጡ።",
}


def conflict_notice(record: dict, language: str) -> str | None:
    """A deterministic sentence for an unresolved conflict on a core fact (amount, duration, eligibility), with the
    official verification channels as the record gives them; None when the conflict is only about e.g. a phone."""
    fields, contacts = [], []
    for c in record.get("conflicts") or []:
        if c.get("resolved"):
            continue
        f = str(c.get("field") or "")
        key = next((k for k in CORE_FIELDS if k in f), None)
        if not key:
            continue
        key = {"variants": "eligibility", "group": "eligibility"}.get(key, key)
        if key not in fields:
            fields.append(key)
        if c.get("verify_with_he") and c["verify_with_he"] not in contacts:
            contacts.append(c["verify_with_he"])
    if not fields:
        return None
    what = ", ".join(WHAT[f].get(language, WHAT[f]["en"]) for f in fields)
    lead = CONFLICT_LEAD.get(language, CONFLICT_LEAD["en"]).format(what=what)
    return lead + " " + "; ".join(contacts) if contacts else lead.rstrip(":：")
