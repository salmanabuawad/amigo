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
    assert R.APPLICABILITY["possibly_applicable"]["he"] in deltas        # the notice is code, not model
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
