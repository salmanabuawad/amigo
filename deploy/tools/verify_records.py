"""Check Amigo's structured rights records (mks/data/rights/*.json) against the official page snapshots.

    python deploy/tools/verify_records.py            # exit code 1 when any record fails

A record may only state what an official page says:
  * every evidence quote must appear, word for word (spacing aside), in the snapshot it names;
  * every number in a record's text fields must appear in one of its evidence quotes;
  * every address (info_url, apply_url, links) must be a snapshot's own address or appear in a snapshot's text
    (no address is ever composed);
  * every field with content must have at least one evidence quote;
  * ids are unique, domains are 1-15, related ids exist.
Writes knowledge/official/VERIFICATION.json (per record: ok / problems).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SNAP = ROOT / "knowledge" / "official"
GOVIL = ROOT / "knowledge" / "gov-il-olim-rights-guide"
RECORDS = ROOT / "mks" / "data" / "rights"
TEXT_FIELDS = ("name_he", "description_he", "authority_he", "contact_he", "documents_he", "procedure_he")
VARIANT_FIELDS = ("group_he", "eligibility_he", "exclusions_he", "benefit_he", "duration_he", "applicable_dates_he")
_NUM = re.compile(r"\d[\d,.]*\d|\d")


def norm(s: str) -> str:
    s = s.replace("׳", "'").replace("״", '"').replace("״", '"').replace("׳", "'")
    s = re.sub(r"[–—]", "-", s)
    return re.sub(r"\s+", " ", s).strip()


def snapshots() -> dict[str, tuple[str, str]]:
    """slug → (address, normalized text). The gov.il guide chapters are snapshots too (slug govil-chNN)."""
    out = {}
    for f in sorted(SNAP.glob("*.txt")):
        lines = f.read_text(encoding="utf-8").split("\n")
        out[f.stem] = (lines[1].strip(), norm("\n".join(lines)))
    for f in sorted(GOVIL.glob("ch*.txt")):
        lines = f.read_text(encoding="utf-8").split("\n")
        out[f"govil-{f.stem}"] = (lines[1].strip(), norm("\n".join(lines)))
    return out


def _texts(rec: dict) -> list[tuple[str, str]]:
    out = []
    for k in TEXT_FIELDS:
        v = rec.get(k)
        for x in (v if isinstance(v, list) else [v]):
            if x:
                out.append((k, str(x)))
    for i, var in enumerate(rec.get("variants") or []):
        for k in VARIANT_FIELDS:
            v = var.get(k)
            for x in (v if isinstance(v, list) else [v]):
                if x:
                    out.append((f"variants[{i}].{k}", str(x)))
    return out


def check(rec: dict, snaps: dict, ids: set[str]) -> list[str]:
    probs = []
    ev = rec.get("evidence") or []
    if not ev:
        return ["no evidence"]
    quotes = []
    for e in ev:
        sl, q = e.get("snapshot"), norm(str(e.get("quote") or ""))
        if sl not in snaps:
            probs.append(f"evidence names unknown snapshot {sl!r}")
        elif len(q) < 6 or q not in snaps[sl][1]:
            probs.append(f"quote not in {sl}: {q[:70]!r}")
        quotes.append(q)
    allq = " ".join(quotes)
    qnums = {n.replace(",", "").rstrip(".") for n in _NUM.findall(allq)}
    for field, text in _texts(rec):
        for n in _NUM.findall(text):
            if n.replace(",", "").rstrip(".") not in qnums:
                probs.append(f"{field}: number {n} not in any evidence quote")
        base = field.split("[")[0] if not field.startswith("variants") else field
        if not any(e.get("field", "").split("[")[0] == base.split("[")[0] or e.get("field") == base for e in ev):
            probs.append(f"{field}: no evidence for this field")
    known = {u for u, _ in snaps.values()}
    alltext = " ".join(t for _, t in snaps.values())
    for k in ("info_url", "apply_url"):
        u = rec.get(k)
        if u and u not in known and u not in alltext:
            probs.append(f"{k} {u} is not an official page's address nor on one")
    for ln in rec.get("links") or []:
        u = ln.get("url")
        if u and u not in known and u not in alltext:
            probs.append(f"link {u} is not an official page's address nor on one")
    if str(rec.get("domain")) not in {str(i) for i in range(1, 16)}:
        probs.append(f"domain {rec.get('domain')!r} is not 1-15")
    for r in rec.get("related") or []:
        if r not in ids:
            probs.append(f"related id {r} does not exist")
    return probs


def load() -> list[dict]:
    recs = []
    for f in sorted(RECORDS.glob("[0-9]*.json")):
        for r in json.loads(f.read_text(encoding="utf-8")):
            r["_file"] = f.name
            recs.append(r)
    return recs


def main() -> int:
    snaps = snapshots()
    recs = load()
    ids = [r.get("id") for r in recs]
    dup = {i for i in ids if ids.count(i) > 1}
    report, bad = {}, 0
    for r in recs:
        p = check(r, snaps, set(ids)) + ([f"duplicate id {r.get('id')}"] if r.get("id") in dup else [])
        report[r.get("id")] = {"file": r["_file"], "ok": not p, "problems": p}
        bad += bool(p)
        print(f"{'ok  ' if not p else 'FAIL'} {r.get('id')}" + ("".join(f"\n       {x}" for x in p[:8]) if p else ""))
    out = json.dumps(report, ensure_ascii=False, indent=1)
    (SNAP / "VERIFICATION.json").write_text(out, encoding="utf-8")
    (RECORDS / "_verification.json").write_text(out, encoding="utf-8")     # shipped: the service skips failed records
    print(f"\n{len(recs) - bad} of {len(recs)} records verified; {len(snaps)} snapshots")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
