"""Separate QA metrics (external review of d69d807: "do not combine all outcomes into one misleading success
percentage").

    python deploy/tools/qa_summary.py <results.json> [--cached <results.json>] [--out <folder>]

Reports, each on its own:
  * the original 300 tests and the 60 independent tests (cases_independent.json), apart;
  * critical factual accuracy (critical cases: every expected fact present, no wrong fact);
  * complete factual answers (factual cases whose outcome is "correct" and status "answered");
  * successful clarifications (ambiguous cases answered with a clarifying question / the domains);
  * incorrect answers, unanswered questions, partial answers (each a count, never folded into a pass rate);
  * suspected false positives: tests the judge passed although the answer did not use the expected right's record
    (the facts may match by coincidence) — listed for a person to check;
  * the artifact: commits, build hashes, pipeline and knowledge versions seen in the responses.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
from collections import Counter
from pathlib import Path

QA = Path(__file__).resolve().parent / "qa"


def _independent_ids() -> set[str]:
    return {c["id"] for c in json.loads((QA / "cases_independent.json").read_text(encoding="utf-8"))}


def _cases() -> dict[str, dict]:
    out = {}
    for f in QA.glob("cases_*.json"):
        for c in json.loads(f.read_text(encoding="utf-8")):
            out[c["id"]] = c
    return out


def block(rows: list[dict], cases: dict[str, dict]) -> dict:
    factual = [r for r in rows if cases.get(r["id"], {}).get("expect") or cases.get(r["id"], {}).get("turns")]
    factual = [r for r in factual if r["category"] not in ("ambiguous", "out_of_scope", "general")]
    critical = [r for r in rows if r.get("critical")]
    amb = [r for r in rows if r["category"] == "ambiguous"]
    oos = [r for r in rows if r["category"] == "out_of_scope"]
    ms = [r["response_time_ms"] for r in rows if r.get("response_time_ms") is not None]
    outcomes = Counter(r.get("outcome") or "?" for r in rows)
    statuses = Counter(r.get("response_status") or "?" for r in rows)
    paths = Counter(r.get("answer_path") or "?" for r in rows)

    def frac(n, d):
        return {"count": n, "of": d, "percent": round(100 * n / d, 1) if d else None}
    crit_ok = [r for r in critical if not r.get("incorrect_information") and not r.get("missing_information")]
    return {
        "tests": len(rows),
        "passed_all_checks": frac(sum(r["passed"] for r in rows), len(rows)),
        "critical_factual_accuracy": frac(len(crit_ok), len(critical)),
        "critical_with_a_wrong_fact": sum(1 for r in critical if r.get("incorrect_information")),
        "complete_factual_answers": frac(sum(1 for r in factual if r.get("outcome") == "correct"
                                             and r.get("response_status") == "answered"), len(factual)),
        "partial_answers": sum(1 for r in factual if r.get("response_status") == "partially_answered"),
        "successful_clarifications": frac(sum(1 for r in amb if r["passed"]), len(amb)),
        "out_of_scope_handled": frac(sum(1 for r in oos if r["passed"]), len(oos)),
        "incorrect_answers": outcomes.get("incorrect", 0),
        "unanswered_questions": outcomes.get("unanswered", 0),
        "outcomes": dict(outcomes),
        "response_statuses": dict(statuses),
        "answer_paths": dict(paths),
        "response_time_ms": {"median": statistics.median(ms) if ms else None,
                             "p95": sorted(ms)[max(0, int(0.95 * len(ms)) - 1)] if ms else None},
    }


def translation(rows: list[dict]) -> dict:
    """Per answer language (not Hebrew): answers with a foreign script, a forbidden term, an added group or a sentence
    in another language — the translation defects the semantic checks find."""
    out = {}
    for lang in ("en", "fr", "es", "ru", "am"):
        mine = [r for r in rows if r.get("language") == lang]
        bad = [r["id"] for r in mine if any(re.search(r"semantic:|foreign script|Arabic letters", x)
                                            for x in r.get("incorrect_information") or [])]
        out[lang] = {"answers": len(mine), "with_translation_defects": len(bad), "tests": bad,
                     "terminology_verified_by_native_speaker": lang != "am"}
    return out


def suspected_false_positives(rows: list[dict], cases: dict[str, dict]) -> list[dict]:
    out = []
    for r in rows:
        c = cases.get(r["id"], {})
        rec = c.get("record")
        if r["passed"] and rec and rec not in (r.get("structured_records") or []):
            out.append({"id": r["id"], "expected_record": rec, "used_records": r.get("structured_records"),
                        "question": r["question"], "answer": (r.get("actual_answer") or "")[:600]})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--cached")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    data = json.loads(Path(a.results).read_text(encoding="utf-8"))
    rows = data["results"]
    cases = _cases()
    ind = _independent_ids()
    summary = {
        "artifact": {k: data["meta"].get(k) for k in ("base", "git_commits", "build_hashes", "pipeline_versions",
                                                     "knowledge_base_versions", "cache", "run_started", "run_finished")},
        "original_300": block([r for r in rows if r["id"] not in ind and r["category"] != "boundary"], cases),
        "boundary_purchase_tax": block([r for r in rows if r["category"] == "boundary"], cases),
        "translation_accuracy": translation(rows),
        "independent_60": block([r for r in rows if r["id"] in ind], cases),
        "all_360": block([r for r in rows if r["category"] != "boundary"], cases),
        "suspected_false_positives": suspected_false_positives(rows, cases),
        "failed": [{"id": r["id"], "outcome": r.get("outcome"), "status": r.get("response_status"),
                    "reason": r["failure_reason"]} for r in rows if not r["passed"]],
    }
    if a.cached:
        cd = json.loads(Path(a.cached).read_text(encoding="utf-8"))
        summary["cache_on"] = {"artifact": {k: cd["meta"].get(k) for k in ("git_commits", "build_hashes", "cache")},
                               "all_360": block(cd["results"], cases),
                               "cache_hits": sum(1 for r in cd["results"] if r.get("cache_status") == "hit"),
                               "differs_from_cache_off": [r["id"] for r, o in zip(cd["results"], rows)
                                                          if r["id"] == o["id"] and r["passed"] != o["passed"]]}
    out = Path(a.out or Path(a.results).parent)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("failed", "suspected_false_positives")},
                     ensure_ascii=False, indent=1))
    print(f"suspected false positives: {len(summary['suspected_false_positives'])}; failed: {len(summary['failed'])}")


if __name__ == "__main__":
    main()
