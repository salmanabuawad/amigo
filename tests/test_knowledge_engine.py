"""Netanya crawl (several sections, case-insensitive), page dates, rights-card grounding, official-source lookup."""
from __future__ import annotations

from datetime import date

from mks.ai.rights import card_text, check_card
from mks.connectors import web
from mks.connectors.base import SyncContext
from mks.official_lookup import _path_words, query_tokens
from mks.security.ssrf import FetchResult

PAGE = ("עולה חדש, למשך שנה אחת מתוך 24 חודשים, זכאי להנחה בשיעור של 81% לדירה, עד גודל 100 מ''ר משטח דירתו. "
        "אישורים נדרשים: תעודת זהות ותעודת עולה.")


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


def test_rights_card_keeps_only_grounded_facts():
    card = {"has_benefit": True, "benefit": "הנחה בארנונה לעולים", "amount": "81%", "duration": "שנה מתוך 24 חודשים",
            "conditions": ["עד 100 מ''ר", "גיל 67 ומעלה"],            # 67 is not on the page: dropped
            "required_documents": ["תעודת זהות", "תעודת עולה"], "how_to_apply": [], "where": "טלפון 09-8888888",
            "quote": "זכאי להנחה בשיעור של 81% לדירה"}
    out = check_card(card, PAGE)
    assert out["amount"] == "81%" and out["conditions"] == ["עד 100 מ''ר"] and out["where"] == ""
    assert "מסמכים נדרשים: תעודת זהות; תעודת עולה" in card_text(out, "הנחות לעולים", "https://x")


def test_rights_card_rejects_invented_quote_or_no_benefit():
    assert check_card({"has_benefit": True, "benefit": "x", "quote": "משפט שלא מופיע בדף בכלל ולא קיים"}, PAGE) is None
    assert check_card({"has_benefit": False, "benefit": "x", "quote": "זכאי להנחה"}, PAGE) is None


def test_lookup_query_uses_hebrew_terms_for_other_languages():
    q = query_tokens("Is there an arnona discount for new immigrants?", "ארנונה הנחה עולה חדש עולים")
    assert {"ארנונה", "arnona", "olim"} <= q and "immigrants" not in q
    assert "arnona" in _path_words("https://www.netanya.muni.il/Residents/Arnona/CSRC/RPTD/Pages/OlimDiscounts.aspx")
    assert "olim discounts" in _path_words("https://www.netanya.muni.il/Residents/Arnona/CSRC/RPTD/Pages/OlimDiscounts.aspx")


def test_source_config_keeps_pipeline_settings(monkeypatch):
    """The connector validates its own keys; the rule-extraction settings must survive (they were dropped before,
    so every crawled page fell back to model-based rule extraction)."""
    import pytest
    from fastapi import HTTPException

    from mks.api.routers.sources import _validate_config
    from mks.models import SourceType
    monkeypatch.setattr(web, "validate_url", lambda u: (u, "93.184.216.34"))
    cfg = _validate_config(SourceType.website_section, {"start_url": "https://city.example/a/",
                                                        "rules_extraction": "card", "rules_max_per_document": "5"})
    assert cfg["rules_extraction"] == "card" and cfg["rules_max_per_document"] == 5
    with pytest.raises(HTTPException):
        _validate_config(SourceType.url, {"urls": ["https://city.example/"], "rules_extraction": "everything"})


def test_spoken_figures_must_be_in_the_sources_with_the_same_unit():
    from mks.conversation import _grounded
    ctx = ("זכאי להנחה בשיעור של 81% לדירה, עד גודל 100 מ''ר, למשך שנה אחת מתוך 24 חודשים. 6 נפשות ומעלה. "
           "15 ימים מתוך חודש. עד 3,507 ₪ לנפש. מוקד 106")
    for ok in ["Yes - 81% off for up to 100 square meters, for one year out of 24 months.",
               "Скидка 12 месяцев из 24 месяцев.", "81 % de réduction jusqu'à 100 m².", "Call 106 for details.",
               "עד 3,507 ₪ לנפש", "ለ100 ካሬ ሜትር 81% ቅናሽ"]:
        assert _grounded(ok, ctx), ok
    for bad in ["הסל ניתן למשך 6 חודשים לעולה.",          # '6 people' is not '6 months'
                "Olim may get public housing for 15 years.",  # '15 days' is not '15 years'
                "The discount is 90% for 2 years."]:
        assert not _grounded(bad, ctx), bad


def test_fragments_are_not_spoken_and_glossary_terms():
    from mks.ai.glossary import hebrew_terms
    from mks.conversation import _speakable
    assert not _speakable(". .") and not _speakable("olim2netanya.co.il") and not _speakable("106")
    assert _speakable("פנו למוקד 106.") and _speakable("ለተጨማሪ መረጃ ይጎብኙ።")
    assert "מענק" not in hebrew_terms("How do I open a bank account as a new immigrant?")   # 'immiGRANT'
    assert "קופת חולים" in hebrew_terms("Могу ли я зарегистрироваться в фонде здоровья в аэропорту?")
    assert "סל קליטה" in hebrew_terms("የመቀበያ ቅርጫቱን ለምን ያህል ጊዜ እቀበላለሁ?")
    assert "תושב חוזר" in hebrew_terms("¿Los residentes que regresan reciben una canasta de absorción?")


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
    assert _tsq_word("בארנונה") == "בארנונה | ארנונה" and _tsq_word("arnona") == "arnona"
