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


@pytest.mark.parametrize("text", ["Merci pour ces renseignements.", "Thank you for the information!", "תודה על המידע",
                                  "Спасибо за информацию.", "Gracias por la información"])
def test_thanks_for_the_information_is_a_thank_you(text):
    assert _SMALLTALK["thanks"].match(text)


def test_thanks_with_a_new_question_is_answered():
    assert not _SMALLTALK["thanks"].match("תודה, ואיך נרשמים לאולפן?")


def test_the_city_word_does_not_pick_the_idf_guidance():
    assert "netanya-klita-idf-guidance" not in ids("אני רוצה קודם כל שתשמע את ראש העיר.")
    assert ids('מה הכוונה לגיוס לצה"ל לעולים בנתניה?')[0] == "netanya-klita-idf-guidance"


@pytest.mark.parametrize("q", ["הנחה בארנונה לאזרח ותיק", "אני בת 65, מגיעה לי הנחה בארנונה?",
                               "réduction de l'arnona à partir de 60 ans", "Мне 68 лет, есть скидка на арнону?",
                               "אני מקבל קצבת זקנה, יש הנחה בארנונה?"])
def test_senior_arnona_questions_find_netanyas_senior_discounts(q):
    from mks.glossary import hebrew_terms
    assert [r["id"] for r in RR.find(q + " " + hebrew_terms(q), [], k=2)][0] == "arnona-seniors-netanya"


@pytest.mark.parametrize("q", ["עליתי לפני 6 שנים, מגיעה לי הנחה בארנונה?", "יש לי 3 ילדים בני 6, הנחה בארנונה?",
                               "אני בן 30, הנחה בארנונה"])
def test_other_numbers_are_not_a_senior_age(q):
    assert "arnona-seniors-netanya" not in ids(q)


def test_records_for_olim_and_returning_residents_answer_olim():
    returning_only = [r["id"] for r in RR.records() if RR._for_returning(r)]
    assert set(returning_only) == {"health-waiting-period-returning-residents", "customs-returning-resident-household-goods"}
    assert ids("פטור ממס הכנסה לעולה חדש")[0] == "tax-income-exemption-2026-2030-olim"


@pytest.mark.parametrize("q", ["I'm looking for a job in Netanya", "Ищу работу", "אני מחפש עבודה בנתניה",
                               "Trabajo en entidades educativas en Netanya, trabajar en bibliotecas"])
def test_job_search_finds_the_employment_centre(q):
    from mks.glossary import hebrew_terms
    assert RR.find(q + " " + hebrew_terms(q), [], k=2)[0]["id"] == "emp-employment-center-olim"


@pytest.mark.parametrize("q", ["Los subsidios para compra de vivienda nueva a los nuevos migrantes",
                               "I want to buy an apartment, is there help for olim?", "Хочу купить квартиру, есть льготы?"])
def test_buying_a_home_finds_mortgage_and_purchase_tax(q):
    from mks.glossary import hebrew_terms
    got = {r["id"] for r in RR.find(q + " " + hebrew_terms(q), [], k=3)}
    assert {"mortgage-olim", "tax-purchase-tax-olim"} <= got


def test_returning_resident_general_question_gets_their_checklist():
    from mks import profile as PR
    p = PR.build(["Мне нужна информация для возвращенцев, тошав хозер, не для оле хадаш."])
    assert p.get("returning") and PR.general_question("Мне нужна информация для возвращенцев")
    assert PR.candidates(p)[0] == "tax-income-exemption-2026-2030-olim"


@pytest.mark.parametrize("text, out", [("El pasaje menciona que el ministerio otorga cupones [1].", "El ministerio otorga cupones [1]."),
                                       ("Le passage mentionne que la réduction est de 81% [1].", "La réduction est de 81% [1]."),
                                       ("В отрывке говорится, что скидка 81% [1].", "Скидка 81% [1].")])
def test_passage_openings_are_removed_in_other_languages(text, out):
    assert soften(text) == out


@pytest.mark.parametrize("q", ["איפה רשות האוכלוסין בנתניה?", "Where is the population authority in Netanya?",
                               "Где МВД в Нетании?", "¿Dónde está la oficina del Ministerio del Interior en Netanya?"])
def test_population_authority_questions_find_the_netanya_branch(q):
    from mks.glossary import hebrew_terms
    assert RR.find(q + " " + hebrew_terms(q), [], k=2)[0]["id"] == "netanya-population-authority-id-card"


def test_population_authority_record_text_names_the_ministry():
    assert "МВД" in RR.context([RR.by_id("netanya-population-authority-id-card")])
