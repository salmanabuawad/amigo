"""Run the rights-realization regression suite (deploy/tools/rights_suite_cases.py) against AMIGO's production QA
endpoint, black-box, as an external evaluator would.

    python deploy/tools/rights_suite.py                     # dev + holdout, https://amigo.kortexd.com
    python deploy/tools/rights_suite.py --set dev           # dev only
    python deploy/tools/rights_suite.py --base URL --out reports/rights-suite

Writes <out>/results.json (every answer, its checks and timing) and <out>/summary.md (pass rate per category, dev
and holdout apart, response times). Exit code 1 when any case fails. Respects the QA endpoint's limits (one question
at a time, a short pause between questions).
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rights_suite_cases import DEV, HOLDOUT  # noqa: E402


def ask(base: str, question: str, language: str, session: str | None, new: bool) -> tuple[dict, int]:
    body = {"question": question, "language": language}
    if session:
        body.update(session_id=session, new_conversation=new)
    req = urllib.request.Request(f"{base}/api/qa/ask", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=150) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        d = json.loads(e.read() or b"{}")
    d["wall_ms"] = round((time.time() - t0) * 1000)
    return d, d["wall_ms"]


def run(base: str, which: str, out: Path, pause: float) -> int:
    sets = {"dev": DEV, "holdout": HOLDOUT}
    chosen = [("dev", c) for c in DEV] * (which in ("dev", "all")) + [("holdout", c) for c in HOLDOUT] * (which in ("holdout", "all"))
    results = []
    for kind, (cid, cat, lang, q, need, never, path) in chosen:
        turns = [x.strip() for x in q.split("||")]
        session = f"suite-{cid}-{int(time.time())}" if len(turns) > 1 else None
        d, ms = {}, 0
        for i, turn in enumerate(turns):
            d, ms = ask(base, turn, lang if i == 0 else "auto", session, new=(i == 0))   # later turns: as the app
            time.sleep(pause)
        answer = d.get("answer") or ""
        probs = [f"missing /{p}/" for p in need if not re.search(p, answer, re.I | re.M)]
        probs += [f"must not say /{p}/" for p in never if re.search(p, answer, re.I)]
        if path and d.get("answer_path") != path:
            probs.append(f"path {d.get('answer_path')}, expected {path}")
        results.append({"set": kind, "id": cid, "category": cat, "language": lang, "question": q, "answer": answer,
                        "answer_path": d.get("answer_path"), "eligibility": d.get("eligibility"),
                        "status": d.get("status"), "ms": ms, "ok": not probs, "problems": probs})
        print(f"{'ok  ' if not probs else 'FAIL'} {kind:7} {cid:18} {ms:5} ms  {'; '.join(probs)}", flush=True)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "summary.md").write_text(summary(results, base), encoding="utf-8")
    return 0 if all(r["ok"] for r in results) else 1


def summary(results: list[dict], base: str) -> str:
    lines = [f"# Rights-realization regression suite — {time.strftime('%Y-%m-%d %H:%M')}", "",
             f"Endpoint: {base}/api/qa/ask (black-box). Cases: {len(results)}.", ""]
    for kind in ("dev", "holdout"):
        rs = [r for r in results if r["set"] == kind]
        if not rs:
            continue
        ok = sum(r["ok"] for r in rs)
        lines += [f"## {kind}: {ok}/{len(rs)} passed ({ok / len(rs):.0%})", "", "| Category | Passed |", "|---|---|"]
        by = defaultdict(list)
        for r in rs:
            by[r["category"]].append(r["ok"])
        lines += [f"| {c} | {sum(v)}/{len(v)} |" for c, v in sorted(by.items())]
        lines.append("")
    ms = [r["ms"] for r in results]
    if ms:
        lines += ["## Response time (last turn of each case)", "",
                  f"mean {statistics.mean(ms):.0f} ms · median {statistics.median(ms):.0f} ms · "
                  f"p95 {sorted(ms)[max(0, int(0.95 * len(ms)) - 1)]} ms · max {max(ms)} ms", ""]
    fails = [r for r in results if not r["ok"]]
    if fails:
        lines += ["## Failures", "", "| Set | Case | Category | Problems | Answer (start) |", "|---|---|---|---|---|"]
        lines += [f"| {r['set']} | {r['id']} | {r['category']} | {'; '.join(r['problems'])} | "
                  f"{r['answer'][:120].replace(chr(10), ' ').replace('|', '/')} |" for r in fails]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="https://amigo.kortexd.com")
    ap.add_argument("--set", default="all", choices=["all", "dev", "holdout"])
    ap.add_argument("--out", default="reports/rights-suite")
    ap.add_argument("--pause", type=float, default=2.0)
    a = ap.parse_args()
    sys.exit(run(a.base.rstrip("/"), a.set, Path(a.out), a.pause))
