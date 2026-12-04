"""The three-layer engine (mks/engine): incremental index, Hebrew keyword search, domain filter, and layer C's
sentence grounding / fallbacks with a scripted model. Needs the `rag` extra (Haystack)."""
from __future__ import annotations

import copy
import os

import pytest

pytest.importorskip("haystack")
pytest.importorskip("haystack_integrations.document_stores.pgvector")

from mks import rights_engine as R  # noqa: E402
from mks.ai.embeddings import HashEmbedder  # noqa: E402
from mks.engine import answer as A  # noqa: E402
from mks.engine.index import store, sync  # noqa: E402
from mks.engine.retrieval import HybridRetriever  # noqa: E402

DSN = os.environ["MKS_TEST_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
TABLE = "amigo_rights_test"


@pytest.fixture(scope="module")
def setup():
    emb = HashEmbedder(1024)
    recs = R.load()
    ds = store(1024, DSN, table=TABLE)
    ds.delete_all_documents()
    import psycopg
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute(f"DROP TABLE IF EXISTS {TABLE}_versions")
    rep = sync(recs, ds, emb)
    retr = HybridRetriever(ds, DSN, embedder=emb, top_k=3, table=TABLE)
    return recs, ds, emb, retr, rep


def test_incremental_sync(setup):
    recs, ds, emb, _, first = setup
    assert (first.added, first.updated, first.removed) == (375, 0, 0)
    again = sync(recs, ds, emb)
    assert (again.added, again.updated, again.unchanged, again.removed) == (0, 0, 375, 0)
    changed = copy.copy(recs)
    r = copy.copy(changed["FAIR-033"])
    r.description += " (עודכן)"
    changed["FAIR-033"] = r
    del changed["FAIR-034"]
    rep = sync(changed, ds, emb)
    assert (rep.added, rep.updated, rep.removed) == (0, 1, 1)
    rep = sync(recs, ds, emb)                       # back to the original
    assert (rep.added, rep.updated, rep.removed) == (1, 1, 0)
    assert ds.count_documents() == 375
    import psycopg                                  # every change is in the version history, nothing lost
    with psycopg.connect(DSN) as c, c.cursor() as cur:
        cur.execute(f"SELECT version, change FROM {TABLE}_versions WHERE record_id = 'FAIR-033' ORDER BY version")
        assert [c for _, c in cur.fetchall()] == ["added", "updated", "updated"]
        cur.execute(f"SELECT version, change, content FROM {TABLE}_versions WHERE record_id = 'FAIR-034' ORDER BY version")
        hist = cur.fetchall()
        assert [h[1] for h in hist] == ["added", "removed", "added"] and hist[1][2] is None


def test_keyword_search_finds_record(setup):
    _, _, _, retr, _ = setup
    docs = retr.keyword.run(query="כמה הנחה בארנונה מקבל עולה חדש בנתניה ולכמה זמן?")["documents"]
    assert "FAIR-032" in [d.id for d in docs[:5]]
    # Hebrew prefixes: "בארנונה" finds records that write "ארנונה"
    assert retr.keyword.run(query="בארנונה")["documents"]


def test_domain_filter_and_fallback(setup):
    _, _, _, retr, _ = setup
    got = retr.run("How much is the arnona discount for new immigrants?", "en")
    assert 3 in got.domains and got.filtered            # "immigrants" also names domain 1: the filter is a union
    assert all(d.meta["domain"] in got.domains for d in got.documents)
    got = retr.run("something unrelated", "en")
    assert got.domains == [] and not got.filtered and got.documents


def _scripted(text=None, error=None):
    def fake(cfg, messages, out):
        if error:
            out.put(("error", error))
            return
        for i in range(0, len(text), 7):
            out.put(("chunk", text[i:i + 7]))
        out.put(("end", None))
    return fake


def _run(setup, monkeypatch, reply=None, error=None, question="כמה הנחת ארנונה מגיעה לעולה חדש בנתניה?",
         language="he"):
    recs, _, _, retr, _ = setup
    monkeypatch.setattr(A, "_stream_llm", _scripted(reply, error))
    eng = A.Engine(retr, recs, A.Settings(min_vector_score=0.0))
    trace = A.Trace()
    events = list(eng.events(None, question, language=language, trace=trace))
    return events, trace


def test_grounded_sentences_stream_and_ungrounded_are_dropped(setup, monkeypatch):
    recs = setup[0]
    content = A.layer_b_text([recs["FAIR-032"]], "he")
    pct = next(w for w in content.split() if w.rstrip("%.,").isdigit() and "%" in w) if "%" in content else None
    good = f"ההנחה מפורטת ברשומה [1]. "
    bad = "ההנחה היא 99% לעשר שנים [1]."
    events, trace = _run(setup, monkeypatch, good + bad)
    kinds = [e["type"] for e in events]
    assert kinds[0] == "language" and kinds[1] == "sources" and kinds[-1] == "done"
    deltas = "".join(e["text"] for e in events if e["type"] == "delta")
    assert "99%" not in deltas and "ההנחה מפורטת ברשומה" in deltas
    assert trace.dropped == ["ההנחה היא 99% לעשר שנים ."] or any("99%" in d for d in trace.dropped)
    assert R.APPLICABILITY["under_review"]["he"] in deltas               # notices are code, not model
    done = events[-1]
    assert done["status"] in ("answered", "partial") and trace.layer == "C"
    assert "first_sentence_ms" in trace.timings and trace.prompt_chars > 0
    del pct


def test_no_answer_and_clarify(setup, monkeypatch):
    events, trace = _run(setup, monkeypatch, A.NO_ANSWER)
    assert events[-1]["status"] == "no_knowledge" and trace.layer == "C:no_knowledge"
    events, trace = _run(setup, monkeypatch, "על איזו הנחה אתם שואלים?")
    assert events[-1]["status"] == "clarify"


def test_model_down_falls_back_to_layer_b(setup, monkeypatch):
    events, trace = _run(setup, monkeypatch, error=RuntimeError("ollama down"))
    assert trace.layer == "B:fallback" and events[-1]["status"] == "answered"
    assert events[-1]["answer"]


def test_wrong_language_sentence_is_dropped(setup, monkeypatch):
    events, trace = _run(setup, monkeypatch, "Это ответ на русском языке про скидку [1].", language="en",
                         question="How much arnona discount does a new immigrant get?")
    assert trace.dropped and events[-1]["status"] == "no_knowledge"


def test_notices_and_answer_tidying(setup):
    recs, _, _, retr, _ = setup
    eng = A.Engine(retr, recs)
    doc = lambda rid: type("D", (), {"meta": {"record_id": rid}})()   # noqa: E731
    assert eng._is_right(doc("FAIR-032"))            # arnona discount: a benefit -> "may apply to you"
    assert not eng._is_right(doc("FAIR-202"))        # the absorption department's phone: no benefit notice
    assert A._similar("ניתן ליצור קשר בטלפון 09-9678142 לתיאום", "הטלפון של האגף הוא 09-9678142")
    assert not A._similar("מוקד המידע הוא *2994", "הטלפון של האגף הוא 09-9678142")
    assert A._CITE.sub("", "ברחוב 12 [1, 3].") == "ברחוב 12."
    from datetime import date
    fair = "האולפן ברחוב 12. ביריד אפשר לפנות לדוכן הביטוח הלאומי. יריד תעסוקה עירוני."
    assert "ביריד" in A.for_model(fair, date(2026, 12, 4))            # before the fair its lines are useful
    after = A.for_model(fair, date(2026, 12, 10))
    assert "ביריד" not in after and "יריד תעסוקה" in after and "האולפן" in after


def test_official_names_only_when_present():
    from mks.engine.names import names_for
    out = names_for("יש לפנות לביטוח הלאומי ולקופת חולים", "es")
    assert "Bituaj Leumí" in out and "kupat jolim" in out and "arnona" not in out
    assert names_for("ביטוח לאומי", "he") == ""


def test_hebrew_weekdays_are_explained():
    from mks.engine.names import names_for
    out = names_for("קבלת קהל בימים א'-ה' בתיאום מראש", "ru")
    assert "воскресенье" in out and "четверг" in out
    assert "воскресенье" not in names_for("אגף הקליטה", "ru")


def test_weekday_letters_localized_only_after_day_words():
    from mks.engine.names import localize_days
    assert localize_days("קבלת קהל בימים א'-ה' בתיאום", "ru") == "קבלת קהל בימים воскресенье-четверг בתיאום"
    assert localize_days("בימים ג' ו-ה' בשעות 9", "en") == "בימים Tuesday ו-Thursday בשעות 9"
    assert localize_days("מי שסיים עברית ברמה א'", "en") == "מי שסיים עברית ברמה א'"
    assert localize_days("בימים א'-ה'", "he") == "בימים א'-ה'"


def test_general_question_gets_the_domain_menu(setup):
    from mks.engine.menu import NAMES, is_general
    for q in ("מה הזכויות שלי?", "What are my rights?", "Quels sont mes droits ?", "¿Cuáles son mis derechos?",
              "Какие у меня права?", "መብቶቼ ምንድን ናቸው?", "What can you help me with?"):
        assert is_general(q), q
    for q in ("What are my rights as a lone soldier?", "מה הזכויות שלי בארנונה?", "How much is the arnona discount?"):
        assert not is_general(q), q
    assert all(len(v) == 15 for v in NAMES.values())
    recs, _, _, retr, _ = setup
    ev = list(A.Engine(retr, recs).events(None, "Какие у меня права?", language="ru", language_locked=True))
    assert ev[-1]["kind"] == "domain_menu" and "Скидки на арнону" in ev[-1]["answer"]


def test_direct_path_and_cache(setup, monkeypatch):
    recs, _, emb, retr, _ = setup
    eng = A.Engine(retr, recs)
    eng.index_titles()
    r = recs["FAIR-032"]
    m = eng.direct_match(r.title)                       # the record's own question: the record, no model
    assert m and m[0].id == "FAIR-032"
    calls = []
    monkeypatch.setattr(A, "_stream_llm", lambda *a, **k: calls.append(1))
    t = A.Trace()
    ev = list(eng.events(None, r.title, language="he", language_locked=True, trace=t))
    assert t.layer == "B:direct" and not calls and r.description in ev[-1]["answer"]
    t2 = A.Trace()                                      # the same question again: from the cache
    ev2 = list(eng.events(None, r.title, language="he", language_locked=True, trace=t2))
    assert t2.layer == "cache" and ev2[-1]["answer"] == ev[-1]["answer"] and ev2[0]["type"] == "language"
    assert eng.direct_match("something entirely different about the weather") is None


def test_empty_knowledge_base_answers_nothing_and_keeps_history(setup):
    recs, ds, emb, retr, _ = setup
    rep = sync({}, ds, emb)                                  # the knowledge base dropped
    assert rep.removed == 375 and ds.count_documents() == 0
    eng = A.Engine(retr, {})
    eng.index_titles()
    ev = list(eng.events(None, "כמה הנחת ארנונה מגיעה לעולה חדש?", language="he", language_locked=True))
    assert ev[-1]["status"] == "no_knowledge"
    import psycopg
    with psycopg.connect(DSN) as c, c.cursor() as cur:
        cur.execute(f"SELECT count(*) FROM {TABLE}_versions WHERE change = 'removed' AND record_id = 'FAIR-032'")
        assert cur.fetchone()[0] >= 1                        # the removal is in the history, the text before it too
    sync(recs, ds, emb)                                      # (restore for any later test)


def test_weekday_words_and_place_names_localized():
    from mks.engine.names import localize_days, localize_names
    assert localize_days("נתניה בימי שלישי וחמישי בין השעות 9:00", "ru") == "נתניה בימי вторник ו-четверг בין השעות 9:00"
    assert localize_days("ביום ראשון עד חמישי", "en") == "ביום Sunday עד Thursday"
    assert localize_days("בפעם השנייה", "en") == "בפעם השנייה"            # "שני" outside a day phrase stays
    out = localize_names('אצטדיון "מרים", רחוב המכביה, הביטוח הלאומי, ארנונה', "en")
    assert "Miriam Stadium" in out and "HaMaccabia Street" in out and "National Insurance" in out and "ארנונה" in out
    assert localize_names("אצטדיון \"מרים\"", "he") == "אצטדיון \"מרים\""
