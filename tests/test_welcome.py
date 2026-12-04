"""The mayor's welcome: nothing is public without approvals; the mayor's recordings need consent; revocation unpublishes.
Recordings and videos are uploaded (nothing is generated)."""
import io
from datetime import date

import numpy as np

from mks import welcome as W
from mks.audio import ogg_opus


def _tone(seconds: float = 4.0) -> bytes:
    n = int(48000 * seconds)
    return ogg_opus((np.sin(np.linspace(0, 400 * seconds, n)) * 0.2).astype("float32"), 48000)


def _consent(client, admin, langs="he,en,fr,es,ru,am", **flags):
    return client.post("/api/admin/welcome/consents", headers=admin,
                       data={"person": "Avi Salama", "scope": "Amigo Netanya welcome messages only",
                             "granted_on": str(date.today()), "languages": langs, **flags},
                       files={"document": ("consent.pdf", b"%PDF-1.4 signed consent", "application/pdf")}).json()


def _upload(client, admin, lang, seconds=4.0):
    r = client.post(f"/api/admin/welcome/recordings/{lang}/upload", headers=admin,
                    files={"file": ("mayor.ogg", _tone(seconds), "audio/ogg")})
    assert r.status_code == 200, r.text
    return r.json()


def _jpeg():
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (64, 64), (0, 120, 200)).save(b, "JPEG")
    return b.getvalue()


def test_publication_needs_both_approvals(client, admin):
    st = client.get("/api/admin/welcome", headers=admin).json()
    assert {s["language"] for s in st["scripts"]} == set(W.WELCOME_LANGS)
    assert all(s["status"] == "draft" for s in st["scripts"])
    assert client.get("/api/public/welcome").json() == {"enabled": False}

    _consent(client, admin)
    rec = _upload(client, admin, "he")
    assert rec["status"] == "pending" and rec["kind"] == "mayor_recording" and len(rec["cues"]) == 5
    assert rec["cues"][0]["start"] == 0

    r = client.post(f"/api/admin/welcome/recordings/{rec['id']}/decide", headers=admin, json={"approve": True})
    assert r.status_code == 409 and "mayor's office" in r.text
    assert client.post("/api/admin/welcome/scripts/he/approve", headers=admin, json={}).status_code == 422
    assert client.post("/api/admin/welcome/scripts/he/approve", headers=admin,
                       json={"note": "Approved by the mayor's spokesperson by email"}).status_code == 200
    r = client.post(f"/api/admin/welcome/recordings/{rec['id']}/decide", headers=admin, json={"approve": True})
    assert r.status_code == 200 and r.json()["published"] is True

    assert client.get("/api/public/welcome").json() == {"enabled": False}       # still switched off
    assert client.get("/api/public/welcome/he").status_code == 404
    client.put("/api/admin/welcome/setting", headers=admin, json={"enabled": True})
    pub = client.get("/api/public/welcome").json()
    assert pub["enabled"] is True and pub["languages"] == ["he"] and pub["photo"] is None
    msg = client.get("/api/public/welcome/he").json()
    assert msg["kind"] == "mayor_recording" and msg["cues"]
    assert msg["fps"] == 25 and len(msg["env"]) > 10 and set(msg["env"]) <= set("0123456789abcdef")
    a = client.get(msg["audio"]["ogg"])
    assert a.status_code == 200 and a.content[:4] == b"OggS"
    assert client.get(msg["audio"]["mp3"]).status_code == 200
    assert client.get("/api/public/welcome/en").status_code == 404              # nothing published for English

    # an edited script goes back to draft
    client.put("/api/admin/welcome/scripts/he", headers=admin, json={"text": "ברוכים הבאים לנתניה! שמחים שבאתם."})
    st = client.get("/api/admin/welcome", headers=admin).json()
    assert next(s for s in st["scripts"] if s["language"] == "he")["status"] == "draft"
    client.put("/api/admin/welcome/setting", headers=admin, json={"enabled": False})


def test_mayor_recording_needs_consent_and_revocation_unpublishes(client, admin, db):
    r = client.post("/api/admin/welcome/recordings/en/upload", headers=admin,
                    files={"file": ("mayor.ogg", _tone(), "audio/ogg")})
    assert r.status_code == 409 and "consent" in r.text
    c = _consent(client, admin, "he,en")
    assert c["active"] is True and c["languages"] == ["he", "en"]
    rec = _upload(client, admin, "en")
    client.post("/api/admin/welcome/scripts/en/approve", headers=admin, json={"note": "office"})
    assert client.post(f"/api/admin/welcome/recordings/{rec['id']}/decide", headers=admin,
                       json={"approve": True}).status_code == 200
    r = client.post(f"/api/admin/welcome/consents/{c['id']}/revoke", headers=admin)
    assert r.json() == {"ok": True, "unpublished": 1}
    assert client.get(f"/api/public/welcome/audio/{rec['id']}.ogg").status_code == 404
    # the consent document stays available to administrators only
    assert client.get(f"/api/admin/welcome/consents/{c['id']}/document").status_code in (401, 403)


def test_photo_shown_only_when_authorized(client, admin):
    r = client.post("/api/admin/welcome/photo", headers=admin, data={"source": "netanya.muni.il", "credit": "R. Z."},
                    files={"file": ("m.jpg", _jpeg(), "image/jpeg")})
    assert r.status_code == 200
    client.put("/api/admin/welcome/setting", headers=admin, json={"enabled": True})
    assert client.get("/api/public/welcome/photo").status_code == 404
    client.put("/api/admin/welcome/photo", headers=admin, json={"authorized": True, "note": "Mayor's office, email"})
    r = client.get("/api/public/welcome/photo")
    assert r.status_code == 200 and r.content[:2] == b"\xff\xd8"
    client.put("/api/admin/welcome/setting", headers=admin, json={"enabled": False})
    assert client.get("/api/public/welcome/photo").status_code == 404


def test_nothing_is_generated(client):
    paths = set(client.app.openapi()["paths"])
    assert sorted(p for p in paths if p.startswith("/api/public/welcome")) == [
        "/api/public/welcome", "/api/public/welcome/audio/{name}", "/api/public/welcome/photo",
        "/api/public/welcome/video/{name}", "/api/public/welcome/{lang}"]
    welcome = [p for p in paths if "/welcome" in p]
    assert not any(w in p for p in welcome for w in ("/generate", "/animate", "/clone", "/evaluate", "/samples", "/preview"))


def _mp4(seconds: float) -> bytes:
    import av
    buf = io.BytesIO()
    with av.open(buf, "w", format="mp4") as out:
        s = out.add_stream("mpeg4", rate=10)
        s.width = s.height = 64
        s.pix_fmt = "yuv420p"
        for i in range(int(seconds * 10)):
            fr = av.VideoFrame.from_ndarray(np.full((64, 64, 3), i % 255, dtype=np.uint8), format="rgb24")
            for pkt in s.encode(fr):
                out.mux(pkt)
        for pkt in s.encode(None):
            out.mux(pkt)
    return buf.getvalue()


def test_uploaded_video_needs_likeness_consent(client, admin):
    _consent(client, admin, "en")
    rec = _upload(client, admin, "en")
    video = _mp4(rec["duration_s"])
    r = client.post(f"/api/admin/welcome/recordings/{rec['id']}/video", headers=admin,
                    files={"file": ("talk.mp4", video, "video/mp4")})
    assert r.status_code == 409 and "consent" in r.text
    c = _consent(client, admin, "en", allows_likeness="true")
    r = client.post(f"/api/admin/welcome/recordings/{rec['id']}/video", headers=admin,
                    files={"file": ("talk.mp4", _mp4(1.0), "video/mp4")})
    assert r.status_code == 409                                             # length must match the recording
    r = client.post(f"/api/admin/welcome/recordings/{rec['id']}/video", headers=admin,
                    data={"engine": "filmed"}, files={"file": ("talk.mp4", video, "video/mp4")})
    assert r.status_code == 200 and r.json()["has_video"] is True
    client.post("/api/admin/welcome/scripts/en/approve", headers=admin, json={"note": "ok"})
    assert client.post(f"/api/admin/welcome/recordings/{rec['id']}/decide", headers=admin, json={"approve": True}).status_code == 200
    client.put("/api/admin/welcome/setting", headers=admin, json={"enabled": True, "spoken": "each"})
    msg = client.get("/api/public/welcome/en").json()
    assert msg["video"] and client.get(msg["video"]).status_code == 200
    client.post(f"/api/admin/welcome/consents/{c['id']}/revoke", headers=admin)
    assert client.get("/api/public/welcome/en").status_code == 404
    client.put("/api/admin/welcome/setting", headers=admin, json={"enabled": False})


def test_mayor_speaks_hebrew_with_translated_subtitles(client, admin):
    _consent(client, admin)
    rec = _upload(client, admin, "he")
    client.post("/api/admin/welcome/scripts/he/approve", headers=admin, json={"note": "office"})
    client.post(f"/api/admin/welcome/recordings/{rec['id']}/decide", headers=admin, json={"approve": True})
    client.put("/api/admin/welcome/setting", headers=admin, json={"enabled": True, "spoken": "he"})
    assert client.get("/api/public/welcome").json()["languages"] == ["he"]
    assert client.get("/api/public/welcome/fr").status_code == 404           # French text not approved yet
    client.post("/api/admin/welcome/scripts/fr/approve", headers=admin, json={"note": "office"})
    assert client.get("/api/public/welcome").json()["languages"] == ["he", "fr"]
    fr = client.get("/api/public/welcome/fr").json()
    assert fr["spoken"] == "he"
    assert [c["start"] for c in fr["cues"]] == [c["start"] for c in rec["cues"]]   # same timing as his Hebrew
    assert fr["cues"][0]["text"].startswith("Bienvenue") and "Amigo" in fr["text"]
    client.put("/api/admin/welcome/setting", headers=admin, json={"enabled": False})


def test_language_with_own_recording_speaks_it_in_hebrew_mode(client, admin):
    _consent(client, admin)
    he = _upload(client, admin, "he")
    for l in ("he", "fr", "en"):
        client.post(f"/api/admin/welcome/scripts/{l}/approve", headers=admin, json={"note": "office"})
    client.post(f"/api/admin/welcome/recordings/{he['id']}/decide", headers=admin, json={"approve": True})
    fr = _upload(client, admin, "fr")
    client.post(f"/api/admin/welcome/recordings/{fr['id']}/decide", headers=admin, json={"approve": True})
    client.put("/api/admin/welcome/setting", headers=admin, json={"enabled": True, "spoken": "he"})
    assert client.get("/api/public/welcome").json()["languages"] == ["he", "en", "fr"]
    m = client.get("/api/public/welcome/fr").json()
    assert m["spoken"] == "fr" and m["audio"]["ogg"].endswith(f"/{fr['id']}.ogg")     # his French recording
    e = client.get("/api/public/welcome/en").json()
    assert e["spoken"] == "he" and e["audio"]["ogg"].endswith(f"/{he['id']}.ogg")     # Hebrew + English subtitles
    assert client.put("/api/admin/welcome/setting", headers=admin, json={"spoken": "x"}).status_code == 422
    client.put("/api/admin/welcome/setting", headers=admin, json={"enabled": False})
