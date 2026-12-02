"""The resident app's municipal knowledge graph: built only from the knowledge base, served read-only, editable by
administrators, and mapping retrieved sources to their organization and service."""
from __future__ import annotations

from pathlib import Path

import pytest

from mks import appsettings
from mks import knowledge_graph as KG

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def graph():
    records, routing = KG.load_inputs(ROOT)
    sources = [{"id": 18, "name": "עיריית נתניה – אתר: ארנונה"}, {"id": 14, "name": "ביטוח לאומי – עולים חדשים"},
               {"id": 15, "name": "כל זכות – עולים"}]
    return KG.build(records, routing, sources)


def test_built_only_from_the_knowledge_base(graph):
    records, routing = KG.load_inputs(ROOT)
    fair = {p["id"] for p in routing["providers"]}
    deps = {d["id"] for d in graph["departments"]}
    assert fair <= deps and deps - fair == {KG.MUNICIPALITY, KG.GENERIC}
    # every service is a category the organization really has records in (or a mapped municipal website area)
    have = {(KG._dept_of(r), r["category"]) for r in records}
    web = {(d, c) for _, d, c in KG.NETANYA_PATHS}
    for s in graph["services"]:
        assert (s["department"], s["category"]) in have | web
    assert graph["stats"]["mapped_records"] == len(records) == 375
    # shared services are linked (housing: the Aliyah ministry and Maof; welfare: National Insurance and city welfare)
    pairs = {frozenset((ln["source"], ln["target"])) for ln in graph["links"]}
    cats = {}
    for ln in graph["links"]:
        cats.setdefault(ln["category"], set()).update({ln["source"].split(":")[0], ln["target"].split(":")[0]})
    assert {"01", "12"} <= cats["housing"] and {"06", "09"} <= cats["welfare"]
    assert pairs
    # no booth numbers anywhere
    assert "booth" not in str(graph["departments"]).lower()


def test_source_mapping(graph):
    m = KG.map_source
    # a fair record by its exact title
    assert m(graph, title="מתי מתחיל ולכמה זמן ניתן סיוע בשכירות לעולה?") == {"department": "12", "service": "12:housing", "via": "title"}
    # by URL when the title is not a record title
    assert m(graph, url="https://www.netanya.muni.il/Residents/Arnona/CSRC/RPTD/Pages/BenefitCause.aspx", title="x")["department"] == "05"
    # the municipal website by area
    r = m(graph, url="https://www.netanya.muni.il/Residents/Arnona/CSRC/RPTD/Pages/Another.aspx")
    assert r == {"department": "nt", "service": "nt:arnona", "via": "host"}
    assert m(graph, url="https://www.netanya.muni.il/Residents/Welfare/Pages/x.aspx")["service"] == "06:welfare"
    assert m(graph, url="https://www.netanya.muni.il/Pages/Other.aspx")["service"] == "nt:services"
    # National Insurance by host, with the document category picking the service
    r = m(graph, url="https://www.btl.gov.il/benefits/Unknown/Pages/x.aspx", category="maternity")
    assert r == {"department": "09", "service": "09:maternity", "via": "host"}
    # the shared gov.il portal is never mapped by host alone; the source name decides, else generic
    assert m(graph, url="https://www.gov.il/he/pages/unknown-page")["department"] == KG.GENERIC
    assert m(graph, url="https://www.gov.il/he/pages/unknown", source_id=14)["department"] == "09"
    assert m(graph, url="https://www.kolzchut.org.il/he/x", source_id=15) == {"department": KG.GENERIC, "service": None, "via": "generic"}


def test_contacts_come_from_records(graph):
    lk = graph["lookup"]
    i = lk["titleContact"]["מתי מתחיל ולכמה זמן ניתן סיוע בשכירות לעולה?"]
    assert "8583" in lk["contacts"][i]


def test_public_endpoint_and_admin_edit(client, admin, db, graph):
    pub = client.get("/api/public/knowledge-graph")
    assert pub.status_code == 200
    body = pub.json()
    assert {"departments", "services", "links", "lookup"} <= set(body) and "stats" not in body
    # administrators edit labels and icons; invalid edits are refused
    g = dict(graph)
    g["departments"] = [dict(d) for d in graph["departments"]]
    g["departments"][0]["labels"] = {**g["departments"][0]["labels"], "en": "Aliyah Ministry (edited)"}
    r = client.put("/api/admin/settings/knowledge_graph", headers=admin, json=g)
    assert r.status_code == 200, r.text
    appsettings._cache.pop("knowledge_graph", None)
    assert client.get("/api/public/knowledge-graph").json()["departments"][0]["labels"]["en"] == "Aliyah Ministry (edited)"
    bad = dict(g, departments=[{**g["departments"][0], "icon": "smiley"}])
    assert client.put("/api/admin/settings/knowledge_graph", headers=admin, json=bad).status_code == 422
    # regenerate from the knowledge base snapshot
    r = client.post("/api/admin/knowledge-graph/regenerate", headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["stats"]["mapped_records"] == 375
    assert client.post("/api/admin/knowledge-graph/regenerate").status_code in (401, 403)


def test_sources_carry_ids_and_category():
    from mks.conversation import _sources
    from mks.retrieval import Hit
    h = Hit(chunk_id=1, document_id=7, source_id=3, title="t", url="https://x", text="abc", language="he", authority_level=3,
            authority="", jurisdiction="national", effective_date=None, score=0.5, collection="public", category="housing")
    s = _sources([h])[0]
    assert (s["source_id"], s["document_id"], s["category"]) == (3, 7, "housing")
    assert {"n", "title", "url", "authority", "excerpt", "under_review"} <= set(s)
