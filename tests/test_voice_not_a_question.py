"""Clear words that are no question to AMIGO are asked to repeat (owner 2026-12-09, the "final" kiosk)."""
import pytest

from mks.speech import not_a_question

# heard on the kiosks on 2026-12-09
BACKGROUND = [
    "לא, זה צריך רק... לא, אבל הוא מחכה את כל הבקשה, הבנת? אבל... מדהים, מד",
    'סקרלר צה"ל. לא צה"ל, מה זה? עולים חדשים. מה, לא סיימת בית ספר? מה זה, ',
    "[קולות דיבור ברקע] מה קורה? מה אתה עושה פה? אני, יש לי פה תו",
    "איפה את רואה פה שיש פה משהו? כנס רגע. בוא. בני, מה הכתובת Wi",
    "זה פה. [רעש רקע]",
    "discount for my payment for the",
    "אמ, איך אני מ-- How do I get, אה...",
]
QUESTIONS = [
    "So, how can I meet a doctor?", "מבקש לקבל הנחה בארנונה.", "Arnona discount.", "הנחת ארנונה.", "כן.", "3",
    "If I want to take my child to a child physician, how do I do that?", "איך אני מקבלת, אה, את רישיון הנהיגה שלי?",
    "Как попасть к врачу?", "¿Cuánto es el descuento de arnona?", "Je suis médecin, comment faire reconnaître mon diplôme?",
    "How long do I get the absorption basket", "אני עולה חדש מצרפת, מה מגיע לי?", "[רעש רקע] כמה זמן מקבלים סל קליטה?",
    "[фоновые голоса] Добрый день! Как я могу получить скидку на арнону? Как я могу полу-",
]


@pytest.mark.parametrize("text", BACKGROUND)
def test_background_and_cut_off_speech_is_not_answered(text):
    assert not_a_question(text)


@pytest.mark.parametrize("text", QUESTIONS)
def test_questions_are_answered(text):
    assert not_a_question(text) is None
