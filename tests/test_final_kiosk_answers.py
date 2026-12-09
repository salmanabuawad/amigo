"""Answers the "final" kiosk got wrong on 2026-12-09 (owner: "fix them")."""
import json
from pathlib import Path

import pytest

from mks import rights_records as RR
from mks.conversation import _SMALLTALK
from mks.llm import soften
from mks.speech import not_a_question


def ids(q):
    return [r["id"] for r in RR.find(q, [], k=3)]


def test_tell_me_about_netanya_is_the_klita_department():
    assert ids("ספר לי על העיר נתניה.")[0] == "netanya-klita-department"


def test_short_hebrew_doctor_phrasing_is_the_health_fund():
    assert ids("צריך רופא.")[0] == "health-fund-registration-olim"
    assert ids("אני רופא, איך מקבלים רישיון לעסוק ברפואה?")[0] == "emp-professional-licensing-olim"


def test_no_money_brings_the_income_test_first_and_arnona_not_health():
    assert ids("אבל אין לי כסף. איך אני אשלם את הארנונה? מישהו אמר לי שיש תשעים אחוז הנחה.")[0] == "arnona-income-test-netanya"
    assert "health-tax-exemption-olim" not in ids("אני עולה חדשה ואין לי כסף לשלם ארנונה.")
    assert ids("מה ההנחה בארנונה לעולה חדש?")[0] == "arnona-olim-netanya"     # no money said: the 81% first


@pytest.mark.parametrize("text", ["לא, תודה.", "לא תודה", "No, thanks", "Нет, спасибо.", "non merci", "No, gracias"])
def test_declining_the_offer_gets_a_short_reply(text):
    assert _SMALLTALK["no_thanks"].match(text)


def test_a_question_is_not_a_decline():
    assert not _SMALLTALK["no_thanks"].match("לא קיבלתי את סל הקליטה")


def test_loudspeaker_announcement_is_not_answered():
    assert not_a_question("Сейчас состоится лекция по бизнес-консультированию и налогам в кабинете номер девять на русском "
                          "языке. Все заинтересованные, пожалуйста, пройдите в кабинет номер девять.") == "announcement"
    assert not_a_question("מתי יש הרצאה על מיסים לעולים?") is None


def test_passage_lead_in_becomes_a_sentence():
    assert soften("The passage describes an 81% discount on arnona [1].") == "There is an 81% discount on arnona [1]."


def test_property_holder_is_not_translated_as_owner():
    for lang in ("en", "fr", "es", "ru"):
        d = json.loads((Path(RR.__file__).parent / "data" / "rights" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        v = d["מחזיק בנכס ורשום בנתניה"]
        assert not any(w in v.lower() for w in ("owns", "possède", "posee", "poseedor", "владеет")), (lang, v)
