"""'בית' read as 'bayit' where it stands alone, and as the construct 'beit' before a construct noun."""
from mks.speech.text import speakable


def test_bayit_alone_gets_vowels():
    assert "בַּבַּיִת" in speakable("ולהרגיש בבית.", "he")
    assert "כְּבַיִת" in speakable("בחרתם בעיר שלנו כבית החדש שלכם.", "he")
    assert "בַּבַּיִת" in speakable("אני בבית שלי", "he")


def test_construct_forms_stay_plain():
    for t in ("הילד לומד בבית ספר", "הוא בבית החולים.", "ביקור בבית הכנסת", "בבית המשפט"):
        assert "בַּ" not in speakable(t, "he"), t
