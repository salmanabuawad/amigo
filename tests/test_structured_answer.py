"""Deterministic answers from verified structured records (mks/structured_answer.py)."""
from mks import rights_records as RR
from mks import structured_answer as SA


def _rec(rid):
    return next(r for r in RR.records() if r["id"] == rid)


def test_aspects():
    assert SA.aspects("כמה זמן מקבלים סל קליטה?") == {"duration"}
    assert SA.aspects("Which documents do I need to apply?") == {"documents"}
    assert "amount" in SA.aspects("¿Cuánto dinero recibo?")


def test_duration_answer_states_only_the_period_with_citation():
    q = "עליתי באפריל 2025. מאיזה חודש ועד מתי אקבל סיוע בשכר דירה?"
    r = RR.for_aliyah_date(_rec("rent-assistance-olim"), RR.aliyah_date([q]))
    text = SA.compose(r, q, "personal", "he", [q])
    assert text and "השביעי" in text and "30" in text and "[1]" in text
    assert "התגייסו" not in text            # no special-group rule the resident did not mention


def test_documents_answer():
    text = SA.compose(_rec("arnona-olim-netanya"), "אילו מסמכים צריך להנחה בארנונה?", "procedure", "he")
    assert text.startswith(SA.L["documents"]["he"]) and "תעודת עולה" in text


def test_missing_translation_falls_back_to_the_model(monkeypatch):
    monkeypatch.setattr(SA, "_table", lambda lang: {})
    assert SA.compose(_rec("arnona-olim-netanya"), "What documents do I need?", "procedure", "en") is None


def test_every_number_of_a_translation_is_the_hebrew_one():
    for lang in ("en", "fr", "es", "ru", "am"):
        for he, tr in SA._table(lang).items():
            assert RR._atoms(he) <= RR._atoms(tr), (lang, he, tr)


# ---------------------------------------------------------------------------------------------- applicability (37aa86f)
def test_applicability_purchase_tax_2025_home_buyer_gets_only_the_current_home_rule():
    from datetime import date
    from mks import applicability as A
    q = "Мы репатриировались в 2025 году и покупаем единственную квартиру. Какой налог на покупку?"
    r = A.filter_record(_rec("tax-purchase-tax-olim"), [q], RR.aliyah_date([q]), date(2026, 12, 5))
    assert len(r["variants"]) == 1 and "15.08.2024 ואילך" in r["variants"][0]["group_he"]
    text = SA.compose(r, q, "personal", "he", [q], search="מס רכישה דירה יחידה כמה", aliyah=RR.aliyah_date([q]))
    assert "0.5%" in text and "עסק" not in text and "המסלול הישן" not in text


def test_applicability_earlier_oleh_may_choose_either_home_scheme_and_business_is_separate():
    from datetime import date
    from mks import applicability as A
    q = "עליתי ב-2023 ואני קונה דירה יחידה, מה מס הרכישה?"
    r = A.filter_record(_rec("tax-purchase-tax-olim"), [q], RR.aliyah_date([q]), date(2026, 12, 5))
    assert len(r["variants"]) == 2 and all("דירת מגורים" in v["group_he"] for v in r["variants"])
    b = "עליתי ב-2023, אני קונה חנות לעסק"
    r = A.filter_record(_rec("tax-purchase-tax-olim"), [b], RR.aliyah_date([b]), date(2026, 12, 5))
    assert [v["group_he"] for v in r["variants"]] == ["מבנה לעסק – כל העולים"]


def test_expired_scheme_is_not_rendered():
    from datetime import date
    from mks import applicability as A
    rec = {"id": "x", "variants": [{"group_he": "ישן", "applicable_dates_he": "מדרגות לרכישה מ-1.1.2020 עד 31.12.2021"},
                                   {"group_he": "חדש", "applicable_dates_he": "מדרגות לרכישה מ-1.1.2022 עד 31.12.2030"}]}
    assert [v["group_he"] for v in A.filter_record(rec, ["מס"], None, date(2026, 1, 1))["variants"]] == ["חדש"]


def test_personal_months_from_the_aliyah_month():
    q = "עליתי באפריל 2025. מאיזה חודש ועד מתי אקבל סיוע בשכר דירה?"
    p = SA.personal_period("מהחודש השביעי לעלייה ועד החודש ה-30 לעלייה", RR.aliyah_date([q]), "he")
    assert "אוקטובר 2025" in p and "ספטמבר 2027" in p and "בתנאי" in p
    assert SA.personal_period("מהחודש השביעי לעלייה ועד החודש ה-30 לעלייה", RR.aliyah_date(["עליתי ב-2025"]), "he") is None


def test_date_question_answers_the_deadline_first():
    q = "עד מתי צריך להגיש בקשה למלגת שכר לימוד לסטודנט עולה חדש שמתחיל בסמסטר א?"
    text = SA.compose(_rec("olim-student-tuition-scholarship"), q, "specific", "he", [q], search=q)
    assert text.index("10 בנובמבר") < 40


def test_foreign_scripts_are_detected():
    from mks.script_check import days_kept, foreign
    assert foreign("ለአዲስ ተ移移民 የቤት ኪራይ", "am") == "cjk"
    assert foreign("ወደ ኔታንያ የመጣ አዲስ مهاجر", "am") == "arabic"
    assert foreign("Rent assistance (Ministry of Housing)", "en") is None
    assert foreign("ለስደተኞች የቤት ኪራይ ድጋፍ (Ministry of Housing)", "am") is None
    assert not days_kept("א'-ה' 8:00-16:00", "ሰኞ-ሐሙስ 8:00-16:00")
    assert days_kept("א'-ה' 8:00-16:00", "Sun-Thu 8:00-16:00")


# ---------------------------------------------------------------------------------------------- 72cd36b review
def test_terminology_rejects_displaced_students_police_and_mixed_language():
    from mks import terminology as T
    assert T.issues("מוקד סיוע בשכר דירה לעולים", "ለተሰደዱ ተማሪዎች የቤት ኪራይ ድጋፍ", "am")
    assert T.issues("להירשם במשרד הפנים", "Register at the police registry", "en")
    assert T.issues("מי שלא מימש", "Those who did not utilize the benefit: submit a tax refund request online or at the tax office", "fr")
    assert not T.issues("מי שלא מימש", "Ceux qui n'ont pas utilisé l'avantage peuvent demander un remboursement", "fr")


def test_purchase_tax_cap_boundaries():
    from datetime import date
    from mks import applicability as A
    base = "עלינו ב-2025 ואנחנו קונים דירה יחידה ב-{} ₪"
    for price, applies in (("20,183,565", True), ("20,183,566", False), ("21 מיליון", False), ("3,000,000", True)):
        q = base.format(price)
        r = A.filter_record(_rec("tax-purchase-tax-olim"), [q], RR.aliyah_date([q]), date(2026, 12, 5))
        assert (not r.get("_exclusion")) == applies, price
        text = SA.compose(r, q, "personal", "he", [q], search=q, aliyah=RR.aliyah_date([q]))
        assert "20,183,565" in text
        assert ("0.5%" in text) == applies


def test_the_cap_is_stated_with_the_brackets():
    q = "עלינו ב-2025 וקונים דירה יחידה, כמה מס רכישה?"
    from datetime import date
    from mks import applicability as A
    r = A.filter_record(_rec("tax-purchase-tax-olim"), [q], RR.aliyah_date([q]), date(2026, 12, 5))
    text = SA.compose(r, q, "personal", "he", [q], search=q, aliyah=RR.aliyah_date([q]))
    assert text.count("20,183,565") >= 2                     # as a bracket boundary AND as the condition


def test_customs_remaining_period_from_two_years_ago():
    from datetime import date
    q = "עד מתי יש לי פטור ממכס? עליתי לפני שנתיים"
    p = SA.personal_until("עד 3 שנים מהעלייה", RR.aliyah_date([q]), "he", today=date(2026, 12, 6))
    assert p and "2027" in p and "נותרו" in p
    assert SA.personal_until("עד 3 שנים מהעלייה", (date(2020, 1, 1), date(2020, 1, 31)), "en", today=date(2026, 12, 6)).find("ended around") > 0


def test_aspect_words_are_whole_words():
    """'час' inside 'частный', 'የት' at the start of 'የትምህርት', 'המס' at the start of 'המספר' are not aspect words."""
    from mks import structured_answer as SA
    assert SA.aspects("могу ли получить ваучер на частный ульпан?") == {"eligibility"}
    assert SA.aspects("ለልጄ የትምህርት ክፍያ ድጋፍ ስንት ነው?") == {"amount"}
    assert SA.aspects("מה המספר של המוקד") == {"contact"}
    assert SA.aspects("מה הטלפון של אגף הקליטה") == {"contact"}
    assert "contact" not in SA.aspects("כמה שעות עברית בשבוע מקבל תלמיד עולה")
    assert "procedure" in SA.aspects("מה צריך לעשות כדי לקבל שובר לאולפן פרטי")


def test_no_clarification_when_a_specific_fact_is_asked():
    from mks import rights_records as RR
    rec = next(r for r in RR.records() if r["id"] == "rent-assistance-olim")
    q = "My official aliyah date is 1 March 2024. From which month do I get rent assistance, and until when?"
    assert RR.clarification([rec], [q], "en") is None
    assert RR.clarification([rec], ["עלינו לפני 3 חודשים ולא קיבלנו, מה לעשות?"], "he") is None


def test_unstated_cap_is_found():
    from mks import rights_records as RR
    rec = next(r for r in RR.records() if r["id"] == "tax-purchase-tax-olim")
    ans = ("The brackets valid from 15.08.2024 to 15.01.2028: 0 – 1,978,745 ₪: 0 (no tax); 1,978,745 – 6,055,070 ₪: "
           "0.5%; 6,055,070 – 20,183,565 ₪: 8% [1].")
    assert any("20,183,565" in c for c in RR.unstated_caps(rec, ans))
    assert not RR.unstated_caps(rec, ans + " The apartment price must not exceed 20,183,565 ₪ [1].")


def test_rejected_conflict_values_are_not_grounded():
    """A resolved conflict's note names the rejected value (*2310); the model must not see it as a fact."""
    from mks import rights_records as RR
    rec = next(r for r in RR.records() if r["id"] == "rent-assistance-olim")
    assert "2310" not in RR.text_for_grounding([rec])
    assert "2310" not in RR.context([rec])


def test_refusal_sentences_are_recognised():
    from mks.conversation import _REFUSAL
    for s in ["Служба поддержки не содержит информации о том, как долго выплачивается корзина абсорбции.",
              "El pasaje no proporciona información sobre la cantidad.", "אין לי מידע על כך.",
              "ይህ መረጃ ስለ ንግድ ለመጀመር የመንግስት ዋስትና ብድር መጠን አይገልጽም።"]:
        assert _REFUSAL.search(s)
    assert not _REFUSAL.search("The discount is 81% for up to 100 m² [1].")
