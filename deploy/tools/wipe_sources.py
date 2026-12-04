"""Remove EVERY knowledge source through the admin API, so the knowledge base can be rebuilt from scratch.

    python deploy/tools/wipe_sources.py --url http://127.0.0.1:8125            # lists, then asks you to type REMOVE
    python deploy/tools/wipe_sources.py --url http://127.0.0.1:8125 --yes      # removes without asking

The admin password is prompted (or read from MKS_ADMIN_PASSWORD). Removal is the portal's own "remove": the source's
index entries and embeddings are deleted, cached answers citing it are invalidated, its queued syncs cancelled and
dependent rules sent to revalidation. Documents, versions and the audit trail are archived, not deleted.
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys

import httpx


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8125")
    ap.add_argument("--user", default="admin")
    ap.add_argument("--yes", action="store_true", help="actually remove (default is a dry run)")
    a = ap.parse_args()
    password = os.environ.get("MKS_ADMIN_PASSWORD") or getpass.getpass(f"{a.user} password: ")
    c = httpx.Client(base_url=a.url, timeout=300)
    tok = c.post("/api/auth/login", json={"username": a.user, "password": password}).raise_for_status().json()["token"]
    c.headers["Authorization"] = f"Bearer {tok}"
    sources = c.get("/api/admin/sources").raise_for_status().json()
    if not sources:
        print("no active sources: nothing to remove")
        return
    for s in sources:
        print(f"#{s['id']:<5} {s['type']:<18} {s['name']}")
    if not a.yes:
        if not sys.stdin.isatty():
            print(f"\ndry run: {len(sources)} sources would be removed; rerun with --yes")
            return
        if input(f"\nType REMOVE to remove these {len(sources)} sources: ").strip() != "REMOVE":
            print("cancelled, nothing removed")
            return
    totals: dict[str, int] = {}
    failed = 0
    for s in sources:
        r = c.delete(f"/api/admin/sources/{s['id']}")
        if r.status_code >= 400:
            failed += 1
            print(f"FAILED   #{s['id']} {s['name']}: {r.status_code} {r.text[:200]}", file=sys.stderr)
            continue
        for k, v in r.json().items():
            if isinstance(v, int) and not isinstance(v, bool):
                totals[k] = totals.get(k, 0) + v
        print(f"removed  #{s['id']} {s['name']}")
    left = c.get("/api/admin/sources").raise_for_status().json()
    print(f"\nremoved {len(sources) - failed} of {len(sources)}; {totals}; active sources left: {len(left)}")
    sys.exit(1 if failed or left else 0)


if __name__ == "__main__":
    main()
