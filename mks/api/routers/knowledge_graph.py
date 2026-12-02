"""The municipal knowledge graph: read-only for the resident app, regenerated from the knowledge base by administrators.
Editing goes through the generic setting endpoint (PUT /api/admin/settings/knowledge_graph)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from ... import appsettings, audit
from ... import knowledge_graph as KG
from ...db import get_db
from ...security.auth import Principal, require

router = APIRouter(tags=["knowledge-graph"])


@router.get("/api/public/knowledge-graph")
def public_graph(response: Response, db: Session = Depends(get_db)):
    g = appsettings.get("knowledge_graph", db)
    response.headers["Cache-Control"] = "public, max-age=300"
    return {k: g.get(k) for k in ("version", "center", "departments", "services", "links", "lookup") if k in g}


@router.post("/api/admin/knowledge-graph/regenerate")
def regenerate(db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    try:
        graph = KG.regenerate(db)
    except FileNotFoundError as e:
        raise HTTPException(409, str(e)) from e
    value = appsettings.put(db, "knowledge_graph", graph, p.actor)
    audit.record(db, p.actor, "knowledge_graph.regenerated", "setting", "knowledge_graph", stats=graph.get("stats"))
    db.commit()
    return {"stats": graph.get("stats"), "departments": len(value["departments"]), "services": len(value["services"]),
            "links": len(value["links"])}
