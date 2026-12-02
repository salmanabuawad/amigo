"""Machine-translate the fair knowledge base (question + answer + key fields) with the LOCAL model.

    python deploy/tools/translate_fair_kb.py [--langs en,fr,es,ru,am] [--batch 5]

Reads knowledge/fair-2026-complete/out/all-records.jsonl, writes out/multilingual/records-<lang>.jsonl (appends; already
translated ids are skipped, so the run can resume). Every translated field must contain exactly the same numbers as the
Hebrew field and must not still be mostly Hebrew (amounts, dates, percentages, phone numbers); otherwise that record is retried once and then marked
`numbers_mismatch`. Each row says translation_status = "machine_generated_unreviewed": these are NOT professionally
reviewed translations and are not used for retrieval (Amigo answers from the Hebrew record in the visitor's language).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2] / "knowledge" / "fair-2026-complete" / "out"
NAMES = {"en": "English", "fr": "French", "es": "Spanish", "ru": "Russian", "am": "Amharic"}
FIELDS = ("question", "answer", "eligibility", "documents", "procedure", "amounts")
NUM = re.compile(r"\d+(?:[.,:/]\d+)*")


def nums(t: str) -> list[str]:
    return sorted(n.replace(",", "") for n in NUM.findall(t or ""))


def ask(c: httpx.Client, model: str, lang: str, batch: list[dict]) -> list[dict]:
    items = [{"id": r["id"], **{f"{f}_he": r.get(f) or "" for f in FIELDS}} for r in batch]
    keys = ", ".join(f'"{f}_{lang}"' for f in FIELDS)
    prompt = (f"Translate these Israeli government-service records from Hebrew into {NAMES[lang]} for new immigrants. "
              f"Write the {NAMES[lang]} text (never Hebrew, except official names) in the keys \"id\", {keys}. "
              "Keep every number, amount, percentage, date and phone number exactly as written. Keep official Hebrew "
              "names of bodies and programs, followed by a short translation in parentheses the first time (e.g. "
              "Bituah Leumi (National Insurance)). Do not add or drop information. Empty fields stay empty. "
              "Return only a JSON list of objects with the same keys.\n" + json.dumps(items, ensure_ascii=False))
    r = c.post("/chat/completions", json={"model": model, "temperature": 0, "max_tokens": 6000,
                                          "chat_template_kwargs": {"enable_thinking": False},
                                          "messages": [{"role": "user", "content": prompt}]}).raise_for_status().json()
    text = r["choices"][0]["message"]["content"]
    rows = json.loads(re.search(r"\[.*\]", text, re.S).group(0))
    return [{"id": x.get("id"), **{f: x.get(f"{f}_{lang}", "") for f in FIELDS}} for x in rows]


def hebrew_share(t: str) -> float:
    letters = re.findall(r"[^\W\d_]", t or "")
    return len(re.findall(r"[\u0590-\u05FF]", t or "")) / max(1, len(letters))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--langs", default="en,fr,es,ru,am")
    ap.add_argument("--batch", type=int, default=5)
    ap.add_argument("--llm", default="http://127.0.0.1:8081/v1")
    ap.add_argument("--model", default="gemma-4-e4b")
    a = ap.parse_args()
    recs = [json.loads(l) for l in open(ROOT / "all-records.jsonl", encoding="utf-8") if l.strip()]
    (ROOT / "multilingual").mkdir(exist_ok=True)
    c = httpx.Client(base_url=a.llm, timeout=600)
    for lang in a.langs.split(","):
        path = ROOT / "multilingual" / f"records-{lang}.jsonl"
        done = {json.loads(l)["id"] for l in open(path, encoding="utf-8")} if path.exists() else set()
        todo = [r for r in recs if r["id"] not in done]
        t0 = time.time()
        for i in range(0, len(todo), a.batch):
            batch = todo[i:i + a.batch]
            by = {r["id"]: r for r in batch}
            out: dict[str, dict] = {}
            for attempt in (1, 2):
                try:
                    for t in ask(c, a.model, lang, [by[k] for k in by if k not in out or out[k].get("_bad")]):
                        if t.get("id") not in by:
                            continue
                        bad = [f for f in FIELDS if nums(t.get(f, "")) != nums(by[t["id"]].get(f) or "")
                               or (by[t["id"]].get(f) and hebrew_share(t.get(f, "")) > 0.3)]
                        out[t["id"]] = {**t, "_bad": bad}
                except Exception as e:  # noqa: BLE001 - retry once, then record the failure
                    print(f"  {lang} batch {i}: {type(e).__name__}: {str(e)[:120]}", flush=True)
                if all(k in out and not out[k]["_bad"] for k in by):
                    break
            with open(path, "a", encoding="utf-8") as f:
                for k, r in by.items():
                    t = out.get(k)
                    row = {"id": k, "language": lang, "translation_status": "machine_generated_unreviewed",
                           "source_language": "he", "provider": r["provider"], "url": r["url"]}
                    if t is None:
                        row["translation_status"] = "failed"
                    else:
                        row.update({fld: t.get(fld, "") for fld in FIELDS})
                        if t["_bad"]:
                            row["translation_status"] = "failed_check"
                            row["failed_fields"] = t["_bad"]   # number mismatch or still mostly Hebrew
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(f"{lang} {min(i + a.batch, len(todo))}/{len(todo)} {time.time() - t0:.0f}s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
