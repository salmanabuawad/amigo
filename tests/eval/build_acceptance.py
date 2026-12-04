"""Write the acceptance test set and its review sheet from tests/eval/acceptance_cases.py.

    python3 tests/eval/build_acceptance.py          # -> tests/eval/acceptance.jsonl, release_qa/acceptance-review.csv

Validates: >= 300 cases, all 15 domains and all 6 languages covered, every gold record exists, a case's domain
matches its first gold record's domain in mks/rights_engine.py, conflict cases point at records under conflict review.
The review sheet is never overwritten once a reviewer has filled it in (pass --force to rebuild it anyway).
"""
import argparse
import collections
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mks import rights_engine as R  # noqa: E402
from tests.eval.acceptance_cases import CASES, L, expand  # noqa: E402

REVIEW_FIELDS = ["case_id", "type", "domain", "language", "question", "history", "gold_records", "expected_behavior",
                 "gold_confirmed", "expected_answer", "expected_source", "reviewer", "reviewed_date", "notes"]


def validate(rows: list[dict]) -> dict:
    recs = R.load()
    errors = []
    for cid, typ, dom, gold, behaviour, _, _ in CASES:
        for g in gold:
            if g not in recs:
                errors.append(f"{cid}: unknown record {g}")
        if gold and dom is not None and recs[gold[0]].domain != dom and typ != "multi":
            errors.append(f"{cid}: domain {dom} but {gold[0]} is in domain {recs[gold[0]].domain}")
        if typ == "contradictory" and not any(recs[g].verification_status in ("conflict", "partial") for g in gold):
            errors.append(f"{cid}: no gold record under review")
    if errors:
        raise SystemExit("\n".join(errors))
    types = collections.Counter(r["type"] for r in rows)
    domains = {r["domain"] for r in rows if r["domain"]}
    langs = collections.Counter(r["language"] for r in rows)
    assert len(rows) >= 300, len(rows)
    assert domains == set(range(1, 16)), sorted(domains)
    assert set(langs) == set(L) and len(set(langs.values())) == 1, langs
    return {"cases": len(rows), "scenarios": len(CASES), "types": dict(types), "languages": dict(langs),
            "domains": len(domains), "with_gold": sum(bool(r["gold_records"]) for r in rows)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="rebuild the review sheet even if reviewers filled it in")
    a = ap.parse_args()
    rows = list(expand())
    summary = validate(rows)
    out = ROOT / "tests/eval/acceptance.jsonl"
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    sheet = ROOT / "release_qa/acceptance-review.csv"
    if sheet.exists() and not a.force:
        filled = [r for r in csv.DictReader(sheet.open(encoding="utf-8-sig")) if r.get("reviewer") or r.get("expected_answer")]
        if filled:
            print(f"kept {sheet.relative_to(ROOT)}: {len(filled)} rows already reviewed (--force to rebuild)")
            print(json.dumps(summary, ensure_ascii=False))
            return
    with sheet.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=REVIEW_FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({"case_id": r["case_id"], "type": r["type"], "domain": r["domain"] or "",
                        "language": r["language"], "question": r["question"],
                        "history": " / ".join(h["content"] for h in r["history"]),
                        "gold_records": "|".join(r["gold_records"]), "expected_behavior": r["expected_behavior"]})
    print(f"wrote {out.relative_to(ROOT)} and {sheet.relative_to(ROOT)}")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
