"""Approve re-extracted PDF versions only when they contain exactly the same words as the version they replace.

    python deploy/tools/approve_reextracted.py --sources 13,18,19,20,31,33 [--dry-run]

Used after the PDF extractor fix (pdftotext instead of pypdf): the corrected text has the same words in a different
order/spacing ("תוספת של18" -> "תוספת של 3 ... 18"). Words are compared as a multiset after splitting digits from
letters and dropping punctuation/direction marks; a version that differs in any word stays pending for a human.
Decision by the operator, 2026-12-03.
"""
from __future__ import annotations

import argparse
import os
import re
from collections import Counter

import httpx

TOKEN = re.compile(r"\d+(?:[.,]\d+)*|[^\W\d_]+")


def words(text: str) -> Counter:
    return Counter(t.replace(",", "") for t in TOKEN.findall(text or ""))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", required=True)
    ap.add_argument("--url", default="http://127.0.0.1:8125")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    sids = {int(x) for x in a.sources.split(",")}
    c = httpx.Client(base_url=a.url, timeout=120)
    tok = c.post("/api/auth/login", json={"username": "admin", "password": os.environ["AMIGO_ADMIN_PASSWORD"]}).json()
    c.headers["Authorization"] = "Bearer " + (tok.get("token") or tok.get("access_token"))
    pend = [x for x in c.get("/api/admin/approvals", params={"limit": 1000}).json() if x.get("source_id") in sids]
    approved, kept = 0, []
    for x in pend:
        d = c.get(f"/api/admin/approvals/{x['id']}").json()
        diff_lines = d.get("diff")
        if not diff_lines:   # a new document (no current version) or an unchanged one: not this tool's case
            kept.append((x["id"], x.get("title", "")[:60], "no diff against a current approved version"))
            continue
        old = "\n".join(l[1:] for l in diff_lines if l.startswith("-") and not l.startswith("---"))
        new = "\n".join(l[1:] for l in diff_lines if l.startswith("+") and not l.startswith("+++"))
        a_w, b_w = words(new), words(old)
        diff = (a_w - b_w) + (b_w - a_w)
        if not diff:
            if not a.dry_run:
                c.post(f"/api/admin/approvals/{x['id']}/decision", json={"approve": True, "note":
                       "Re-extracted with the RTL-correct PDF extractor: identical words, corrected order only (auto-check)."})
            approved += 1
        else:
            kept.append((x["id"], x.get("title", "")[:60], f"{sum(diff.values())} words differ, e.g. {list(diff)[:6]}"))
    print(f"pending {len(pend)}: approved {approved}{' (dry run)' if a.dry_run else ''}, left for review {len(kept)}")
    for k in kept[:40]:
        print("  keep pending:", *k)


if __name__ == "__main__":
    main()
