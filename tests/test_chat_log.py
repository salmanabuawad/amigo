"""The chat log (mks/chat_log.py): each resident question and its answer is written once, readable in the portal with
audit.read; automated checks and the public test page are not written."""
from sqlalchemy import func, select

from mks.models import ChatLog, Role

from .conftest import login


def test_resident_question_and_answer_are_logged(client, db):
    r = client.post("/api/public/chat", json={"question": "hello", "session": "conv-1"})
    assert r.status_code == 200, r.text
    rows = db.scalars(select(ChatLog)).all()
    assert len(rows) == 1
    row = rows[0]
    assert row.question == "hello" and row.answer == r.json()["answer"] and row.session == "conv-1"
    assert row.caller == "resident-web" and row.node


def test_follow_up_keeps_the_earlier_question(client, db):
    client.post("/api/public/chat", json={"question": "שלום", "session": "c2",
                                          "history": [{"role": "user", "content": "hello"},
                                                      {"role": "assistant", "content": "Hi"}]})
    row = db.scalars(select(ChatLog)).one()
    assert row.previous == "hello"


def test_test_page_is_not_logged(client, db):
    client.get("/api/test/chat", params={"q": "hello"})
    assert db.scalar(select(func.count()).select_from(ChatLog)) == 0


def test_portal_reads_the_log_with_audit_permission(client):
    client.post("/api/public/chat", json={"question": "hello", "session": "c3"})
    admin = login(client, Role.admin)
    rows = client.get("/api/admin/chat-log", headers=admin).json()
    assert rows and rows[0]["question"] == "hello"
    csv = client.get("/api/admin/chat-log.csv", headers=admin)
    assert csv.status_code == 200 and "hello" in csv.text
    viewer = login(client, Role.viewer)
    assert client.get("/api/admin/chat-log", headers=viewer).status_code == 403
