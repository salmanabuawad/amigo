"""The external QA API (/api/qa/ask): the production conversation by POST (JSON) or by URL (HTML / text / JSON),
caller-named synthetic sessions carrying follow-ups, never cached or indexed, not written to the chat log."""
from sqlalchemy import func, select

from mks.models import ChatLog


def test_post_returns_the_requested_shape(client):
    r = client.post("/api/qa/ask", json={"question": "hello", "language": "en", "session_id": "external-qa-001"})
    assert r.status_code == 200, r.text
    d = r.json()
    for k in ("answer", "language", "sources", "response_time_ms", "session_id"):
        assert k in d
    assert d["session_id"] == "external-qa-001" and d["language"] == "en" and d["answer"]
    assert "no-store" in r.headers["cache-control"] and "noindex" in r.headers["x-robots-tag"]


def test_named_session_carries_follow_ups_and_can_start_over(client):
    client.post("/api/qa/ask", json={"question": "hello", "session_id": "qa-follow"})
    d = client.post("/api/qa/ask", json={"question": "שלום", "session_id": "qa-follow"}).json()
    assert d["conversation_turns"] == 2
    d = client.post("/api/qa/ask", json={"question": "hello", "session_id": "qa-follow", "new_conversation": True}).json()
    assert d["conversation_turns"] == 1


def test_get_by_url_is_readable_without_javascript(client):
    r = client.get("/api/qa/ask", params={"q": "hello", "language": "fr", "session_id": "qa-get"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "Bonjour" in r.text and "<script" not in r.text and 'name="robots" content="noindex' in r.text
    t = client.get("/api/qa/ask", params={"q": "hello", "format": "text"})
    assert t.headers["content-type"].startswith("text/plain") and "Question: hello" in t.text
    j = client.get("/api/qa/ask", params={"q": "hello", "format": "json"}).json()
    assert j["answer"]
    assert "POST /api/qa/ask" in client.get("/api/qa/ask", params={"format": "text"}).text


def test_qa_questions_are_not_in_the_chat_log(client, db):
    client.get("/api/qa/ask", params={"q": "hello"})
    assert db.scalar(select(func.count()).select_from(ChatLog)) == 0


def test_without_session_each_question_stands_alone(client):
    a = client.post("/api/qa/ask", json={"question": "hello"}).json()
    b = client.post("/api/qa/ask", json={"question": "hello"}).json()
    assert a["session_id"] is None and a["conversation_turns"] == 1 and b["conversation_turns"] == 1
    t = client.get("/api/qa/ask", params={"q": "hello", "format": "text"}).text
    assert "one question" in t
    assert client.get("/api/qa/ask", params={"q": "hello"}).status_code == 200


def test_health_is_readable_and_reveals_no_infrastructure(client):
    r = client.get("/api/qa/health")
    assert r.status_code in (200, 503) and r.headers["content-type"].startswith("text/plain")
    for k in ("application: available", "ai engine:", "knowledge base:", "qa interface:", "application version:", "server time utc:"):
        assert k in r.text
    assert "127.0.0.1" not in r.text and "11434" not in r.text and "http://" not in r.text
    assert "ok" in client.get("/api/qa/health", params={"format": "json"}).json()
