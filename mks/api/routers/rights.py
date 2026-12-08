"""The rights-providers registry: read by the resident app (localized), managed by administrators (mks/rights.py)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ... import audit
from ... import rights as R
from ...db import get_db
from ...security.auth import Principal, require

router = APIRouter(tags=["rights"])


def _ensure(db: Session) -> None:
    """The registry is seeded at bootstrap; an empty one (an older install) is seeded on first use."""
    if db.scalar(select(R.RightsProvider.id).limit(1)) is None:
        made = R.seed(db)
        audit.record(db, "system", "rights.seeded", "rights", "registry", **made)
        db.commit()


# ------------------------------------------------------------------------------------------ public
@router.get("/api/public/rights-providers")
def public_rights(response: Response, lang: str = "he", db: Session = Depends(get_db)):
    _ensure(db)
    response.headers["Cache-Control"] = "public, max-age=120"
    return R.public_view(db, lang)


class RouteIn(BaseModel):
    question: str = Field("", max_length=2000)
    answer: str = Field("", max_length=6000)
    language: str = "he"


@router.post("/api/public/rights-providers/route")
def public_route(body: RouteIn, db: Session = Depends(get_db)):
    """Which rights domains and providers a question is about: the question bank of the corpus review first, the
    domains' words second (no model, no eligibility). With `answer`, the answer's words are used only when the
    question alone pointed nowhere."""
    _ensure(db)
    out = R.route_question(db, body.question, body.answer)
    out["providers"] = R.localize_providers(db, out["providers"], body.language)
    return out


# ------------------------------------------------------------------------------------------ administration
def _bad(e: ValueError):
    raise HTTPException(422, str(e)) from e


@router.get("/api/admin/rights-providers")
def admin_rights(db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    _ensure(db)
    return R.admin_view(db)


@router.get("/api/admin/rights-providers/export")
def admin_export(db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    return R.export_file(db)


@router.post("/api/admin/rights-providers/providers")
def create_provider(body: dict, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    try:
        pr = R.new_provider(db, body, p.actor)
    except ValueError as e:
        _bad(e)
    db.flush()
    audit.record(db, p.actor, "rights.provider.created", "rights_provider", pr.id, **R.provider_dict(pr))
    db.commit()
    return R.provider_dict(pr)


@router.put("/api/admin/rights-providers/providers/{pid}")
def update_provider(pid: str, body: dict, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    pr = db.get(R.RightsProvider, pid)
    if pr is None:
        raise HTTPException(404, "no such provider")
    before = R.provider_dict(pr)
    try:
        R.apply_provider(db, pr, body, p.actor)
    except ValueError as e:
        db.rollback()
        _bad(e)
    after = R.provider_dict(pr)
    audit.record(db, p.actor, "rights.provider.updated", "rights_provider", pid,
                 changes={k: [before[k], after[k]] for k in after if before.get(k) != after[k] and k not in ("updated_at", "updated_by")})
    db.commit()
    return after


@router.delete("/api/admin/rights-providers/providers/{pid}")
def delete_provider(pid: str, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    """Only an organization an administrator added, and only without links; the file's organizations are disabled instead."""
    pr = db.get(R.RightsProvider, pid)
    if pr is None:
        raise HTTPException(404, "no such provider")
    if pr.origin != "admin":
        raise HTTPException(409, "organizations from the registry file are disabled, not deleted")
    if db.scalar(select(R.RightsLink.id).where(R.RightsLink.provider_id == pid).limit(1)):
        raise HTTPException(409, "remove this organization's domain links first")
    db.delete(pr)
    audit.record(db, p.actor, "rights.provider.deleted", "rights_provider", pid)
    db.commit()
    return {"deleted": pid}


@router.put("/api/admin/rights-providers/domains/{did}")
def update_domain(did: str, body: dict, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    d = db.get(R.RightsDomain, did)
    if d is None:
        raise HTTPException(404, "no such domain")
    if "name_he" in body:
        if not str(body["name_he"] or "").strip():
            raise HTTPException(422, "a Hebrew name is required")
        d.name_he = str(body["name_he"]).strip()[:200]
    if "enabled" in body:
        d.enabled = bool(body["enabled"])
    if "keywords" in body:
        kw = body["keywords"] or {}
        if not isinstance(kw, dict) or any(k not in R.LANGS or not isinstance(v, list) for k, v in kw.items()):
            raise HTTPException(422, "keywords: {language: [words]}")
        d.keywords = {k: [str(w).strip()[:80] for w in v if str(w).strip()][:80] for k, v in kw.items()}
    d.updated_by, d.updated_at = p.actor, R.utcnow()
    audit.record(db, p.actor, "rights.domain.updated", "rights_domain", did, fields=sorted(body))
    db.commit()
    return {"id": d.id, "name_he": d.name_he, "enabled": d.enabled, "keywords": d.keywords}


@router.post("/api/admin/rights-providers/links")
def create_link(body: dict, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    d = db.get(R.RightsDomain, str(body.get("domain_id") or ""))
    pr = db.get(R.RightsProvider, str(body.get("provider_id") or ""))
    if d is None or pr is None:
        raise HTTPException(404, "unknown domain or provider")
    if db.scalar(select(R.RightsLink.id).where(R.RightsLink.domain_id == d.id, R.RightsLink.provider_id == pr.id)):
        raise HTTPException(409, "this organization is already linked to the domain")
    try:
        ents = R.validate_link(db, pr, str(body.get("role") or "grants"), body.get("entitlements_he") or [])
    except ValueError as e:
        _bad(e)
    ln = R.RightsLink(domain_id=d.id, provider_id=pr.id, role=body.get("role") or "grants", entitlements_he=ents,
                      origin="admin", updated_by=p.actor, position=99)
    db.add(ln)
    db.flush()
    audit.record(db, p.actor, "rights.link.created", "rights_link", ln.id, **R.link_dict(ln))
    db.commit()
    return R.link_dict(ln)


@router.put("/api/admin/rights-providers/links/{lid}")
def update_link(lid: int, body: dict, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    ln = db.get(R.RightsLink, lid)
    if ln is None:
        raise HTTPException(404, "no such link")
    pr = db.get(R.RightsProvider, ln.provider_id)
    role = str(body.get("role") or ln.role)
    try:
        ents = R.validate_link(db, pr, role, body["entitlements_he"] if "entitlements_he" in body else ln.entitlements_he)
    except ValueError as e:
        _bad(e)
    before = R.link_dict(ln)
    ln.role, ln.entitlements_he, ln.updated_by, ln.updated_at = role, ents, p.actor, R.utcnow()
    audit.record(db, p.actor, "rights.link.updated", "rights_link", lid, before=before, after=R.link_dict(ln))
    db.commit()
    return R.link_dict(ln)


@router.delete("/api/admin/rights-providers/links/{lid}")
def delete_link(lid: int, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    ln = db.get(R.RightsLink, lid)
    if ln is None:
        raise HTTPException(404, "no such link")
    audit.record(db, p.actor, "rights.link.deleted", "rights_link", lid, **R.link_dict(ln))
    db.delete(ln)
    db.commit()
    return {"deleted": lid}


@router.get("/api/admin/rights-providers/translations")
def list_translations(lang: str, db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    if lang not in R.NAMES:
        raise HTTPException(422, "unknown language")
    rows = {t.src_hash: t for t in db.scalars(select(R.RightsTranslation).where(R.RightsTranslation.lang == lang))}
    out = []
    for he in R.hebrew_texts(db):
        t = rows.get(R.src_hash(he))
        out.append({"he": he, "text": t.text if t else None, "status": t.status if t else "missing",
                    "engine": t.engine if t else None, "updated_by": t.updated_by if t else None})
    return {"language": lang, "items": out}


@router.put("/api/admin/rights-providers/translations")
def put_translation(body: dict, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    try:
        row = R.set_translation(db, str(body.get("he") or ""), str(body.get("lang") or ""), str(body.get("text") or ""),
                                bool(body.get("approve")), p.actor)
    except ValueError as e:
        _bad(e)
    audit.record(db, p.actor, "rights.translation.saved", "rights_translation", f"{row.lang}:{row.src_hash[:12]}",
                 status=row.status, he=row.src_he, text=row.text)
    db.commit()
    return {"he": row.src_he, "lang": row.lang, "text": row.text, "status": row.status}


# ------------------------------------------------------------------------------------------------ registry
@router.get("/api/admin/rights-registry")
def rights_registry(p: Principal = Depends(require("dashboard.read"))):
    """The structured immigrant rights registry in the brief's field names (mks/registry.py); null = not held."""
    from ... import registry
    return registry.registry()


@router.get("/api/admin/rights-registry/coverage")
def rights_registry_coverage(p: Principal = Depends(require("dashboard.read"))):
    """The coverage matrix (markdown): rights per domain, missing fields, translations."""
    from fastapi.responses import PlainTextResponse

    from ... import registry
    return PlainTextResponse(registry.coverage_markdown(), media_type="text/markdown; charset=utf-8")
