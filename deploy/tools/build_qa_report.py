"""Assemble AMIGO_PRODUCTION_QA_REPORT's data files from what actually exists — the structured records and their
verification, the official snapshots and link checks, and the latest production QA run (deploy/tools/qa_run.py).

    python deploy/tools/build_qa_report.py <qa latest.json> <out folder>

Writes KNOWLEDGE_BASE_AUDIT.csv, OFFICIAL_SOURCES.csv, SOURCE_CONFLICTS.csv, QA_TEST_CASES.json, QA_RESULTS.json,
QA_RESULTS.csv, PERFORMANCE_REPORT.json and FAILED_TESTS.md. The narrative files (summary, root causes, changelog,
validation, go/no-go) are written by hand from these numbers.
"""
from __future__ import annotations

import csv
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deploy" / "tools"))
from qa_run import load_cases  # noqa: E402
from verify_records import load as load_records  # noqa: E402

FIELDS = ["description_he", "documents_he", "procedure_he", "authority_he", "info_url", "apply_url", "contact_he",
          "source_version"]


def pct(xs: list[float], p: float) -> float | None:
    if not xs:
        return None
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, max(0, int(round(p / 100 * len(xs))) - 1))], 1)


def main() -> None:
    qa_path, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    recs = load_records()
    ver = json.loads((ROOT / "knowledge" / "official" / "VERIFICATION.json").read_text(encoding="utf-8"))
    links = {}
    lp = ROOT / "knowledge" / "official" / "LINKS.json"
    if lp.exists():
        links = json.loads(lp.read_text(encoding="utf-8"))

    # KNOWLEDGE_BASE_AUDIT.csv: one row per structured right
    with (out / "KNOWLEDGE_BASE_AUDIT.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["right_id", "domain", "name_he", "geography", "source_authority", "verification_status",
                    "checker_ok", "checker_problems", "variants", "has_eligibility", "has_benefit", "has_duration",
                    "has_documents", "has_procedure", "has_apply_url", "has_info_url", "has_contact", "conflicts",
                    "unresolved_conflicts", "evidence_quotes", "missing_fields", "last_verified"])
        for r in recs:
            v = r.get("variants") or []
            missing = [k for k in FIELDS if not r.get(k)]
            for k in ("eligibility_he", "benefit_he", "duration_he"):
                if not any(x.get(k) for x in v):
                    missing.append(k)
            vr = ver.get(r["id"], {})
            w.writerow([r["id"], r.get("domain"), r.get("name_he"), r.get("geography"), r.get("source_authority"),
                        r.get("verification_status"), vr.get("ok"), "; ".join(vr.get("problems") or []), len(v),
                        any(x.get("eligibility_he") for x in v), any(x.get("benefit_he") for x in v),
                        any(x.get("duration_he") for x in v), bool(r.get("documents_he")),
                        bool(r.get("procedure_he")), bool(r.get("apply_url")), bool(r.get("info_url")),
                        bool(r.get("contact_he")), len(r.get("conflicts") or []),
                        sum(1 for c in r.get("conflicts") or [] if not c.get("resolved")),
                        len(r.get("evidence") or []), "; ".join(missing), r.get("last_verified")])

    # OFFICIAL_SOURCES.csv: every snapshot + every cited address with its check
    with (out / "OFFICIAL_SOURCES.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["slug", "title", "url", "fetched", "publisher", "cited_by_records", "link_status", "link_ok",
                    "link_check"])
        cited: dict[str, list[str]] = {}
        for r in recs:
            for e in r.get("evidence") or []:
                cited.setdefault(e.get("snapshot"), []).append(r["id"])
        for d in (ROOT / "knowledge" / "official", ROOT / "knowledge" / "gov-il-olim-rights-guide"):
            for p in sorted(d.glob("*.txt")):
                lines = p.read_text(encoding="utf-8").split("\n")
                slug = p.stem if d.name == "official" else f"govil-{p.stem}"
                url = lines[1].strip()
                pub = ("Netanya municipality" if "netanya" in url or "olim2netanya" in url else
                       "gov.il (Ministry of Aliyah and Integration)" if "gov.il" in url and "btl" not in url else
                       "National Insurance Institute" if "btl.gov.il" in url else
                       "Kol Zchut" if "kolzchut" in url else "IDF" if "idf.il" in url else url.split("/")[2])
                lk = links.get(url, {})
                w.writerow([slug, lines[0].strip(), url, lines[2].replace("fetched: ", "").strip() if
                            lines[2].startswith("fetched") else "", pub, " ".join(sorted(set(cited.get(slug, [])))),
                            lk.get("status"), lk.get("ok"), lk.get("how")])
        snap_urls = set()
        for u, lk in links.items():
            if u not in snap_urls:
                pass
        w.writerow([])
        w.writerow(["# cited addresses (records' info/apply links, knowledge base pages)"])
        for u, lk in sorted(links.items()):
            w.writerow(["", "", u, lk.get("checked"), "", " ".join(lk.get("cited_by") or []), lk.get("status"),
                        lk.get("ok"), lk.get("how")])

    # SOURCE_CONFLICTS.csv
    with (out / "SOURCE_CONFLICTS.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["right_id", "domain", "field", "values", "resolved", "resolution", "verify_with"])
        for r in recs:
            for c in r.get("conflicts") or []:
                w.writerow([r["id"], r.get("domain"), c.get("field"), " || ".join(c.get("values") or []),
                            c.get("resolved"), c.get("resolution_he"), c.get("verify_with_he")])

    # QA files
    qa = json.loads(qa_path.read_text(encoding="utf-8"))
    (out / "QA_TEST_CASES.json").write_text(json.dumps(load_cases(None), ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "QA_RESULTS.json").write_text(json.dumps(qa, ensure_ascii=False, indent=1), encoding="utf-8")
    src_csv = qa_path.with_suffix(".csv")
    if src_csv.exists():
        (out / "QA_RESULTS.csv").write_bytes(src_csv.read_bytes())
    res = qa["results"]

    # PERFORMANCE_REPORT.json: per stage and per intent, from the service's own timings
    stages = ["language_ms", "context_ms", "intent_ms", "retrieval_ms", "llm_first_sentence_ms", "llm_ms",
              "validation_ms", "total_ms"]
    perf = {"measured_on": "production AI PC (Ollama gemma4:e4b on the RTX 3050 6 GB), via /api/test/chat",
            "run": qa["meta"], "end_to_end_ms": {}, "by_intent": {}, "by_stage": {}}
    fresh = [r for r in res if r.get("cache_status") != "hit" and r.get("response_time_ms")]
    allms = [r["response_time_ms"] for r in fresh]
    perf["end_to_end_ms"] = {"n": len(allms), "median": pct(allms, 50), "p95": pct(allms, 95), "max": max(allms or [0])}
    for intent in sorted({r.get("detected_intent") or "none" for r in fresh}):
        xs = [r["response_time_ms"] for r in fresh if (r.get("detected_intent") or "none") == intent]
        perf["by_intent"][intent] = {"n": len(xs), "median": pct(xs, 50), "p95": pct(xs, 95)}
    for st in stages:
        xs = [r["timings_ms"][st] for r in fresh if isinstance(r.get("timings_ms"), dict) and st in r["timings_ms"]]
        perf["by_stage"][st] = {"n": len(xs), "median": pct(xs, 50), "p95": pct(xs, 95)}
    perf["targets"] = {"overview_under_500ms": perf["by_intent"].get("overview", {}).get("p95"),
                       "complex_median_under_3000ms": perf["end_to_end_ms"]["median"],
                       "complex_p95_under_5000ms": perf["end_to_end_ms"]["p95"]}
    (out / "PERFORMANCE_REPORT.json").write_text(json.dumps(perf, ensure_ascii=False, indent=1), encoding="utf-8")

    # FAILED_TESTS.md
    failed = [r for r in res if not r["passed"]]
    lines = [f"# Failed tests — {len(failed)} of {len(res)}", "",
             f"Run: {qa['meta'].get('run_started')} → {qa['meta'].get('run_finished')} against {qa['meta'].get('base')}.",
             "Every answer below is the production service's own (nothing mocked).", ""]
    for r in failed:
        lines += [f"## {r['id']} ({r['category']}, {r['language']}){' — CRITICAL' if r.get('critical') else ''}",
                  f"- **Question:** {r['question']}", f"- **Failure:** {r['failure_reason']}",
                  f"- **Expected (basis):** {r.get('basis')}", f"- **Answer:** {(r.get('actual_answer') or '').strip()}",
                  f"- **Intent / domains:** {r.get('detected_intent')} / {r.get('detected_domains')}",
                  f"- **Time:** {r.get('response_time_ms')} ms, cache {r.get('cache_status')}", ""]
    (out / "FAILED_TESTS.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"written to {out}: {len(recs)} records, {len(res)} results, {len(failed)} failed")


if __name__ == "__main__":
    main()
