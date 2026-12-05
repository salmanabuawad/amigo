"""Offline check of the deterministic part of the pipeline for the domain QA cases: does the question reach the
expected rights domain and the expected structured record? (No answer is written; seconds instead of minutes.)

    python deploy/tools/record_eval.py [--only d03] [-v]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    from mks import intent as I
    from mks import llm
    from mks import rights_records as RR
    from mks.conversation import search_question
    from mks.db import session_scope
    cases = []
    for f in sorted((ROOT / "deploy" / "tools" / "qa").glob("cases_domain_*.json")):
        cases += json.loads(f.read_text(encoding="utf-8"))
    dom_ok = rec_ok = rec_top = n = 0
    with session_scope() as db:
        for c in cases:
            if a.only and a.only not in c["id"]:
                continue
            n += 1
            q = c["question"]
            it = I.classify(db, q, [])
            query = search_question(q, [])
            if not re.search(r"[֐-׿]", q):
                query = f"{query} {llm.to_hebrew(query)}"
            from mks.retrieval import _NAMES_CITY
            recs = RR.find(query, it.domains, city_named=bool(_NAMES_CITY.search(q)))
            if recs:
                it.domains = list(dict.fromkeys([str(recs[0].get("domain"))] + it.domains))
            ids = [r["id"] for r in recs]
            d_ok = str(c["domain"]) in it.domains
            r_ok = c.get("record") in ids
            dom_ok += d_ok
            rec_ok += r_ok
            rec_top += bool(ids) and ids[0] == c.get("record")
            if a.v or not (d_ok and r_ok):
                print(f"{'ok  ' if d_ok and r_ok else 'MISS'} {c['id']:8} {it.kind:9} dom {it.domains} (want {c['domain']}) "
                      f"recs {ids} (want {c.get('record')})  | {q[:70]}")
    print(f"\n{n} cases: domain {dom_ok}/{n}, record found {rec_ok}/{n}, record first {rec_top}/{n}")
    # questions that must NOT reach a record (out of scope; ambiguous)
    neg = []
    for name in ("cases_out_of_scope.json", "cases_ambiguous.json"):
        neg += [c for c in json.loads((ROOT / "deploy" / "tools" / "qa" / name).read_text(encoding="utf-8"))
                if not c.get("expect")]
    with session_scope() as db:
        wrong = []
        for c in neg:
            q = c["question"]
            it = I.classify(db, q, [])
            if it.kind == "ambiguous":
                continue
            query = search_question(q, [])
            if not re.search(r"[\u0590-\u05FF]", q):
                query = f"{query} {llm.to_hebrew(query)}"
            from mks.retrieval import _NAMES_CITY
            ids = [r["id"] for r in RR.find(query, it.domains, city_named=bool(_NAMES_CITY.search(q)))]
            if ids:
                wrong.append((c["id"], q, ids))
    for w in wrong:
        print("NEG ", *w)
    print(f"out-of-scope / ambiguous questions that reached a record: {len(wrong)}/{len(neg)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
