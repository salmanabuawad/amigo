"""Reviewed answers: served as they are only after staff approval, per language, while unchanged; clear matches only."""
from __future__ import annotations

import pytest

from mks import reviewed_answers as RA
from mks import rights as R

DATA = RA.load_file()


def alias(lang: str, answer_id: str) -> str:
    return next(a["text"] for a in DATA["aliases"] if a["lang"] == lang and a["answer_id"] == answer_id)


def test_file_has_the_48_drafts_with_sources():
    assert len(DATA["answers"]) == 48
    assert all(a["source_refs"] and a["answer_he"] for a in DATA["answers"])
    assert all(a["independent_verification_date"] is None for a in DATA["answers"])


def test_drafts_are_never_served(db):
    assert RA.seed(db) == 48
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
    assert RA.match(db, alias("en", "A-ARN-0001"), "en", []) is None     # a machine draft is not served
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


class _Sem:
    def __init__(self, hits):
        self.hits = hits

    def search(self, text, k=5):
        return self.hits


def test_meaning_match_needs_a_clear_winner(db, monkeypatch):
    RA.seed(db)
    a = db.get(RA.ReviewedAnswer, "A-ARN-0001")
    q1 = a.question_ids[0]
    monkeypatch.setattr(R, "_sem", _Sem([(q1, 0.91), ("ABS-0001", 0.80)]))
    assert RA.find(db, "Положена ли мне скидка на арнону как новому репатрианту?")[0].id == "A-ARN-0001"
    monkeypatch.setattr(R, "_sem", _Sem([(q1, 0.90), ("ABS-0001", 0.89)]))        # another answer nearly as close
    assert RA.find(db, "x y z")[0] is None
    monkeypatch.setattr(R, "_sem", _Sem([(q1, 0.80)]))                             # not close enough
    assert RA.find(db, "x y z")[0] is None


def test_chat_returns_the_approved_answer_with_its_sources(client, db):
    RA.seed(db)
    a = db.get(RA.ReviewedAnswer, "A-ARN-0001")
    RA.approve(a, "tester")
    db.commit()
    r = client.post("/api/public/chat", json={"question": alias("he", "A-ARN-0001"), "language": "he"}).json()
    assert r["status"] == "answered" and r["answer"] == a.answer_he
    assert r["sources"][0]["url"] == a.source_refs[0]["url"]


def test_admin_flow(client, admin):
    rows = client.get("/api/admin/reviewed-answers", headers=admin).json()
    assert len(rows) == 48 and all(r["status"] == "draft" for r in rows)
    r = client.post("/api/admin/reviewed-answers/A-ARN-0001/approve", headers=admin).json()
    assert r["status"] == "approved" and r["served_in"] == ["he"]
    r = client.put("/api/admin/reviewed-answers/A-ARN-0001/translations/ru", headers=admin,
                   json={"text": "Новые репатрианты в Нетании получают скидку на арнону.", "approve": True}).json()
    assert r["served_in"] == ["he", "ru"]
    r = client.put("/api/admin/reviewed-answers/A-ARN-0001", headers=admin, json={"source_refs": [{"url": "http://x"}]})
    assert r.status_code == 422


def test_verified_answer_is_replayed_from_the_cache(db, monkeypatch):
    """The same first question, same knowledge: the second answer comes from the cache (no pipeline run)."""
    from mks import conversation as C
    from mks.config import get_settings

    monkeypatch.setattr(get_settings(), "answer_cache", True)
    C._answer_cache = None
    calls = []

    def fake(db, question, **kw):
        calls.append(question)
        yield {"type": "language", "language": "he"}
        yield {"type": "sources", "verified": True, "sources": [{"n": 1, "url": "https://www.gov.il/x"}]}
        yield {"type": "delta", "text": "תשובה"}
        yield {"type": "done", "status": "answered", "answer": "תשובה [1]", "language": "he"}

    monkeypatch.setattr(C, "_chat_events", fake)
    kw = dict(language="he", history=[], collections=["public"], caller="t")
    first = list(C.chat_events(db, "מה זה סל קליטה?", **kw))
    second = list(C.chat_events(db, "מה זה סל קליטה ?", **kw))
    assert calls == ["מה זה סל קליטה?"]
    assert second[-1]["answer"] == first[-1]["answer"] and second[-1]["answer_path"] == "cache"
    list(C.chat_events(db, "מה זה סל קליטה?", language="he", history=[{"role": "user", "content": "x"}],
                       collections=["public"], caller="t"))
    assert len(calls) == 2                      # a follow-up in a conversation is never served from the cache


def test_the_cards_own_question_matches_exactly(db):
    RA.seed(db)
    a = db.get(RA.ReviewedAnswer, "A-HEB-0002")
    assert RA.find(db, a.question_he)[0].id == "A-HEB-0002"


def test_a_close_match_is_not_blocked_by_an_uncovered_neighbour(db, monkeypatch):
    RA.seed(db)
    q1 = db.get(RA.ReviewedAnswer, "A-HEB-0002").question_ids[0]
    monkeypatch.setattr(R, "_sem", _Sem([(q1, 0.93), ("HED-0049", 0.92)]))      # HED-0049 has no card
    assert RA.find(db, "x y z")[0].id == "A-HEB-0002"
    monkeypatch.setattr(R, "_sem", _Sem([(q1, 0.88), ("HED-0049", 0.87)]))      # weaker: stay careful
    assert RA.find(db, "x y z")[0] is None
