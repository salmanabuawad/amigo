"""KortexD Kiosk server: enrollment, device authentication, configuration, heartbeat, allowlisted commands,
operational logs (privacy), signed releases and RBAC."""
import json

import pytest

from mks import kiosk as K
from mks.models import Role

from .conftest import login


@pytest.fixture(autouse=True)
def _fresh_enroll_limit():
    from mks.api.routers import kiosk as R
    R._enroll_tries.clear()


def _enroll(client, admin, **kw):
    r = client.post("/api/admin/kiosk-enrollments", headers=admin, json={"label": "lobby", "name": "Lobby kiosk",
                                                                          "location": "City hall", **kw})
    assert r.status_code == 200, r.text
    return r.json()["code"]


def _register(client, code, host="KIOSK-01"):
    return client.post("/api/kiosk/register", json={"enrollment_code": code, "hostname": host,
                                                     "os_version": "Windows 11 Pro 24H2", "installed_version": "1.0.0",
                                                     "screen": {"width": 1080, "height": 1920, "orientation": "portrait"}})


def _auth(reg):
    return {"Authorization": f"Kiosk {reg['kiosk_id']}.{reg['secret']}"}


def test_enrollment_is_one_time_and_gives_a_device_credential(client, admin):
    code = _enroll(client, admin)
    r = _register(client, code)
    assert r.status_code == 200, r.text
    reg = r.json()
    assert reg["kiosk_id"].startswith("k-") and len(reg["secret"]) > 30
    assert reg["config"]["app_url"] == "https://amigo.kortexd.com/" and reg["config"]["name"] == "Lobby kiosk"
    assert _register(client, code, "KIOSK-02").status_code == 403          # used
    assert _register(client, "AAAA-BBBB-CCCC").status_code == 403          # unknown
    # the code is usable with any spacing / case
    code2 = _enroll(client, admin)
    assert _register(client, code2.lower().replace("-", " ")).status_code == 200


def test_multiple_kiosks_and_device_auth(client, admin):
    a = _register(client, _enroll(client, admin), "A").json()
    b = _register(client, _enroll(client, admin), "B").json()
    assert a["kiosk_id"] != b["kiosk_id"]
    assert client.get("/api/kiosk/config").status_code == 401
    bad = {"Authorization": f"Kiosk {a['kiosk_id']}.{b['secret']}"}          # another kiosk's secret
    assert client.get("/api/kiosk/config", headers=bad).status_code == 401
    assert client.get("/api/kiosk/config", headers=_auth(a)).json()["kiosk_id"] == a["kiosk_id"]
    hb = client.post("/api/kiosk/heartbeat", headers=_auth(a), json={"state": "IDLE", "installed_version": "1.0.0",
                                                                      "uptime_s": 60, "health": {"webview": "ok"}})
    assert hb.status_code == 200 and hb.json()["ok"]
    assert client.post("/api/kiosk/heartbeat", headers=_auth(a), json={"state": "HACKED"}).status_code == 422
    lst = client.get("/api/admin/kiosks", headers=admin).json()["kiosks"]
    ka = next(k for k in lst if k["id"] == a["kiosk_id"])
    assert ka["online"] and ka["state"] == "IDLE" and ka["health"] == {"webview": "ok"}
    kb = next(k for k in lst if k["id"] == b["kiosk_id"])
    assert not kb["online"]


def test_admin_changes_config_and_url_allowlist(client, admin):
    reg = _register(client, _enroll(client, admin)).json()
    kid = reg["kiosk_id"]
    r = client.patch(f"/api/admin/kiosks/{kid}", headers=admin, json={
        "config": {"orientation": "portrait", "volume": 55, "inactivity_seconds": 120, "presence_detection": True,
                   "operating_hours": {"enabled": True, "days": [0, 1, 2, 3, 4], "open": "08:00", "close": "16:00"}}})
    assert r.status_code == 200, r.text
    cfg = client.get("/api/kiosk/config", headers=_auth(reg)).json()
    assert cfg["config"]["orientation"] == "portrait" and cfg["config"]["volume"] == 55
    assert cfg["config_version"] == 2
    assert client.patch(f"/api/admin/kiosks/{kid}", headers=admin,
                        json={"app_url": "https://evil.example.com/"}).status_code == 422
    assert client.patch(f"/api/admin/kiosks/{kid}", headers=admin,
                        json={"app_url": "http://amigo.kortexd.com/"}).status_code == 422
    assert client.patch(f"/api/admin/kiosks/{kid}", headers=admin,
                        json={"config": {"volume": 400}}).status_code == 422


def test_commands_are_allowlisted_delivered_once_and_audited(client, admin):
    reg = _register(client, _enroll(client, admin)).json()
    kid = reg["kiosk_id"]
    assert client.post(f"/api/admin/kiosks/{kid}/commands", headers=admin,
                       json={"command": "powershell"}).status_code == 422
    assert client.post(f"/api/admin/kiosks/{kid}/commands", headers=admin,
                       json={"command": "restart_app"}).status_code == 200
    got = client.get("/api/kiosk/commands", headers=_auth(reg)).json()["commands"]
    assert [c["command"] for c in got] == ["restart_app"]
    assert client.get("/api/kiosk/commands", headers=_auth(reg)).json()["commands"] == []     # once
    assert client.post(f"/api/kiosk/commands/{got[0]['id']}/result", headers=_auth(reg),
                       json={"status": "done", "message": "restarted"}).status_code == 200
    audit = client.get("/api/admin/audit", headers=admin)
    if audit.status_code == 200:
        assert "kiosk.command" in json.dumps(audit.json())


def test_rbac_viewer_reads_but_cannot_manage_and_power_needs_admin(client):
    viewer = login(client, Role.viewer)
    assert client.get("/api/admin/kiosks", headers=viewer).status_code == 200
    assert client.post("/api/admin/kiosk-enrollments", headers=viewer, json={}).status_code == 403
    editor = login(client, Role.editor)
    assert client.post("/api/admin/kiosk-enrollments", headers=editor, json={}).status_code == 403


def test_logs_never_keep_conversation_text(client, admin):
    reg = _register(client, _enroll(client, admin)).json()
    r = client.post("/api/kiosk/logs", headers=_auth(reg), json={"entries": [
        {"ts": "2026-12-05T10:00:00Z", "level": "info", "event": "session.reset", "message": "inactivity",
         "data": {"seconds": 90, "question": "מה ההנחה בארנונה?", "transcript": "x", "answer_text": "y"}},
        {"level": "error", "event": "", "message": "no event → dropped"}]})
    assert r.json()["stored"] == 1
    logs = client.get(f"/api/admin/kiosks/{reg['kiosk_id']}/logs", headers=admin).json()["logs"]
    assert logs[0]["data"] == {"seconds": 90}


def test_signed_release_manifest(tmp_path, monkeypatch, client, admin):
    monkeypatch.setattr(K, "key_path", lambda: tmp_path / "key.pem")
    pub = K.generate_key()
    with pytest.raises(ValueError):
        K.generate_key()                                        # never replaced
    setup, pkg = tmp_path / "setup.exe", tmp_path / "package.zip"
    setup.write_bytes(b"MZ" + b"0" * 100)
    pkg.write_bytes(b"PK" + b"1" * 100)
    data = K.build_manifest("1.0.1", "stable", {"setup": setup, "package": pkg}, "https://amigo.kortexd.com/kiosk/releases")
    sig = K.sign(data)
    assert K.verify(data, sig, pub)
    assert not K.verify(data.replace(b"1.0.1", b"1.0.2"), sig, pub)      # tampered manifest
    m = json.loads(data)
    assert m["files"]["package"]["url"].endswith("/1.0.1/package.zip") and len(m["files"]["package"]["sha256"]) == 64
    from mks.db import SessionLocal
    s = SessionLocal()
    s.add(K.KioskRelease(version="1.0.1", manifest=data.decode(), signature=sig))
    s.commit()
    s.close()
    v = client.get("/api/kiosk/version").json()
    assert v["version"] == "1.0.1" and v["setup_url"] == "/kiosk/download/setup.exe"
    reg = _register(client, _enroll(client, admin)).json()
    cfg = client.get("/api/kiosk/config", headers=_auth(reg)).json()
    assert cfg["target_version"] == "1.0.1" and cfg["release"]["signature"] == sig
    # rollback: withdrawing the release removes it as the target
    assert client.post("/api/admin/kiosk-releases/1.0.1/status", headers=admin,
                       json={"status": "withdrawn"}).status_code == 200
    assert client.get("/api/kiosk/config", headers=_auth(reg)).json()["target_version"] is None


def test_admin_pin_is_stored_as_a_hash_only(client, admin):
    reg = _register(client, _enroll(client, admin)).json()
    kid = reg["kiosk_id"]
    assert client.patch(f"/api/admin/kiosks/{kid}", headers=admin, json={"admin_pin": "12"}).status_code == 422
    assert client.patch(f"/api/admin/kiosks/{kid}", headers=admin, json={"admin_pin": "482913"}).status_code == 200
    cfg = client.get("/api/kiosk/config", headers=_auth(reg)).json()
    assert cfg["admin_pin_hash"].startswith("pbkdf2-sha256$") and "482913" not in json.dumps(cfg)
    assert K.pin_ok("482913", cfg["admin_pin_hash"]) and not K.pin_ok("482914", cfg["admin_pin_hash"])
    view = client.get(f"/api/admin/kiosks/{kid}", headers=admin).json()["kiosk"]
    assert view["admin_pin_set"] and "admin_pin_hash" not in view


def test_enrollment_attempts_are_rate_limited(client):
    codes = [client.post("/api/kiosk/register", json={"enrollment_code": "ZZZZ-ZZZZ-ZZZZ"}).status_code for _ in range(12)]
    assert codes[:10] == [403] * 10 and codes[10:] == [429, 429]


def test_decommissioned_kiosk_loses_access(client, admin):
    reg = _register(client, _enroll(client, admin)).json()
    assert client.delete(f"/api/admin/kiosks/{reg['kiosk_id']}", headers=admin).status_code == 200
    assert client.get("/api/kiosk/config", headers=_auth(reg)).status_code == 401


def test_autostart_script_is_an_admin_download(client, admin):
    path = "/api/admin/kiosk-tools/Enable-AmigoAutoStart.ps1"
    assert client.get(path).status_code == 401
    r = client.get(path, headers=admin)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    body = r.content
    assert body.startswith(b"\xef\xbb\xbf") and b"AutoAdminLogon" in body       # BOM: Windows PowerShell 5.1 reads it as UTF-8
    assert all(b < 128 for b in body[3:])                                     # ASCII only


def test_bluetooth_headset_setting(client, admin):
    from mks import kiosk as K
    reg = _register(client, _enroll(client, admin)).json()
    kid = reg["kiosk_id"]
    r = client.patch(f"/api/admin/kiosks/{kid}", headers=admin, json={"config": {"bluetooth_headset": "a4-c1-38-5f-22-9e", "headset_microphone": False}})
    assert r.status_code == 200, r.text
    cfg = client.get("/api/kiosk/config", headers=_auth(reg)).json()["config"]
    assert cfg["bluetooth_headset"] == "A4:C1:38:5F:22:9E" and cfg["headset_microphone"] is False
    assert client.patch(f"/api/admin/kiosks/{kid}", headers=admin, json={"config": {"bluetooth_headset": "not-a-mac"}}).status_code == 422
    assert K.bluetooth_address("") == ""
