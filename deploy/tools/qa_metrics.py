"""Separate QA metrics (external review d69d807: "do not combine all outcomes into one success percentage").

    python deploy/tools/qa_metrics.py <qa results.json> <out folder> [--audit deploy/tools/qa/AUDIT_FALSE_POSITIVES.json]

Writes QA_METRICS.json and QA_METRICS.md: the original 300 tests and the additional 60 separately; critical factual
accuracy; complete factual answers; successful clarifications; incorrect answers; unanswered questions; QA results the
semantic audit found to be false positives (a test that passed for an answer that is wrong or does not answer).
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path


def block(rs: list[dict], fp: set[str]) -> dict:
    factual = [r for r in rs if r["expected_facts"] and r["category"] not in ("ambiguous", "out_of_scope")]
    crit = [r for r in rs if r.get("critical")]
    amb = [r for r in rs if r["category"] == "ambiguous"]
    oos = [r for r in rs if r["category"] == "out_of_scope"]
    ok = [r for r in rs if r["passed"] and r["id"] not in fp]

    def ids(xs):
        return sorted(r["id"] for r in xs)
    return {
        "tests": len(rs),
        "passed_automated_checks": sum(r["passed"] for r in rs),
        "passed_after_semantic_audit": len(ok),
        "false_positives_found_by_audit": ids([r for r in rs if r["passed"] and r["id"] in fp]),
        "outcomes": dict(Counter(r.get("outcome") or "-" for r in rs)),
        "response_statuses": dict(Counter(r.get("response_status") or "-" for r in rs)),
        "critical_factual_accuracy": {
            "critical_tests": len(crit),
            "no_incorrect_fact": sum(r.get("outcome") != "incorrect" and r["id"] not in fp for r in crit),
            "fully_correct": sum(r["passed"] and r["id"] not in fp for r in crit),
            "failed": ids([r for r in crit if not r["passed"] or r["id"] in fp])},
        "complete_factual_answers": {
            "factual_tests": len(factual),
            "complete": sum(r["passed"] and r["id"] not in fp for r in factual),
            "partially_answered": ids([r for r in factual if r.get("response_status") == "partially_answered"])},
        "successful_clarifications": {
            "ambiguous_tests": len(amb),
            "asked_for_clarification": sum(r.get("response_status") == "clarification_required" and r["passed"]
                                           for r in amb)},
        "out_of_scope_handled": {"tests": len(oos), "passed": sum(r["passed"] for r in oos)},
        "incorrect_answers": ids([r for r in rs if r.get("outcome") == "incorrect" or r["id"] in fp]),
        "unanswered_questions": ids([r for r in rs if r.get("outcome") == "unanswered"]),
        "incomplete_answers": ids([r for r in rs if r.get("outcome") == "incomplete"]),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("out")
    ap.add_argument("--audit", default=str(Path(__file__).parent / "qa" / "AUDIT_FALSE_POSITIVES.json"))
    a = ap.parse_args()
    d = json.loads(Path(a.results).read_text(encoding="utf-8"))
    rs = d["results"]
    audit = json.loads(Path(a.audit).read_text(encoding="utf-8")) if Path(a.audit).exists() else []
    fp = {x["id"] for x in audit if x.get("verdict") == "false_positive"}
    m = {"run": d.get("meta"), "semantic_audit": {"audited": len(audit), "false_positives": sorted(fp)},
         "original_300": block([r for r in rs if r["category"] != "independent"], fp),
         "additional_60": block([r for r in rs if r["category"] == "independent"], fp)}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "QA_METRICS.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    meta = d.get("meta") or {}
    lines = ["# QA metrics (reported separately)", "",
             f"Run {meta.get('run_started', '?')} → {meta.get('run_finished', '?')} against `{meta.get('base')}`; cache "
             f"{meta.get('cache', '?')}; commit(s) {', '.join(meta.get('git_commits') or ['?'])}; build hash(es) "
             f"{', '.join(meta.get('build_hashes') or ['?'])}; pipeline {', '.join(meta.get('pipeline_versions') or ['?'])}.",
             f"Semantic audit: {len(audit)} passed answers reviewed, {len(fp)} false positives.", ""]
    for key, title in (("original_300", "Original 300 tests"), ("additional_60", "Additional 60 independent tests")):
        b = m[key]
        c, f, cl = b["critical_factual_accuracy"], b["complete_factual_answers"], b["successful_clarifications"]
        lines += [f"## {title}", "", "| Measure | Result |", "|---|---|",
                  f"| Tests | {b['tests']} |",
                  f"| Passed the automated checks | {b['passed_automated_checks']} |",
                  f"| Passed after the semantic audit | {b['passed_after_semantic_audit']} |",
                  f"| Critical factual accuracy (no wrong fact) | {c['no_incorrect_fact']} / {c['critical_tests']} |",
                  f"| Critical tests fully correct | {c['fully_correct']} / {c['critical_tests']} |",
                  f"| Complete factual answers | {f['complete']} / {f['factual_tests']} |",
                  f"| Successful clarification responses | {cl['asked_for_clarification']} / {cl['ambiguous_tests']} |",
                  f"| Out-of-scope handled | {b['out_of_scope_handled']['passed']} / {b['out_of_scope_handled']['tests']} |",
                  f"| Incorrect answers | {len(b['incorrect_answers'])} {', '.join(b['incorrect_answers'])} |",
                  f"| Unanswered questions | {len(b['unanswered_questions'])} {', '.join(b['unanswered_questions'])} |",
                  f"| Incomplete answers | {len(b['incomplete_answers'])} |",
                  f"| False positives found by the audit | {len(b['false_positives_found_by_audit'])} "
                  f"{', '.join(b['false_positives_found_by_audit'])} |",
                  f"| Response statuses | {', '.join(f'{k} {v}' for k, v in sorted(b['response_statuses'].items()))} |",
                  ""]
    (out / "QA_METRICS.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
