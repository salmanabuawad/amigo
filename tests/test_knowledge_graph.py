"""The resident app's municipal knowledge graph: served read-only, editable by administrators; regenerating it needs
knowledge records (none are bundled)."""
from __future__ import annotations

from mks import appsettings
from mks import knowledge_graph as KG

GRAPH = {"version": 1, "center": {"id": "amigo", "labels": {"he": "AMIGO", "en": "AMIGO"}},
         "departments": [{"id": "01", "labels": {"he": "משרד העלייה", "en": "Aliyah Ministry"}, "icon": "building"}],
         "services": [], "links": [], "lookup": {}}


def test_public_endpoint_and_admin_edit(client, admin):
    pub = client.get("/api/public/knowledge-graph")
    assert pub.status_code == 200
    assert {"departments", "services", "links", "lookup"} <= set(pub.json()) and "stats" not in pub.json()
    # administrators edit labels and icons; invalid edits are refused
    g = {**GRAPH, "departments": [{**GRAPH["departments"][0], "labels": {"he": "משרד העלייה", "en": "Aliyah Ministry (edited)"}}]}
    r = client.put("/api/admin/settings/knowledge_graph", headers=admin, json=g)
    assert r.status_code == 200, r.text
    appsettings._cache.pop("knowledge_graph", None)
    assert client.get("/api/public/knowledge-graph").json()["departments"][0]["labels"]["en"] == "Aliyah Ministry (edited)"
    bad = {**g, "departments": [{**g["departments"][0], "icon": "smiley"}]}
    assert client.put("/api/admin/settings/knowledge_graph", headers=admin, json=bad).status_code == 422
    assert client.post("/api/admin/knowledge-graph/regenerate").status_code in (401, 403)


def test_regenerate_without_knowledge_records_is_refused(client, admin, monkeypatch, tmp_path):
    monkeypatch.setattr(KG, "KB_SNAPSHOT", tmp_path / "none")
    monkeypatch.setattr(KG, "load_inputs", lambda root: (_ for _ in ()).throw(FileNotFoundError("no knowledge records")))
    assert client.post("/api/admin/knowledge-graph/regenerate", headers=admin).status_code == 409


def test_sources_carry_ids_and_category():
    from mks.conversation import _sources
    from mks.retrieval import Hit
    h = Hit(chunk_id=1, document_id=7, source_id=3, title="t", url="https://x", text="abc", language="he", authority_level=3,
            authority="", jurisdiction="national", effective_date=None, score=0.5, collection="public", category="housing")
    s = _sources([h])[0]
    assert (s["source_id"], s["document_id"], s["category"]) == (3, 7, "housing")
    assert {"n", "title", "url", "authority", "excerpt", "under_review"} <= set(s)
