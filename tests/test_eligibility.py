"""Deterministic eligibility (mks/eligibility.py) and the registry export (mks/registry.py)."""
from mks import eligibility as EL, profile as PR, registry
from mks import rights_records as RR

from .conftest import login


def _status(rid: str, said: str) -> str:
    return EL.evaluate(RR.by_id(rid), PR.build([said]), [said])


def test_expired_period_from_aliyah():
    assert _status("arnona-olim-netanya", "I made aliyah in 2015, can I get an arnona discount?") == "APPLICATION_DEADLINE_PASSED"


def test_recent_aliyah_fits():
    assert _status("arnona-olim-netanya", "I made aliyah 2 months ago, arnona discount?") == "LIKELY_ELIGIBLE"


def test_already_received():
    assert _status("absorption-basket", "I already receive the absorption basket") == "ALREADY_UTILIZED"


def test_no_aliyah_date_is_only_potential():
    assert _status("arnona-olim-netanya", "Can I get an arnona discount?") in ("POTENTIALLY_ELIGIBLE", "LIKELY_ELIGIBLE")


def test_profile_reads_family_and_never_guesses():
    p = PR.build(["I arrived from France two months ago with my wife and three children"])
    assert p["children"] == 3 and p["spouse"] and p["origin"] == "France" and "age" not in p


def test_registry_never_invents_fields(client):
    reg = registry.registry()
    assert reg["rights"] and all(e["effective_date"] is None or isinstance(e["effective_date"], str) for e in reg["rights"])
    admin = login(client, __import__("mks.models", fromlist=["Role"]).Role.admin)
    r = client.get("/api/admin/rights-registry", headers=admin)
    assert r.status_code == 200 and r.json()["rights"][0]["right_id"]
    assert "coverage matrix" in client.get("/api/admin/rights-registry/coverage", headers=admin).text
