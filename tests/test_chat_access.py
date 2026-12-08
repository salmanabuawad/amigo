"""Resident chat limited to the kiosks (mks/chat_access.py): off by default; when on, only a valid kiosk chat token or
a signed-in staff cookie may use the chat and voice endpoints; the QA endpoint stays open."""
import time

import pytest

from mks import appsettings
from mks import kiosk as K
from mks.models import Role

from .conftest import login


def _kiosk(db, kid="k-test01"):
    k = K.KioskDevice(id=kid, secret_hmac=K.secret_hmac(kid, "s3cret"), enabled=True)
    db.add(k)
    db.commit()
    return k


def _only(db, on: bool):
    appsettings.put(db, "chat_access", {"kiosk_only": on}, "test")
    db.commit()


@pytest.fixture(autouse=True)
def _reset(db):
    yield
    _only(db, False)          # the setting is cached in the process: never leak it into other tests


def test_open_by_default(client):
    assert client.post("/api/public/chat", json={"question": "hello"}).status_code == 200
    assert client.get("/api/public/config").json()["access"] == {"kiosk_only": False, "allowed": True}


def test_kiosk_only_blocks_browsers_but_not_kiosks_or_qa(client, db):
    _kiosk(db)
    _only(db, True)
    r = client.post("/api/public/chat", json={"question": "hello"})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "kiosk_only"
    assert client.get("/api/public/config").json()["access"]["allowed"] is False
    # the kiosk's background service gets a token with its device credential; the screen sends it
    t = client.post("/api/kiosk/chat-token", headers={"Authorization": "Kiosk k-test01.s3cret"}).json()["token"]
    assert client.post("/api/public/chat", json={"question": "hello"}, headers={"X-Kiosk-Chat": t}).status_code == 200
    assert client.post("/api/public/chat", json={"question": "hello"}, headers={"X-Kiosk-Chat": t + "x"}).status_code == 403
    assert client.post("/api/qa/ask", json={"question": "hello"}).status_code == 200


def test_expired_or_disabled_kiosk_token_is_refused(db):
    k = _kiosk(db, "k-test02")
    old, _ = K.chat_token(k.id, now=time.time() - 2 * K.CHAT_TOKEN_SECONDS)
    assert K.chat_token_kiosk(db, old) is None
    t, _ = K.chat_token(k.id)
    assert K.chat_token_kiosk(db, t) is not None
    k.enabled = False
    db.commit()
    assert K.chat_token_kiosk(db, t) is None


def test_signed_in_staff_may_test_the_chat(client, db):
    _only(db, True)
    token = login(client, Role.admin)["Authorization"][7:]
    # the cookie the portal's sign-in sets (Secure: sent over https in production; set here for the http test client)
    client.cookies.set("amigo_staff", token)
    assert client.post("/api/public/chat", json={"question": "hello"}).status_code == 200
    client.cookies.clear()
