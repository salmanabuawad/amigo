"""Assemble amigo-netanya-fair-kb-complete.zip from knowledge/fair-2026-complete/.

    python deploy/tools/package_fair_kb.py [--zip ~/Downloads/amigo-netanya-fair-kb-complete.zip]

Writes the reports into out/ (organization-coverage.md, missing-information.md, review-queue.csv, source-registry.csv,
IMPORT.md, README.md), then the ZIP with a SHA-256 manifest, and re-opens the ZIP to check every file and every JSONL
line.
"""
from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
import zipfile
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "knowledge" / "fair-2026-complete"
OUT = ROOT / "out"
V12 = Path(__file__).resolve().parents[2] / "knowledge" / "fair-2026"


def jl(p: Path) -> list[dict]:
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if p.exists() else []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", default=str(Path.home() / "Downloads" / "amigo-netanya-fair-kb-complete.zip"))
    a = ap.parse_args()
    recs = jl(OUT / "all-records.jsonl")
    new_ids = {r["id"] for r in jl(OUT / "new-records.jsonl")}
    corrected = {r["id"]: r for r in jl(OUT / "corrected-records.jsonl")}
    stats = json.loads((OUT / "stats.json").read_text(encoding="utf-8"))

    # organization coverage
    by = defaultdict(list)
    for r in recs:
        by[r["provider"]].append(r)
    cov = ["# Organization coverage", "", f"{len(recs)} records ({stats['v12']} from v12, {stats['new']} new, "
           f"{stats['corrected']} corrected), {date.today().isoformat()}.", "",
           "| Organization | Records | New | Verified official | Partial | Categories |", "|---|---|---|---|---|---|"]
    for prov, rs in sorted(by.items(), key=lambda x: -len(x[1])):
        v = Counter(r.get("verification_status") for r in rs)
        cats = ", ".join(f"{c} ({n})" for c, n in Counter(r["category"] for r in rs).most_common())
        cov.append(f"| {prov} | {len(rs)} | {sum(r['id'] in new_ids for r in rs)} | {v['verified_official']} | "
                   f"{v['partial']} | {cats} |")
    (OUT / "organization-coverage.md").write_text("\n".join(cov) + "\n", encoding="utf-8")

    # missing information: the research agents' gap reports + the v12 gaps
    miss = ["# Missing and conflicting information", "",
            "Collected from each research pass. Nothing here is used as evidence; these are open questions for the "
            "organizations' professional reviewers.", "",
            "## Conflicts between official sources (top priority)", "",
            "- FAIR-038 (Tax Authority): last arrival date for the 2026 temporary order — 31.12.2026 (circular 7/2026, "
            "form 116ע, 02.08.2026 notice) vs 10.02.2027 (service page, olim guide updated 01.11.2026). Both stated.",
            "- FAIR-139 (Transport): senior fares — NII page 'free from 67 with the Zahav profile' vs Transport "
            "Ministry page (09.09.2026) '50% from 67 (men) / 62 (women), free from 75'. Both stated.", ""]
    for f in sorted(glob.glob(str(ROOT / "gaps" / "*.md"))):
        miss += [f"## Research pass {Path(f).stem}", "", Path(f).read_text(encoding="utf-8").strip(), ""]
    if (V12 / "gaps.md").exists():
        miss += ["## Earlier v4 gaps", "", (V12 / "gaps.md").read_text(encoding="utf-8").strip(), ""]
    (OUT / "missing-information.md").write_text("\n".join(miss) + "\n", encoding="utf-8")

    # professional review queue: conflicts and corrections first, then partial, then new verified, then v12
    def prio(r):
        if r["id"] in ("FAIR-038", "FAIR-139"):
            return 0, "conflict between official sources"
        if r["id"] in corrected:
            return 1, "corrected: " + str(r.get("correction_note", ""))[:160]
        if r.get("verification_status") == "partial":
            return 2, "partial: " + str(r.get("limitations", ""))[:160]
        if r["id"] in new_ids:
            return 3, "new record (verified against official source)"
        return 4, "v12 record (pending professional review)"
    with open(OUT / "review-queue.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["priority", "id", "organization", "category", "question", "verification_status", "reason", "url",
                    "reviewer", "decision", "date"])
        for r in sorted(recs, key=lambda r: (prio(r)[0], r["provider"], r["id"])):
            p, why = prio(r)
            w.writerow([p, r["id"], r["provider"], r["category"], r["question"], r.get("verification_status", ""), why,
                        r["url"], "", "", ""])

    # source registry: every URL the records cite + the research passes' registries
    reg = {}
    for f in sorted(glob.glob(str(ROOT / "sources" / "*-registry.csv"))):
        for row in csv.DictReader(open(f, encoding="utf-8")):
            if row.get("url"):
                reg[row["url"]] = {**row, "pass": Path(f).stem.replace("-registry", "")}
    for r in recs:
        reg.setdefault(r["url"], {"url": r["url"], "organization": r["provider"], "title": r["question"][:80],
                                  "type": "pdf" if r["url"].lower().endswith(".pdf") else "page", "accessed": r.get("reviewed_at", ""),
                                  "access_result": r.get("source_access", ""), "notes": "", "pass": "v12"})
    cited = Counter(r["url"] for r in recs)
    with open(OUT / "source-registry.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["url", "organization", "title", "type", "accessed", "access_result", "records_citing", "research_pass", "notes"])
        for u, row in sorted(reg.items()):
            w.writerow([u, row.get("organization", ""), row.get("title", ""), row.get("type", ""), row.get("accessed", ""),
                        row.get("access_result", ""), cited.get(u, 0), row.get("pass", ""), row.get("notes", "")])

    langs = {p.stem.split("-")[-1]: jl(p) for p in sorted((OUT / "multilingual").glob("records-*.jsonl"))}
    lang_lines = [f"- {l}: {len(rows)} rows, {sum(r.get('translation_status') == 'machine_generated_unreviewed' for r in rows)} passed the "
                  f"number/language checks" for l, rows in langs.items()]
    tests = (OUT / "test-results.md").read_text(encoding="utf-8") if (OUT / "test-results.md").exists() else "Not run yet."
    (OUT / "IMPORT.md").write_text(f"""# Importing into AMIGO

1. Copy `knowledge/amigo-municipal.jsonl` and `knowledge/amigo-national.jsonl` to `knowledge/fair-2026/` in the AMIGO
   repository (same file names: the re-upload updates sources 30/32 record by record; unchanged records stay).
2. `python deploy/tools/import_fair_kb.py --register-originals` (admin password from AMIGO_ADMIN_PASSWORD or prompt).
   It uploads the records and queues every cited official page for ingestion (sources 31/33). It never deletes data.
3. Approve in the admin portal (Approvals) or with the approval script. Only records whose verification_status is
   `verified_official` or `partial` are in the import files; `knowledge/amigo-unverified.jsonl` must not be approved.
4. Rebuild the knowledge graph (admin → Knowledge graph → Regenerate) so new organizations/services appear.
5. Run `python deploy/tools/fair_acceptance.py run` and compare with `tests/test-results.md`.
""", encoding="utf-8")
    (OUT / "README.md").write_text(f"""# AMIGO Netanya — rights fair knowledge base (complete)

Fair: 9 December 2026, Miriam Stadium, Netanya, 10:00–14:00. 13 organizations. Built {date.today().isoformat()}.

- **{len(recs)} distinct records** (target 300): {stats['v12']} from v12, {stats['new']} new from six research passes
  over official sources (gov.il, btl.gov.il, netanya.muni.il, health.gov.il, taasuka.gov.il, sba.org.il), {stats['corrected']}
  corrected. No duplicates (exact and near-duplicate question check). Every new record cites an official page or PDF
  and carries a verbatim supporting passage; numbers were checked against the source.
- Verification: {Counter(r.get('verification_status') for r in recs)}. No unverified records are in the import files.
- All records remain **pending professional review** by the organizations (review-queue.csv). Conflicts between
  official sources are stated in the answers, not resolved silently.
- Hebrew is the canonical language. Machine translations (local model, not professionally reviewed) for the five
  other languages are in `multilingual/` — every row's numbers match the Hebrew and the text is not left in Hebrew,
  otherwise the row is marked failed_check:
{chr(10).join(lang_lines)}
- AMIGO answers from the Hebrew record in the visitor's language; the translations are for review and display.
- No personal data. Booth numbers/locations are not verified and are not stated anywhere.

## Contents
- knowledge/all-records.jsonl — consolidated records; new-records.jsonl; corrected-records.jsonl;
  amigo-municipal.jsonl / amigo-national.jsonl (import files); amigo-unverified.jsonl (do not approve)
- multilingual/records-<lang>.jsonl — machine translations
- sources/source-registry.csv; sources/docs/ — official PDFs and forms downloaded during research
- tests/acceptance-tests.csv; tests/test-results.md / .jsonl
- reports/organization-coverage.md; reports/missing-information.md; reports/review-queue.csv
- IMPORT.md; tools/ (consolidate, translate, acceptance, package, import)

## Acceptance test results
{tests}
""", encoding="utf-8")

    # ZIP
    files = {
        "README.md": OUT / "README.md", "IMPORT.md": OUT / "IMPORT.md",
        "knowledge/all-records.jsonl": OUT / "all-records.jsonl", "knowledge/new-records.jsonl": OUT / "new-records.jsonl",
        "knowledge/corrected-records.jsonl": OUT / "corrected-records.jsonl",
        "knowledge/amigo-municipal.jsonl": OUT / "amigo-municipal.jsonl", "knowledge/amigo-national.jsonl": OUT / "amigo-national.jsonl",
        "knowledge/amigo-unverified.jsonl": OUT / "amigo-unverified.jsonl", "knowledge/stats.json": OUT / "stats.json",
        "sources/source-registry.csv": OUT / "source-registry.csv",
        "tests/acceptance-tests.csv": OUT / "acceptance-tests.csv",
        "reports/organization-coverage.md": OUT / "organization-coverage.md",
        "reports/missing-information.md": OUT / "missing-information.md", "reports/review-queue.csv": OUT / "review-queue.csv",
        "fair-routing.json": V12 / "fair-routing.json",
    }
    for name in ("test-results.md", "test-results.jsonl"):
        if (OUT / name).exists():
            files[f"tests/{name}"] = OUT / name
    for p in sorted((OUT / "multilingual").glob("records-*.jsonl")):
        files[f"multilingual/{p.name}"] = p
    for p in sorted((ROOT / "sources" / "docs").rglob("*")):
        if p.is_file():
            files[f"sources/docs/{p.relative_to(ROOT / 'sources' / 'docs')}"] = p
    tools = Path(__file__).resolve().parent
    for t in ("consolidate_fair_kb.py", "translate_fair_kb.py", "fair_acceptance.py", "package_fair_kb.py", "import_fair_kb.py"):
        files[f"tools/{t}"] = tools / t
    manifest = []
    zp = Path(a.zip).expanduser()
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for arc, src in files.items():
            data = src.read_bytes()
            z.writestr(f"amigo-netanya-fair-kb-complete/{arc}", data)
            manifest.append(f"{hashlib.sha256(data).hexdigest()}  {arc}")
        z.writestr("amigo-netanya-fair-kb-complete/MANIFEST.sha256", "\n".join(manifest) + "\n")
    # integrity: reopen, test CRCs, parse every JSONL line
    bad = []
    with zipfile.ZipFile(zp) as z:
        if z.testzip():
            bad.append("crc")
        for n in z.namelist():
            if n.endswith(".jsonl"):
                for i, line in enumerate(z.read(n).decode("utf-8").splitlines(), 1):
                    if line.strip():
                        try:
                            json.loads(line)
                        except json.JSONDecodeError:
                            bad.append(f"{n}:{i}")
    print(f"{zp}  {zp.stat().st_size // 1024} KB  {len(files) + 1} files  integrity: {'OK' if not bad else bad[:5]}")


if __name__ == "__main__":
    main()
