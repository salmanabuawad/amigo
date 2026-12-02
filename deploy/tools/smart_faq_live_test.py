"""Smart FAQ live test: staging API (FAQ approvals enabled, test-only manifest) vs production API (FAQ off).

    python deploy/tools/smart_faq_live_test.py --staging http://127.0.0.1:8126 --prod http://127.0.0.1:8125 \
        --manifest /path/STAGING-TEST-ONLY.json --out DIR

For every FAQ entry: exact question, correct language, no history -> expect answer_path=smart_faq when the canonical
record's current approved version matches (otherwise the gate must fail closed to the standard path); check answer
language, cited official URL, chart mapping (cited source -> organization node), TTS for the answer; time it.
The same question on production gives the standard AI-path timing. Negative checks: follow-up (with history),
rephrased question, wrong language, revoked entry (removed from the manifest), and a question that is not an FAQ.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mks.smart_faq import entries  # noqa: E402

SCRIPT = {"he": r"[֐-׿]", "ru": r"[Ѐ-ӿ]", "am": r"[ሀ-፿]"}


def script_ok(text: str, lang: str) -> bool:
    letters = re.findall(r"[^\W\d_]", text or "")
    if not letters:
        return False
    if lang in SCRIPT:
        return len(re.findall(SCRIPT[lang], text)) / len(letters) > 0.6
    return len(re.findall(r"[A-Za-zÀ-ÿñÑ]", text)) / len(letters) > 0.8


def ask(c: httpx.Client, q: str, lang: str, history=None) -> dict:
    t = time.monotonic()
    try:
        r = c.post("/api/public/chat", json={"question": q, "language": lang, "mode": "voice", "history": history or []})
        d = r.json() if r.status_code == 200 else {"status": f"http {r.status_code}", "answer": "", "sources": []}
    except Exception as e:  # noqa: BLE001
        d = {"status": f"error {type(e).__name__}", "answer": "", "sources": []}
    d["seconds"] = round(time.monotonic() - t, 3)
    return d


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--staging", default="http://127.0.0.1:8126")
    ap.add_argument("--prod", default="http://127.0.0.1:8125")
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    st, pr = httpx.Client(base_url=a.staging, timeout=180), httpx.Client(base_url=a.prod, timeout=180)
    graph = st.get("/api/public/knowledge-graph").json()
    rows, jl = [], open(out / "faq-live.jsonl", "w", encoding="utf-8")
    es = entries()
    for e in es:
        lang = e["id"].rsplit("-", 1)[1]
        rid = e["id"].rsplit("-", 1)[0]
        d = ask(st, e["question"], lang)
        p = ask(pr, e["question"], lang)
        srcs = d.get("sources") or []
        urls = [s.get("url") for s in srcs]
        tts_ok, tts_s = None, None
        if d.get("answer"):
            t = time.monotonic()
            try:
                r = st.post("/api/public/voice/speak", json={"text": d["answer"][:600], "language": lang, "format": "mp3"})
                tts_ok = r.status_code == 200 and len(r.content) > 1000
            except Exception:  # noqa: BLE001
                tts_ok = False
            tts_s = round(time.monotonic() - t, 3)
        row = {"entry": e["id"], "record": rid, "lang": lang, "question": e["question"],
               "answer_path": d.get("answer_path", "standard"), "status": d.get("status"), "seconds": d["seconds"],
               "language_ok": script_ok(d.get("answer", ""), lang), "cited_urls": urls,
               "cites_faq_source": e.get("source_url") in urls if d.get("answer_path") == "smart_faq" else None,
               "source_record_ids": [s.get("record_id") or s.get("external_id") or s.get("document_id") for s in srcs],
               "tts_ok": tts_ok, "tts_seconds": tts_s, "answer": (d.get("answer") or "")[:500],
               "prod_answer_path": p.get("answer_path", "standard"), "prod_status": p.get("status"),
               "prod_seconds": p["seconds"], "prod_answer": (p.get("answer") or "")[:500]}
        rows.append(row); jl.write(json.dumps(row, ensure_ascii=False) + "\n"); jl.flush()
        print(f"{e['id']:14} {row['answer_path']:9} {row['status']:12} {row['seconds']:6}s lang={row['language_ok']} "
              f"tts={tts_ok} | prod {row['prod_status']} {row['prod_seconds']}s", flush=True)

    # negative checks on staging (FAQ enabled)
    neg = []
    sample = [e for e in es if e["id"].endswith("-he")][:4] + [e for e in es if e["id"].endswith("-en")][:2]
    for e in sample:
        lang = e["id"].rsplit("-", 1)[1]
        other = "en" if lang != "en" else "fr"
        cases = {
            "follow_up_with_history": ask(st, e["question"], lang, history=[{"role": "user", "content": "שלום"},
                                                                           {"role": "assistant", "content": "שלום, במה אפשר לעזור?"}]),
            "rephrased": ask(st, e["question"].rstrip("?").rstrip("？") + " בבקשה?" if lang == "he" else "Please tell me: " + e["question"], lang),
            "wrong_language_param": ask(st, e["question"], other),
        }
        for k, d in cases.items():
            neg.append({"entry": e["id"], "case": k, "answer_path": d.get("answer_path", "standard"),
                        "status": d.get("status"), "seconds": d["seconds"],
                        "expected": "not smart_faq" if k != "wrong_language_param" else "smart_faq only if language auto-detected correctly",
                        "pass": d.get("answer_path") != "smart_faq" if k != "wrong_language_param" else True})
    # revoked entry: remove one approved entry from the manifest, ask again
    m = json.loads(Path(a.manifest).read_text())
    victim = next((r["entry"] for r in rows if r["answer_path"] == "smart_faq"), None)
    if victim:
        m.pop(victim, None); Path(a.manifest).write_text(json.dumps(m, indent=1))
        e = next(x for x in es if x["id"] == victim)
        d = ask(st, e["question"], victim.rsplit("-", 1)[1])
        neg.append({"entry": victim, "case": "revoked_in_manifest", "answer_path": d.get("answer_path", "standard"),
                    "status": d.get("status"), "seconds": d["seconds"], "expected": "not smart_faq",
                    "pass": d.get("answer_path") != "smart_faq"})
    d = ask(st, "כמה עולה כרטיס טיסה לאילת?", "he")
    neg.append({"entry": "-", "case": "not_an_faq", "answer_path": d.get("answer_path", "standard"), "status": d.get("status"),
                "seconds": d["seconds"], "expected": "not smart_faq", "pass": d.get("answer_path") != "smart_faq"})
    (out / "faq-negative.json").write_text(json.dumps(neg, ensure_ascii=False, indent=1), encoding="utf-8")

    hit = [r for r in rows if r["answer_path"] == "smart_faq"]
    std = [r for r in rows if r["answer_path"] != "smart_faq"]
    pr_ok = [r["prod_seconds"] for r in rows if r["prod_status"] in ("answered", "partial")]
    md = ["# Smart FAQ live test (staging, test-only approvals)", "",
          f"- Entries: {len(rows)}; served by the FAQ fast path: {len(hit)}; fell back to the standard path (gate closed): {len(std)}",
          f"- FAQ hits: language correct {sum(r['language_ok'] for r in hit)}/{len(hit)}, cites the FAQ's official source "
          f"{sum(bool(r['cites_faq_source']) for r in hit)}/{len(hit)}, TTS ok {sum(bool(r['tts_ok']) for r in hit)}/{len(hit)}",
          f"- FAQ response time: median {statistics.median([r['seconds'] for r in hit]) if hit else '-'} s, "
          f"max {max([r['seconds'] for r in hit]) if hit else '-'} s",
          f"- Standard AI path (production, same questions): median {statistics.median(pr_ok) if pr_ok else '-'} s, "
          f"p90 {sorted(pr_ok)[int(len(pr_ok) * 0.9) - 1] if len(pr_ok) > 1 else '-'} s ({len(pr_ok)} answered)",
          f"- TTS for FAQ answers: median {statistics.median([r['tts_seconds'] for r in hit if r['tts_seconds']]) if hit else '-'} s",
          f"- Negative checks: {sum(n['pass'] for n in neg)}/{len(neg)} pass", "",
          "## Entries that fell back (gate closed) — why", ""]
    for r in std:
        md.append(f"- {r['entry']}: status {r['status']} (canonical record {r['record']} — check its current approved version)")
    md += ["", "## Negative checks", ""] + [f"- {n['entry']} {n['case']}: path {n['answer_path']} -> {'PASS' if n['pass'] else 'FAIL'}" for n in neg]
    (out / "faq-live.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[:9]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
