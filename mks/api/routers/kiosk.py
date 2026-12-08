"""KortexD Kiosk: device API (enrollment, configuration, heartbeat, commands, logs, releases) and the
administrators' Kiosk Management API. See mks/kiosk.py."""
from __future__ import annotations

import time
from pathlib import Path
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ... import audit
from ... import kiosk as K
from ...db import get_db
from ...security.auth import Principal, require

router = APIRouter(tags=["kiosk"])


def _ip(request: Request) -> str:
    return (request.headers.get("x-real-ip") or (request.client.host if request.client else ""))[:60]


def device(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> K.KioskDevice:
    k = K.authenticate(db, authorization)
    if not k:
        raise HTTPException(401, "invalid kiosk credential", headers={"WWW-Authenticate": "Kiosk"})
    return k


# per-address limit on enrollment attempts (codes are 12 random characters; this stops guessing at the door)
_enroll_tries: dict[str, list[float]] = {}


def _enroll_limit(ip: str) -> None:
    now = time.monotonic()
    recent = [t for t in _enroll_tries.get(ip, []) if now - t < 900]
    if len(recent) >= 10:
        raise HTTPException(429, "too many enrollment attempts; try again later")
    _enroll_tries[ip] = recent + [now]


# ------------------------------------------------------------------------------------------------ device API
@router.get("/api/kiosk/version")
def version(channel: str = "stable", db: Session = Depends(get_db)):
    """The available software version (public: the download page and the updater)."""
    r = K.latest_release(db, channel)
    if not r:
        return {"version": None, "channel": channel}
    import json
    m = json.loads(r.manifest)
    setup = m["files"].get("setup") or {}
    return {"version": r.version, "channel": r.channel, "released_at": m.get("released_at"),
            "manifest_url": f"/api/kiosk/releases/{r.version}/manifest", "setup_url": "/kiosk/download/setup.exe",
            "setup_sha256": setup.get("sha256"), "setup_size": setup.get("size")}


@router.get("/api/kiosk/releases/{ver}/manifest")
def manifest(ver: str, db: Session = Depends(get_db)):
    r = db.get(K.KioskRelease, ver)
    if not r:
        raise HTTPException(404, "no such release")
    return {"manifest": r.manifest, "signature": r.signature, "status": r.status}


class RegisterIn(BaseModel):
    enrollment_code: str = Field(min_length=6, max_length=40)
    hostname: str = Field("", max_length=120)
    os_version: str = Field("", max_length=120)
    installed_version: str = Field("", max_length=40)
    screen: dict = Field(default_factory=dict)
    devices: dict = Field(default_factory=dict)


@router.post("/api/kiosk/register")
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    """One-time enrollment: a valid, unused, unexpired code → this kiosk's ID and its device secret (returned once)."""
    ip = _ip(request)
    _enroll_limit(ip)
    e = db.scalar(select(K.KioskEnrollment).where(K.KioskEnrollment.code_hmac == K.code_hmac(body.enrollment_code)))
    now = K.utcnow()
    if not e or e.revoked or e.used_at or e.expires_at < now:
        audit.record(db, f"kiosk-enroll:{ip}", "kiosk.enroll_failed", "kiosk", None, hostname=body.hostname[:60])
        db.commit()
        raise HTTPException(403, "invalid or expired enrollment code")
    import secrets as _s
    kid = "k-" + _s.token_hex(6)
    secret = K.new_device_secret()
    d = e.defaults or {}
    k = K.KioskDevice(id=kid, secret_hmac=K.secret_hmac(kid, secret), name=str(d.get("name") or body.hostname)[:120],
                      municipality=str(d.get("municipality") or "")[:120], location=str(d.get("location") or "")[:200],
                      app_url=K.valid_app_url(d.get("app_url") or K.DEFAULT_APP_URL), config=K.valid_config({}),
                      hostname=body.hostname, os_version=body.os_version, installed_version=body.installed_version,
                      screen=body.screen, devices=body.devices, last_ip=ip, state="STARTING")
    db.add(k)
    e.used_at, e.kiosk_id = now, kid
    audit.record(db, f"kiosk:{kid}", "kiosk.enrolled", "kiosk", kid, hostname=body.hostname[:60], ip=ip,
                 enrollment=e.id)
    db.commit()
    return {"kiosk_id": kid, "secret": secret, "config": _config(db, k)}


def _config(db: Session, k: K.KioskDevice) -> dict:
    target = K.target_release(db, k)
    return {"kiosk_id": k.id, "name": k.name, "municipality": k.municipality, "location": k.location,
            "app_url": k.app_url, "allowed_origins": list(K.ALLOWED_ORIGINS), "enabled": k.enabled,
            "maintenance": k.maintenance, "config": K.valid_config(k.config or {}), "config_version": k.config_version,
            "admin_pin_hash": k.admin_pin_hash or None,
            "target_version": target.version if target else None,
            "release": {"manifest": target.manifest, "signature": target.signature} if target else None,
            "server_time": K.utcnow().isoformat()}


@router.get("/api/kiosk/config")
def config(k: K.KioskDevice = Depends(device), db: Session = Depends(get_db)):
    return _config(db, k)


class HeartbeatIn(BaseModel):
    state: str = Field("IDLE", max_length=20)
    installed_version: str = Field("", max_length=40)
    previous_version: str = Field("", max_length=40)
    os_version: str = Field("", max_length=120)
    hostname: str = Field("", max_length=120)
    screen: dict = Field(default_factory=dict)
    devices: dict = Field(default_factory=dict)
    uptime_s: int = 0
    health: dict = Field(default_factory=dict)
    server_connectivity: str = Field("", max_length=40)
    last_error: str = Field("", max_length=500)


@router.post("/api/kiosk/chat-token")
def kiosk_chat_token(k: K.KioskDevice = Depends(device)):
    """A short-lived token the kiosk screen sends with its resident-chat requests (mks/kiosk.py chat_token)."""
    if not k.enabled:
        raise HTTPException(403, "kiosk disabled")
    token, exp = K.chat_token(k.id)
    return {"token": token, "expires_unix": exp}


@router.post("/api/kiosk/heartbeat")
def heartbeat(body: HeartbeatIn, request: Request, k: K.KioskDevice = Depends(device), db: Session = Depends(get_db)):
    if body.state not in K.STATES:
        raise HTTPException(422, "unknown state")
    for f in ("state", "installed_version", "previous_version", "os_version", "hostname", "screen", "devices",
              "uptime_s", "health", "server_connectivity", "last_error"):
        setattr(k, f, getattr(body, f))
    k.last_heartbeat, k.last_ip = K.utcnow(), _ip(request)
    pending = db.scalars(select(K.KioskCommand.id).where(K.KioskCommand.kiosk_id == k.id,
                                                         K.KioskCommand.status == "pending")).all()
    target = K.target_release(db, k)
    db.commit()
    return {"ok": True, "enabled": k.enabled, "maintenance": k.maintenance, "config_version": k.config_version,
            "commands_pending": len(pending), "target_version": target.version if target else None}


@router.get("/api/kiosk/commands")
def commands(k: K.KioskDevice = Depends(device), db: Session = Depends(get_db)):
    """Pending allowlisted commands (each delivered once; the kiosk reports the result)."""
    now = K.utcnow()
    out = []
    for c in db.scalars(select(K.KioskCommand).where(K.KioskCommand.kiosk_id == k.id, K.KioskCommand.status == "pending")
                        .order_by(K.KioskCommand.id)):
        if c.expires_at < now:
            c.status = "expired"
            continue
        if c.not_before and c.not_before > now:
            continue
        if c.command not in K.COMMANDS:
            c.status, c.result = "failed", "not an allowed command"
            continue
        c.status = "sent"
        out.append({"id": c.id, "command": c.command, "args": c.args or {}, "created_at": c.created_at.isoformat()})
    db.commit()
    return {"commands": out}


class CommandResultIn(BaseModel):
    status: str = Field(pattern="^(done|failed)$")
    message: str = Field("", max_length=500)


@router.post("/api/kiosk/commands/{cid}/result")
def command_result(cid: int, body: CommandResultIn, k: K.KioskDevice = Depends(device), db: Session = Depends(get_db)):
    c = db.get(K.KioskCommand, cid)
    if not c or c.kiosk_id != k.id:
        raise HTTPException(404, "no such command")
    c.status, c.result, c.acked_at = body.status, body.message, K.utcnow()
    audit.record(db, f"kiosk:{k.id}", f"kiosk.command_{body.status}", "kiosk", k.id, command=c.command, id=c.id,
                 message=body.message[:200])
    db.commit()
    return {"ok": True}


class LogsIn(BaseModel):
    entries: list[dict] = Field(default_factory=list, max_length=200)


@router.post("/api/kiosk/logs")
def logs(body: LogsIn, k: K.KioskDevice = Depends(device), db: Session = Depends(get_db)):
    n = 0
    for e in body.entries:
        c = K.clean_log(e if isinstance(e, dict) else {})
        if c:
            db.add(K.KioskLog(kiosk_id=k.id, **c))
            n += 1
    db.execute(delete(K.KioskLog).where(K.KioskLog.received_at < K.utcnow() - K.LOG_RETENTION))
    db.commit()
    return {"stored": n}


# ------------------------------------------------------------------------------------------------ administration
@router.get("/api/admin/kiosks")
def admin_list(p: Principal = Depends(require("kiosks.read")), db: Session = Depends(get_db)):
    rows = db.scalars(select(K.KioskDevice).order_by(K.KioskDevice.created_at)).all()
    latest = K.latest_release(db)
    return {"kiosks": [K.device_view(k, db) for k in rows], "latest_version": latest.version if latest else None,
            "commands": K.COMMANDS, "states": K.STATES, "allowed_origins": K.ALLOWED_ORIGINS,
            "defaults": K.DEFAULT_CONFIG}


@router.get("/api/admin/kiosks/{kid}")
def admin_get(kid: str, p: Principal = Depends(require("kiosks.read")), db: Session = Depends(get_db)):
    k = db.get(K.KioskDevice, kid)
    if not k:
        raise HTTPException(404, "no such kiosk")
    cmds = db.scalars(select(K.KioskCommand).where(K.KioskCommand.kiosk_id == kid)
                      .order_by(K.KioskCommand.id.desc()).limit(30)).all()
    return {"kiosk": K.device_view(k, db),
            "commands": [{"id": c.id, "command": c.command, "args": c.args, "status": c.status, "result": c.result,
                          "created_by": c.created_by, "created_at": c.created_at.isoformat(),
                          "not_before": c.not_before.isoformat() if c.not_before else None,
                          "acked_at": c.acked_at.isoformat() if c.acked_at else None} for c in cmds]}


class KioskPatch(BaseModel):
    name: str | None = Field(None, max_length=120)
    municipality: str | None = Field(None, max_length=120)
    location: str | None = Field(None, max_length=200)
    app_url: str | None = Field(None, max_length=300)
    config: dict | None = None
    channel: str | None = Field(None, pattern="^(stable|pilot)$")
    pinned_version: str | None = Field(None, max_length=40)
    unpin: bool = False
    enabled: bool | None = None
    maintenance: bool | None = None
    admin_pin: str | None = Field(None, max_length=12)


@router.patch("/api/admin/kiosks/{kid}")
def admin_patch(kid: str, body: KioskPatch, p: Principal = Depends(require("kiosks.manage")), db: Session = Depends(get_db)):
    k = db.get(K.KioskDevice, kid)
    if not k:
        raise HTTPException(404, "no such kiosk")
    changes: dict = {}
    for f in ("name", "municipality", "location", "channel", "enabled", "maintenance"):
        v = getattr(body, f)
        if v is not None and v != getattr(k, f):
            changes[f] = v
            setattr(k, f, v)
    if body.app_url is not None and body.app_url != k.app_url:
        k.app_url = changes["app_url"] = K.valid_app_url(body.app_url)
    if body.config is not None:
        new = K.valid_config(body.config, k.config or {})
        if new != K.valid_config(k.config or {}):
            changes["config"] = {x: new[x] for x in new if new[x] != K.valid_config(k.config or {}).get(x)}
            k.config = new
    if body.unpin and k.pinned_version:
        changes["pinned_version"] = None
        k.pinned_version = None
    elif body.pinned_version:
        r = db.get(K.KioskRelease, body.pinned_version)
        if not r or r.status != "active":
            raise HTTPException(422, "that version is not an active release")
        k.pinned_version = changes["pinned_version"] = body.pinned_version
    if body.admin_pin:
        k.admin_pin_hash = K.pin_hash(body.admin_pin)
        changes["admin_pin"] = "changed"
    if changes:
        k.config_version += 1
        audit.record(db, p.actor, "kiosk.updated", "kiosk", kid, **changes)
    db.commit()
    return {"kiosk": K.device_view(k, db)}


@router.delete("/api/admin/kiosks/{kid}")
def admin_delete(kid: str, p: Principal = Depends(require("kiosks.manage")), db: Session = Depends(get_db)):
    """Decommission: the kiosk's credential stops working at once; its commands and logs are removed."""
    k = db.get(K.KioskDevice, kid)
    if not k:
        raise HTTPException(404, "no such kiosk")
    db.execute(delete(K.KioskCommand).where(K.KioskCommand.kiosk_id == kid))
    db.execute(delete(K.KioskLog).where(K.KioskLog.kiosk_id == kid))
    db.delete(k)
    audit.record(db, p.actor, "kiosk.deleted", "kiosk", kid, name=k.name, hostname=k.hostname)
    db.commit()
    return {"ok": True}


class CommandIn(BaseModel):
    command: str
    not_before: datetime | None = None      # scheduled (e.g. an update at night)


@router.post("/api/admin/kiosks/{kid}/commands")
def admin_command(kid: str, body: CommandIn, p: Principal = Depends(require("kiosks.manage")),
                  db: Session = Depends(get_db)):
    k = db.get(K.KioskDevice, kid)
    if not k:
        raise HTTPException(404, "no such kiosk")
    if body.command not in K.COMMANDS:
        raise HTTPException(422, "not an allowed command")
    if body.command in K.POWER_COMMANDS and not p.can("kiosks.power"):
        raise HTTPException(403, "missing permission kiosks.power")
    nb = body.not_before
    if nb and nb.tzinfo is None:
        nb = nb.replace(tzinfo=timezone.utc)
    c = K.KioskCommand(kiosk_id=kid, command=body.command, args={}, created_by=p.actor, not_before=nb,
                       expires_at=(nb or K.utcnow()) + K.COMMAND_TTL)
    db.add(c)
    db.flush()
    audit.record(db, p.actor, "kiosk.command", "kiosk", kid, command=body.command, id=c.id,
                 not_before=nb.isoformat() if nb else None)
    db.commit()
    return {"id": c.id, "status": c.status}


@router.get("/api/admin/kiosks/{kid}/logs")
def admin_logs(kid: str, level: str | None = None, limit: int = 200, p: Principal = Depends(require("kiosks.read")),
               db: Session = Depends(get_db)):
    q = select(K.KioskLog).where(K.KioskLog.kiosk_id == kid)
    if level:
        q = q.where(K.KioskLog.level == level)
    rows = db.scalars(q.order_by(K.KioskLog.ts.desc()).limit(max(1, min(limit, 1000)))).all()
    return {"logs": [{"ts": r.ts.isoformat(), "level": r.level, "event": r.event, "message": r.message, "data": r.data}
                     for r in rows]}


class EnrollIn(BaseModel):
    label: str = Field("", max_length=200)
    name: str = Field("", max_length=120)
    municipality: str = Field("", max_length=120)
    location: str = Field("", max_length=200)
    valid_hours: int = Field(48, ge=1, le=24 * 14)


AUTOSTART_SCRIPT = Path(K.__file__).parent / "data" / "kiosk" / "Enable-AmigoAutoStart.ps1"


@router.get("/api/admin/kiosk-tools/Enable-AmigoAutoStart.ps1")
def admin_autostart_script(p: Principal = Depends(require("kiosks.read"))):
    """The PowerShell script that makes a kiosk PC open AMIGO at power-on (automatic sign-in, no sleep, Windows Update
    active hours); run on the kiosk PC as Administrator."""
    return FileResponse(AUTOSTART_SCRIPT, media_type="text/plain; charset=utf-8", filename=AUTOSTART_SCRIPT.name,
                        headers={"Cache-Control": "no-store"})


@router.get("/api/admin/kiosk-enrollments")
def admin_enrollments(p: Principal = Depends(require("kiosks.manage")), db: Session = Depends(get_db)):
    rows = db.scalars(select(K.KioskEnrollment).order_by(K.KioskEnrollment.id.desc()).limit(100)).all()
    now = K.utcnow()
    return {"enrollments": [{"id": e.id, "label": e.label, "defaults": e.defaults, "created_by": e.created_by,
                             "created_at": e.created_at.isoformat(), "expires_at": e.expires_at.isoformat(),
                             "used_at": e.used_at.isoformat() if e.used_at else None, "kiosk_id": e.kiosk_id,
                             "status": "used" if e.used_at else "revoked" if e.revoked else
                             "expired" if e.expires_at < now else "open"} for e in rows]}


@router.post("/api/admin/kiosk-enrollments")
def admin_enroll(body: EnrollIn, p: Principal = Depends(require("kiosks.manage")), db: Session = Depends(get_db)):
    code = K.new_enrollment_code()
    e = K.KioskEnrollment(code_hmac=K.code_hmac(code), label=body.label, created_by=p.actor,
                          defaults={"name": body.name, "municipality": body.municipality, "location": body.location},
                          expires_at=K.utcnow() + timedelta(hours=body.valid_hours))
    db.add(e)
    db.flush()
    audit.record(db, p.actor, "kiosk.enrollment_created", "kiosk_enrollment", e.id, label=body.label,
                 valid_hours=body.valid_hours)
    db.commit()
    return {"id": e.id, "code": code, "expires_at": e.expires_at.isoformat(),
            "note": "Shown once. Enter it in the installer on the kiosk computer."}


@router.delete("/api/admin/kiosk-enrollments/{eid}")
def admin_enroll_revoke(eid: int, p: Principal = Depends(require("kiosks.manage")), db: Session = Depends(get_db)):
    e = db.get(K.KioskEnrollment, eid)
    if not e:
        raise HTTPException(404, "no such enrollment code")
    e.revoked = True
    audit.record(db, p.actor, "kiosk.enrollment_revoked", "kiosk_enrollment", eid)
    db.commit()
    return {"ok": True}


@router.get("/api/admin/kiosk-releases")
def admin_releases(p: Principal = Depends(require("kiosks.read")), db: Session = Depends(get_db)):
    import json
    rows = db.scalars(select(K.KioskRelease)).all()
    rows = sorted(rows, key=lambda r: K._version_key(r.version), reverse=True)
    return {"releases": [{"version": r.version, "channel": r.channel, "status": r.status, "notes": r.notes,
                          "published_by": r.published_by, "published_at": r.published_at.isoformat(),
                          "files": {k: {"name": v["name"], "sha256": v["sha256"], "size": v["size"]}
                                    for k, v in json.loads(r.manifest)["files"].items()}} for r in rows]}


class ReleaseStatusIn(BaseModel):
    status: str = Field(pattern="^(active|withdrawn)$")


@router.post("/api/admin/kiosk-releases/{ver}/status")
def admin_release_status(ver: str, body: ReleaseStatusIn, p: Principal = Depends(require("kiosks.manage")),
                         db: Session = Depends(get_db)):
    """Withdrawing a release rolls back every kiosk following its channel to the previous active release."""
    r = db.get(K.KioskRelease, ver)
    if not r:
        raise HTTPException(404, "no such release")
    r.status = body.status
    audit.record(db, p.actor, f"kiosk.release_{body.status}", "kiosk_release", ver)
    db.commit()
    return {"ok": True}
