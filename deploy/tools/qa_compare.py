"""Compare two QA runs test by test and classify every changed result (external QA, 37aa86f: "do not assume that all
additional failures are regressions").

    python deploy/tools/qa_compare.py <before.json> <after.json> <out.md> [--csv out.csv]

Categories (the reviewer's):
  1 genuine application regression        5 translation corruption
  2 previously undetected factual error   6 incorrect QA expectation (needs human review; never auto-applied)
  3 stricter validation requirement       7 missing verified knowledge
  4 incomplete structured answer          8 incorrect eligibility variant / right selection
Every rule is mechanical and shown in the report; "before" is also re-judged with the current judge, so a test the
old run passed only because the old judge was laxer is category 3 (or 2 when the re-judge finds a wrong fact).
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qa_run  # noqa: E402

NAMES = {1: "genuine application regression", 2: "previously undetected factual error", 3: "stricter validation requirement",
         4: "incomplete structured answer", 5: "translation corruption", 6: "incorrect QA expectation (to review)",
         7: "missing verified knowledge", 8: "incorrect eligibility variant / right selection"}


def rejudge(r: dict, cases: dict, urls: set) -> dict:
    c = cases[r["id"]]
    srcs = r.get("official_sources") or []
    d = {"answer": r.get("actual_answer"), "response_language": r.get("response_language"),
         "detected_intent": r.get("detected_intent"), "status": r.get("status"), "answer_path": r.get("answer_path"),
         "detected_rights_domains": [{"id": x} for x in r.get("detected_domains") or []],
         "structured_records": r.get("structured_records"), "response_status": r.get("response_status"),
         "knowledge_sources": [{"url": s.get("url"), "n": s.get("n", i + 1), "also_n": s.get("also_n") or []}
                               for i, s in enumerate(srcs)]}
    spec = c["turns"][-1] if c.get("turns") and isinstance(c["turns"][-1], dict) else c
    return qa_run.judge(c, spec, d, urls)


def classify(a: dict, b: dict, a_now: dict, case: dict) -> tuple[int, str]:
    """Why a test that passed before fails now."""
    reason = b["failure_reason"]
    rec = case.get("record")
    if "foreign script" in reason or "Arabic letters" in reason:
        return 5, "a writing system foreign to the answer language"
    if not a_now["passed"]:
        facts = [x for x in a_now["incorrect"] if not re.search(r"unfinished|cites source|web address|foreign script|Arabic", x)]
        if facts:
            return 2, "the earlier answer already had a wrong fact (found by the current judge): " + "; ".join(facts)[:120]
        return 3, "the earlier answer fails the current checks too: " + a_now["failure_reason"][:120]
    if (re.fullmatch(r"response status partially_answered, expected answered", reason)
            and "response_status" not in a):
        # the earlier run had no status: was its answer complete by the same key-fact check?
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from mks import rights_records as RR
        recs = {r["id"]: r for r in RR.records()}
        rid = rec or (a.get("structured_records") or [None])[0]
        if rid in recs:
            q = case.get("question") or ""
            missing = RR.missing_facts(RR.key_facts(recs[rid], a.get("detected_intent") or "specific", q),
                                       a.get("actual_answer") or "", q)
            if missing:
                return 3, "the earlier answer lacked the same key facts but had no status to say so: " + missing[0][:90]
            return 1, "the earlier answer had the key facts; this one is partial"
    if rec and rec not in (b.get("structured_records") or []) and rec in (a.get("structured_records") or []):
        return 8, f"the expected right ({rec}) was not selected: {b.get('structured_records')}"
    if "domains" in reason or "intent" in reason:
        return 1, "classification changed: " + reason[:120]
    if b.get("outcome") == "unanswered" and not b.get("structured_records"):
        return 7, "no verified record answered it"
    if b.get("answer_path") == "structured" and ("missing" in reason or "partially" in reason):
        return 4, "the structured answer left out: " + reason[:120]
    if b.get("incorrect_information"):
        return 8 if b.get("answer_path") == "structured" else 1, "wrong fact: " + "; ".join(b["incorrect_information"])[:120]
    if "missing" in reason and re.search(r"missing: [^;]*[א-תa-zA-Zа-яА-Я]{4,}", reason) and not re.search(r"\\d", reason.split("missing:")[1][:40]):
        return 6, "a wording expectation (no number) the answer may state differently — to review: " + reason[:120]
    return 1, reason[:160]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("before")
    ap.add_argument("after")
    ap.add_argument("out")
    ap.add_argument("--csv")
    a_ = ap.parse_args()
    cases = {c["id"]: c for c in qa_run.load_cases(None)}
    urls = qa_run.official_urls()
    A = {r["id"]: r for r in json.loads(Path(a_.before).read_text(encoding="utf-8"))["results"]}
    B = {r["id"]: r for r in json.loads(Path(a_.after).read_text(encoding="utf-8"))["results"]}
    rows = []
    for tid, b in B.items():
        a = A.get(tid)
        if not a or tid not in cases or a["passed"] == b["passed"]:
            continue
        if b["passed"]:
            rows.append({"id": tid, "change": "fixed", "category": "", "why": "passes now", "before": a["failure_reason"][:160], "after": ""})
            continue
        cat, why = classify(a, b, rejudge(a, cases, urls), cases[tid])
        rows.append({"id": tid, "change": "now failing", "category": cat, "why": why, "before": "passed", "after": b["failure_reason"][:200]})
    lost = [r for r in rows if r["change"] == "now failing"]
    fixed = [r for r in rows if r["change"] == "fixed"]
    cnt = Counter(r["category"] for r in lost)
    out = [f"# QA comparison by test ID\n", f"* before: `{a_.before}` — {sum(r['passed'] for r in A.values())}/{len(A)} passed",
           f"* after: `{a_.after}` — {sum(r['passed'] for r in B.values())}/{len(B)} passed",
           f"* changed: {len(lost)} now failing, {len(fixed)} now passing\n", "## Now failing, by category\n",
           "| # | Category | Tests |", "|---|---|---|"]
    for k in sorted(cnt):
        out.append(f"| {k} | {NAMES[k]} | {cnt[k]} |")
    out += ["\n## Every changed test\n", "| Test | Change | Category | Why |", "|---|---|---|---|"]
    for r in sorted(rows, key=lambda x: (x["change"], str(x["category"]), x["id"])):
        cat = f"{r['category']} {NAMES.get(r['category'], '')}" if r["category"] else ""
        out.append(f"| {r['id']} | {r['change']} | {cat} | {r['why'].replace('|', '/')} |")
    Path(a_.out).write_text("\n".join(out) + "\n", encoding="utf-8")
    if a_.csv:
        with open(a_.csv, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["id", "change", "category", "why", "before", "after"])
            w.writeheader()
            w.writerows(rows)
    print("\n".join(out[:12 + len(cnt)]))


if __name__ == "__main__":
    main()
