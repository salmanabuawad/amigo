"""Amigo's avatar clips: administration and the resident app."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ... import appsettings, audit
from ... import avatar as A
from ...db import get_db
from ...security.auth import Principal, require

router = APIRouter(tags=["avatar"])


def _out(c: A.AvatarClip) -> dict:
    return {"state": c.state, "mime": c.mime, "duration_s": c.duration_s, "width": c.width, "height": c.height,
            "source": c.source, "updated_by": c.updated_by, "updated_at": c.updated_at, "bytes": len(c.data)}


@router.get("/api/admin/avatar")
def state(db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    from ... import avatar_gen as G
    from ...models import Job
    clips = {c.state: _out(c) for c in db.scalars(select(A.AvatarClip)) if c.state != "visemes"}
    faces = [{"id": f.id, "model": f.model, "prompt": f.prompt, "chosen": f.chosen, "created_at": f.created_at}
             for f in db.scalars(select(G.AvatarFace).order_by(G.AvatarFace.id.desc()).limit(12))]
    jobs = [{"id": j.id, "status": getattr(j.status, "value", j.status), "step": (j.payload or {}).get("step"),
             "error": j.error, "created_at": j.created_at}
            for j in db.scalars(select(Job).where(Job.kind == "avatar_generate").order_by(Job.id.desc()).limit(5))]
    return {"setting": appsettings.get("avatar", db), "states": A.STATES, "required": A.REQUIRED, "clips": clips,
            "public": A.public_state(db, appsettings.get("avatar", db)), "faces": faces, "jobs": jobs,
            "image_models": G.IMAGE_MODELS,
            "persona": (appsettings.get("voice.elevenlabs", db) or {}).get("persona", "")}


def _busy(db: Session):
    from ...models import Job
    j = db.scalar(select(Job).where(Job.kind == "avatar_generate", Job.status.in_(["queued", "running"])))
    if j is not None:
        raise HTTPException(409, f"a generation is already in progress (job {j.id})")


@router.post("/api/admin/avatar/generate/faces")
def gen_faces(body: dict, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    from ... import avatar_gen as G
    from ...lifecycle import enqueue
    desc = str(body.get("description") or "").strip()
    if not 10 <= len(desc) <= 1500:
        raise HTTPException(422, "describe Amigo's look in 10–1500 characters")
    model = body.get("model") or G.IMAGE_MODELS[0]
    if model not in G.IMAGE_MODELS:
        raise HTTPException(422, "unknown image model")
    _busy(db)
    job = enqueue(db, "avatar_generate", {"step": "faces", "description": desc, "model": model,
                                          "count": max(1, min(int(body.get("count") or 2), 4))}, requested_by=p.actor)
    audit.record(db, p.actor, "avatar.generate_requested", "avatar", None, step="faces", job=job.id)
    db.commit()
    return {"job_id": job.id}


@router.post("/api/admin/avatar/generate/clips")
def gen_clips(body: dict, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    from ... import avatar_gen as G
    from ...lifecycle import enqueue
    face = db.get(G.AvatarFace, int(body.get("face_id") or 0))
    if face is None:
        raise HTTPException(404, "portrait not found")
    states = [s for s in (body.get("states") or ["idle", "talking", "listening"]) if s in A.STATES]
    if not states:
        raise HTTPException(422, "choose the clips to make")
    _busy(db)
    job = enqueue(db, "avatar_generate", {"step": "clips", "face_id": face.id, "states": states,
                                          "lang": body.get("lang") or "he"}, requested_by=p.actor)
    audit.record(db, p.actor, "avatar.generate_requested", "avatar", None, step="clips", job=job.id, face=face.id)
    db.commit()
    return {"job_id": job.id}


@router.get("/api/admin/avatar/faces/{fid}")
def face_image(fid: int, db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    from fastapi.responses import Response

    from ... import avatar_gen as G
    f = db.get(G.AvatarFace, fid)
    if f is None:
        raise HTTPException(404, "not found")
    return Response(f.data, media_type=f.mime, headers={"Cache-Control": "no-store"})


@router.put("/api/admin/avatar")
def put(body: dict, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    try:
        v = appsettings.put(db, "avatar", body, p.actor)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    if v["mode"] == "video" and not all(db.get(A.AvatarClip, s) for s in A.REQUIRED):
        db.rollback()
        raise HTTPException(409, "upload at least the idle and talking clips first")
    audit.record(db, p.actor, "avatar.mode", "setting", "avatar", mode=v["mode"])
    db.commit()
    return v


@router.post("/api/admin/avatar/visemes")
async def upload_visemes(file: UploadFile = File(...), meta: str = Form(...), source: str = Form(""),
                         db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    import json
    try:
        c = A.save_visemes(db, await file.read(8 * 1024 * 1024 + 1), json.loads(meta), p.actor, source)
    except (A.AvatarError, ValueError) as e:
        raise HTTPException(422, str(e)) from e
    audit.record(db, p.actor, "avatar.visemes_uploaded", "avatar_clip", "visemes", **c.meta)
    db.commit()
    return {"state": "visemes", **c.meta}


@router.post("/api/admin/avatar/{state}")
async def upload(state: str, file: UploadFile = File(...), source: str = Form(""), db: Session = Depends(get_db),
                 p: Principal = Depends(require("collections.manage"))):
    try:
        c = A.save_clip(db, state, await file.read(40 * 1024 * 1024 + 1), file.filename or "clip.mp4", p.actor, source)
    except A.AvatarError as e:
        raise HTTPException(422, str(e)) from e
    audit.record(db, p.actor, "avatar.clip_uploaded", "avatar_clip", state, seconds=c.duration_s, source=source[:200])
    db.commit()
    return _out(c)


@router.delete("/api/admin/avatar/{state}")
def remove(state: str, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    c = db.get(A.AvatarClip, state)
    if c is None:
        raise HTTPException(404, "no clip")
    if state in A.REQUIRED and appsettings.get("avatar", db).get("mode") == "video":
        raise HTTPException(409, "switch Amigo back to the illustrated character before removing a required clip")
    db.delete(c)
    audit.record(db, p.actor, "avatar.clip_removed", "avatar_clip", state)
    db.commit()
    return {"ok": True}


@router.get("/api/public/avatar")
def public(db: Session = Depends(get_db)):
    return A.public_state(db, appsettings.get("avatar", db))


@router.get("/api/public/avatar/{name}")
def clip(name: str, request: Request, db: Session = Depends(get_db)):
    from .public import _ranged
    state, _, ext = name.partition(".")
    ok = (state in A.STATES and ext in ("mp4", "webm")) or (state == "visemes" and ext == "jpg")
    c = db.get(A.AvatarClip, state) if ok else None
    if c is None:
        raise HTTPException(404, "not found")
    return _ranged(c.data, c.mime, request, "public, max-age=86400")


@router.get("/api/admin/avatar/{state}/video")
def admin_clip(state: str, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    from .public import _ranged
    c = db.get(A.AvatarClip, state)
    if c is None:
        raise HTTPException(404, "not found")
    return _ranged(c.data, c.mime, request, "no-store")
