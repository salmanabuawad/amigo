"""Rebuild Amigo's knowledge base from AMIGO_COMPACT_KB (deep.sqlite: the 607 official source texts of 2026-12-03).

Creates two record-file sources — national and Netanya — whose records are the source texts with their URL, language,
category, download date and the package's own checks; they are live at once (approval policy "none") and marked as
snapshots. With --remove-old, every other source is removed afterwards (run it only once the new ones are indexed).
Runs in-process with the service's configuration (no admin password needed); every change is audited as
"user:kb-rebuild".

    python deploy/tools/import_compact_kb.py /path/to/unzipped/AMIGO_COMPACT_KB            # import
    python deploy/tools/import_compact_kb.py /path/to/unzipped/AMIGO_COMPACT_KB --status   # indexing progress
    python deploy/tools/import_compact_kb.py /path/to/unzipped/AMIGO_COMPACT_KB --remove-old
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import zlib
from pathlib import Path
from urllib.parse import urlsplit

NAMES = {"national": "AMIGO knowledge base 2026-12-03 — national sources",
         "netanya": "AMIGO knowledge base 2026-12-03 — Netanya municipality"}


def _d(v):
    return zlib.decompress(v).decode() if isinstance(v, bytes) else v


LANG_SEG = re.compile(r"/(he|en|fr|es|ru|am|ar)(?=/|$)")
GIANT_CHARS = 150_000          # a general handbook this long crowds every search; specific procedures are shorter


def _page_key(url: str) -> str:
    """The same page in another language: gov.il /en/pages/x ↔ /he/pages/x, ...-fr.pdf ↔ ...-he.pdf."""
    p = urlsplit(url)
    path = LANG_SEG.sub("/{L}", p.path)
    path = re.sub(r"-(he|en|fr|es|ru|am)\.pdf$", "-{L}.pdf", path, flags=re.I)
    return f"{(p.hostname or '').lower()}{path}{'?' + p.query if p.query else ''}"


def slim_reason(r: dict, hebrew_pages: set[str]) -> str | None:
    """Why a source text is left out of the slim knowledge base (None: kept)."""
    if r["kind"] in ("dataset-metadata", "datastore-json", "datastore-csv"):
        return "raw dataset"
    if "ALIYA-TOVA-" in r["url"]:
        return "rights-guide PDF (the guide's web chapters hold the same text)"
    if r["language"] != "he" and _page_key(r["url"]) in hebrew_pages:
        return "another language of a page kept in Hebrew (search is multilingual)"
    if r["chars"] > GIANT_CHARS:
        return f"general handbook of {r['chars']:,} characters (crowds the search)"
    return None


def records(pkg: Path, slim: bool = False, report: list | None = None) -> dict[str, list[dict]]:
    c = sqlite3.connect(pkg / "deep.sqlite")
    out: dict[str, list[dict]] = {"national": [], "netanya": []}
    raw = []
    for sid, url, title, lang, cat, meta, text in c.execute(
            "select id,url,title,language,category,metadata,cleaned_text from sources"):
        m = json.loads(_d(meta) or "{}")
        raw.append((sid, url, title, lang, cat, m, (_d(text) or "").strip()))
    hebrew_pages = {_page_key(m.get("final_url") or url) for sid, url, title, lang, cat, m, text in raw if lang == "he"}
    for sid, url, title, lang, cat, m, text in raw:
        if not text:
            continue
        u = m.get("final_url") or url
        if slim:
            why = slim_reason({"kind": m.get("kind"), "url": u, "language": lang, "chars": len(text)}, hebrew_pages)
            if why:
                if report is not None:
                    report.append({"id": sid, "url": u, "title": title, "language": lang, "reason": why})
                continue
        host = (urlsplit(u).hostname or "").lower()
        body = m.get("responsible_body") or ""
        t = (title or "").strip()
        if not t or t in ("package_show", "datastore_search"):
            t = f"{body} – {m.get('kind') or 'dataset'}".strip(" –")
        out["netanya" if host.endswith("netanya.muni.il") else "national"].append({
            "id": sid, "title": t[:300], "text": text, "url": u,
            "category": str(cat or "").lower(), "language": lang if lang in ("he", "en", "fr", "es", "ru", "am") else "he",
            "updated_at": (m.get("downloaded_at") or "")[:10] or None,
        })
    return out


def client():
    from fastapi.testclient import TestClient

    from mks.api.app import create_app
    from mks.models import Role
    from mks.security.auth import Principal, current_user

    app = create_app()
    app.dependency_overrides[current_user] = lambda: Principal("user", 0, "kb-rebuild", role=Role.admin)
    return TestClient(app)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("package")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--remove-old", action="store_true")
    ap.add_argument("--slim", action="store_true", help="leave out language copies, raw datasets, guide PDFs, giant handbooks")
    ap.add_argument("--dry-run", action="store_true", help="only print what --slim keeps and leaves out")
    a = ap.parse_args()
    c = client()
    sources = c.get("/api/admin/sources").json()
    mine = {s["name"]: s for s in sources if s["name"] in NAMES.values()}
    if a.status:
        for s in mine.values():
            print(s["id"], s["name"], s.get("status"), "documents:", s.get("documents") or s.get("document_counts"))
        return
    if a.remove_old:
        if len(mine) != 2:
            raise SystemExit("the new sources are not there: import first")
        for s in sources:
            if s["name"] not in NAMES.values():
                r = c.delete(f"/api/admin/sources/{s['id']}")
                print("removed", s["id"], s["name"], r.status_code)
        return
    report: list = []
    recs = records(Path(a.package), slim=a.slim, report=report)
    if a.slim:
        from collections import Counter
        print("kept:", {k: len(v) for k, v in recs.items()}, "left out:", len(report))
        for why, n in Counter(r["reason"].split(" of ")[0] for r in report).most_common():
            print(f"  {n:4}  {why}")
        Path(a.package, "slim-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.dry_run:
        return
    for kind, rows in recs.items():
        name = NAMES[kind]
        if name in mine:
            sid = mine[name]["id"]
        else:
            body = {"name": name, "type": "files", "collection": "public",
                    "jurisdiction": "municipal:netanya" if kind == "netanya" else "national",
                    "authority_level": 3 if kind == "netanya" else 2,
                    "categories": sorted({r["category"] for r in rows}), "languages": ["he", "en", "fr", "es", "ru", "am"],
                    "approval_policy": "none", "enabled": True,
                    "description": "Official pages and documents downloaded on 2026-12-03 (AMIGO_COMPACT_KB). Snapshots: "
                                   "not re-verified on the web and not independently certified.",
                    "config": {"rows_as_records": True, "rules_extraction": "off"}}
            r = c.post("/api/admin/sources", json=body)
            r.raise_for_status()
            sid = r.json()["id"]
        data = "\n".join(json.dumps(x, ensure_ascii=False) for x in rows).encode()
        r = c.post(f"/api/admin/sources/{sid}/files", files=[("files", (f"amigo-kb-{kind}.jsonl", data, "application/json"))])
        print(kind, sid, len(rows), "records", r.status_code, r.json() if r.status_code != 200 else "uploaded")


if __name__ == "__main__":
    main()
