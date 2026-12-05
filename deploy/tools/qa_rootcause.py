"""Group every failed test of a QA run by root cause (the mechanism to fix), not by question.

    python deploy/tools/qa_rootcause.py <results.json> <out.md>

Each failed test gets exactly one cause, the first that applies in this order:
  translation      a foreign script, a forbidden term, an added eligibility group, another language
  wrong_fact       a forbidden statement (a wrong amount, a wrong condition)
  wrong_right      the expected right's record was not used (another right answered)
  no_record        no verified record answered it (retrieval found none)
  conflict         the right has an unresolved conflict between official sources (partial by design)
  mandatory        a mandatory condition (a benefit cap) is missing
  structured_incomplete   an answer built from the record lacks an expected fact
  model_incomplete        an answer written by the model lacks an expected fact / is partial
  clarification    a question was asked where an answer was expected, or the reverse
  classification   wrong intent / domain / language
  other
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qa_run  # noqa: E402

ORDER = ["translation", "wrong_fact", "wrong_right", "no_record", "conflict", "mandatory", "structured_incomplete",
         "model_incomplete", "clarification", "classification", "other"]
TITLES = {
    "translation": "Translation / terminology defects", "wrong_fact": "Wrong fact stated",
    "wrong_right": "Wrong right selected (record search)", "no_record": "No verified record found",
    "conflict": "Unresolved conflict between official sources", "mandatory": "Mandatory condition missing",
    "structured_incomplete": "Structured answer incomplete", "model_incomplete": "Model-written answer incomplete",
    "clarification": "Clarification instead of an answer (or the reverse)", "classification": "Intent / domain / language",
    "other": "Other",
}


def cause(r: dict, case: dict) -> str:
    why = r["failure_reason"]
    wrong = " ".join(r.get("incorrect_information") or [])
    if "semantic:" in wrong or "foreign script" in wrong or "Arabic letters" in wrong:
        return "translation"
    if wrong and "unfinished" not in wrong and "cites source" not in wrong:
        return "wrong_fact"
    rec = case.get("record")
    used = r.get("structured_records") or []
    if rec and used and rec not in used:
        return "wrong_right"
    if rec and not used:
        return "no_record"
    if r.get("conflict") or "partially_answered" in why and r.get("outcome") == "safe_uncertainty":
        return "conflict"
    if "mandatory condition" in why:
        return "mandatory"
    if "clarification_required" in why:
        return "clarification"
    if "missing" in why or "partially_answered" in why:
        return "structured_incomplete" if r.get("answer_path") == "structured" else "model_incomplete"
    if "intent" in why or "domains" in why or "language" in why:
        return "classification"
    return "other"


def main() -> None:
    src, out = sys.argv[1], sys.argv[2]
    rows = json.loads(Path(src).read_text(encoding="utf-8"))["results"]
    cases = {c["id"]: c for c in qa_run.load_cases(None)}
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        if not r["passed"]:
            groups[cause(r, cases.get(r["id"], {}))].append(r)
    lines = [f"# Failures by root cause — `{src}`\n",
             f"{sum(len(v) for v in groups.values())} failed of {len(rows)}. One cause per test (see the order in "
             "deploy/tools/qa_rootcause.py).\n", "| Root cause | Tests |", "|---|---|"]
    for k in ORDER:
        if groups.get(k):
            lines.append(f"| {TITLES[k]} | {len(groups[k])} |")
    for k in ORDER:
        if not groups.get(k):
            continue
        lines += [f"\n## {TITLES[k]} ({len(groups[k])})\n", "| Test | Lang | Path | Request | Why |", "|---|---|---|---|---|"]
        for r in sorted(groups[k], key=lambda x: x["id"]):
            lines.append(f"| {r['id']} | {r.get('language') or ''} | {r.get('answer_path') or ''} | "
                         f"{(r.get('request_id') or '')[:12]} | {r['failure_reason'][:150].replace('|', '/')} |")
    Path(out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:4 + len([k for k in ORDER if groups.get(k)])]))


if __name__ == "__main__":
    main()
