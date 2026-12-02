"""Amigo answer evaluation: 100 realistic olim questions in the six languages, against the running service.

    python tests/eval/run_eval.py [--langs he,en,fr,es,ru,am] [--ids 1-12] [--out tests/eval/results]

questions.tsv holds the questions in English and Hebrew (written by hand); French, Spanish, Russian and Amharic are
machine-translated once by the local model and cached in the same file. For each answer the run records the outcome
(answered / missing information / live lookup of an official page), the language of the answer, the latency, the
sources, and - where the question has expected facts (e.g. 81|100 for the arnona discount) - which facts the answer
states, so the same facts can be compared across languages.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import statistics
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

HERE = Path(__file__).parent
TSV = HERE / "questions.tsv"
LANGS = ["he", "en", "fr", "es", "ru", "am"]
NAMES = {"fr": "French", "es": "Spanish", "ru": "Russian", "am": "Amharic"}
SCRIPT = {"he": r"[֐-׿]", "ru": r"[Ѐ-ӿ]", "am": r"[ሀ-፿]"}
from mks.conversation import _REFUSAL as REFUSAL  # noqa: E402  (the service's own refusal patterns)
_OLD_REFUSAL = re.compile(r"אין לי (את ה)?מידע|אין בידי|don.t have (specific |verified )?(information|details)|"
                     r"do not have (specific |verified )?(information|details)|je n.ai pas d.information|"
                     r"no tengo (información|informaci)|нет (точной |проверенной )?информации|не располагаю|መረጃ የለኝም", re.I)


def load() -> list[dict]:
    with TSV.open(encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def save(rows: list[dict]) -> None:
    cols = ["id", "topic", "expect", "en", "he", "fr", "es", "ru", "am"]
    with TSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def translate(rows: list[dict], llm: str, model: str) -> None:
    """Fill missing fr/es/ru/am columns with the local model (batches of 10, JSON list out)."""
    c = httpx.Client(timeout=180)
    for lang, name in NAMES.items():
        todo = [r for r in rows if not (r.get(lang) or "").strip()]
        for i in range(0, len(todo), 10):
            batch = todo[i:i + 10]
            prompt = (f"Translate each question into natural {name}, as a new immigrant in Netanya would ask it. Keep "
                      f"Israeli terms as residents say them (arnona, ulpan, kupat holim, oleh/olim) in {name} script. "
                      f"Return only a JSON list of {len(batch)} strings, same order.\n"
                      + json.dumps([r["en"] for r in batch], ensure_ascii=False))
            r = c.post(f"{llm}/chat/completions", json={
                "model": model, "temperature": 0, "max_tokens": 1500,
                "chat_template_kwargs": {"enable_thinking": False},
                "messages": [{"role": "user", "content": prompt}]}).raise_for_status().json()
            text = r["choices"][0]["message"]["content"]
            out = json.loads(re.search(r"\[.*\]", text, re.S).group(0))
            for row, t in zip(batch, out):
                row[lang] = " ".join(str(t).split())
            save(rows)
            print(f"  translated {lang} {i + len(batch)}/{len(todo)}", flush=True)


def ask(c: httpx.Client, q: str, lang: str) -> dict:
    t = time.monotonic()
    r = c.post("/api/public/chat", json={"question": q, "language": lang, "mode": "voice"},
               headers={"X-Real-IP": f"10.{random.randint(1, 250)}.{random.randint(1, 250)}.{random.randint(1, 250)}"})
    d = r.json() if r.status_code == 200 else {"status": f"http {r.status_code}", "answer": None, "sources": []}
    d["seconds"] = round(time.monotonic() - t, 2)
    return d


def right_script(answer: str, lang: str) -> bool:
    letters = re.findall(r"\w", answer)
    if not letters:
        return False
    if lang in SCRIPT:
        return len(re.findall(SCRIPT[lang], answer)) / len(letters) > 0.6
    return len(re.findall(r"[A-Za-zÀ-ÿ]", answer)) / len(letters) > 0.8


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8125")
    ap.add_argument("--llm", default="http://127.0.0.1:8081/v1")
    ap.add_argument("--model", default="gemma-4-e4b")
    ap.add_argument("--langs", default=",".join(LANGS))
    ap.add_argument("--ids", default="")
    ap.add_argument("--out", default=str(HERE / "results"))
    ap.add_argument("--resume", default="", help="an interrupted run's .jsonl: skip its answers and append to it")
    a = ap.parse_args()
    rows = load()
    translate(rows, a.llm, a.model)
    if a.ids:
        lo, _, hi = a.ids.partition("-")
        rows = [r for r in rows if int(lo) <= int(r["id"]) <= int(hi or lo)]
    langs = a.langs.split(",")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    results = []
    if a.resume:
        prev = Path(a.resume)
        stamp = prev.stem.removeprefix("eval-")
        results = [json.loads(line) for line in prev.open(encoding="utf-8") if line.strip()]
        jl = prev.open("a", encoding="utf-8")
    else:
        stamp = time.strftime("%Y%m%d-%H%M")
        jl = (out / f"eval-{stamp}.jsonl").open("w", encoding="utf-8")
    done = {(r["id"], r["lang"]) for r in results}
    c = httpx.Client(base_url=a.url, timeout=120)
    for row in rows:
        for lang in langs:
            q = row.get(lang) or ""
            if not q or (int(row["id"]), lang) in done:
                continue
            d = ask(c, q, lang)
            ans = d.get("answer") or ""
            expect = [e for e in (row.get("expect") or "").split("|") if e]
            res = {"id": int(row["id"]), "topic": row["topic"], "lang": lang, "question": q, "answer": ans,
                   "status": d.get("status"), "outcome": d.get("outcome"),
                   "live_lookup": d.get("live_lookup", False), "seconds": d["seconds"],
                   "refusal": bool(REFUSAL.search(ans)), "right_language": right_script(ans, lang) if ans else False,
                   "facts": [e for e in expect if e in ans], "expected": expect,
                   "sources": [s.get("url") for s in d.get("sources", [])][:4]}
            results.append(res)
            jl.write(json.dumps(res, ensure_ascii=False) + "\n")
            jl.flush()
            flag = "MISSING" if (res["refusal"] or not ans) else ("LIVE" if res["live_lookup"] else "ok")
            print(f"[{row['id']:>3} {lang}] {d['seconds']:>5}s {flag:7} {ans[:110]}", flush=True)
    jl.close()
    (out / f"eval-{stamp}.md").write_text(summary(results, langs), encoding="utf-8")
    print(summary(results, langs))


def summary(results: list[dict], langs: list[str]) -> str:
    lines = ["| Language | Questions | Answered | Missing info | Live lookup | Right language | Median s | p90 s |",
             "|---|---|---|---|---|---|---|---|"]
    for lang in langs + ["all"]:
        rs = [r for r in results if lang == "all" or r["lang"] == lang]
        if not rs:
            continue
        secs = sorted(r["seconds"] for r in rs)
        missing = sum(1 for r in rs if r["refusal"] or not r["answer"])
        lines.append(f"| {lang} | {len(rs)} | {len(rs) - missing} | {missing} | {sum(r['live_lookup'] for r in rs)} | "
                     f"{sum(r['right_language'] for r in rs)} | {statistics.median(secs):.1f} | "
                     f"{secs[int(len(secs) * 0.9) - 1 if len(secs) > 1 else 0]:.1f} |")
    # fact consistency: questions with expected facts, per language
    fact_ids = sorted({r["id"] for r in results if r["expected"]})
    if fact_ids:
        lines += ["", "Expected facts stated (consistency across languages):", "",
                  "| Q | " + " | ".join(langs) + " |", "|---|" + "---|" * len(langs)]
        for i in fact_ids:
            cells = []
            for lang in langs:
                r = next((x for x in results if x["id"] == i and x["lang"] == lang), None)
                cells.append("—" if not r else ("✓ " + ",".join(r["facts"]) if r["facts"] else "✗"))
            lines.append(f"| {i} | " + " | ".join(cells) + " |")
    by_topic: dict[str, list] = {}
    for r in results:
        by_topic.setdefault(r["topic"], []).append(r)
    lines += ["", "| Topic | Answers | Missing info |", "|---|---|---|"]
    for t, rs in by_topic.items():
        lines.append(f"| {t} | {len(rs)} | {sum(1 for r in rs if r['refusal'] or not r['answer'])} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
