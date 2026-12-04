"""The exact-match public FAQ fast path: approved, fresh, first-turn, public, exact phrasing only (no fuzzy guessing).
Uses its own small entry file (the shipped one is empty while the knowledge base is rebuilt)."""
from __future__ import annotations

import json
from datetime import date

import pytest

from mks import smart_faq as F

ENTRY = {"id": "faq-arnona-en", "record_id": "KB-001", "provider_id": "05", "language": "en",
         "question": "Do new immigrants get an arnona discount?", "aliases": ["Arnona discount for olim"],
         "answer": "Yes: new immigrants get an arnona discount for one year.", "canonical_text": "x",
         "source_title": "Arnona", "source_url": "https://www.netanya.muni.il/arnona", "source_basis": "x",
         "category": "arnona", "source_checked_on": "2026-12-01", "expires_on": "2026-12-31"}


@pytest.fixture
def faq(tmp_path, monkeypatch):
    p = tmp_path / "smart_faq.json"
    p.write_text(json.dumps([ENTRY]), encoding="utf-8")
    monkeypatch.setattr(F, "DATA", p)
    F.entries.cache_clear()
    F.index.cache_clear()
    yield {ENTRY["id"]: F.fingerprint(ENTRY)}
    F.entries.cache_clear()
    F.index.cache_clear()


def test_exact_match_and_every_negative_path(faq):
    args = dict(history=[], collections=["public"], approvals=faq, today=date(2026, 12, 3))
    q = ENTRY["question"]
    assert F.match(q, "en", **args) == ENTRY
    assert F.match("  do new immigrants get an ARNONA discount ", "en", **args) == ENTRY     # case, spaces, '?'
    assert F.match("arnona discount for olim!", "en", **args) == ENTRY                       # an alias
    assert F.match(q + " 2027", "en", **args) is None                                         # qualifiers are kept
    assert F.match("Is there an arnona discount for new immigrants?", "en", **args) is None   # no meaning match
    assert F.match(q, "en", **{**args, "history": [{"role": "user", "content": "prior"}]}) is None
    assert F.match(q, "en", **{**args, "collections": ["private"]}) is None
    assert F.match(q, "en", **{**args, "approvals": {}}) is None
    assert F.match(q, "en", **{**args, "approvals": {ENTRY["id"]: "wrong"}}) is None
    assert F.match(q, "en", **{**args, "today": date(2027, 1, 1)}) is None                   # expired
    assert F.match(q, "en", **{**args, "today": date(2026, 11, 30)}) is None                 # before the source check
    assert all(F.match(q, other, **args) is None for other in ("he", "fr", "es", "ru", "am"))


def test_events_cite_the_source(faq):
    src = {"n": 1, "record_id": ENTRY["record_id"], "url": ENTRY["source_url"]}
    ev = list(F.events(ENTRY, src, ENTRY["question"]))
    assert ev[0]["verified"] and ev[2]["answer"].endswith("[1]") and ev[2]["answer_path"] == "smart_faq"


def test_approvals_manifest(tmp_path):
    assert F.read_approvals(None) == {}
    assert F.read_approvals(str(tmp_path / "missing.json")) == {}
    p = tmp_path / "approvals.json"
    p.write_text(json.dumps({"a": "b"}))
    assert F.read_approvals(str(p)) == {"a": "b"}


def test_the_shipped_file_loads():
    F.entries.cache_clear()
    F.index.cache_clear()
    assert isinstance(F.entries(), tuple) and isinstance(F.index(), dict)
