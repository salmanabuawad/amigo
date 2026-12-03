"""Build mks/data/reviewed_answers.json from AMIGO_COMPACT_KB (fast.sqlite): the 48 draft answers written from the
official sources, and their question phrasings in five languages. They arrive as drafts ("archive_grounded_draft",
not approved for direct delivery): residents get one only after staff approve it in the admin portal.

    python deploy/tools/build_reviewed_answers.py /path/to/unzipped/AMIGO_COMPACT_KB
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "mks" / "data" / "reviewed_answers.json"


def _d(v):
    return zlib.decompress(v).decode() if isinstance(v, bytes) else v


def main(pkg: str) -> None:
    db = Path(pkg) / "fast.sqlite"
    c = sqlite3.connect(db)
    answers = []
    for (rec,) in c.execute("select record from answers order by id"):
        r = json.loads(_d(rec))
        answers.append({k: r.get(k) for k in (
            "id", "question_ids", "question_he", "answer_he", "eligibility", "benefit", "procedure", "required_documents",
            "responsible_agency", "applicability", "source_refs", "review_status", "independent_verification_date",
            "source_scope", "domain_id", "source_review_date", "source_review_type")})
    aliases = [{"lang": lang, "text": text, "question_id": qid, "answer_id": aid}
               for lang, text, qid, aid in c.execute("select lang, normalized, qid, aid from aliases order by aid, lang")]
    data = {"source": {"package": "AMIGO_COMPACT_KB.zip", "received": "2026-12-03", "file": "fast.sqlite",
                       "sha256": hashlib.sha256(db.read_bytes()).hexdigest()},
            "note": "Draft answers grounded in the official snapshot of 2026-12-03; not approved for direct delivery until "
                    "staff review them (admin portal → Reviewed answers).",
            "answers": answers, "aliases": aliases}
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(answers)} answers, {len(aliases)} phrasings -> {OUT}")


if __name__ == "__main__":
    main(sys.argv[1])
