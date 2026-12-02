"""Consolidate the fair knowledge base: v12 records + research agents' new and corrected records.

    python deploy/tools/consolidate_fair_kb.py            (reads/writes knowledge/fair-2026-complete/)

- new/*.jsonl        new records from each research agent (temporary ids AGENT-NNN)
- corrected/*.jsonl  corrected versions of existing records (same FAIR id, with correction_note)
- existing/v12-all-records.jsonl  the 172 v12 records

Writes out/: all-records.jsonl (consolidated), new-records.jsonl, corrected-records.jsonl, rejected.jsonl (schema or
duplicate problems, with the reason), amigo-municipal.jsonl / amigo-national.jsonl (import split: only records that may
be public — verified_official or partial; unverified records go to amigo-unverified.jsonl and are never imported as
approved), id-map.csv (temporary id -> FAIR id), and stats.json.
"""
from __future__ import annotations

import csv
import glob
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "knowledge" / "fair-2026-complete"
OUT = ROOT / "out"
REQUIRED = ("question", "answer", "url", "provider", "jurisdiction", "category")
OFFICIAL = re.compile(r"^https://([a-z0-9-]+\.)*(gov\.il|btl\.gov\.il|netanya\.muni\.il|muni\.il|health\.gov\.il|"
                      r"taasuka\.gov\.il|taxes\.gov\.il|sba\.org\.il|education\.gov\.il|knesset\.gov\.il|nevo\.co\.il)(/|$)", re.I)
VERIFY = {"verified_official", "partial", "unverified"}
# one name per fair booth (the fair routing labels)
PROVIDER_ALIASES = {"רשות האוכלוסין": ("רשות האוכלוסין וההגירה", "08")}


def norm_q(q: str) -> str:
    q = re.sub(r"[\"'״׳?!.,:;()\-–—]", " ", q or "")
    q = re.sub(r"\b(ה|ו|ב|ל|מ|ש|כ)(?=[֐-׿]{3,})", "", q)
    return " ".join(q.split())


def words(q: str) -> set[str]:
    return {w for w in norm_q(q).split() if len(w) > 2}


def similar(a: str, b: str) -> float:
    A, B = words(a), words(b)
    return len(A & B) / max(1, len(A | B))


def build_text(r: dict) -> str:
    parts = [r["question"], r["answer"]]
    for key, label in (("eligibility", "זכאות"), ("not_eligible", "לא זכאים"), ("exceptions", "חריגים"),
                       ("documents", "מסמכים"), ("procedure", "איך מגישים"), ("amounts", "סכומים"),
                       ("deadlines", "מועדים"), ("contact", "יצירת קשר"), ("netanya_specific", "בנתניה"),
                       ("effective_date", "בתוקף מ")):
        v = r.get(key)
        if v and str(v).strip() and str(v).strip() != "לא צוין במקור":
            parts.append(f"{label}: {v}")
    parts.append(f"מקור רשמי: {r['url']}")
    return "\n".join(parts)


def main() -> int:
    OUT.mkdir(exist_ok=True)
    base = [json.loads(l) for l in open(ROOT / "existing" / "v12-all-records.jsonl", encoding="utf-8") if l.strip()]
    by_id = {r["id"]: r for r in base}
    for r in base:
        r.setdefault("verification_status", "verified_official" if r.get("source_access") in ("full_page", "opened_passage") else "partial")
    corrected, rejected, new = [], [], []
    for f in sorted(glob.glob(str(ROOT / "corrected" / "*.jsonl"))):
        for n, line in enumerate(open(f, encoding="utf-8"), 1):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError as e:
                rejected.append({"file": f, "line": n, "reason": f"invalid JSON: {e}"}); continue
            if r.get("id") not in by_id:
                rejected.append({"file": f, "line": n, "id": r.get("id"), "reason": "correction for unknown id"}); continue
            merged = {**by_id[r["id"]], **{k: v for k, v in r.items() if v not in (None, "")}}
            merged["text"] = build_text(merged)
            by_id[r["id"]] = merged
            corrected.append(merged)
    seen_q = [(norm_q(r["question"]), r["question"], r["id"]) for r in by_id.values()]
    for f in sorted(glob.glob(str(ROOT / "new" / "*.jsonl"))):
        for n, line in enumerate(open(f, encoding="utf-8"), 1):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError as e:
                rejected.append({"file": f, "line": n, "reason": f"invalid JSON: {e}"}); continue
            missing = [k for k in REQUIRED if not str(r.get(k) or "").strip()]
            why = None
            if missing:
                why = f"missing {missing}"
            elif not OFFICIAL.match(r["url"]):
                why = f"not an official source: {r['url']}"
            elif r.get("verification_status") not in VERIFY:
                why = f"bad verification_status {r.get('verification_status')!r}"
            elif r.get("verification_status") != "unverified" and len(str(r.get("supporting_evidence") or "")) < 15:
                why = "no supporting evidence passage"
            else:
                for nq, q, rid in seen_q:
                    nums = lambda t: re.findall(r"\d[\d.,/]*", t)
                    if nq == norm_q(r["question"]) or (similar(q, r["question"]) >= 0.8 and nums(q) == nums(r["question"])):
                        why = f"duplicate of {rid}: {q}"
                        break
            if why:
                rejected.append({**r, "reason": why, "file": Path(f).name}); continue
            r["_tmp"] = r.get("id")
            new.append(r)
            seen_q.append((norm_q(r["question"]), r["question"], r["id"]))
    last = max(int(i.split("-")[1]) for i in by_id if i.startswith("FAIR-"))
    idmap = []
    for r in new:
        last += 1
        tmp = r.pop("_tmp")
        r["id"] = f"FAIR-{last:03d}"
        r["title"] = r.get("title") or r["question"]
        r.setdefault("language", "he"); r.setdefault("review_status", "pending")
        r.setdefault("question_ids", []); r.setdefault("partial_question_ids", [])
        r["text"] = build_text(r)
        by_id[r["id"]] = r
        idmap.append((tmp, r["id"]))
    for r in by_id.values():
        if r.get("provider") in PROVIDER_ALIASES:
            name, pid = PROVIDER_ALIASES[r["provider"]]
            r["provider"] = r["organization"] = r["booth"] = name
            r["provider_id"] = r.get("provider_id") or pid
    allr = sorted(by_id.values(), key=lambda r: int(r["id"].split("-")[1]))
    dump = lambda name, rows: (OUT / name).write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf-8")
    dump("all-records.jsonl", allr)
    dump("new-records.jsonl", [r for r in allr if r["id"] in {b for _, b in idmap}])
    dump("corrected-records.jsonl", corrected)
    dump("rejected.jsonl", rejected)
    public = [r for r in allr if r.get("verification_status") != "unverified"]
    dump("amigo-municipal.jsonl", [r for r in public if r["jurisdiction"].startswith("municipal")])
    dump("amigo-national.jsonl", [r for r in public if not r["jurisdiction"].startswith("municipal")])
    dump("amigo-unverified.jsonl", [r for r in allr if r.get("verification_status") == "unverified"])
    with open(OUT / "id-map.csv", "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows([("temporary_id", "fair_id"), *idmap])
    per = defaultdict(Counter)
    for r in allr:
        per[r["provider"]][r.get("verification_status")] += 1
        per[r["provider"]]["total"] += 1
    stats = {"v12": len(base), "new": len(new), "corrected": len(corrected), "rejected": len(rejected),
             "total": len(allr), "public": len(public), "unverified": len(allr) - len(public),
             "by_organization": {k: dict(v) for k, v in sorted(per.items(), key=lambda x: -x[1]["total"])},
             "rejected_reasons": Counter(x["reason"].split(":")[0] for x in rejected).most_common()}
    (OUT / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in stats.items() if k != "by_organization"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
