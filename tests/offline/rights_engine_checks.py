"""Layer B (mks/rights_engine.py) over the structured records: every record in exactly one of the 15 domains, fields
copied verbatim, no eligibility decision without structured conditions. Standard library only."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mks import rights_engine as R  # noqa: E402
from mks.knowledge_graph import load_inputs  # noqa: E402

raw = {r["id"]: r for r in load_inputs(ROOT)[0]}
recs = R.load()
assert len(recs) == len(raw) == 375
assert {int(d["id"]) for d in R.domains()} == set(range(1, 16))
counts = R.domain_counts(recs)
assert all(v["records"] > 0 for v in counts.values()), {d: v["records"] for d, v in counts.items()}
for rid, r in recs.items():
    src = raw[rid]
    assert 1 <= r.domain <= 15 and r.domains[0] == r.domain and len(set(r.domains)) == len(r.domains)
    assert r.domain_status == "proposed"
    for f in R.FIELDS:   # verbatim: never rewritten, only trimmed
        v = src.get(f)
        want = [x.strip() for x in v if x.strip()] or None if isinstance(v, list) else ((v or "").strip() or None)
        assert getattr(r, f) == want, (rid, f)
    assert r.url == src.get("url") and r.verified_on == src.get("reviewed_at")
    assert r.verified == (src.get("verification_status") == "verified_official" and not src.get("conflict_review"))
    for lang in R.LANGS:
        c = R.card(r, lang)
        assert c["applicability"] == "possibly_applicable" and c["notices"]
        assert all(s["text"] for s in c["sections"])
        if not r.verified:
            assert len(c["notices"]) == 2
    assert R.evaluate(r, {})["result"] == "not_determined"

# structured conditions: met / not met / missing facts
r = recs["FAIR-033"]
r.conditions = [{"field": "years_since_aliyah", "op": "le", "value": 2}]
assert R.evaluate(r, {"years_since_aliyah": 1})["result"] == "conditions_met"
assert R.evaluate(r, {"years_since_aliyah": 5})["result"] == "conditions_not_met"
assert R.evaluate(r, {})["missing"] == ["years_since_aliyah"]
r.conditions = []

# domain detection from the per-language keywords; nothing matched means no filter
assert R.domains_for("How much is the arnona discount for new olim?", "en") == [3]
assert 3 in R.domains_for("הנחה בארנונה לעולים", "he")
assert 14 in R.domains_for("Je suis soldat seul, quelle aide ?", "fr")
assert 11 in R.domains_for("customs on household goods", "en")
assert R.domains_for("hello", "en") == []
assert 3 in R.domains_for("discount on ארנונה", "en")   # Hebrew term inside another language

print(f"{len(recs)} records in 15 domains "
      f"({', '.join(f'{d}:{v['records']}' for d, v in counts.items())}); "
      f"{sum(r.verified for r in recs.values())} verified_official; cards in 6 languages; no eligibility decided "
      f"without structured conditions.")
print(json.dumps({d: v["records"] for d, v in counts.items()}))
