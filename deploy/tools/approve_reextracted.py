"""Approve re-extracted PDF versions whose only change is the extraction itself.

    AMIGO_ADMIN_PASSWORD=... python deploy/tools/approve_reextracted.py --sources 13,18,19,20,31,33 [--dry-run]

After the PDF extractor fix (poppler pdftotext instead of pypdf), a PDF that did not change online gets a new
version: same content, corrected right-to-left order, headers on their own lines (and stripped as boilerplate).
Comparing old and new version texts directly does not work - pypdf glued and partly reversed words. So the check
goes to the source: the official PDF is downloaded again and extracted with BOTH extractors; if every page yields
the same letters/digits from both (per-page multiset, <= 0.5% difference), the content is unchanged and only the
extraction differs, and the pending version is approved. Anything else - non-PDF documents, PDFs whose pages differ,
downloads that fail - stays pending for a human. Only document versions are handled. Operator decision, 2026-12-03.
"""
from __future__ import annotations

import argparse
import io
import os
import subprocess
import tempfile
from collections import Counter

import httpx

TOLERANCE = 0.005


def chars(text: str) -> Counter:
    return Counter(ch for ch in (text or "") if ch.isalnum())


def same_content_both_extractors(pdf: bytes) -> tuple[bool, str]:
    from pypdf import PdfReader
    old_pages = [p.extract_text() or "" for p in PdfReader(io.BytesIO(pdf)).pages]
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(pdf); f.flush()
        out = subprocess.run(["pdftotext", "-enc", "UTF-8", "-q", f.name, "-"], capture_output=True, timeout=60)
    new_pages = out.stdout.decode("utf-8", "replace").split("\f")
    if out.returncode != 0:
        return False, "pdftotext failed"
    worst = 0.0
    for i, op in enumerate(old_pages):
        a, b = chars(op), chars(new_pages[i] if i < len(new_pages) else "")
        d = sum(((a - b) + (b - a)).values()) / max(1, sum(a.values()))
        worst = max(worst, d)
    return worst <= TOLERANCE, f"{len(old_pages)} pages, worst page difference {worst:.2%}"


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
    web = httpx.Client(timeout=60, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 (amigo-kms re-extraction check)"})
    pend = [x for x in c.get("/api/admin/approvals", params={"limit": 1000}).json()
            if x.get("source_id") in sids and x.get("kind") == "document_version" and x.get("document_id")]
    approved, kept = 0, []
    for x in pend:
        doc = c.get(f"/api/admin/documents/{x['document_id']}").json()
        url = (doc.get("url") or "")
        vers = c.get(f"/api/admin/documents/{x['document_id']}/versions").json()
        if not any(v.get("status") == "approved" for v in vers):
            kept.append((x["id"], x.get("title", "")[:60], "new document (no earlier approved version)")); continue
        if not url.lower().split("?")[0].endswith(".pdf"):
            kept.append((x["id"], x.get("title", "")[:60], "not a PDF: the page itself changed")); continue
        try:
            r = web.get(url)
            r.raise_for_status()
            ok, why = same_content_both_extractors(r.content)
        except Exception as e:  # noqa: BLE001
            kept.append((x["id"], x.get("title", "")[:60], f"could not re-check the PDF: {type(e).__name__}")); continue
        if ok:
            if not a.dry_run:
                c.post(f"/api/admin/approvals/{x['id']}/decision", json={"approve": True, "note":
                       f"Re-extracted with the RTL-correct PDF extractor; same content from both extractors ({why})."})
            approved += 1
            print(f"  approve {x['id']} {x.get('title', '')[:60]} ({why})")
        else:
            kept.append((x["id"], x.get("title", "")[:60], f"PDF content differs between extractors ({why})"))
    print(f"pending document versions {len(pend)}: approved {approved}{' (dry run)' if a.dry_run else ''}, left for review {len(kept)}")
    for k in kept[:60]:
        print("  keep pending:", *k)


if __name__ == "__main__":
    main()
