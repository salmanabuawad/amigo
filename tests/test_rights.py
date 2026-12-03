"""The rights-providers registry: built only from AMIGO_RIGHTS_PROVIDERS.json, routing questions to rights domains and
their providers, never inventing entitlements, keeping supporting organizations apart, and administrable."""
from __future__ import annotations

import json

import pytest

from mks import rights as R
from tests.conftest import Role, login

PROV, DOMS = R.load_files()
BY_ID = {p["id"]: p for p in PROV["providers"]}


@pytest.fixture
def router():
    return R.Router(DOMS["domains"], DOMS["general_patterns"])


def providers_of(domain_ids):
    out = []
    for d in DOMS["domains"]:
        if d["id"] in domain_ids:
            out += [ln["provider"] for ln in d["links"]]
    return out


# ------------------------------------------------------------------------------------------ the files
def test_files_are_consistent():
    assert R.check_files() == []


def test_registry_counts_match_the_file():
    groups = [p["group"] for p in PROV["providers"]]
    assert groups.count("public") == 15 and groups.count("netanya") == 7
    assert len(PROV["secondary_entities_he"]) == 6
    assert len(DOMS["domains"]) == 15


def test_every_entitlement_quotes_its_providers_summary():
    for d in DOMS["domains"]:
        for ln in d["links"]:
            assert ln["entitlements_he"], (d["id"], ln["provider"])
            for e in ln["entitlements_he"]:
                assert e in BY_ID[ln["provider"]]["services_summary_he"]


def test_supporting_organizations_are_never_linked_in_the_file():
    linked = {ln["provider"] for d in DOMS["domains"] for ln in d["links"]}
    assert linked == set(BY_ID)          # every provider, and only providers


def test_shipped_file_is_the_received_file_unchanged():
    assert PROV["status"] == "proposed_unverified"
    assert all(p["verification_status"] == "pending" and p["official_source_url"] is None and p["verified_at"] is None
               for p in PROV["providers"])


# ------------------------------------------------------------------------------------------ routing
def test_domains_are_the_corpus_domains():
    bank = json.loads(R.QUESTIONS_FILE.read_text(encoding="utf-8"))
    assert [(d["id"], d["name_he"]) for d in DOMS["domains"]] == [(d["id"], d["name_he"]) for d in bank["domains"]]
    assert len(bank["questions"]) == 2583


def test_question_bank_keeps_sources_and_empty_verification():
    bank = json.loads(R.QUESTIONS_FILE.read_text(encoding="utf-8"))
    q = next(x for x in bank["questions"] if x["id"] == "ABS-0001")
    assert q["references"] and q["references"][0]["url"].startswith("https://")
    assert q["independent_verification_date"] is None
    assert all(x["independent_verification_date"] is None for x in bank["questions"])


@pytest.mark.parametrize("q,domain", [
    ("Положена ли мне скидка на арнону?", "3"),          # Russian: not in the bank, the words route it
    ("Могу ли я получить помощь в оплате аренды?", "2"),
    ("¿Puedo recibir ayuda con el alquiler?", "2"),
    ("איך ממירים רישיון נהיגה?", "15"),
    ("Where can I study Hebrew in an ulpan?", "7"),
    ("I am a nurse, how do I get a licence to practise?", "4"),
    ("Je voudrais importer ma voiture, quelle douane ?", "11"),
    ("Какие налоговые льготы положены?", "10"),
    ("I need a lawyer", "12"),
    ("¿Cómo abro un negocio?", "13"),
])
def test_keyword_routing(router, q, domain):
    out = router.route(q)
    assert out["kind"] == "domains" and out["domains"][0] == domain


@pytest.mark.parametrize("q", ["What rights am I entitled to?", "אילו זכויות יש לי?",
                               "Quels droits ai-je ?", "¿Qué derechos tengo?", "Какие у меня права?", "ምን መብቶች አሉኝ?"])
def test_general_question_shows_the_domains_not_the_organizations(router, q):
    assert router.route(q) == {"kind": "general", "domains": []}


@pytest.mark.parametrize("q", ["", "שלום", "What time is it?", "Bonjour", "immigrant", "current affairs"])
def test_no_evidence_no_routing(router, q):
    """'immigrant' contains 'grant' and 'current' contains 'rent': words match from their start only."""
    assert router.route(q)["kind"] == "none"


def test_specific_phrase_wins_over_a_generic_word(router):
    assert router.route("муниципальный налог")["domains"] == ["3"]


def test_several_domains_for_a_complex_question(router):
    assert set(router.route("I need help with rent and with my health fund")["domains"]) == {"2", "8"}


# ------------------------------------------------------------------------------------------ database and API
def test_seed_is_idempotent_and_keeps_admin_edits(db):
    made = R.seed(db)
    assert made == {"groups": 3, "providers": 22, "supporting": 6, "domains": 15, "links": 27}
    p = db.get(R.RightsProvider, "housing")
    p.enabled = False
    db.commit()
    assert R.seed(db) == {"groups": 0, "providers": 0, "supporting": 0, "domains": 0, "links": 0}
    assert db.get(R.RightsProvider, "housing").enabled is False
    sup = db.get(R.RightsProvider, "support_02")
    assert sup.kind == "supporting" and sup.name_he == "רשות האוכלוסין וההגירה"


def test_public_view_shows_two_branches_and_hides_supporting(client):
    v = client.get("/api/public/rights-providers?lang=he").json()
    assert [g["id"] for g in v["groups"]] == ["public", "netanya"]
    assert len(v["providers"]) == 22
    assert not any(p["id"].startswith("support_") for p in v["providers"])
    assert len(v["domains"]) == 15
    arn = next(d for d in v["domains"] if d["id"] == "3")
    assert arn["links"] == [{"provider": "netanya_arnona", "role": "grants", "entitlements": ["הנחות בארנונה"]}]
    # missing source and verification fields stay empty
    aliyah = next(p for p in v["providers"] if p["id"] == "aliyah")
    assert aliyah["verification_status"] == "pending" and aliyah["official_source_url"] is None and aliyah["verified_at"] is None


def route(client, q, lang="he", answer=""):
    return client.post("/api/public/rights-providers/route", json={"question": q, "language": lang, "answer": answer}).json()


def test_spec_examples(client):
    """The three routing examples of the request (routing, not eligibility)."""
    r = route(client, "Can I receive an Arnona discount?", "en")
    assert r["domains"] == ["3"] and r["providers"][0]["provider"] == "netanya_arnona" and r["providers"][0]["role"] == "grants"
    assert r["match"]["question_id"].startswith("ARN-") and r["match"]["references"]
    assert r["match"]["independent_verification_date"] is None
    r = route(client, "האם אפשר לקבל סיוע בשכר דירה?")
    assert r["domains"] == ["2"] and r["providers"][0]["provider"] in {"housing", "aliyah"}
    r = route(client, "What financial assistance can I receive?", "en")
    assert r["domains"] == ["1"] and [p["provider"] for p in r["providers"]][:2] == ["aliyah", "btl"]


def test_bank_question_gives_its_own_organizations(client):
    r = route(client, "מי זכאי לסל קליטה – רק עולים חדשים, או גם אזרחים עולים וקטינים חוזרים?")
    assert r["match"]["question_id"] == "ABS-0001"
    assert r["providers"][0] == {"provider": "aliyah", "role": "grants", "entitlements": ["סל קליטה"]}


def test_supporting_body_from_the_bank_only_assists(client):
    """The Population Authority (a supporting body in the registry) is responsible for ID-card questions in the bank:
    it is shown as assisting, never as granting."""
    r = route(client, "איך מוציאים תעודת זהות לעולה חדש?")
    for p in r["providers"]:
        if p["provider"].startswith("support_"):
            assert p["role"] == "assists"


def test_route_general_none_and_answer(client):
    assert route(client, "What rights am I entitled to?", "en")["kind"] == "general"
    assert route(client, "שלום")["kind"] == "none"
    r = route(client, "ומה איתי?", answer="אפשר לבקש הנחה בארנונה.")
    assert r["domains"] == ["3"] and r["via"] == "answer"


def test_admin_disable_provider_removes_it_from_the_resident_view(client, admin):
    client.get("/api/admin/rights-providers", headers=admin)
    r = client.put("/api/admin/rights-providers/providers/housing", json={"enabled": False}, headers=admin)
    assert r.status_code == 200 and r.json()["enabled"] is False
    v = client.get("/api/public/rights-providers?lang=he").json()
    assert "housing" not in {p["id"] for p in v["providers"]}
    assert "2" not in {d["id"] for d in v["domains"]}   # its only provider is off


def test_admin_cannot_invent_an_entitlement(client, admin):
    client.get("/api/admin/rights-providers", headers=admin)
    r = client.post("/api/admin/rights-providers/links", headers=admin,
                    json={"domain_id": "3", "provider_id": "btl", "role": "grants", "entitlements_he": ["הנחה בארנונה לעולים"]})
    assert r.status_code == 422 and "services summary" in r.json()["detail"]


def test_supporting_organization_can_only_assist(client, admin):
    client.get("/api/admin/rights-providers", headers=admin)
    r = client.post("/api/admin/rights-providers/links", headers=admin,
                    json={"domain_id": "1", "provider_id": "support_03", "role": "grants", "entitlements_he": []})
    assert r.status_code == 422 and "only assist" in r.json()["detail"]
    r = client.post("/api/admin/rights-providers/links", headers=admin,
                    json={"domain_id": "1", "provider_id": "support_03", "role": "assists", "entitlements_he": []})
    assert r.status_code == 200 and r.json()["role"] == "assists"
    # and it is still not shown to residents (supporting organizations are not rights providers)
    v = client.get("/api/public/rights-providers?lang=he").json()
    assert all(ln["provider"] != "support_03" for d in v["domains"] for ln in d["links"])


def test_verified_needs_source_and_date(client, admin):
    client.get("/api/admin/rights-providers", headers=admin)
    r = client.put("/api/admin/rights-providers/providers/tax", json={"verification_status": "verified"}, headers=admin)
    assert r.status_code == 422
    r = client.put("/api/admin/rights-providers/providers/tax", headers=admin, json={
        "verification_status": "verified", "official_source_url": "https://www.gov.il/he/departments/israel_tax_authority",
        "verified_at": "2026-12-03"})
    assert r.status_code == 200 and r.json()["verification_status"] == "verified"


def test_admin_add_edit_and_delete_provider(client, admin):
    client.get("/api/admin/rights-providers", headers=admin)
    r = client.post("/api/admin/rights-providers/providers", headers=admin, json={
        "id": "netanya_youth", "name_he": "נוער", "services_summary_he": "פעילויות לנוער", "group": "netanya", "parent_id": "netanya"})
    assert r.status_code == 200, r.text
    assert r.json()["origin"] == "admin" and r.json()["verification_status"] == "pending"
    r = client.post("/api/admin/rights-providers/links", headers=admin, json={
        "domain_id": "15", "provider_id": "netanya_youth", "role": "grants", "entitlements_he": ["פעילויות לנוער"]})
    assert r.status_code == 200
    # the summary cannot drop a phrase a link quotes
    r = client.put("/api/admin/rights-providers/providers/netanya_youth", headers=admin, json={"services_summary_he": "חוגים"})
    assert r.status_code == 422
    assert client.delete("/api/admin/rights-providers/providers/netanya_youth", headers=admin).status_code == 409
    lid = next(ln["id"] for d in client.get("/api/admin/rights-providers", headers=admin).json()["domains"] for ln in d["links"]
               if ln["provider_id"] == "netanya_youth")
    assert client.delete(f"/api/admin/rights-providers/links/{lid}", headers=admin).status_code == 200
    assert client.delete("/api/admin/rights-providers/providers/netanya_youth", headers=admin).status_code == 200
    # the file's organizations are disabled, not deleted
    assert client.delete("/api/admin/rights-providers/providers/aliyah", headers=admin).status_code == 409


def test_viewer_cannot_change_the_registry(client):
    viewer = login(client, Role.viewer)
    client.get("/api/admin/rights-providers", headers=viewer)
    assert client.put("/api/admin/rights-providers/providers/aliyah", json={"enabled": False}, headers=viewer).status_code == 403


class _Translator:
    """A stand-in for the local model: '[en] <Hebrew>' for every item."""
    model = "fake-local"

    def __init__(self):
        self.calls = 0

    def chat_json(self, messages, **kw):
        self.calls += 1
        lang = "en" if "into English" in messages[0]["content"] else "xx"
        items = json.loads(messages[1]["content"])["items"]
        return {"items": [f"[{lang}] item {len(x)}" for x in items]}


def test_translations_are_cached_and_approved_ones_kept(db):
    R.seed(db)
    t = _Translator()
    done = R.translate_missing(db, ["en"], llm=t)
    n = len(R.hebrew_texts(db))
    assert done == {"en": n}
    db.commit()
    assert R.translate_missing(db, ["en"], llm=t) == {"en": 0}       # cached: nothing to do
    R.set_translation(db, "ארנונה", "en", "Arnona (property tax)", True, "tester")
    db.commit()
    R.translate_missing(db, ["en"], llm=t, retranslate=True)
    db.commit()
    v = R.public_view(db, "en")
    arn = next(p for p in v["providers"] if p["id"] == "netanya_arnona")
    assert arn["label"] == "Arnona (property tax)"                     # the approved one survives a re-translation
    assert next(p for p in v["providers"] if p["id"] == "aliyah")["label"] == f"[en] item {len('משרד העלייה והקליטה')}"
    assert v["machine_translated"] > 0


def test_untranslated_text_falls_back_to_hebrew(db):
    R.seed(db)
    db.commit()
    v = R.public_view(db, "fr")
    assert next(p for p in v["providers"] if p["id"] == "aliyah")["label"] == "משרד העלייה והקליטה"


@pytest.mark.parametrize("lang,text,ok", [
    ("en", "Ministry of Health", True), ("en", "משרד הבריאות", False), ("en", "Ministry of הבריאות", False),
    ("am", "የጤና ሚኒስቴር", True), ("am", "עבור סטודנטים עולים", False), ("am", "በደህንነት፣ በ커뮤ኒቲ", False),
    ("am", "ጤና እና የህክምና ኢንሹራንስ (Kupat Holim)", True), ("ru", "Скидки на Arnona", True), ("ru", "Arnona discounts", False),
    ("fr", "Sœurs et aînés", True), ("fr", "Скидки", False),
])
def test_machine_translation_script_check(lang, text, ok):
    assert R.script_ok(lang, "משרד הבריאות והרבה מילים", text) is ok


def test_weak_matches_that_disagree_route_nowhere(client):
    """An ID-card question has no strong match and its nearest questions point to different domains: nothing is
    highlighted (no provider is forced)."""
    assert route(client, "איך מוציאים תעודת זהות לעולה חדש?")["kind"] == "none"


class _FakeSemantic:
    """Stands in for the GPU matcher: fixed neighbours per question (the decision rules are what is tested)."""

    def __init__(self, hits):
        bank = json.loads(R.QUESTIONS_FILE.read_text(encoding="utf-8"))
        self.questions = {q["id"]: q for q in bank["questions"]}
        self.hits = hits

    def search(self, text, k=5):
        return self.hits.get(text, [])


@pytest.fixture
def semantic(monkeypatch):
    def use(hits):
        monkeypatch.setattr(R, "_sem", _FakeSemantic(hits))
    return use


def test_semantic_clear_match_uses_that_questions_organizations(client, semantic):
    semantic({"q": [("ABS-0001", 0.9), ("ABS-0002", 0.8), ("ABS-0003", 0.79), ("FIN-0001", 0.78), ("ABS-0004", 0.77)]})
    r = route(client, "q")
    assert r["match"]["question_id"] == "ABS-0001" and r["providers"][0]["provider"] == "aliyah"
    assert r["providers"][0]["entitlements"] == ["סל קליטה"]


def test_semantic_generic_question_uses_the_domain_wording(client, semantic):
    """Several arnona questions almost equally near: the registry's wording, not one specific question's."""
    semantic({"q": [("ARN-0030", 0.83), ("ARN-0033", 0.80), ("ARN-0016", 0.78), ("ARN-0001", 0.77), ("ARN-0011", 0.76)]})
    r = route(client, "q")
    assert r["domains"] == ["3"]
    assert r["providers"][0] == {"provider": "netanya_arnona", "role": "grants", "entitlements": ["הנחות בארנונה"]}


def test_semantic_disagreeing_neighbours_route_nowhere(client, semantic):
    semantic({"q": [("DEG-0002", 0.74), ("ARN-0001", 0.73), ("HOU-0019", 0.73), ("MIL-0009", 0.72), ("HED-0045", 0.72)]})
    assert route(client, "q")["kind"] == "none"


def test_semantic_low_similarity_routes_nowhere(client, semantic):
    semantic({"שלום": [("DEG-0002", 0.53), ("ARN-0001", 0.51)]})
    assert route(client, "שלום")["kind"] == "none"


def test_semantic_open_question_shows_the_domains(client, semantic):
    semantic({"מה מגיע לי כעולה חדש?": [("PRO-0001", 0.8), ("SEN-0001", 0.74), ("NET-0001", 0.74), ("HOU-0001", 0.73), ("PRO-0002", 0.73)]})
    assert route(client, "מה מגיע לי כעולה חדש?")["kind"] == "general"
