"""Knowledge-base audit of the rights records: what each record is missing, near-duplicates, outdated dates, conflicts,
fair-only content and doubtful domain assignments. Read-only; writes release_qa/kb-audit/{audit.json,audit.md}.

    python deploy/tools/audit_kb.py [--today 2026-12-04] [--dup 0.93]

Near-duplicates use the engine's own record vectors (table amigo_rights, MKS_RAG_DATABASE_URL / MKS_DATABASE_URL);
without a database that part is skipped and the report says so.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mks import rights_engine as R  # noqa: E402
from mks.engine.documents import record_text  # noqa: E402

CORE = {  # the brief's required content of a right, and the record field that holds it
    "eligibility": "eligibility", "benefit / amount": "amounts", "procedure": "procedure",
    "documents": "documents", "authority": "authority", "official URL": "url", "source passage": "source_passage",
    "verification date": "verified_on"}
_DATE = re.compile(r"\b(\d{1,2})[./](\d{1,2})[./](20\d{2})\b")
_YEAR = re.compile(r"(?<!\d)(20[12]\d)(?!\d)")
_FAIR = re.compile(r"ביריד|בדוכן|לדוכן|דוכן ה|יום היריד")
_PASSED = re.compile(r"כבר חלפו|חלף המועד|המועד חלף|הסתיימה ההרשמה|ההרשמה הסתיימה")
_DEADLINE = re.compile(r"עד |עד ה-|עד ל|לא יאוחר מ|מועד אחרון|יש להגיש|ההרשמה עד|עד תאריך")


def raw_records() -> dict[str, dict]:
    out = {}
    for f in ("amigo-municipal.jsonl", "amigo-national.jsonl"):
        for line in open(ROOT / "knowledge/fair-2026" / f, encoding="utf-8"):
            r = json.loads(line)
            out[r["id"]] = r
    return out


def near_duplicates(threshold: float) -> tuple[list, str]:
    import os
    dsn = (os.environ.get("MKS_RAG_DATABASE_URL") or os.environ.get("MKS_DATABASE_URL") or "").replace("+psycopg", "")
    if not dsn:
        return [], "skipped: no database (set MKS_DATABASE_URL)"
    try:
        import psycopg
        with psycopg.connect(dsn) as c, c.cursor() as cur:
            cur.execute("SELECT a.id, b.id, 1 - (a.embedding <=> b.embedding) FROM amigo_rights a JOIN amigo_rights b "
                        "ON a.id < b.id WHERE 1 - (a.embedding <=> b.embedding) >= %s ORDER BY 3 DESC", [threshold])
            return [(a, b, round(float(s), 3)) for a, b, s in cur.fetchall()], "ok"
    except Exception as e:  # noqa: BLE001
        return [], f"skipped: {type(e).__name__}: {str(e)[:120]}"


def audit(today: date, dup: float) -> dict:
    recs, raw = R.load(), raw_records()
    doms = {int(d["id"]): d for d in R.domains()}
    rep: dict = {"today": today.isoformat(), "records": len(recs)}

    # 1. completeness, per domain
    missing = defaultdict(list)
    cov = defaultdict(Counter)
    for r in recs.values():
        cov[r.domain]["records"] += 1
        for name, f in CORE.items():
            if getattr(r, f):
                cov[r.domain][name] += 1
            else:
                missing[r.id].append(name)
    rep["coverage"] = {d: dict(c) for d, c in sorted(cov.items())}
    rep["missing_by_record"] = {k: v for k, v in sorted(missing.items())}

    # 2. near-duplicates (same right twice) and identical questions
    pairs, status = near_duplicates(dup)
    same_q = defaultdict(list)
    for r in raw.values():
        same_q[re.sub(r"\W+", " ", r.get("question") or "").strip()].append(r["id"])
    rep["near_duplicates"] = {"status": status, "threshold": dup,
                              "pairs": [{"a": a, "b": b, "similarity": s, "a_title": recs[a].title,
                                         "b_title": recs[b].title} for a, b, s in pairs if a in recs and b in recs]}
    rep["identical_questions"] = [ids for ids in same_q.values() if len(ids) > 1]

    # 3. outdated: dates already past, earlier years, deadlines said to be over
    # an effective date in the past ("from 1.1.2026") is current; a deadline in the past, a past year in the question,
    # or "the deadline has passed" is not
    outdated = []
    for r in recs.values():
        text = record_text(r)
        past = sorted({m.group(0) for m in _DATE.finditer(text) if _valid(m)
                       and date(int(m.group(3)), int(m.group(2)), int(m.group(1))) < today
                       and _DEADLINE.search(text[max(0, m.start() - 25):m.start()])})
        title_years = sorted({y for y in _YEAR.findall(r.title) if int(y) < today.year})
        flags = _PASSED.findall(text)
        if r.expires_on and r.expires_on < today.isoformat():
            flags.append(f"expired {r.expires_on}")
        if past or title_years or flags:
            outdated.append({"id": r.id, "title": r.title, "past_deadlines": past, "past_year_in_title": title_years,
                             "flags": flags})
    rep["outdated_candidates"] = outdated

    # 4. contradictions recorded by the sources' review
    rep["conflicts"] = [{"id": k, "title": v.get("title"), "note": (v.get("conflict_review") or "")[:300]
                         if isinstance(v.get("conflict_review"), str) else v.get("conflict_review")}
                        for k, v in raw.items() if v.get("conflict_review")]

    # 5. content only meaningful at the Olim fair (9.12.2026)
    rep["fair_only"] = [{"id": r.id, "lines": [s.strip() for s in re.split(r"(?<=[.;])\s+|\n", record_text(r))
                                                if _FAIR.search(s)][:3], "booth_field": bool(raw[r.id].get("booth"))}
                        for r in recs.values() if _FAIR.search(record_text(r))]
    rep["booth_field_records"] = sum(bool(v.get("booth")) for v in raw.values())

    # 6. classification: the title's own keywords point to other domains only
    doubt = []
    for r in recs.values():
        kw = R._kw_hits(r.title, "he")
        if kw and r.domain not in kw and r.id not in R.OVERRIDES:
            doubt.append({"id": r.id, "title": r.title, "assigned": r.domain, "keywords_say": kw})
    rep["classification_doubts"] = doubt
    rep["domain_names"] = {d: doms[d].get("name_en") or doms[d]["name_he"] for d in doms}
    rep["verification"] = dict(Counter(r.verification_status for r in recs.values()))
    rep["review_status"] = dict(Counter(v.get("review_status") for v in raw.values()))
    return rep


def _valid(m) -> bool:
    try:
        date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        return True
    except ValueError:
        return False


def markdown(rep: dict) -> str:
    names = rep["domain_names"]
    out = [f"# Knowledge-base audit ({rep['today']})", "",
           f"Records: {rep['records']}. Verification: {rep['verification']}. Staff review: {rep['review_status']}.", "",
           "## Completeness per domain (records that have the field)", "",
           "| domain | records | " + " | ".join(CORE) + " |", "|---|---|" + "---|" * len(CORE)]
    for d, c in rep["coverage"].items():
        n = c["records"]
        out.append(f"| {d}. {names.get(int(d), '')} | {n} | " +
                   " | ".join(f"{c.get(k, 0)}" for k in CORE) + " |")
    nd = rep["near_duplicates"]
    out += ["", f"## Near-duplicates (vector similarity >= {nd['threshold']}; {nd['status']})", ""]
    out += [f"- {p['a']} / {p['b']} ({p['similarity']}): {p['a_title'][:70]} | {p['b_title'][:70]}" for p in nd["pairs"]] \
        or ["- none"]
    out += ["", "Identical questions: " + (", ".join("/".join(x) for x in rep["identical_questions"]) or "none")]
    out += ["", f"## Outdated candidates ({len(rep['outdated_candidates'])})", ""]
    out += [f"- {o['id']}: {o['title'][:70]} | past deadlines {o['past_deadlines']} past year {o['past_year_in_title']} {o['flags']}"
            for o in rep["outdated_candidates"]]
    out += ["", f"## Conflicts recorded by the sources' review ({len(rep['conflicts'])})", ""]
    out += [f"- {c['id']}: {c['title']}" for c in rep["conflicts"]]
    out += ["", f"## Olim-fair-only content ({len(rep['fair_only'])} records with fair lines; "
                f"{rep['booth_field_records']} with a booth field)", ""]
    out += [f"- {f['id']}: {' / '.join(x[:80] for x in f['lines'])}" for f in rep["fair_only"]]
    out += ["", f"## Domain assignment doubts ({len(rep['classification_doubts'])})", ""]
    out += [f"- {c['id']} assigned {c['assigned']}, title keywords say {c['keywords_say']}: {c['title'][:80]}"
            for c in rep["classification_doubts"]]
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--today", default=date.today().isoformat())
    ap.add_argument("--dup", type=float, default=0.93)
    ap.add_argument("--out", default=str(ROOT / "release_qa/kb-audit"))
    a = ap.parse_args()
    rep = audit(date.fromisoformat(a.today), a.dup)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "audit.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "audit.md").write_text(markdown(rep), encoding="utf-8")
    print(f"near-duplicate pairs: {len(rep['near_duplicates']['pairs'])} ({rep['near_duplicates']['status']}); "
          f"outdated candidates: {len(rep['outdated_candidates'])}; conflicts: {len(rep['conflicts'])}; "
          f"fair-only: {len(rep['fair_only'])}; classification doubts: {len(rep['classification_doubts'])}")
    print("written to", out)


if __name__ == "__main__":
    main()
