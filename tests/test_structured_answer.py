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
