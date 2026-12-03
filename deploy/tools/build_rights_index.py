"""Build mks/data/rights_questions.json from the corpus review package (AMIGO_FULL_CORPUS_REVIEW.zip, amigo_qa/).

Reads only questions.json and domains.json of that package (nothing else, nothing from the web) and keeps, per question:
its texts and variations in the bank's five languages, the domain and category as given, the related service, the
responsible and additional organizations (codes and the bank's confirmation status), the official reference URLs with
their check status, and the verification date (null when the bank has none — never filled in).

    python deploy/tools/build_rights_index.py /path/to/amigo_qa
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "mks" / "data" / "rights_questions.json"
LANGS = ("he", "en", "fr", "es", "am")


def main(src: str) -> None:
    root = Path(src)
    qfile, dfile = root / "questions.json", root / "domains.json"
    questions = json.loads(qfile.read_text(encoding="utf-8"))
    domains = json.loads(dfile.read_text(encoding="utf-8"))
    out = []
    for q in questions:
        texts: dict[str, list[str]] = {}
        for lang in LANGS:
            ts = [(q.get("question") or {}).get(lang)] + list((q.get("variations") or {}).get(lang) or [])
            ts = [t.strip() for t in ts if t and t.strip()]
            if ts:
                texts[lang] = list(dict.fromkeys(ts))
        org = q.get("responsible_organization") or {}
        svc = q.get("related_service") or {}
        out.append({
            "id": q["id"],
            "domain": None if q.get("domain_id") is None else str(q["domain_id"]),
            "category": q.get("category_code"),
            "texts": texts,
            "service": {"he": svc.get("name_he"), "en": svc.get("name_en"), "verified_in_research": bool(svc.get("verified_in_research"))}
            if svc else None,
            "organization": {"code": org.get("code"), "status": org.get("status")} if org else None,
            "additional": [a.get("code") for a in q.get("additional_organizations") or [] if isinstance(a, dict) and a.get("code")],
            "references": [{"url": r.get("url"), "check_status": r.get("check_status")} for r in q.get("official_reference_urls") or []
                           if r.get("url")],
            "reference_status": q.get("reference_status"),
            "independent_verification_date": q.get("independent_verification_date"),
            "scope": q.get("scope"),
            "netanya_specific": bool(q.get("netanya_specific")),
            "priority": q.get("priority"),
        })
    data = {
        "source": {"package": "AMIGO_FULL_CORPUS_REVIEW.zip", "received": "2026-12-03",
                   "files": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (qfile, dfile)}},
        "note": "Question bank of the corpus review: not verified answers. Used only to route a question to its domain and "
                "organizations; the bank's own confirmation status and reference checks are kept as given.",
        "domains": [{"id": str(d["id"]), "name_he": d["name_he"]} for d in domains],
        "questions": out,
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(out)} questions -> {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main(sys.argv[1])
