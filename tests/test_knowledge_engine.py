"""Netanya crawl (several sections, case-insensitive), page dates, source config, record extraction, keyword stems."""
from __future__ import annotations

from datetime import date

from mks.connectors import web
from mks.connectors.base import SyncContext
from mks.security.ssrf import FetchResult


def test_crawler_several_sections_case_insensitive(monkeypatch):
    pages = {
        "https://city.example/Residents/Arnona/Pages/default.aspx":
            '<a href="/residents/arnona/x/Pages/Olim.aspx">olim</a><a href="/News/n.aspx">news</a>'
            '<a href="/Residents/Arnona/Pages/{{FixUrl(f.Link)}}">tpl</a><a href="/Pages/Search.aspx?k=x">s</a>',
        "https://city.example/residents/arnona/x/Pages/Olim.aspx": "<main>תאריך 08/07/2026 discount page</main>",
        "https://city.example/en/Pages/default.aspx": "<main>English home</main>",
    }
    fetched = []

    def fake_get(url, **kw):
        fetched.append(url)
        if url.endswith("robots.txt"):
            return FetchResult(url, 404, {}, b"")
        return FetchResult(url, 200, {"content-type": "text/html"},
                           f"<html><body>{pages.get(url, '')}</body></html>".encode())

    monkeypatch.setattr(web, "safe_get", fake_get)
    monkeypatch.setattr(web, "validate_url", lambda u: (u, "93.184.216.34"))
    conn = web.WebsiteSectionConnector()
    cfg = conn.validate_config({"start_urls": ["https://city.example/Residents/Arnona/Pages/default.aspx",
                                               "https://city.example/en/Pages/default.aspx"],
                                "path_prefixes": ["/residents/arnona/", "/en/"], "max_depth": 2, "max_pages": 20})
    items = [i for i in conn.items(SyncContext(source_id=1, config=cfg, secrets={})) if hasattr(i, "extracted")]
    assert "https://city.example/residents/arnona/x/Pages/Olim.aspx" in fetched      # other letter case, same section
    assert "https://city.example/en/Pages/default.aspx" in fetched                    # second start URL
    assert not any("News" in u or "{{" in u or "%7B" in u or "Search" in u for u in fetched)
    olim = next(i for i in items if i.url.endswith("Olim.aspx"))
    assert olim.effective_date == date(2026, 7, 8)


def test_old_single_start_url_config_still_valid(monkeypatch):
    monkeypatch.setattr(web, "validate_url", lambda u: (u, "93.184.216.34"))
    cfg = web.WebsiteSectionConnector().validate_config({"start_url": "https://city.example/services/"})
    assert cfg["start_urls"] == ["https://city.example/services/"] and cfg["path_prefixes"] == ["/services/"]








def test_source_config_keeps_pipeline_settings(monkeypatch):
    """The connector validates its own keys; the rule-extraction settings must survive."""
    import pytest
    from fastapi import HTTPException

    from mks.api.routers.sources import _validate_config
    from mks.models import SourceType
    monkeypatch.setattr(web, "validate_url", lambda u: (u, "93.184.216.34"))
    cfg = _validate_config(SourceType.website_section, {"start_url": "https://city.example/a/",
                                                        "rules_extraction": "heuristic", "rules_max_per_document": "5"})
    assert cfg["rules_extraction"] == "heuristic" and cfg["rules_max_per_document"] == 5
    with pytest.raises(HTTPException):
        _validate_config(SourceType.url, {"urls": ["https://city.example/"], "rules_extraction": "everything"})






def test_record_title_is_searchable_and_summary_disclaimer_is_dropped():
    import json
    from types import SimpleNamespace

    from mks.connectors.data import FilesConnector
    from mks.extract import strip_boilerplate
    rec = {"id": "KB-012", "title": "רכישת דירה — סיוע במשכנתא",
           "text": "תקציר מידע שנערך על בסיס מקור ציבורי; נבדק ב-02.12.2026.\nהלוואת משכנתא בתנאים מועדפים."}
    f = SimpleNamespace(id=1, filename="kb.jsonl")
    item = next(FilesConnector()._records(f, (json.dumps(rec, ensure_ascii=False) + "\n").encode()))
    text = strip_boilerplate(item.extracted.text)
    assert text.startswith("רכישת דירה — סיוע במשכנתא\n") and "תקציר מידע" not in text


def test_hebrew_prefix_stems_for_keyword_search():
    from mks.retrieval import _he_stem, _tsq_word
    assert _he_stem("בארנונה") == "ארנונה" and _he_stem("במשכנתא") == "משכנתא" and _he_stem("לעולים") == "עולים"
    assert _he_stem("הטבה") == "הטבה"          # 'טבה' is not a word: stems keep at least four letters
    from mks.retrieval import he_root, he_roots
    assert all("הנח" in he_roots(w) for w in ("הנחה", "הנחת", "הנחות", "בהנחה", "וההנחות"))
    assert he_root("עולים") == he_root("לעולים") == he_root("עולה") == "עול" and he_root("זכאים") == "זכא"
    assert _tsq_word("arnona") == "arnona:*" and _tsq_word("id") == "id" and "הנח:*" in _tsq_word("הנחות")


def test_rule_cues_are_heuristic_candidates_only():
    from mks.rule_cues import extract_rules
    text = ("Residents aged 67 and over are entitled to a discount of 30% on arnona. "
            "The municipal library is open on Sunday.")
    rules = extract_rules(text, "Arnona", mode="heuristic")
    assert rules and all(r["method"] == "heuristic" for r in rules)
    assert any("67" in r["rule_text"] for r in rules) and not any("library" in r["rule_text"] for r in rules)
    assert extract_rules(text, "Arnona", mode="off") == []


def test_conflict_similarity_is_word_overlap():
    from mks.conflicts import overlap, words
    a = words("Residents aged 67 and over get a 30% arnona discount")
    b = words("Residents aged 67 and over get a 25% arnona discount")
    c = words("Parking permits are issued by the parking department")
    assert overlap(a, b) > 0.5 > overlap(a, c)


def test_written_answers_keep_only_sentences_whose_numbers_are_in_the_sources():
    from mks.llm import grounded, sentences
    src = "הנחה בשיעור של 81% על שטח של עד 100 מ\"ר. טלפון: 09-9678142. יום רביעי, 9.12.2026, 10:00–14:00."
    assert grounded("עולה חדש זכאי להנחה של 81% על עד 100 מ\"ר [1].", src)
    assert grounded("התקשרו לטלפון 09-9678142.", src) and grounded("היריד ב-9.12.2026 בשעה 10:00.", src)
    assert not grounded("ההנחה היא 90% [1].", src)            # an invented figure
    assert not grounded("התקשרו ל-09-9999999.", src)
    assert grounded("מתוך 120 מ\"ר שלכם, 20 מ\"ר מחויבים במלואם.", "דירה של 120 מ\"ר\n" + src)   # 120 - 100
    out = list(sentences(iter(["ההנחה היא 81%. ", "ואולי ", "90% לגמלאים. ", "פנו לאגף הקליטה."]), src))
    assert out == ["ההנחה היא 81%.", "פנו לאגף הקליטה."]


def test_index_holds_hebrew_words_also_without_their_prefix_letter():
    from mks.retrieval import search_text
    t = search_text("הנחה בארנונה לעולים חדשים", "הנחה בארנונה בנתניה")
    assert {"בארנונה", "ארנונה", "עולים", "נתניה"} <= set(t.split())


def test_hebrew_day_ranges_get_their_meaning_for_the_model():
    from mks.llm import _days
    assert _days("קבלת קהל בימים א'–ה' בתיאום מראש") == "קבלת קהל בימים א'–ה' (Sunday–Thursday) בתיאום מראש"


def test_answer_sentences_in_another_script_are_dropped():
    from mks.llm import script_ok, sentences
    assert not script_ok("አዲስ مهاجر በናታንያ ከተማ የአርኖና ቅናሽ 81% ነው", "am")      # an Arabic word in Amharic
    assert script_ok("አዲስ ኦሌ በናታንያ የአርኖና ቅናሽ 81% ነው", "am")
    assert script_ok("Адрес: יואל סולומון 4, נתניה", "ru") and not script_ok("Скидка ቅናሽ 81%", "ru")
    assert list(sentences(iter(["ቅናሹ 81% ነው። ", "ለአዲስ مهاجر ብቻ። "]), "81%", "am")) == ["ቅናሹ 81% ነው።"]


def test_hebrew_speech_text_reads_times_days_references_and_olim_abbreviations():
    from mks.speech.text import speakable
    said = speakable("קבלת קהל בימים א'–ה', 10:00–14:00 [1]. מלש\"בים ושכ\"ד.", "he")
    assert "ראשון עד חמישי" in said and "עשר עד ארבע עשרה" in said and "אפס" not in said and "אחת" not in said
    assert "מיועדים לשירות ביטחון" in said and "שכר דירה" in said
