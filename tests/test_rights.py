"""The rights-providers registry: built only from its files, routing questions to rights domains and their providers
by words (keywords and the question bank's exact wording), never inventing entitlements, keeping supporting
organizations apart, and administrable. Uses the small data set of conftest.py (the shipped files are empty)."""
from __future__ import annotations

import pytest

from mks import rights as R
from tests.conftest import KB_DOMAINS, KB_PROVIDERS, Role, login

pytestmark = pytest.mark.usefixtures("kb_files")


@pytest.fixture
def router():
    return R.Router(KB_DOMAINS["domains"], KB_DOMAINS["general_patterns"])


# ------------------------------------------------------------------------------------------ the files
def test_files_are_consistent():
    assert R.check_files() == []


def test_check_files_finds_invented_entitlements_and_unlinked_providers():
    import copy
    doms = copy.deepcopy(KB_DOMAINS)
    doms["domains"][2]["links"][0]["entitlements_he"] = ["הנחה בארנונה לעולים"]      # not in the summary
    doms["domains"][4]["links"] = []                                                  # 'tax' is now in no domain
    errs = R.check_files(KB_PROVIDERS, doms)
    assert any("is not in the provider's services summary" in e for e in errs)
    assert any("provider tax is in no rights domain" in e for e in errs)


def test_shipped_files_load():
    """The shipped files are empty while the knowledge base is rebuilt, but must stay well-formed."""
    import json
    from pathlib import Path
    data = Path(R.__file__).resolve().parent / "data"
    p = json.loads((data / "rights_providers.json").read_text(encoding="utf-8"))
    d = json.loads((data / "rights_domains.json").read_text(encoding="utf-8"))
    assert R.check_files(p, d) == []


# ------------------------------------------------------------------------------------------ routing
@pytest.mark.parametrize("q,domain", [
    ("Положена ли мне скидка на арнону?", "3"),
    ("Могу ли я получить помощь в оплате аренды?", "2"),
    ("¿Puedo recibir ayuda con el alquiler?", "2"),
    ("איך מקבלים הנחה בארנונה?", "3"),
    ("Can I get a grant?", "1"),
    ("Какие налоговые льготы положены?", "10"),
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
    assert made == {"groups": 3, "providers": 5, "supporting": 2, "domains": 5, "links": 7}
    p = db.get(R.RightsProvider, "housing")
    p.enabled = False
    db.commit()
    assert R.seed(db) == {"groups": 0, "providers": 0, "supporting": 0, "domains": 0, "links": 0}
    assert db.get(R.RightsProvider, "housing").enabled is False
    sup = db.get(R.RightsProvider, "support_01")
    assert sup.kind == "supporting" and sup.name_he == "רשות האוכלוסין וההגירה"


def test_public_view_shows_the_branches_and_hides_supporting(client):
    v = client.get("/api/public/rights-providers?lang=he").json()
    assert [g["id"] for g in v["groups"]] == ["public", "netanya"]
    assert len(v["providers"]) == 5
    assert not any(p["id"].startswith("support_") for p in v["providers"])
    assert len(v["domains"]) == 5
    arn = next(d for d in v["domains"] if d["id"] == "3")
    assert arn["links"] == [{"provider": "netanya_arnona", "role": "grants", "entitlements": ["הנחות בארנונה"]}]
    # missing source and verification fields stay empty
    aliyah = next(p for p in v["providers"] if p["id"] == "aliyah")
    assert aliyah["verification_status"] == "pending" and aliyah["official_source_url"] is None and aliyah["verified_at"] is None
    assert "machine_translated" not in v


def route(client, q, lang="he", answer=""):
    return client.post("/api/public/rights-providers/route", json={"question": q, "language": lang, "answer": answer}).json()


def test_keyword_routes_through_the_api(client):
    r = route(client, "Can I receive an Arnona discount?", "en")
    assert r["domains"] == ["3"] and r["providers"][0]["provider"] == "netanya_arnona" and r["providers"][0]["role"] == "grants"
    assert r["match"] is None and r["via"] == "question"
    r = route(client, "האם אפשר לקבל סיוע בשכר דירה?")
    assert r["domains"] == ["2"] and [p["provider"] for p in r["providers"]] == ["housing", "aliyah"]
    r = route(client, "What financial assistance can I receive?", "en")
    assert r["domains"] == ["1"] and [p["provider"] for p in r["providers"]] == ["aliyah", "btl"]


def test_bank_question_gives_its_own_organizations(client):
    r = route(client, "מי זכאי לסל קליטה כעולה חדש?")
    assert r["match"]["question_id"] == "ABS-0001" and r["match"]["references"]
    assert r["match"]["independent_verification_date"] is None
    assert r["providers"][0] == {"provider": "aliyah", "role": "grants", "entitlements": ["סל קליטה"]}
    # the bank's research-verified English service name is used in English
    r = route(client, "Who is entitled to the absorption basket as a new immigrant?", "en")
    assert r["providers"][0]["entitlements"] == ["Absorption basket"]


def test_supporting_body_from_the_bank_only_assists(client):
    """The Population Authority (a supporting body) is responsible for ID-card questions in the bank: it is shown as
    assisting, never as granting."""
    r = route(client, "איך מוציאים תעודת זהות לעולה חדש?")
    assert r["match"]["question_id"] == "IDC-0001"
    assert r["providers"] and all(p["role"] == "assists" for p in r["providers"] if p["provider"].startswith("support_"))


def test_open_bank_question_shows_the_domains(client):
    assert route(client, "מה מגיע לי כעולה חדש בנתניה?")["kind"] == "general"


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
    r = client.put("/api/admin/rights-providers/providers/tax", json={"enabled": False}, headers=admin)
    v = client.get("/api/public/rights-providers?lang=he").json()
    assert "10" not in {d["id"] for d in v["domains"]}   # its only provider is off


def test_admin_cannot_invent_an_entitlement(client, admin):
    client.get("/api/admin/rights-providers", headers=admin)
    r = client.post("/api/admin/rights-providers/links", headers=admin,
                    json={"domain_id": "3", "provider_id": "btl", "role": "grants", "entitlements_he": ["הנחה בארנונה לעולים"]})
    assert r.status_code == 422 and "services summary" in r.json()["detail"]


def test_supporting_organization_can_only_assist(client, admin):
    client.get("/api/admin/rights-providers", headers=admin)
    r = client.post("/api/admin/rights-providers/links", headers=admin,
                    json={"domain_id": "1", "provider_id": "support_02", "role": "grants", "entitlements_he": []})
    assert r.status_code == 422 and "only assist" in r.json()["detail"]
    r = client.post("/api/admin/rights-providers/links", headers=admin,
                    json={"domain_id": "1", "provider_id": "support_02", "role": "assists", "entitlements_he": []})
    assert r.status_code == 200 and r.json()["role"] == "assists"
    # and it is still not shown to residents (supporting organizations are not rights providers)
    v = client.get("/api/public/rights-providers?lang=he").json()
    assert all(ln["provider"] != "support_02" for d in v["domains"] for ln in d["links"])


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
        "domain_id": "1", "provider_id": "netanya_youth", "role": "grants", "entitlements_he": ["פעילויות לנוער"]})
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


# ------------------------------------------------------------------------------------------ translations (written by staff)
def test_only_approved_translations_are_shown(db):
    R.seed(db)
    db.commit()
    R.set_translation(db, "מחלקת ארנונה", "en", "Arnona department", False, "tester")
    db.commit()
    label = lambda lang: next(p for p in R.public_view(db, lang)["providers"] if p["id"] == "netanya_arnona")["label"]
    assert label("en") == "מחלקת ארנונה"                     # a draft is not shown
    R.set_translation(db, "מחלקת ארנונה", "en", "Arnona department", True, "tester")
    db.commit()
    assert label("en") == "Arnona department"
    assert label("fr") == "Arnona department"                # no French yet: the approved English one
    assert label("he") == "מחלקת ארנונה"


def test_untranslated_text_falls_back_to_hebrew(db):
    R.seed(db)
    db.commit()
    v = R.public_view(db, "fr")
    assert next(p for p in v["providers"] if p["id"] == "aliyah")["label"] == "משרד העלייה והקליטה"


def test_translation_must_be_of_a_registry_text(db):
    R.seed(db)
    db.commit()
    with pytest.raises(ValueError):
        R.set_translation(db, "טקסט שאינו ברשימה", "en", "x", True, "tester")
    with pytest.raises(ValueError):
        R.set_translation(db, "מחלקת ארנונה", "en", "  ", True, "tester")
    with pytest.raises(ValueError):
        R.set_translation(db, "מחלקת ארנונה", "he", "x", True, "tester")


def test_admin_translation_api(client, admin):
    client.get("/api/admin/rights-providers", headers=admin)
    items = client.get("/api/admin/rights-providers/translations?lang=ru", headers=admin).json()["items"]
    assert items and all(i["status"] == "missing" for i in items)
    r = client.put("/api/admin/rights-providers/translations", headers=admin,
                   json={"he": "מחלקת ארנונה", "lang": "ru", "text": "Отдел арноны", "approve": True})
    assert r.status_code == 200 and r.json()["status"] == "approved"
    v = client.get("/api/public/rights-providers?lang=ru").json()
    assert next(p for p in v["providers"] if p["id"] == "netanya_arnona")["label"] == "Отдел арноны"
    assert client.post("/api/admin/rights-providers/translate", headers=admin).status_code in (404, 405)   # no machine translation
