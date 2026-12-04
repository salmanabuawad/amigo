"""Structured extraction: fill a record's empty fields (eligibility, amounts, procedure, documents, deadlines) from the
record's OWN text, with the local model, keeping only values found word for word in that text. Nothing is invented and
the source records are not changed: the values go to knowledge/fair-2026/structured-fields.jsonl (an overlay, marked
derived and pending review) that mks.rights_engine merges into empty fields only.

    python deploy/tools/extract_fields.py [--model gemma4:e4b] [--only FAIR-032,FAIR-033] [--limit N]

Re-running keeps earlier results for records whose text has not changed (content hash).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mks import rights_engine as R  # noqa: E402

OUT = ROOT / "knowledge/fair-2026/structured-fields.jsonl"
TARGET = ("eligibility", "amounts", "procedure", "documents", "deadlines")
PROMPT = """From the Hebrew record below, copy the sentences or phrases that state each of these, EXACTLY as written
(same words, no rewording, no translation). Use null when the record does not state it.
- eligibility: who the right or service applies to (conditions)
- amounts: sums, percentages, sizes, durations of a benefit
- procedure: how to apply or what to do
- documents: required documents
- deadlines: dates or time limits for applying
Reply with JSON only: {{"eligibility": ..., "amounts": ..., "procedure": ..., "documents": ..., "deadlines": ...}}

Record:
{text}"""


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[\"״'׳`]", "", s or "")).strip()


def source_text(raw: dict) -> str:
    return "\n".join(str(raw.get(k) or "") for k in ("answer", "text", "limitations", "supporting_evidence"))


_NOTE_TO_ASSISTANT = re.compile(r"^(?:אין ל|לא ל|אל ת)\S+")     # "don't ask for a diagnosis": not for residents
_NEEDS_FIGURE = {"amounts", "deadlines"}


def verbatim(value, source: str, field: str = "") -> str | None:
    """The value when every part of it is a word-for-word span of the source (quotes ignored), else None. Parts that
    are notes to the assistant are left out; amounts and deadlines must contain a figure or a date."""
    if value is None:
        return None
    parts = value if isinstance(value, list) else [value]
    parts = [q.strip().rstrip(".;") for p in parts for q in re.split(r";\s*", str(p)) if q.strip()]
    parts = [p for p in parts if not _NOTE_TO_ASSISTANT.match(p)]
    if field in _NEEDS_FIGURE:
        parts = [p for p in parts if re.search(r"\d", p)]
    if not parts:
        return None
    src = norm(source)
    if all(len(norm(p)) >= 6 and norm(p) in src for p in parts):
        return "; ".join(parts)
    return None


def ask(model: str, text: str) -> dict:
    import urllib.request
    body = json.dumps({"model": model, "stream": False, "format": "json", "keep_alive": "24h", "think": False,
                       "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 600},
                       "messages": [{"role": "user", "content": PROMPT.format(text=text)}]}).encode()
    req = urllib.request.Request("http://127.0.0.1:11434/api/chat", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(json.loads(r.read())["message"]["content"] or "{}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gemma4:e4b")
    ap.add_argument("--only", default="")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    raw = {}
    for f in ("amigo-municipal.jsonl", "amigo-national.jsonl"):
        for line in open(ROOT / "knowledge/fair-2026" / f, encoding="utf-8"):
            r = json.loads(line)
            raw[r["id"]] = r
    recs = R.load(overlay=False)
    old = {}
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            o = json.loads(line)
            old[o["id"]] = o
    only = set(filter(None, a.only.split(",")))
    todo = [i for i in recs if (not only or i in only) and any(not getattr(recs[i], f) for f in TARGET)]
    if a.limit:
        todo = todo[:a.limit]
    out = dict(old)
    stats = {"records": 0, "filled": 0, "rejected_not_verbatim": 0, "kept": 0}
    t0 = time.perf_counter()
    for n, rid in enumerate(todo, 1):
        src = source_text(raw[rid])
        h = hashlib.sha256(src.encode()).hexdigest()
        if rid in old and old[rid].get("source_hash") == h:
            stats["kept"] += 1
            continue
        try:
            got = ask(a.model, src)
        except Exception as e:  # noqa: BLE001
            print(rid, "error", e, flush=True)
            continue
        fields, rejected = {}, {}
        for f in TARGET:
            if getattr(recs[rid], f):
                continue                                   # the record has it: never overridden
            v = got.get(f)
            ok = verbatim(v, src, f)
            if ok:
                fields[f] = ok
            elif v:
                rejected[f] = str(v)[:200]
        stats["records"] += 1
        stats["filled"] += len(fields)
        stats["rejected_not_verbatim"] += len(rejected)
        out[rid] = {"id": rid, "fields": fields, "rejected_not_verbatim": rejected, "source_hash": h,
                    "method": f"verbatim extraction from the record's own text by {a.model}",
                    "extracted_on": date.today().isoformat(), "review_status": "pending"}
        print(f"[{n}/{len(todo)}] {rid} filled {sorted(fields)} rejected {sorted(rejected)}", flush=True)
    OUT.write_text("".join(json.dumps(out[k], ensure_ascii=False) + "\n" for k in sorted(out)), encoding="utf-8")
    print(json.dumps(stats), f"{time.perf_counter() - t0:.0f}s ->", OUT)


if __name__ == "__main__":
    main()
