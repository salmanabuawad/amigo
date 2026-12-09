"""Hebrew amounts and dates as the voice says them (owner 2026-12-09: "amounts and dates are not pronounced ok")."""
import pytest

from mks.speech.text import speakable


@pytest.mark.parametrize("written, spoken", [
    # dates: also after a prefix and before a full stop; the day in the masculine
    ("בין 10.01.2027 ל-30.01.2027.", "בין עשרה בינואר אלפיים עשרים ושבע לשלושים בינואר אלפיים עשרים ושבע."),
    ("החל מ-1.3.2024", "החל מאחד במרץ אלפיים עשרים וארבע"),
    ("ההרשמה ב-22 בפברואר", "ההרשמה בעשרים ושניים בפברואר"),
    # amounts: thousands separators, millions, the shekel sign, agorot, half a percent
    ("עד 1,988,090 ₪", "עד מיליון תשע מאות שמונים ושמונה אלף ותשעים שקלים"),
    ("המענק הוא ₪1,250 לחודש", "המענק הוא אלף מאתיים וחמישים שקלים לחודש"),
    ("ו-12,000 ש\"ח לשנה", "ושנים עשר אלף שקלים לשנה"),
    ("קצבה של 2,145.50 ₪", "קצבה של אלפיים מאה ארבעים וחמישה שקלים וחמישים אגורות"),
    ("יש לשלם 0.5%", "יש לשלם חצי אחוז"),
    # masculine nouns, the dual, feminine nouns unchanged
    ("הנחה של 81%", "הנחה של שמונים ואחד אחוז"),
    ("זכויות ב-15 תחומים", "זכויות בחמישה עשר תחומים"),
    ("6 חודשים", "שישה חודשים"),
    ("מתוך 24 החודשים", "מתוך עשרים וארבעה החודשים"),
    ("2 חודשים; 2 ילדים; 2 שנים", "חודשיים; שני ילדים; שנתיים"),
    ("ב-3 השנים", "בשלוש השנים"),
    ("7 שנים", "שבע שנים"),
    ("לפחות 1,700 נקודות", "לפחות אלף ושבע מאות נקודות"),
    # phone numbers stay digit by digit
    ("טלפון 09-9678142", "טלפון אפס תשע תשע שש שבע שמונה אחת ארבע שתיים"),
])
def test_hebrew_numbers(written, spoken):
    assert speakable(written, "he") == spoken
