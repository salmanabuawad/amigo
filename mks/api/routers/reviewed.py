"""Reviewed answers: staff review, translate (local AI) and approve the answers residents get as they are."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ... import audit
from ... import reviewed_answers as RA
from ...db import get_db
from ...security.auth import Principal, require

router = APIRouter(prefix="/api/admin/reviewed-answers", tags=["reviewed-answers"])


def _get(db: Session, aid: str) -> RA.ReviewedAnswer:
    if db.scalar(select(RA.ReviewedAnswer.id).limit(1)) is None:
        RA.seed(db)
        db.commit()
    a = db.get(RA.ReviewedAnswer, aid)
    if a is None:
        raise HTTPException(404, "no such answer")
    return a


@router.get("")
def list_answers(db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    if db.scalar(select(RA.ReviewedAnswer.id).limit(1)) is None:
        RA.seed(db)
        db.commit()
    return [RA.answer_dict(db, a) for a in db.scalars(select(RA.ReviewedAnswer).order_by(RA.ReviewedAnswer.id))]


@router.post("/match")
def test_match(body: dict, db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    """Which answer a question would get, and whether it is served in that language (for checking phrasings)."""
    a, how = RA.find(db, str(body.get("question") or ""))
    lang = str(body.get("language") or "he")
    return {"answer_id": a.id if a else None, "how": how, "served": bool(a and RA.served_text(db, a, lang))}


@router.put("/{aid}")
def edit_answer(aid: str, body: dict, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    a = _get(db, aid)
    before = RA.answer_dict(db, a)
    try:
        RA.edit(a, body, p.actor)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    audit.record(db, p.actor, "reviewed_answer.edited", "reviewed_answer", aid,
                 before={k: before[k] for k in ("answer_he", "source_refs", "status")}, after_status=a.status)
    db.commit()
    return RA.answer_dict(db, a)


@router.post("/{aid}/approve")
def approve_answer(aid: str, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    a = _get(db, aid)
    try:
        RA.approve(a, p.actor)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    audit.record(db, p.actor, "reviewed_answer.approved", "reviewed_answer", aid, hash=a.approved_hash, text=a.answer_he)
    db.commit()
    return RA.answer_dict(db, a)


@router.post("/{aid}/status")
def set_status(aid: str, body: dict, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    a = _get(db, aid)
    st = body.get("status")
    if st not in ("draft", "disabled"):
        raise HTTPException(422, "status: draft or disabled (approve with /approve)")
    a.status, a.updated_by, a.updated_at = st, p.actor, RA.utcnow()
    audit.record(db, p.actor, f"reviewed_answer.{st}", "reviewed_answer", aid)
    db.commit()
    return RA.answer_dict(db, a)


@router.post("/{aid}/translate")
def translate_answer(aid: str, body: dict | None = None, db: Session = Depends(get_db),
                     p: Principal = Depends(require("collections.manage"))):
    from ...ai.local import LLMUnavailable

    a = _get(db, aid)
    langs = (body or {}).get("languages") or list(RA.NAMES)
    try:
        done = RA.translate(db, a, langs, actor=p.actor)
    except LLMUnavailable as e:
        db.rollback()
        raise HTTPException(503, f"the local AI model is not available: {e}") from e
    audit.record(db, p.actor, "reviewed_answer.translated", "reviewed_answer", aid, result=done)
    db.commit()
    return {"result": done, "answer": RA.answer_dict(db, a)}


@router.put("/{aid}/translations/{lang}")
def put_translation(aid: str, lang: str, body: dict, db: Session = Depends(get_db),
                    p: Principal = Depends(require("collections.manage"))):
    a = _get(db, aid)
    try:
        t = RA.set_translation(db, a, lang, str(body.get("text") or ""), bool(body.get("approve")), p.actor)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    audit.record(db, p.actor, "reviewed_answer.translation_saved", "reviewed_answer", f"{aid}:{lang}", status=t.status, text=t.text)
    db.commit()
    return RA.answer_dict(db, a)
