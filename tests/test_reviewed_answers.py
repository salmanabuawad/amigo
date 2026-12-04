"""Reviewed answers: served as they are only after staff approval, per language, while unchanged; exact phrasings
only (no meaning match). Uses the small data set of conftest.py (the shipped file is empty)."""
from __future__ import annotations

import pytest

from mks import reviewed_answers as RA
from tests.conftest import KB_ANSWERS

pytestmark = pytest.mark.usefixtures("kb_files")


def alias(lang: str, answer_id: str) -> str:
    return next(a["text"] for a in KB_ANSWERS["aliases"] if a["lang"] == lang and a["answer_id"] == answer_id)


def test_seed_adds_drafts_once(db):
    assert RA.seed(db) == 2
    db.commit()
    assert RA.seed(db) == 0
    assert {a.status for a in db.query(RA.ReviewedAnswer)} == {"draft"}


def test_drafts_are_never_served(db):
    RA.seed(db)
    db.commit()
    q = alias("he", "A-ARN-0001")
    a, how = RA.find(db, q)
    assert a.id == "A-ARN-0001" and how == "exact"
    assert RA.match(db, q, "he", []) is None              # a draft


def test_approved_answer_is_served_per_language(db):
    RA.seed(db)
    a = db.get(RA.ReviewedAnswer, "A-ARN-0001")
    RA.approve(a, "tester")
    db.commit()
    hit = RA.match(db, alias("he", "A-ARN-0001"), "he", [])
    assert hit and hit[1] == a.answer_he
    assert RA.match(db, alias("en", "A-ARN-0001"), "en", []) is None     # no approved English text yet
    RA.set_translation(db, a, "en", "New immigrants in Netanya get an arnona discount.", False, "tester")
    db.commit()
    assert RA.match(db, alias("en", "A-ARN-0001"), "en", []) is None     # a draft translation is not served
    RA.set_translation(db, a, "en", "New immigrants in Netanya get an arnona discount.", True, "tester")
    db.commit()
    assert RA.match(db, alias("en", "A-ARN-0001"), "en", [])[1].startswith("New immigrants")


def test_an_edit_needs_a_new_approval_and_outdates_translations(db):
    RA.seed(db)
    a = db.get(RA.ReviewedAnswer, "A-ARN-0001")
    RA.approve(a, "tester")
    RA.set_translation(db, a, "en", "Old text.", True, "tester")
    RA.edit(a, {"answer_he": a.answer_he + " עודכן."}, "tester")
    db.commit()
    assert a.status == "draft" and RA.match(db, alias("he", "A-ARN-0001"), "he", []) is None
    RA.approve(a, "tester")
    db.commit()
    assert RA.served_text(db, a, "he") and RA.served_text(db, a, "en") is None   # the translation is of the old text


def test_follow_up_goes_to_the_regular_pipeline(db):
    RA.seed(db)
    RA.approve(db.get(RA.ReviewedAnswer, "A-ARN-0001"), "tester")
    db.commit()
    assert RA.match(db, alias("he", "A-ARN-0001"), "he", [{"role": "user", "content": "שלום"}]) is None


def test_exact_phrasings_only(db):
    RA.seed(db)
    db.commit()
    assert RA.find(db, "Do new immigrants get an Arnona discount?")[0].id == "A-ARN-0001"   # case and punctuation
    # the bank question it answers, in its own wording (any language)
    assert RA.find(db, "Положена ли мне скидка на арнону как новому репатрианту?")[0].id == "A-ARN-0001"
    # similar meaning is not enough: no semantic matching
    assert RA.find(db, "Is there an arnona discount for new immigrants?")[0] is None
    assert RA.find(db, "Do new immigrants get an arnona discount in Haifa?")[0] is None


def test_the_cards_own_question_matches_exactly(db):
    RA.seed(db)
    a = db.get(RA.ReviewedAnswer, "A-HEB-0002")
    assert RA.find(db, a.question_he)[0].id == "A-HEB-0002"
    assert RA.find(db, "  " + a.question_he.rstrip("?") + " ")[0].id == "A-HEB-0002"


def test_disabled_answer_is_not_found(db):
    RA.seed(db)
    db.get(RA.ReviewedAnswer, "A-HEB-0002").status = "disabled"
    db.commit()
    assert RA.find(db, "איפה אפשר ללמוד עברית באולפן?")[0] is None


def test_chat_returns_the_approved_answer_with_its_sources(client, db):
    RA.seed(db)
    a = db.get(RA.ReviewedAnswer, "A-ARN-0001")
    RA.approve(a, "tester")
    db.commit()
    r = client.post("/api/public/chat", json={"question": alias("he", "A-ARN-0001"), "language": "he"}).json()
    assert r["status"] == "answered" and r["answer"] == a.answer_he and r["answer_path"] == "reviewed"
    assert r["sources"][0]["url"] == a.source_refs[0]["url"]


def test_admin_flow(client, admin):
    rows = client.get("/api/admin/reviewed-answers", headers=admin).json()
    assert len(rows) == 2 and all(r["status"] == "draft" for r in rows)
    r = client.post("/api/admin/reviewed-answers/A-ARN-0001/approve", headers=admin).json()
    assert r["status"] == "approved" and r["served_in"] == ["he"]
    r = client.put("/api/admin/reviewed-answers/A-ARN-0001/translations/ru", headers=admin,
                   json={"text": "Новые репатрианты в Нетании получают скидку на арнону.", "approve": True}).json()
    assert r["served_in"] == ["he", "ru"] and r["translations"]["ru"]["status"] == "approved"
    r = client.put("/api/admin/reviewed-answers/A-ARN-0001", headers=admin, json={"source_refs": [{"url": "http://x"}]})
    assert r.status_code == 422
    m = client.post("/api/admin/reviewed-answers/match", headers=admin,
                    json={"question": alias("en", "A-ARN-0001"), "language": "ru"}).json()
    assert m == {"answer_id": "A-ARN-0001", "how": "exact", "served": True}
    assert client.post("/api/admin/reviewed-answers/A-ARN-0001/translate", headers=admin).status_code in (404, 405)
