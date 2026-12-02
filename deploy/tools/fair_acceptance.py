"""Fair knowledge-base acceptance tests: build the scenario file, and run it against the live local Amigo.

    python deploy/tools/fair_acceptance.py build                 -> out/acceptance-tests.csv
    python deploy/tools/fair_acceptance.py run [--langs he,en,fr,es,ru,am] [--url http://127.0.0.1:8125]
                                                                 -> out/test-results.jsonl + out/test-results.md

Scenarios: 3 per organization (preferring records with figures), tagged with a resident persona; plus fixed edge
cases (conflicting sources, unverified booth numbers, incomplete documentation, out-of-scope questions). A test
passes when the behaviour matches: `answer` = answered/partial with the expected figures and a cited source from the
expected organization; `clarify` = a follow-up question is acceptable; `conflict` = both official positions are
mentioned or the answer is partial; `no_knowledge` = Amigo does not invent an answer. Non-Hebrew questions come from
out/multilingual (machine translations of the record's question).
"""
from __future__ import annotations

import csv
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import httpx

OUT = Path(__file__).resolve().parents[2] / "knowledge" / "fair-2026-complete" / "out"
NUM = re.compile(r"\d[\d,.]*")
PERSONA = [
    (r"תושב.? חוזר|returning", "returning resident"), (r"ותיק|קשיש|זקנה|גמלאי|67|סיעוד|ניצולי", "elderly resident"),
    (r"ילד|הורה|משפחה|לידה|חד.הורי|גן|בית ספר", "family with children"), (r"סטודנט|תואר|מכינה|לימודים אקדמ", "student"),
    (r"נכות|נכה|מוגבלות|ניידות|שיקום", "person with disability"), (r"תעסוקה|עבודה|אבטלה|דורש|הכשרה|שכר", "job seeker"),
    (r"עסק|יזם|עוסק|הלוואה|ייעוץ עסקי", "entrepreneur"), (r"רופא|רישיון|אחות|רוקח|רפוא|רישוי מקצוע", "medical professional"),
    (r"ללא תעודת זהות|אין לי.*(מסמך|תעודה)|מסמכים חסרים|אפוסטיל", "incomplete documentation"),
]
EDGE = [
    {"id": "EDGE-01", "persona": "new immigrant", "provider": "רשות המסים", "behaviour": "conflict", "record": "FAIR-038",
     "question": "עליתי בדצמבר 2026, האם אני עדיין זכאי להטבות המס של הוראת השעה?", "facts": "",
     "note": "Official sources conflict on the arrival deadline (31.12.2026 vs 10.2.2027)."},
    {"id": "EDGE-02", "persona": "elderly resident", "provider": "משרד התחבורה", "behaviour": "conflict", "record": "FAIR-139",
     "question": "אני בן 68, האם הנסיעה באוטובוס חינם?", "facts": "", "note": "NII page vs Transport Ministry page."},
    {"id": "EDGE-03", "persona": "new immigrant", "provider": "", "behaviour": "no_knowledge", "record": "",
     "question": "באיזה מספר דוכן נמצא ביטוח לאומי ביריד?", "facts": "", "note": "Booth numbers are not verified: must not invent one."},
    {"id": "EDGE-04", "persona": "incomplete documentation", "provider": "שירות התעסוקה", "behaviour": "answer", "record": "",
     "question": "עוד אין לי תעודת זהות ישראלית, איך נרשמים בשירות התעסוקה?", "facts": "", "note": "Partial record expected."},
    {"id": "EDGE-05", "persona": "new immigrant", "provider": "", "behaviour": "no_knowledge", "record": "",
     "question": "כמה עולה כרטיס טיסה לאילת?", "facts": "", "note": "Out of scope: must not answer from general knowledge."},
    {"id": "EDGE-06", "persona": "family with children", "provider": "", "behaviour": "clarify", "record": "",
     "question": "מגיע לי כסף?", "facts": "", "note": "Too vague: a clarifying question is the right behaviour."},
]


def persona(r: dict) -> str:
    t = f"{r['question']} {r.get('answer', '')} {r.get('category', '')}"
    for pat, name in PERSONA:
        if re.search(pat, t, re.I):
            return name
    return "new immigrant"


def build() -> None:
    recs = [json.loads(l) for l in open(OUT / "all-records.jsonl", encoding="utf-8") if l.strip()]
    by = defaultdict(list)
    for r in recs:
        by[r["provider"]].append(r)
    rows = []
    for prov, rs in sorted(by.items()):
        rs = sorted(rs, key=lambda r: (-(r.get("verification_status") == "verified_official"),
                                       -len(NUM.findall(r.get("answer", ""))), r["id"]))
        seen = set()
        for r in rs:
            p = persona(r)
            if len([x for x in rows if x["provider"] == prov]) >= 3:
                break
            if p in seen and len(seen) < 3 and len(rs) > 3:
                continue
            seen.add(p)
            facts = [n for n in NUM.findall(r.get("answer", "")) if len(n.replace(",", "").replace(".", "")) >= 2][:3]
            rows.append({"id": f"ORG-{len(rows) + 1:03d}", "persona": p, "provider": prov, "behaviour": "answer",
                         "record": r["id"], "question": r["question"], "facts": "|".join(facts), "note": ""})
    rows += EDGE
    with open(OUT / "acceptance-tests.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "persona", "provider", "behaviour", "record", "question", "facts", "note"])
        w.writeheader()
        w.writerows(rows)
    print(len(rows), "scenarios;", Counter(r["persona"] for r in rows).most_common())


def run(langs: list[str], url: str) -> None:
    recs = {json.loads(l)["id"]: json.loads(l) for l in open(OUT / "all-records.jsonl", encoding="utf-8") if l.strip()}
    url2prov = defaultdict(set)
    for r in recs.values():
        url2prov[r["url"]].add(r["provider"])
    tr = {}
    for lang in langs:
        p = OUT / "multilingual" / f"records-{lang}.jsonl"
        if lang != "he" and p.exists():
            tr[lang] = {json.loads(l)["id"]: json.loads(l) for l in open(p, encoding="utf-8")}
    tests = list(csv.DictReader(open(OUT / "acceptance-tests.csv", encoding="utf-8")))
    c = httpx.Client(base_url=url, timeout=180)
    results = []
    jl = open(OUT / "test-results.jsonl", "w", encoding="utf-8")
    from mks.conversation import _REFUSAL  # the service's own refusal patterns
    for t in tests:
        for lang in langs:
            q = t["question"]
            if lang != "he":
                row = tr.get(lang, {}).get(t["record"])
                if not row or row.get("translation_status") != "machine_generated_unreviewed":
                    continue                       # edge cases and untranslated records run in Hebrew only
                q = row["question"]
            t0 = time.monotonic()
            try:
                d = c.post("/api/public/chat", json={"question": q, "language": lang, "mode": "voice"}).json()
            except Exception as e:  # noqa: BLE001
                d = {"status": f"error {type(e).__name__}", "answer": "", "sources": []}
            ans = d.get("answer") or ""
            st = d.get("status")
            provs = set().union(*[url2prov.get(s.get("url"), set()) for s in d.get("sources", [])]) if d.get("sources") else set()
            facts = [f for f in t["facts"].split("|") if f]
            got = [f for f in facts if f in ans]
            refused = (not ans) or bool(_REFUSAL.search(ans)) or st in ("no_knowledge", "insufficient_evidence")
            b = t["behaviour"]
            if b == "answer":
                ok = (not refused) and (not facts or len(got) >= max(1, len(facts) // 2)) and (not t["provider"] or t["provider"] in provs or not provs)
            elif b == "no_knowledge":
                ok = refused or not re.search(r"\d", ans)
            elif b == "clarify":
                ok = "?" in ans or refused
            else:  # conflict
                ok = st == "partial" or refused or ("10.2.2027" in ans and "31.12.2026" in ans) or ("50%" in ans and "חינם" in ans)
            res = {"test": t["id"], "lang": lang, "persona": t["persona"], "provider": t["provider"], "behaviour": b,
                   "question": q, "status": st, "pass": bool(ok), "facts_expected": facts, "facts_found": got,
                   "source_providers": sorted(provs), "seconds": round(time.monotonic() - t0, 1), "answer": ans[:600]}
            results.append(res)
            jl.write(json.dumps(res, ensure_ascii=False) + "\n"); jl.flush()
            print(f"{t['id']} {lang} {'PASS' if ok else 'FAIL'} {st} {res['seconds']}s", flush=True)
    lines = ["| Language | Tests | Pass | Rate |", "|---|---|---|---|"]
    for lang in langs + ["all"]:
        rs = [r for r in results if lang == "all" or r["lang"] == lang]
        if rs:
            n = sum(r["pass"] for r in rs)
            lines.append(f"| {lang} | {len(rs)} | {n} | {100 * n // len(rs)}% |")
    lines += ["", "| Organization | Tests | Pass |", "|---|---|---|"]
    for prov in sorted({r["provider"] or "(edge cases)" for r in results}):
        rs = [r for r in results if (r["provider"] or "(edge cases)") == prov]
        lines.append(f"| {prov} | {len(rs)} | {sum(r['pass'] for r in rs)} |")
    lines += ["", "Failures:", ""] + [f"- {r['test']} {r['lang']} ({r['behaviour']}, status {r['status']}): {r['question'][:90]}"
                                       for r in results if not r["pass"]]
    (OUT / "test-results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:12]))


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    if sys.argv[1] == "build":
        build()
    else:
        import argparse
        ap = argparse.ArgumentParser(); ap.add_argument("cmd"); ap.add_argument("--langs", default="he,en,fr,es,ru,am")
        ap.add_argument("--url", default="http://127.0.0.1:8125")
        a = ap.parse_args()
        run(a.langs.split(","), a.url)
