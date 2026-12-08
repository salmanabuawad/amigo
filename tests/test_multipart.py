"""Deterministic multi-part answers (mks/multipart.py): several people, several rights."""
from mks import multipart as MP
from mks import rights_records as RR


def _rec(rid):
    return next(r for r in RR.records() if r["id"] == rid)


def test_people_split_in_several_languages():
    he = MP.people('אני עולה חדש, ואחי חוזר לארץ אחרי 4 שנים בחו"ל כתושב חוזר. כמה משלוחים מגיעים לכל אחד מאיתנו?')
    assert he and set(he[0]) == {"self", "brother"} and "תושב חוזר" in he[0]["brother"]
    es = MP.people("Mi amiga llegó de Yemen y yo de Argentina, las dos hace 5 años. ¿Alguna de nosotras puede recibir la beca?")
    assert es and "Yemen" in es[0]["friend"] and "Argentina" in es[0]["self"]
    am = MP.people("ልጄ ከኢትዮጵያ ነው የመጣው፣ የጓደኛዬ ልጅ ደግሞ ከፈረንሳይ። ለስንት ዓመት ይቆያሉ?")
    assert am and set(am[0]) == {"my_child", "friend_child"}
    # unnamed statements are the speaker's own when the speaker is not named
    es2 = MP.people("Hice aliá en febrero de 2026 y mi primo vuelve a Israel después de 6 años en el extranjero. ¿Los dos tenemos la exención?")
    assert es2 and "2026" in es2[0]["self"] and "6 años" in es2[0]["cousin"]


def test_one_person_is_not_split():
    assert MP.people("עליתי לפני שנתיים ואני בן 29, אפשר לקבל מימון לתואר ראשון?") is None
    assert MP.people("My official aliyah date is 1 March 2024. From which month do I get rent assistance?") is None


def test_each_person_gets_their_own_record_and_rule():
    q = 'אני עולה חדש, ואחי חוזר לארץ אחרי 4 שנים בחו"ל כתושב חוזר. כמה משלוחים של חפצים פטורים ממסים מגיעים לכל אחד מאיתנו?'
    out = MP.answer_people(q, _rec("customs-olim-household-goods"), q, "he", [])
    assert out
    text, recs = out
    assert [r["id"] for r in recs] == ["customs-olim-household-goods", "customs-returning-resident-household-goods"]
    mine, brother = text.split("\n\n")
    assert "3 משלוחים" in mine and "[1]" in mine
    assert "9 חודשים" in brother and "[2]" in brother


def test_origin_rule_only_for_that_origin():
    rec = _rec("bagrut-adjustments-olim")
    q = "ילדי עלה מאתיופיה, והבן של החבר שלי עלה מצרפת. לכמה שנים ההתאמות בבגרות לכל אחד?"
    out = MP.answer_people(q, rec, q, "he", [])
    assert out
    parts = {p.split(":")[0]: p for p in out[0].split("\n\n")}
    mine, friends = parts[MP.LABEL["my_child"]["he"]], parts[MP.LABEL["friend_child"]["he"]]
    assert "12 שנים" in mine and "25" in mine and "10 שנים" in friends and "23" in friends


def test_two_rights_and_back_reference():
    assert MP.questions("עליתי לפני חודשיים. לכמה זמן אני פטור מדמי ביטוח לאומי, ולכמה זמן מדמי ביטוח בריאות?") == [
        "עליתי לפני חודשיים. לכמה זמן אני פטור מדמי ביטוח לאומי", "ולכמה זמן מדמי ביטוח בריאות?"]
    q = "Сколько Битуах Леуми откладывает на счёт моего ребёнка и можно ли увеличить эту сумму?"
    assert MP.answer_rights(q, "ru", [], [q], None, lambda x: "") is None


def test_years_abroad_decides_the_returning_rule():
    from mks import applicability as APP
    rec = _rec("tax-income-exemption-2026-2030-olim")
    told = ["בן דודי חוזר לישראל אחרי 6 שנים בחו\"ל כתושב חוזר"]
    ret = {**rec, "variants": [v for v in rec["variants"] if "חוזר" in v["group_he"]]}
    out = APP.filter_record(ret, told, None)
    assert out.get("_exclusion") and "10 שנים" in out["_exclusion"]
