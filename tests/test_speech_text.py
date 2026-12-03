"""What the Hebrew voice says: dates, ranges, percentages, decimals and abbreviations in words."""
import pytest

from mks.speech.text import speakable


@pytest.mark.parametrize("text,said", [
    ("עד 31/10/2026", "עד שלושים ואחת באוקטובר אלפיים עשרים ושש"),
    ("הנחה של 81% עד 100 מ\"ר", "הנחה של שמונים ואחת אחוז עד מאה מטר רבוע"),
    ("בסך 1,500 ש״ח", "בסך אלף וחמש מאות שקלים"),
    ("זכאי ל-63%", "זכאי לשישים ושלוש אחוז"),
    ("בין 7-30 חודשים", "בין שבע עד שלושים חודשים"),
    ("שיעור של 2.5", "שיעור של שתיים נקודה חמש"),
    ("יש להביא ת״ז", "יש להביא תעודת זהות"),
    ("התקשרו ל-09-8603106", "התקשרו לאפס תשע שמונה שש אפס שלוש אחת אפס שש"),
])
def test_hebrew_speech(text, said):
    assert speakable(text, "he") == said


def test_hebrew_rules_only_for_hebrew():
    said = speakable("Up to 81% until 31/10/2026", "en")
    assert "אחוז" not in said and "באוקטובר" not in said
