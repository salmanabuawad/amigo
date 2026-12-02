"""The mayor's welcome: administration (/api/admin/welcome/*) and the resident app (/api/public/welcome*).

The public side serves published recordings only — there is no public way to make any voice, least of all the
mayor's, say something else."""
from __future__ import annotations

import threading
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ... import appsettings, audit
from ... import welcome as W
from ...db import get_db
from ...security.auth import Principal, require

router = APIRouter(tags=["welcome"])
_lock = threading.Lock()          # one synthesis at a time (shares the CPU with the resident voice)
_mp3: dict[tuple[int, str], bytes] = {}
_env: dict[int, str] = {}         # loudness track per recording (the ring around the photo pulses with the voice)


def _err(e: Exception) -> HTTPException:
    return HTTPException(409 if isinstance(e, W.WelcomeError) else 422, str(e))


def _rec_out(r: W.WelcomeRecording) -> dict:
    return {"id": r.id, "language": r.language, "kind": r.kind.value, "engine": r.engine, "voice": r.voice,
            "ai_translated": r.ai_translated, "duration_s": r.duration_s, "cues": r.cues,
            "pronunciation": r.pronunciation or None, "status": r.status.value, "published": r.published,
            "consent_id": r.consent_id, "has_video": r.video_enc is not None, "has_preview": r.preview_enc is not None, "video_engine": r.video_engine,
            "created_by": r.created_by, "created_at": r.created_at,
            "decided_by": r.decided_by, "decided_at": r.decided_at, "decision_note": r.decision_note,
            "script_text": r.script_text}


def _consent_out(c: W.VoiceConsent, db: Session) -> dict:
    samples = list(db.scalars(select(W.VoiceSample).where(W.VoiceSample.consent_id == c.id)))
    return {"id": c.id, "person": c.person, "scope": c.scope, "allows_clone": c.allows_clone,
            "allows_cloud": c.allows_cloud, "allows_likeness": c.allows_likeness, "languages": c.languages, "granted_on": c.granted_on,
            "expires_on": c.expires_on, "document_name": c.document_name, "recorded_by": c.recorded_by,
            "created_at": c.created_at, "revoked_at": c.revoked_at, "revoked_by": c.revoked_by, "active": c.active(),
            "clone_voice": bool(c.clone_voice_id),
            "samples": [{"id": s.id, "name": s.name, "duration_s": s.duration_s, "uploaded_by": s.uploaded_by,
                         "created_at": s.created_at} for s in samples]}


# ================================================================================================ admin
from ...models import Job  # noqa: E402


@router.get("/api/admin/welcome")
def state(db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    if W.seed_scripts(db):
        db.commit()
    from ...speech.tts import ElevenLabsTTS
    photo = db.get(W.WelcomePhoto, 1)
    return {
        "setting": appsettings.get("welcome", db),
        "engines": {"local": True, "elevenlabs": ElevenLabsTTS().available()[0],
                    "elevenlabs_clone": bool(W.active_consent(db, clone=True, cloud=True))},
        "scripts": [{"language": s.language, "title": s.title, "text": s.text, "origin": s.origin,
                     "status": s.status.value, "approved_by": s.approved_by, "approved_at": s.approved_at,
                     "approval_note": s.approval_note, "updated_by": s.updated_by, "updated_at": s.updated_at}
                    for s in sorted(db.scalars(select(W.WelcomeScript)), key=lambda x: W.WELCOME_LANGS.index(x.language))],
        "recordings": [_rec_out(r) for r in db.scalars(select(W.WelcomeRecording)
                                                        .where(W.WelcomeRecording.status != W.RecStatus.retired)
                                                        .order_by(W.WelcomeRecording.id.desc()).limit(60))],
        "consents": [_consent_out(c, db) for c in db.scalars(select(W.VoiceConsent).order_by(W.VoiceConsent.id.desc()))],
        "animation": {"ready": W.animation_ready()[0], "detail": W.animation_ready()[1],
                      "jobs": [{"id": j.id, "status": getattr(j.status, "value", j.status),
                                "recording_id": (j.payload or {}).get("recording_id"), "error": j.error}
                               for j in db.scalars(select(Job).where(Job.kind == "welcome_video")
                                                   .order_by(Job.id.desc()).limit(5))]},
        "photo": None if photo is None else {"source": photo.source, "credit": photo.credit,
                                             "authorized": photo.authorized, "note": photo.authorization_note,
                                             "updated_by": photo.updated_by, "updated_at": photo.updated_at},
    }


@router.put("/api/admin/welcome/setting")
def put_setting(body: dict, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    try:
        v = appsettings.put(db, "welcome", body, p.actor)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    audit.record(db, p.actor, "welcome.setting", "setting", "welcome", value=v)
    db.commit()
    return v


@router.put("/api/admin/welcome/scripts/{lang}")
def put_script(lang: str, body: dict, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    if lang not in W.WELCOME_LANGS:
        raise HTTPException(404, "unsupported language")
    text = str(body.get("text") or "").strip()
    if not 10 <= len(text) <= 1500:
        raise HTTPException(422, "the message must be 10–1500 characters")
    s = db.get(W.WelcomeScript, lang) or W.WelcomeScript(language=lang, text="", title=W.TITLE[lang])
    changed = s.text.strip() != text
    s.text, s.title = text, str(body.get("title") or s.title or W.TITLE[lang])[:200]
    if body.get("origin") in ("original", "ai_translated", "human_translated"):
        s.origin = body["origin"]
    if changed:  # an edited script needs the mayor's office approval again
        s.status, s.approved_by, s.approved_at, s.approval_note = W.ScriptStatus.draft, None, None, ""
        W.retire_stale(db, lang, text)
    s.updated_by, s.updated_at = p.actor, W.utcnow()
    db.merge(s)
    audit.record(db, p.actor, "welcome.script_edited", "welcome_script", lang, changed=changed, origin=s.origin)
    db.commit()
    return {"ok": True, "status": s.status.value}


@router.post("/api/admin/welcome/scripts/{lang}/approve")
def approve_script(lang: str, body: dict, db: Session = Depends(get_db), p: Principal = Depends(require("approvals.decide"))):
    s = db.get(W.WelcomeScript, lang)
    if s is None:
        raise HTTPException(404, "no script")
    note = str(body.get("note") or "").strip()
    if not note:
        raise HTTPException(422, "record who in the mayor's office approved it (and how)")
    s.status, s.approved_by, s.approved_at, s.approval_note = W.ScriptStatus.approved, p.actor, W.utcnow(), note[:1000]
    audit.record(db, p.actor, "welcome.script_approved", "welcome_script", lang, note=note[:300])
    db.commit()
    return {"ok": True}


@router.post("/api/admin/welcome/generate/{lang}")
def generate(lang: str, body: dict | None = None, db: Session = Depends(get_db),
             p: Principal = Depends(require("collections.manage"))):
    engine = (body or {}).get("engine") or appsettings.get("welcome", db).get("engine", "local")
    if engine not in appsettings.WELCOME_ENGINES:
        raise HTTPException(422, "unknown engine")
    try:
        with _lock:
            rec = W.generate(db, lang, engine, p.actor)
            try:
                W.evaluate_pronunciation(db, rec)
            except Exception as e:  # noqa: BLE001 - the recording stands; the check can be repeated
                rec.pronunciation = {"error": str(e)[:200]}
    except (W.WelcomeError, Exception) as e:  # noqa: BLE001
        db.rollback()
        raise _err(e) from e
    audit.record(db, p.actor, "welcome.generated", "welcome_recording", rec.id, language=lang, engine=engine,
                 kind=rec.kind.value)
    db.commit()
    return _rec_out(rec)


@router.post("/api/admin/welcome/recordings/{lang}/upload")
async def upload(lang: str, file: UploadFile = File(...), db: Session = Depends(get_db),
                 p: Principal = Depends(require("collections.manage"))):
    data = await file.read(25 * 1024 * 1024 + 1)
    try:
        rec = W.upload_recording(db, lang, data, file.filename or "recording", p.actor)
        try:
            with _lock:
                W.evaluate_pronunciation(db, rec)
        except Exception as e:  # noqa: BLE001
            rec.pronunciation = {"error": str(e)[:200]}
    except W.WelcomeError as e:
        db.rollback()
        raise _err(e) from e
    audit.record(db, p.actor, "welcome.recording_uploaded", "welcome_recording", rec.id, language=lang)
    db.commit()
    return _rec_out(rec)


@router.post("/api/admin/welcome/recordings/{rid}/evaluate")
def evaluate(rid: int, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    rec = db.get(W.WelcomeRecording, rid) or _404()
    try:
        with _lock:
            out = W.evaluate_pronunciation(db, rec)
    except Exception as e:  # noqa: BLE001
        raise _err(e) from e
    db.commit()
    return out


@router.post("/api/admin/welcome/recordings/{rid}/decide")
def decide(rid: int, body: dict, db: Session = Depends(get_db), p: Principal = Depends(require("approvals.decide"))):
    rec = db.get(W.WelcomeRecording, rid) or _404()
    approve = bool(body.get("approve"))
    try:
        W.decide(db, rec, approve, p.actor, str(body.get("note") or ""))
    except W.WelcomeError as e:
        raise _err(e) from e
    audit.record(db, p.actor, "welcome.recording_" + ("approved" if approve else "rejected"), "welcome_recording",
                 rid, language=rec.language, kind=rec.kind.value, published=rec.published)
    db.commit()
    _mp3.clear()
    return _rec_out(rec)


@router.post("/api/admin/welcome/recordings/{rid}/unpublish")
def unpublish(rid: int, db: Session = Depends(get_db), p: Principal = Depends(require("approvals.decide"))):
    rec = db.get(W.WelcomeRecording, rid) or _404()
    rec.published, rec.status = False, W.RecStatus.retired
    audit.record(db, p.actor, "welcome.recording_unpublished", "welcome_recording", rid)
    db.commit()
    return _rec_out(rec)


@router.get("/api/admin/welcome/recordings/{rid}/audio")
def admin_audio(rid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    from .public import _ranged
    rec = db.get(W.WelcomeRecording, rid) or _404()
    return _ranged(W.audio_bytes(rec), "audio/ogg", request, "no-store")


@router.post("/api/admin/welcome/recordings/{rid}/video")
async def add_video(rid: int, file: UploadFile = File(...), engine: str = Form(""), db: Session = Depends(get_db),
                    p: Principal = Depends(require("collections.manage"))):
    rec = db.get(W.WelcomeRecording, rid) or _404()
    try:
        W.attach_video(db, rec, await file.read(60 * 1024 * 1024 + 1), file.filename or "video.mp4", engine, p.actor)
    except W.WelcomeError as e:
        raise _err(e) from e
    audit.record(db, p.actor, "welcome.video_attached", "welcome_recording", rid, engine=rec.video_engine,
                 consent=rec.likeness_consent_id)
    db.commit()
    return _rec_out(rec)


@router.post("/api/admin/welcome/recordings/{rid}/animate")
def animate(rid: int, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    """Queue a talking-photo video for this recording (background worker, about 25 minutes)."""
    from ...lifecycle import enqueue
    from ...models import Job
    rec = db.get(W.WelcomeRecording, rid) or _404()
    try:
        W.check_can_animate(db, rec)
    except W.WelcomeError as e:
        raise _err(e) from e
    busy = db.scalar(select(Job).where(Job.kind == "welcome_video", Job.status.in_(["queued", "running"])))
    if busy is not None:
        raise HTTPException(409, f"another animation is in progress (job {busy.id})")
    job = enqueue(db, "welcome_video", {"recording_id": rid}, requested_by=p.actor)
    audit.record(db, p.actor, "welcome.video_requested", "welcome_recording", rid, job=job.id)
    db.commit()
    return {"job_id": job.id}


@router.get("/api/admin/welcome/recordings/{rid}/video")
def admin_video(rid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    from .public import _ranged
    rec = db.get(W.WelcomeRecording, rid) or _404()
    if not rec.video_enc:
        _404()
    return _ranged(W._dec(rec.video_enc), "video/mp4", request, "no-store")


@router.post("/api/admin/welcome/recordings/{rid}/preview")
async def add_preview(rid: int, file: UploadFile = File(...), db: Session = Depends(get_db),
                      p: Principal = Depends(require("collections.manage"))):
    """A watermarked draft (awaiting the mayor's approval) for the mayor's office: administrators only."""
    from ...security.malware import scan
    rec = db.get(W.WelcomeRecording, rid) or _404()
    data = await file.read(60 * 1024 * 1024 + 1)
    if not data or len(data) > 60 * 1024 * 1024:
        raise HTTPException(422, "60 MB at most")
    res = scan(file.filename or "preview.mp4", data, media=True)
    if not res.accepted:
        raise HTTPException(422, f"file refused: {res.detail}")
    rec.preview_enc = W._enc(data)
    audit.record(db, p.actor, "welcome.preview_attached", "welcome_recording", rid, bytes=len(data))
    db.commit()
    return _rec_out(rec)


@router.get("/api/admin/welcome/recordings/{rid}/preview")
def get_preview(rid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    from .public import _ranged
    rec = db.get(W.WelcomeRecording, rid) or _404()
    if not rec.preview_enc:
        _404()
    audit.record(db, p.actor, "welcome.preview_viewed", "welcome_recording", rid)
    db.commit()
    return _ranged(W._dec(rec.preview_enc), "video/mp4", request, "no-store")


@router.post("/api/admin/welcome/consents")
async def add_consent(person: str = Form(..., max_length=200), scope: str = Form(..., max_length=4000),
                      granted_on: date = Form(...), expires_on: date | None = Form(None),
                      allows_clone: bool = Form(False), allows_cloud: bool = Form(False),
                      allows_likeness: bool = Form(False),
                      languages: str = Form(""), document: UploadFile = File(...),
                      db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    from ...security.malware import scan
    data = await document.read(15 * 1024 * 1024 + 1)
    if not data or len(data) > 15 * 1024 * 1024:
        raise HTTPException(422, "attach the signed consent (15 MB at most)")
    res = scan(document.filename or "consent", data, media=True)
    if not res.accepted:
        raise HTTPException(422, f"file refused: {res.detail}")
    langs = [x for x in languages.split(",") if x in W.WELCOME_LANGS]
    c = W.VoiceConsent(person=person.strip(), scope=scope.strip(), granted_on=granted_on, expires_on=expires_on,
                       allows_clone=allows_clone, allows_cloud=allows_cloud, allows_likeness=allows_likeness,
                       languages=langs,
                       document_enc=W._enc(data), document_name=(document.filename or "consent")[:300],
                       document_mime=(document.content_type or "application/octet-stream")[:120], recorded_by=p.actor)
    db.add(c)
    db.flush()
    audit.record(db, p.actor, "welcome.consent_recorded", "voice_consent", c.id, person=c.person, clone=allows_clone, likeness=allows_likeness,
                 cloud=allows_cloud, languages=langs, expires_on=str(expires_on) if expires_on else None)
    db.commit()
    return _consent_out(c, db)


@router.get("/api/admin/welcome/consents/{cid}/document")
def consent_document(cid: int, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    c = db.get(W.VoiceConsent, cid) or _404()
    audit.record(db, p.actor, "welcome.consent_viewed", "voice_consent", cid)
    db.commit()
    return Response(W._dec(c.document_enc), media_type=c.document_mime,
                    headers={"Content-Disposition": f'attachment; filename="consent-{cid}"', "Cache-Control": "no-store"})


@router.post("/api/admin/welcome/consents/{cid}/revoke")
def revoke(cid: int, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    c = db.get(W.VoiceConsent, cid) or _404()
    if c.revoked_at:
        raise HTTPException(409, "already revoked")
    n = W.revoke_consent(db, c, p.actor)
    W.delete_clone_voice(c)
    audit.record(db, p.actor, "welcome.consent_revoked", "voice_consent", cid, unpublished=n)
    db.commit()
    _mp3.clear()
    return {"ok": True, "unpublished": n}


@router.post("/api/admin/welcome/consents/{cid}/samples")
async def add_sample(cid: int, file: UploadFile = File(...), db: Session = Depends(get_db),
                     p: Principal = Depends(require("collections.manage"))):
    c = db.get(W.VoiceConsent, cid) or _404()
    data = await file.read(25 * 1024 * 1024 + 1)
    try:
        s = W.add_sample(db, c, data, file.filename or "sample", p.actor)
    except W.WelcomeError as e:
        raise _err(e) from e
    audit.record(db, p.actor, "welcome.voice_sample_added", "voice_consent", cid, sample=s.id, seconds=s.duration_s)
    db.commit()
    return _consent_out(c, db)


@router.post("/api/admin/welcome/consents/{cid}/clone")
def clone(cid: int, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    c = db.get(W.VoiceConsent, cid) or _404()
    try:
        W.create_clone_voice(db, c)
    except W.WelcomeError as e:
        raise _err(e) from e
    audit.record(db, p.actor, "welcome.clone_voice_created", "voice_consent", cid)
    db.commit()
    return _consent_out(c, db)


@router.post("/api/admin/welcome/photo")
async def photo(file: UploadFile = File(...), source: str = Form(""), credit: str = Form(""),
                authorized: bool = Form(False), note: str = Form(""), db: Session = Depends(get_db),
                p: Principal = Depends(require("collections.manage"))):
    try:
        W.set_photo(db, await file.read(8 * 1024 * 1024 + 1), file.content_type or "", p.actor, source=source,
                    credit=credit, authorized=authorized, note=note)
    except W.WelcomeError as e:
        raise _err(e) from e
    audit.record(db, p.actor, "welcome.photo_set", "welcome_photo", 1, authorized=authorized, source=source[:200])
    db.commit()
    return {"ok": True}


@router.put("/api/admin/welcome/photo")
def photo_authorize(body: dict, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    ph = db.get(W.WelcomePhoto, 1) or _404()
    ph.authorized = bool(body.get("authorized"))
    if "note" in body:
        ph.authorization_note = str(body.get("note") or "")[:2000]
    ph.updated_by, ph.updated_at = p.actor, W.utcnow()
    audit.record(db, p.actor, "welcome.photo_authorization", "welcome_photo", 1, authorized=ph.authorized)
    db.commit()
    return {"ok": True}


@router.get("/api/admin/welcome/photo")
def admin_photo(db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    ph = db.get(W.WelcomePhoto, 1) or _404()
    return Response(W._dec(ph.image_enc), media_type=ph.mime, headers={"Cache-Control": "no-store"})


def _404():
    raise HTTPException(404, "not found")


# ================================================================================================ public
@router.get("/api/public/welcome")
def public_welcome(db: Session = Depends(get_db)):
    return W.public_state(db, appsettings.get("welcome", db))


@router.get("/api/public/welcome/photo")
def public_photo(db: Session = Depends(get_db)):
    ph = db.get(W.WelcomePhoto, 1)
    if not (appsettings.get("welcome", db).get("enabled") and ph and ph.authorized):
        _404()
    return Response(W._dec(ph.image_enc), media_type=ph.mime, headers={"Cache-Control": "public, max-age=3600"})


@router.get("/api/public/welcome/{lang}")
def public_message(lang: str, db: Session = Depends(get_db)):
    setting = appsettings.get("welcome", db)
    if not setting.get("enabled"):
        _404()
    found = W.message_for(db, lang, setting)
    if found is None:
        _404()
    rec, cues, translated = found
    if rec.id not in _env:
        from .public import loudness_track
        _env[rec.id] = loudness_track(W.audio_bytes(rec))
    return {"language": lang, "spoken": rec.language, "title": W.TITLE.get(lang, ""),
            "env": _env[rec.id], "fps": 25,
            "text": " ".join(c["text"] for c in cues), "cues": cues,
            "duration_s": rec.duration_s, "kind": rec.kind.value, "ai_translated": translated,
            "audio": {"ogg": f"/api/public/welcome/audio/{rec.id}.ogg", "mp3": f"/api/public/welcome/audio/{rec.id}.mp3"},
            "video": f"/api/public/welcome/video/{rec.id}.mp4" if rec.video_enc else None}


@router.get("/api/public/welcome/video/{name}")
def public_video(name: str, request: Request, db: Session = Depends(get_db)):
    from .public import _ranged
    rid_s, _, ext = name.partition(".")
    if not rid_s.isdigit() or ext != "mp4":
        _404()
    rec = db.get(W.WelcomeRecording, int(rid_s))
    if rec is None or not rec.published or not rec.video_enc or not appsettings.get("welcome", db).get("enabled"):
        _404()
    return _ranged(W._dec(rec.video_enc), "video/mp4", request, "public, max-age=600")


@router.get("/api/public/welcome/audio/{name}")
def public_audio(name: str, request: Request, db: Session = Depends(get_db)):
    from .public import _ranged
    rid_s, _, ext = name.partition(".")
    if not rid_s.isdigit() or ext not in ("ogg", "mp3"):
        _404()
    rec = db.get(W.WelcomeRecording, int(rid_s))
    if rec is None or not rec.published or not appsettings.get("welcome", db).get("enabled"):
        _404()
    data = W.audio_bytes(rec)
    if ext == "mp3":
        key = (rec.id, "mp3")
        if key not in _mp3:
            from ...speech.audio import mp3_from_ogg
            _mp3[key] = mp3_from_ogg(data)
        data = _mp3[key]
    return _ranged(data, "audio/ogg" if ext == "ogg" else "audio/mpeg", request, "public, max-age=600")
