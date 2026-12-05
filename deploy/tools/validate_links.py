"""Check every official address Amigo can cite: the records' info / application / other links and the knowledge
base's page addresses. Writes knowledge/official/LINKS.json ({url: {status, ok, checked, how}}).

    python deploy/tools/validate_links.py                 # HTTP check (gov.il answers 403 to scripts: listed apart)
    python deploy/tools/validate_links.py --govil results.json   # merge gov.il results checked in a browser

gov.il refuses automated requests, so its addresses are checked from a browser on gov.il itself (same-origin
fetch of each address) and merged with --govil.
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "knowledge" / "official" / "LINKS.json"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def cited_urls() -> dict[str, list[str]]:
    """url → where it is cited."""
    out: dict[str, list[str]] = {}
    for f in sorted((ROOT / "mks" / "data" / "rights").glob("[0-9]*.json")):
        for r in json.loads(f.read_text(encoding="utf-8")):
            for k in ("info_url", "apply_url"):
                if r.get(k):
                    out.setdefault(r[k], []).append(f"{r['id']}.{k}")
            for ln in r.get("links") or []:
                if ln.get("url"):
                    out.setdefault(ln["url"], []).append(f"{r['id']}.links")
    for f in sorted((ROOT / "knowledge" / "gov-il-olim-rights-guide").glob("ch*.txt")):
        out.setdefault(f.read_text(encoding="utf-8").split("\n")[1].strip(), []).append(f"kb:{f.stem}")
    out.setdefault("https://www.gov.il/he/pages/new-olim-rights-guide", []).append("overview source")
    out.setdefault("https://www.kolzchut.org.il/he/%D7%A2%D7%95%D7%9C%D7%99%D7%9D", []).append("kb:kol-zchut")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--govil")
    a = ap.parse_args()
    prev = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    urls = cited_urls()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    res = {}
    if a.govil:
        for u, st in json.loads(Path(a.govil).read_text(encoding="utf-8")).items():
            res[u] = {"status": st, "ok": st == 200, "checked": now,
                      "how": "browser (gov.il: page rendered in a same-origin frame; other sites: opened)"}
    client = httpx.Client(headers={"User-Agent": UA}, follow_redirects=True, timeout=25)
    for u in urls:
        if u in res:
            continue
        if prev.get(u, {}).get("how", "").startswith("browser"):
            res[u] = prev[u]
            continue
        if re.match(r"https?://(www\.)?gov\.il/", u):
            res[u] = {"status": None, "ok": None, "checked": now, "how": "gov.il refuses scripts: check in a browser"}
            continue
        try:
            r = client.get(u)
            ok = r.status_code == 200 and not re.search(r"<title>[^<]*(404|not found|לא נמצא)", r.text[:3000], re.I)
            res[u] = {"status": r.status_code, "ok": ok, "checked": now, "how": "HTTP GET"}
        except Exception as e:  # noqa: BLE001
            res[u] = {"status": None, "ok": False, "checked": now, "how": f"HTTP error {type(e).__name__}"}
    for u, v in res.items():
        v["cited_by"] = urls.get(u, [])
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    # shipped with the records: the service cites only addresses confirmed to work
    (ROOT / "mks" / "data" / "rights" / "_links.json").write_text(
        json.dumps({u: bool(v["ok"]) for u, v in res.items()}, indent=1), encoding="utf-8")
    bad = [u for u, v in res.items() if v["ok"] is False]
    pending = [u for u, v in res.items() if v["ok"] is None]
    for u in bad:
        print("BROKEN ", res[u]["status"], u, res[u]["cited_by"])
    print(f"{sum(1 for v in res.values() if v['ok'])} ok, {len(bad)} broken, {len(pending)} gov.il to check in a browser")
    if pending:
        Path(OUT.parent / "GOVIL_TO_CHECK.json").write_text(json.dumps(pending, indent=1), encoding="utf-8")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
