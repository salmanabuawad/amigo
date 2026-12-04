"""Benchmark the current answer engine (mks/conversation.py) against the layered engine (mks/engine) on the same
knowledge base (the 375 fair-2026 records), the same test cases (tests/eval/acceptance_cases.py) and the same hardware.

    # retrieval only (no language model): hit@1 / hit@3 / MRR against the cases' gold records, latency
    python deploy/tools/benchmark_engines.py --workdir /tmp/amigo-bench retrieval
    # end to end with the local model (Ollama): status, first text, total time, LLM calls, prompt size, answer text
    python deploy/tools/benchmark_engines.py --workdir /tmp/amigo-bench answers --model gemma4:e4b [--limit 60]

The benchmark runs on its own throw-away database (pgserver under --workdir, or --db URL): it never touches the
node's knowledge base. The embedder is the node's configured one (MKS_EMBEDDING_MODEL ...; "hash" is only a smoke
test). Results: <out>/<run>/results.jsonl and summary.md. Answer accuracy is NOT judged here: reviewers compare the
answers with release_qa/acceptance-review.csv; this tool reports only what it can measure.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

SOURCES = {"municipal": "Benchmark fair-2026 municipal", "national": "Benchmark fair-2026 national"}


def setup_db(a) -> str:
    if a.db:
        url = a.db
    else:
        import pgserver
        pg = pgserver.get_server(str(Path(a.workdir) / "pg"), cleanup_mode=None)
        try:
            pg.psql("CREATE DATABASE amigo_bench;")
        except Exception:  # noqa: BLE001 - exists from an earlier run
            pass
        url = pg.get_uri("amigo_bench")
    url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    os.environ["MKS_DATABASE_URL"] = url
    os.environ.setdefault("MKS_STORAGE_DIR", str(Path(a.workdir) / "storage"))
    os.environ.setdefault("MKS_JWT_SECRET", "benchmark-only-secret-benchmark-only-42")
    if "MKS_ENCRYPTION_KEY" not in os.environ:
        from cryptography.fernet import Fernet
        os.environ["MKS_ENCRYPTION_KEY"] = Fernet.generate_key().decode()
    os.environ.setdefault("MKS_ANSWER_CACHE", "false")
    return url


def load_current_engine() -> None:
    """The fair-2026 records as two record-file sources of the current engine, live at once (benchmark only)."""
    from fastapi.testclient import TestClient

    from mks import worker
    from mks.api.app import create_app
    from mks.cli import bootstrap
    from mks.models import Role
    from mks.security.auth import Principal, current_user
    bootstrap(None)
    app = create_app()
    app.dependency_overrides[current_user] = lambda: Principal("user", 0, "benchmark", role=Role.admin)
    c = TestClient(app)
    have = {s["name"]: s for s in c.get("/api/admin/sources").json()}
    for kind, name in SOURCES.items():
        path = ROOT / f"knowledge/fair-2026/amigo-{kind}.jsonl"
        if name in have:
            continue
        sid = c.post("/api/admin/sources", json={
            "name": name, "type": "files", "collection": "public",
            "jurisdiction": "municipal:netanya" if kind == "municipal" else "national",
            "authority_level": 4 if kind == "municipal" else 3, "languages": ["he"], "approval_policy": "none",
            "enabled": True, "config": {"rows_as_records": True, "rules_extraction": "off"}}).raise_for_status().json()["id"]
        c.post(f"/api/admin/sources/{sid}/files",
               files=[("files", (path.name, path.read_bytes(), "application/json"))]).raise_for_status()
    n = worker.drain()
    print(f"current engine: {n} jobs processed")


def record_ids(db, hits) -> list[str]:
    from sqlalchemy import select

    from mks.models import Document
    ids = {h.document_id for h in hits}
    ext = dict(db.execute(select(Document.id, Document.external_id).where(Document.id.in_(ids))).all()) if ids else {}
    out = []
    for h in hits:
        rid = (ext.get(h.document_id) or "").removeprefix("record:")
        if rid and rid not in out:
            out.append(rid)
    return out


def metrics(got: list[str], gold: list[str]) -> dict:
    if not gold:
        return {}
    ranks = [got.index(g) + 1 for g in gold if g in got]
    best = min(ranks) if ranks else None
    return {"hit1": best == 1, "hit3": bool(best and best <= 3), "rr": 1 / best if best else 0.0}


def rss_mb() -> float:
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) / 1024
    return 0.0


def gpu() -> dict:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total,utilization.gpu",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5).stdout
        used, total, util = [x.strip() for x in out.splitlines()[0].split(",")]
        return {"gpu_mem_mb": int(used), "gpu_mem_total_mb": int(total), "gpu_util_pct": int(util)}
    except Exception:  # noqa: BLE001
        return {}


def cases(a) -> list[dict]:
    from tests.eval.acceptance_cases import expand
    rows = list(expand())
    if a.languages:
        rows = [r for r in rows if r["language"] in a.languages.split(",")]
    if a.types:
        rows = [r for r in rows if r["type"] in a.types.split(",")]
    return rows[:a.limit] if a.limit else rows


def run_retrieval(a, out: Path) -> list[dict]:
    from mks.ai.glossary import hebrew_terms
    from mks.db import SessionLocal
    from mks.engine import service
    from mks.engine.retrieval import HybridRetriever
    from mks.retrieval import retrieve
    eng = service.build()
    variants = {
        "layers": eng.retriever,
        "layers_nofilter": HybridRetriever(eng.retriever.vector_pipeline.get_component("vector").document_store,
                                           eng.retriever.keyword.dsn, top_k=3, domain_filter=False),
        "layers_vector_only": HybridRetriever(eng.retriever.vector_pipeline.get_component("vector").document_store,
                                              eng.retriever.keyword.dsn, top_k=3, use_keywords=False),
    }
    store, dsn = eng.retriever.vector_pipeline.get_component("vector").document_store, eng.retriever.keyword.dsn
    variants["layers_vector_nofilter"] = HybridRetriever(store, dsn, top_k=3, use_keywords=False, domain_filter=False)
    for w in (0.1, 0.2, 0.3):
        variants[f"layers_kw{int(w * 100)}"] = HybridRetriever(store, dsn, top_k=3, keyword_weight=w)
    rows = []
    db = SessionLocal()
    for c in cases(a):
        q = c["question"]
        prev = c["history"][-1]["content"] if c["history"] else ""
        search = f"{prev} {q}".strip()
        row = {k: c[k] for k in ("case_id", "type", "domain", "language", "gold_records")}
        # current engine without its translation call (that needs the model): question + glossary, as it searches
        t = time.perf_counter()
        hits = retrieve(db, f"{search} {hebrew_terms(search)}".strip(), collections=["public"], k=5, language=c["language"])
        got = record_ids(db, hits)
        row["current"] = {"records": got[:5], "ms": (time.perf_counter() - t) * 1000, **metrics(got[:3], c["gold_records"])}
        for name, r in variants.items():
            t = time.perf_counter()
            res = r.run(q, c["language"], f"{search} {hebrew_terms(search)}".strip())
            got = [d.meta["record_id"] for d in res.documents]
            row[name] = {"records": got, "ms": (time.perf_counter() - t) * 1000, "domains": res.domains,
                         "filtered": res.filtered, "best_score": round(res.best_score, 3),
                         **metrics(got, c["gold_records"])}
        rows.append(row)
    db.close()
    return rows


def run_answers(a, out: Path) -> list[dict]:
    from mks.ai import local as local_ai
    from mks.conversation import chat_events
    from mks.db import SessionLocal
    from mks.engine import service
    from mks.engine.answer import Trace
    eng = service.build()
    eng.cfg.model = a.model
    eng.warm_up()
    llm = local_ai.get_llm()
    calls = {"n": 0}
    orig = llm.chat

    def counted(*args, **kw):
        calls["n"] += 1
        return orig(*args, **kw)
    llm.chat = counted
    rows = []
    db = SessionLocal()
    for c in cases(a):
        row = {k: c[k] for k in ("case_id", "type", "domain", "language", "question", "gold_records", "expected_behavior")}
        for name in a.engines.split(","):
            calls["n"] = 0
            trace = Trace()
            t = time.perf_counter()
            first = None
            evs = []
            gen = (chat_events(db, c["question"], language=c["language"], history=c["history"], collections=["public"],
                               caller="benchmark", mode="chat", language_locked=True) if name == "current" else
                   eng.events(db, c["question"], language=c["language"], history=c["history"],
                              language_locked=True, trace=trace))
            try:
                for ev in gen:
                    if ev["type"] == "delta" and first is None:
                        first = (time.perf_counter() - t) * 1000
                    evs.append(ev)
            except Exception as e:  # noqa: BLE001 - recorded, the run goes on
                evs.append({"type": "done", "status": f"error:{type(e).__name__}", "answer": str(e)[:200]})
                db.rollback()
            done = evs[-1] if evs and evs[-1]["type"] == "done" else {}
            srcs = [s for ev in evs if ev["type"] == "sources" and ev.get("verified") for s in ev["sources"]]
            row[name] = {"status": done.get("status"), "answer": done.get("answer"),
                         "first_text_ms": first, "total_ms": (time.perf_counter() - t) * 1000,
                         "llm_calls": calls["n"] if name == "current" else int(bool(trace.prompt_chars)),
                         "layer": trace.layer or None, "prompt_chars": trace.prompt_chars or None,
                         "timings": {k: round(v, 1) for k, v in trace.timings.items() if isinstance(v, (int, float))},
                         "sources": [s.get("record_id") for s in srcs], "dropped": trace.dropped,
                         **metrics([s.get("record_id") for s in srcs], c["gold_records"])}
        row["resources"] = {"rss_mb": round(rss_mb()), **gpu()}
        rows.append(row)
        print(row["case_id"], {n: (row[n]["status"], round(row[n]["total_ms"])) for n in a.engines.split(",")}, flush=True)
    db.close()
    return rows


def pct(xs, p):
    xs = sorted(x for x in xs if x is not None)
    return xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))] if xs else None


def summarize(rows: list[dict], names: list[str], kind: str) -> str:
    lines = [f"# Engine benchmark ({kind}), {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC", "",
             f"Cases: {len(rows)}. Embedder: {os.environ.get('MKS_EMBEDDING_MODEL', '?')}. "
             "Answer accuracy is not judged here (reviewers: release_qa/acceptance-review.csv).", ""]
    if kind == "retrieval":
        lines += ["| engine | hit@1 | hit@3 | MRR | p50 ms | p95 ms |", "|---|---|---|---|---|---|"]
        for n in names:
            g = [r[n] for r in rows if r["gold_records"]]
            lines.append(f"| {n} | {sum(x['hit1'] for x in g)/len(g):.1%} | {sum(x['hit3'] for x in g)/len(g):.1%} | "
                         f"{statistics.mean(x['rr'] for x in g):.3f} | {pct([r[n]['ms'] for r in rows], 50):.0f} | "
                         f"{pct([r[n]['ms'] for r in rows], 95):.0f} |")
        lines += ["", "hit@3 by language:", "", "| engine | " + " | ".join(sorted({r['language'] for r in rows})) + " |",
                  "|---|" + "---|" * len({r['language'] for r in rows})]
        for n in names:
            by = defaultdict(list)
            for r in rows:
                if r["gold_records"]:
                    by[r["language"]].append(r[n]["hit3"])
            lines.append(f"| {n} | " + " | ".join(f"{sum(v)/len(v):.0%}" for _, v in sorted(by.items())) + " |")
    else:
        lines += ["| engine | statuses | first text p50 / p95 ms | total p50 / p95 ms | LLM calls (mean) | sources hit@3 |",
                  "|---|---|---|---|---|---|"]
        for n in names:
            st = defaultdict(int)
            for r in rows:
                st[r[n]["status"]] += 1
            g = [r[n] for r in rows if r["gold_records"] and "hit3" in r[n]]
            lines.append(f"| {n} | {dict(st)} | {pct([r[n]['first_text_ms'] for r in rows], 50)} / "
                         f"{pct([r[n]['first_text_ms'] for r in rows], 95)} | {pct([r[n]['total_ms'] for r in rows], 50):.0f} / "
                         f"{pct([r[n]['total_ms'] for r in rows], 95):.0f} | "
                         f"{statistics.mean(r[n]['llm_calls'] for r in rows):.2f} | "
                         f"{(sum(x['hit3'] for x in g)/len(g)) if g else 0:.1%} |")
        beh = defaultdict(lambda: defaultdict(int))
        for r in rows:
            for n in names:
                beh[n][(r["expected_behavior"], r[n]["status"])] += 1
        lines += ["", "Expected behaviour -> status:", ""]
        for n in names:
            lines.append(f"- {n}: " + ", ".join(f"{e}->{s}: {k}" for (e, s), k in sorted(beh[n].items(), key=str)))
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["retrieval", "answers"])
    ap.add_argument("--workdir", default="/tmp/amigo-bench")
    ap.add_argument("--db")
    ap.add_argument("--out", default=str(ROOT / "release_qa/benchmark"))
    ap.add_argument("--model", default="gemma4:e4b")
    ap.add_argument("--engines", default="current,layers")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--languages")
    ap.add_argument("--types")
    a = ap.parse_args()
    Path(a.workdir).mkdir(parents=True, exist_ok=True)
    if a.kind == "answers":   # the current engine talks to the same Ollama through its OpenAI-compatible API
        os.environ.setdefault("MKS_LLM_BASE_URL", "http://127.0.0.1:11434/v1")
        os.environ.setdefault("MKS_LLM_HEALTH_URL", "http://127.0.0.1:11434/")
        os.environ.setdefault("MKS_LLM_MODEL", a.model)
        os.environ.setdefault("MKS_LLM_REASONING_EFFORT", "none")   # else Gemma 4 answers the current engine with ""
        os.environ.setdefault("MKS_RAG_MODEL", a.model)
    setup_db(a)
    load_current_engine()
    run = Path(a.out) / f"{datetime.now(timezone.utc):%Y%m%d-%H%M}-{a.kind}"
    run.mkdir(parents=True, exist_ok=True)
    if a.kind == "retrieval":
        rows = run_retrieval(a, run)
        names = ["current", "layers", "layers_nofilter", "layers_vector_only", "layers_vector_nofilter",
                 "layers_kw10", "layers_kw20", "layers_kw30"]
    else:
        rows = run_answers(a, run)
        names = a.engines.split(",")
    (run / "results.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    md = summarize(rows, names, a.kind)
    (run / "summary.md").write_text(md, encoding="utf-8")
    print(md)
    print("written to", run)


if __name__ == "__main__":
    main()
