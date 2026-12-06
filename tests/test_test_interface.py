"""The public text testing interface (/test, /api/test/chat): the production conversation, without JavaScript,
cookies or voice; server-issued sessions; nothing stored; administrators can switch it off."""
from sqlalchemy import func, select

from mks import appsettings
from mks import test_interface as T
from mks.models import KnowledgeGap


def test_json_get_and_post_use_the_conversation(client):
    r = client.get("/api/test/chat", params={"q": "hello"})
    assert r.status_code == 200, r.text
    d = r.json()
    for k in ("question", "answer", "detected_language", "response_language", "session_id", "response_time_ms",
              "knowledge_sources", "detected_rights_domains", "status", "error_message"):
        assert k in d
    assert d["status"] == d["response_status"] == "answered" and d["pipeline_status"] == "smalltalk" and d["response_language"] == "en" and "Amigo" in d["answer"]
    r = client.post("/api/test/chat", json={"question": "שלום", "session_id": d["session_id"]})
    d2 = r.json()
    assert d2["session_id"] == d["session_id"] and d2["response_language"] == "he"
    assert len(T.history(d["session_id"])) == 4


def test_manual_language_is_used(client):
    d = client.get("/api/test/chat", params={"q": "hello", "lang": "fr"}).json()
    assert d["response_language"] == "fr" and d["detected_language"] == "en" and "Bonjour" in d["answer"]


def test_session_ids_are_issued_by_the_server(client):
    d = client.get("/api/test/chat", params={"q": "hello", "session_id": "chosen-by-me-1234567"}).json()
    assert d["session_id"] != "chosen-by-me-1234567" and "notice" in d


def test_limits(client):
    assert client.get("/api/test/chat", params={"q": ""}).status_code == 400
    r = client.get("/api/test/chat", params={"q": "x" * (T.MAX_QUESTION + 1)})
    assert r.status_code == 400 and r.json()["status"] == "invalid"


def test_unanswered_questions_are_not_recorded(client, db):
    d = client.get("/api/test/chat", params={"q": "zzqx קקקק unknown topic 123456789"}).json()
    assert d["status"] == d["response_status"] in ("out_of_scope", "insufficient_knowledge") and d["pipeline_status"] == "no_knowledge" and d["answer"]
    assert db.scalar(select(func.count()).select_from(KnowledgeGap)) == 0


def test_html_works_without_javascript(client):
    r = client.get("/test", params={"q": "hello"})
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    html = r.text
    assert "<script" not in html and 'id="answer"' in html and "Amigo Netanya" in html
    assert 'method="post" action="/test"' in html and "personal or sensitive" in html
    sid = html.split('name="session_id" value="')[1].split('"')[0]
    r = client.post("/test", data={"q": "thanks", "session_id": sid, "lang": "auto"})
    assert r.status_code == 200 and r.text.count('class="turn"') == 2
    r = client.post("/test", data={"end": sid})
    assert T.history(sid) == [] and "Examples" in r.text


def test_html_escapes_the_question(client):
    r = client.get("/test", params={"q": "<script>alert(1)</script>"})
    assert "<script>alert" not in r.text and "&lt;script&gt;" in r.text


def test_administrators_can_switch_it_off(client, admin, db):
    assert client.put("/api/admin/settings/test_interface", headers=admin, json={"enabled": False}).status_code == 200
    appsettings._cache.clear()
    assert client.get("/api/test/chat", params={"q": "hello"}).status_code == 503
    assert client.get("/test").status_code == 503
    client.put("/api/admin/settings/test_interface", headers=admin, json={"enabled": True})
    appsettings._cache.clear()
    assert client.get("/api/test/chat", params={"q": "hello"}).status_code == 200


def test_head_does_not_ask(client):
    assert client.head("/test", params={"q": "hello"}).status_code == 200
    assert client.head("/api/test/chat", params={"q": "hello"}).status_code == 200


def test_bypass_cache_and_utf8_aliases(client):
    d = client.get("/api/test/chat?question=%D7%A9%D7%9C%D7%95%D7%9D&language=auto&bypass_cache=true").json()
    assert d["question"] == "שלום" and d["bypass_cache"] is True and d["response_language"] == "he"
    r = client.get("/test", params={"q": "привет", "bypass_cache": "true"})
    assert r.status_code == 200 and "bypassed" in r.text and r.headers["cache-control"].startswith("no-store") and "request id" in r.text and "/test/suite" in r.text


def test_a_stated_aliyah_date_is_answered(client):
    """Regression (QA 2026-12-05): a question with an aliyah date crashed the pipeline."""
    d = client.get("/api/test/chat", params={"q": "עליתי באפריל 2025. מאיזה חודש אקבל סיוע בשכר דירה?"}).json()
    assert d["status"] != "error" and d["answer"]


def test_stabilization_rules():
    """AMIGO_STABILIZATION_PATCH, as integrated: date windows, returning residents, conflict notice, Hebrew render."""
    from datetime import date

    from mks import answer_builder as AB
    from mks import rights_records as RR
    rent = RR.by_id("rent-assistance-olim")
    if rent is None:          # records ship with the package; skip in a checkout without them
        return
    far = RR.for_aliyah_date(rent, (date(1995, 1, 1), date(1995, 1, 31)))
    assert far["variants"] or far.get("_date_no_match") is not None
    assert not any(r.get("id", "").startswith("customs-returning") for r in RR.find("עד מתי יש לי פטור ממכס עליתי", ["11"]))
    assert AB.conflict_notice(rent, "en") is None                 # only a phone-number disagreement: no notice
    ulpan = RR.by_id("ulpan-government-olim")
    # an unresolved disagreement on a core fact gives the notice (the real ones were resolved on 2026-12-06)
    disputed = {**ulpan, "conflicts": [{"field": "duration", "values": ["a", "b"], "resolved": False,
                                        "verify_with_he": "משרד העלייה והקליטה *2994"}]}
    assert "differ" in (AB.conflict_notice(disputed, "en") or "")
    assert AB.conflict_notice(ulpan, "en") is None                # resolved by policy: no notice
    one = next(r for r in RR.records() if AB.publishable(r) and len(r.get("variants") or []) == 1)
    assert one["name_he"] in AB.render_he(one)


def test_thank_you_is_marked_for_ending_the_session(client):
    """Owner's rule (2026-12-05): a thank-you ends the resident's session; the server marks it."""
    r = client.post("/api/public/chat/stream", json={"question": "תודה רבה", "history": []})
    assert '"smalltalk": "thanks"' in r.text


def test_voice_session_settings(client, admin):
    """Portal → Assistant → Voice sessions: validated, and given to the resident app."""
    d = client.get("/api/public/config").json()["voice_session"]
    assert d["detect_language"] == "first_question" and d["max_question_seconds"] == 15 and d["end_on_thanks"] is True
    assert d["end_when_nobody_present"] is False
    r = client.put("/api/admin/settings/voice_session", headers=admin, json={"max_question_seconds": 60})
    assert r.status_code == 422
    r = client.put("/api/admin/settings/voice_session", headers=admin,
                   json={"detect_language": "every_question", "max_question_seconds": 20, "end_after_idle_seconds": 0})
    assert r.status_code == 200, r.text
    from mks import appsettings
    appsettings._cache.clear()
    d = client.get("/api/public/config").json()["voice_session"]
    assert d["detect_language"] == "every_question" and d["max_question_seconds"] == 20 and d["end_after_idle_seconds"] == 0


def test_unclear_speech_is_recognised():
    """Noise / uncertain words → ask to repeat (calibrated thresholds)."""
    from mks.speech import unclear
    assert unclear({"words": 0, "events": 1, "mean_logprob": None, "low_share": None, "language_probability": 0.45})
    assert unclear({"words": 6, "mean_logprob": -0.9, "low_share": 0.5, "language_probability": 1.0})
    # real speech (iPhone, 2026-12-06): a 2-word question with one uncertain word is understood, not rejected
    assert unclear({"words": 2, "mean_logprob": -0.43, "low_share": 1.0, "language_probability": 0.97}) is None
    assert unclear({"words": 6, "mean_logprob": -0.5, "low_share": 0.7, "language_probability": 0.9})
    assert unclear({"words": 6, "mean_logprob": -0.09, "low_share": 0.0, "language_probability": 1.0}) is None
    assert unclear({"words": 11, "mean_logprob": -0.05, "low_share": 0.09, "language_probability": 0.96}) is None
    assert unclear(None) is None


def test_unfinished_sentences_are_never_shown():
    """Regression (external QA, d10-08 / d05-02): a sentence cut off by the token limit is dropped."""
    from mks.llm import complete_sentence, sentences, strip_bad_citations
    src = "הנחה של 81% על עד 100 מ\"ר"
    out = list(sentences(iter(["ההנחה היא 81% [1]. ההנחה חלה על עד 100 מ\"ר ו"]), src, "he"))
    assert out == ["ההנחה היא 81% [1]."]
    assert complete_sentence("Готово [1].") and complete_sentence("Готово [1]") and not complete_sentence("Для подачи")
    assert strip_bad_citations("Факт [3].", 2) == "Факт." and strip_bad_citations("Факт [1, 3].", 2) == "Факт [1]."
