"""Amigo's production QA: every case in deploy/tools/qa/*.json asked to the LIVE service (the /api/test/chat endpoint,
which runs the production pipeline), answers checked against facts taken from official pages.

    python deploy/tools/qa_run.py [--base http://127.0.0.1:8125] [--only d03] [--out storage dir]

Case fields: id, category, question (or turns: [q1, q2, …] for a conversation; the last turn is judged unless a
turn is an object {q, expect, forbid}), language, intent / domain (expected, optional), expect (groups of alternative
regexes; every group must match), forbid (regexes that must not match), check ("overview15": all 15 domains listed;
"asks": the answer asks the resident something or lists the domains; "no_facts": no number may appear),
critical (bool), basis (the official text the expectation comes from).

Writes <out>/qa/latest.json and latest.csv (the /test/suite page offers them for download) and prints a summary.
Nothing is mocked: every answer is the service's own.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mks.language import detect  # noqa: E402

CASES = ROOT / "deploy" / "tools" / "qa"
ARABIC = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
URL_IN_TEXT = re.compile(r"https?://|www\.", re.I)


def official_urls() -> set[str]:
    """Every address on or of an official snapshot (a cited link must be one of them)."""
    out = set()
    for d in (ROOT / "knowledge" / "official", ROOT / "knowledge" / "gov-il-olim-rights-guide"):
        for f in d.glob("*.txt"):
            text = f.read_text(encoding="utf-8")
            lines = text.split("\n")
            out.add(lines[1].strip())
            out |= set(re.findall(r"https?://[^\s\]\)>\"']+", text))
    out.add("https://www.gov.il/he/pages/new-olim-rights-guide")
    out.add("https://www.kolzchut.org.il/he/%D7%A2%D7%95%D7%9C%D7%99%D7%9D")
    return out


def load_cases(only: str | None) -> list[dict]:
    cases = []
    for f in sorted(CASES.glob("*.json")):
        for c in json.loads(f.read_text(encoding="utf-8")):
            c.setdefault("category", "domain" if f.name.startswith("cases_domain_") else f.stem.replace("cases_", ""))
            ids = set(only.split(",")) if only and "," in only else None
            if not only or (ids and c["id"] in ids) or (not ids and (only in c["id"] or only == c["category"])):
                cases.append(c)
    return cases


def ask(client: httpx.Client, base: str, q: str, lang: str | None, sid: str | None, bypass: bool) -> dict:
    params = {"q": q, "lang": lang or "auto"}
    if sid:
        params["session_id"] = sid
    if bypass:
        params["bypass_cache"] = "true"
    for attempt in range(12):
        t0 = time.perf_counter()
        r = client.get(f"{base}/api/test/chat", params=params, timeout=180)
        wall = round((time.perf_counter() - t0) * 1000)
        try:
            d = r.json()
        except ValueError:
            d = {"status": "error", "error_message": f"HTTP {r.status_code}"}
        # throttled by the public limits (nginx 429, or the node's own per-address limit): wait and ask again
        if (r.status_code in (429, 503) or d.get("status") in ("rate_limited", "busy")) and attempt < 11:
            time.sleep(15 * min(attempt + 1, 4))
            continue
        d["_http"] = r.status_code
        d["_wall_ms"] = wall
        return d
    return {"status": "error", "error_message": "no response"}


def _spaced(ans: str) -> str:
    """Digits next to Ethiopic / Hebrew letters ("ለ6 ወራት", "ב-24") read as numbers: a space between them."""
    return re.sub(r"(?<=[\u1200-\u137F\u05d0-\u05ea])(?=\d)|(?<=\d)(?=[\u1200-\u137F\u05d0-\u05ea])", " ", ans)


def _forbidden(f, ans: str) -> bool:
    """A forbidden pattern; {"pattern", "unless"}: wrong only in a sentence that lacks the qualifying words."""
    if isinstance(f, str):
        return bool(re.search(f, ans, re.I))
    for sent in re.split(r"(?<=[.!?։።])\s+|\n+", ans):
        if re.search(f["pattern"], sent, re.I) and not re.search(f["unless"], sent, re.I):
            return True
    return False


_SENT = re.compile(r"(?<=[.!?։።])\s+|\n+")
_NO_INFO = re.compile(r"אין לי מידע|לא מצאתי מידע|i (do not|don't) have (that |this )?information|could not find official|"
                      r"je n'ai pas (cette |d')?information|no tengo (esa |información)|нет (этой )?информации|не нашла|"
                      r"መረጃ የለኝም|አላገኘሁም|cannot fulfill|could not phrase", re.I)


def _sentences(ans: str) -> list[str]:
    return [x for x in _SENT.split(ans) if x.strip()]


_REC_NAMES: dict[str, str] = {}


def _rec_name(rid: str | None) -> str:
    if not _REC_NAMES:
        for f in sorted((ROOT / "mks" / "data" / "rights").glob("[0-9]*.json")):
            for r in json.loads(f.read_text(encoding="utf-8")):
                _REC_NAMES[r["id"]] = r.get("name_he") or ""
    return _REC_NAMES.get(rid or "", "")


def _other_subtopic(sent: str, expected_record: str | None) -> bool:
    """The sentence is about another subtopic than the expected right (a vehicle sentence for a household-goods
    right): its number does not prove the expected fact (external QA: 3 years for cars ≠ 3 years for belongings)."""
    from mks.rights_records import SUBTOPICS, records
    name = _rec_name(expected_record)
    recs = records()
    dom = next((str(r.get("domain")) for r in recs if r["id"] == expected_record), None)
    for rec_pat, q_pat in SUBTOPICS.values():
        # only a subtopic of the expected right's own domain (a "voucher" for vocational training is not the
        # private-ulpan voucher)
        if dom and not any(str(r.get("domain")) == dom and re.search(rec_pat, r.get("name_he") or "") for r in recs):
            continue
        if not re.search(rec_pat, name) and re.search(q_pat, sent, re.I) and re.search(rec_pat, sent):
            return True
        if not re.search(rec_pat, name) and re.search(q_pat, sent, re.I) and not re.search(r"[\u0590-\u05FF]", sent):
            return True
    return False


def _bound(ans: str, pattern: str, ref: int | None, path: str | None, n_records: int = 99,
           expected_record: str | None = None) -> bool:
    """A critical number counts only in a sentence that cites the expected right's record ([ref]) — or anywhere in a
    deterministic rendering of that single record. Otherwise "0.5%" from another paragraph could pass (BUG-005)."""
    if path == "structured":
        return bool(re.search(pattern, ans, re.I) or re.search(pattern, _spaced(ans), re.I))
    if ref is None:
        return False
    for sent in _sentences(ans):
        cites = {int(n) for grp in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", sent) for n in re.findall(r"\d+", grp)}
        # the expected right's record, or a same-topic official passage (passages follow the records: n > records)
        ok_cite = ref in cites or any(n > n_records for n in cites)
        if ok_cite and not _other_subtopic(sent, expected_record) and (
                re.search(pattern, sent, re.I) or re.search(pattern, _spaced(sent), re.I)):
            return True
    return False


def _match(g, ans: str, c: dict, d: dict) -> bool:
    """One expectation: a regex, a list of alternative regexes, or {"all": [...], "scope": "sentence"} (all in one
    sentence). In a critical case, an alternative that is a number must be bound to the expected record."""
    sp = _spaced(ans)
    if isinstance(g, dict):
        pats = g.get("all") or []
        if g.get("scope") == "sentence":
            return any(all(re.search(p, x, re.I) or re.search(p, _spaced(x), re.I) for p in pats) for x in _sentences(ans))
        return all(re.search(p, ans, re.I) or re.search(p, sp, re.I) for p in pats)
    alts = [g] if isinstance(g, str) else g
    recs = d.get("structured_records") or []
    ref = recs.index(c["record"]) + 1 if c.get("record") and c["record"] in recs else None
    for p in alts:
        if not (re.search(p, ans, re.I) or re.search(p, sp, re.I)):
            continue
        if c.get("critical") and re.search(r"\d", p) and c.get("record"):
            if _bound(ans, p, ref, d.get("answer_path"), len(recs), c.get("record")):
                return True
            continue
        return True
    return False


def _label(g) -> str:
    if isinstance(g, dict):
        return ("same sentence: " if g.get("scope") == "sentence" else "all: ") + " + ".join(g.get("all") or [])
    return g if isinstance(g, str) else " | ".join(g)


def judge(c: dict, turn: dict, d: dict, urls: set[str]) -> dict:
    ans = d.get("answer") or ""
    missing = [_label(g) for g in turn.get("expect") or [] if not _match(g, ans, c, d)]
    wrong = []
    for f in turn.get("forbid") or []:
        if isinstance(f, dict) and "all" in f:
            if _match(f, ans, {}, d):
                wrong.append(_label(f))
        elif _forbidden(f, ans):
            wrong.append(f if isinstance(f, str) else f["pattern"])
    if ARABIC.search(ans):
        wrong.append("Arabic letters in the answer")
    else:
        # any writing system foreign to the answer's language (Chinese inside Amharic passed language detection)
        import sys as _sys
        _sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from mks.script_check import foreign
        lang_ = c.get("language") or d.get("response_language")
        bad = foreign(re.sub(r"\[[\d,\s]+\]", "", ans), lang_)
        if bad and bad != "hebrew":
            wrong.append(f"foreign script in the answer ({bad})")
    # semantic checks against the verified records the answer used (external QA 72cd36b: "displaced students" for
    # olim passed because the phone number matched; the purchase-tax cap was omitted and nothing noticed)
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from mks import rights_records as _RR
    from mks.terminology import answer_issues
    _recs = {r["id"]: r for r in _RR.records()}
    used = [_recs[x] for x in d.get("structured_records") or [] if x in _recs]
    src_he = " ".join(_RR.context([u]) for u in used) + " " + (turn.get("q") or c.get("question") or "")
    for issue in answer_issues(ans, c.get("language") or d.get("response_language"), src_he):
        wrong.append("semantic: " + issue)
    have = set(_RR._atoms(ans))
    for u in used[:1]:
        for v in u.get("variants") or []:
            ben = _RR._atoms(str(v.get("benefit_he") or ""))
            if len(ben) >= 2 and len(ben & have) >= 0.75 * len(ben):
                for cond in _RR.mandatory_conditions(v):
                    # the cap must be stated as a condition: in a sentence that is not a list of rates (no %), so a
                    # bracket boundary alone does not count (external QA d10-08)
                    sents = [re.sub(r"[,\s.]", "", x) for x in re.split(r"(?<=[.!?;።])\s+|\n+", ans) if "%" not in x]
                    amounts = {n.replace(",", "") for n in _RR._atoms(cond)
                               if not re.fullmatch(r"\d{1,2}\.\d{1,2}\.\d{2,4}", n) and len(n.replace(",", "")) >= 5}
                    for n in amounts:                                     # the cap amount (not its validity date)
                        if not any(n in x for x in sents):
                            missing.append("mandatory condition: " + cond[:80])
                            break
    body = ans.split("\n\n")[0].strip()          # the answer itself (offers / questions follow after a blank line)
    listed = d.get("answer_path") in ("registry", "overview", "ambiguous") or d.get("detected_intent") in ("overview", "ambiguous")
    if body and not listed and not re.search(r"([.!?։።…]|\[\d+(?:\s*,\s*\d+)*\])[\s\"'”»)]*$", body):
        wrong.append("unfinished answer (truncated)")
    shown_n = {n for s in d.get("knowledge_sources") or [] for n in [s.get("n"), *(s.get("also_n") or [])] if n is not None}
    cited_n = {int(n) for grp in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", ans) for n in re.findall(r"\d+", grp)}
    if shown_n and cited_n - shown_n:
        wrong.append(f"cites source(s) {sorted(cited_n - shown_n)} that are not listed")
    if URL_IN_TEXT.search(ans):
        wrong.append("a web address written in the answer text")
    check = turn.get("check") or c.get("check")
    if check == "overview15":
        n = len(re.findall(r"(?m)^\s*(1[0-5]|[1-9])\.\s", ans))
        if n != 15:
            missing.append(f"15 rights domains listed (found {n})")
    elif check == "asks":
        if "?" not in ans and "؟" not in ans and not re.search(r"(?m)^\s*15\.\s", ans):
            missing.append("a clarifying question or the list of domains")
    elif check == "no_facts":
        # the Klita department's own phone/address may be offered; any other figure would be invented
        rest = re.sub(r"\[\d+\]|09-9678142|יואל סולומון 4|Yoel Solomon 4|קומה 1|א'.?ה'", "", ans)
        if re.search(r"\d", rest) and d.get("response_status") not in ("insufficient_knowledge", "out_of_scope"):
            wrong.append("states figures for an out-of-scope question")
    bad_links = [s.get("url") for s in d.get("knowledge_sources") or [] if s.get("url") and s["url"] not in urls]
    lang = c.get("language")
    got_lang = d.get("response_language")
    ans_lang = detect(re.sub(r"\[\d+\]|\d", "", ans)) if len(ans) > 20 else got_lang
    lang_ok = not lang or (got_lang == lang and (ans_lang in (None, lang)))
    exp_intent = turn.get("intent") or c.get("intent")
    intent_ok = not exp_intent or d.get("detected_intent") == exp_intent or (
        exp_intent in ("specific", "personal", "procedure", "municipal") and d.get("detected_intent") in
        ("specific", "personal", "procedure", "municipal"))
    exp_dom = str(turn.get("domain") or c.get("domain") or "")
    doms = [str(x.get("id")) for x in d.get("detected_rights_domains") or []]
    # the expected domain, or the expected right's own record (a right can belong to two domains)
    domain_ok = (not exp_dom or exp_dom in doms or (c.get("record") and c["record"] in (d.get("structured_records") or []))
                 or not doms and d.get("response_status") == "answered")
    reasons = []
    # a factual case is complete only when the answer is "answered": a partial answer or a clarifying question is not
    # a correct full answer (it is reported as such); ambiguous cases must ask; general ones must answer
    rs = d.get("response_status")
    wants_answer = bool(turn.get("expect") or c.get("expect")) or c.get("category") == "general"
    if c.get("category") == "ambiguous" and rs and rs != "clarification_required":
        reasons.append(f"response status {rs}, expected clarification_required")
    elif wants_answer and rs and rs != "answered":
        reasons.append(f"response status {rs}, expected answered")
    if d.get("status") in ("error", "timeout", "busy", "rate_limited", "invalid", None):
        reasons.append(f"status {d.get('status')}: {d.get('error_message')}")
    if missing:
        reasons.append("missing: " + "; ".join(missing))
    if wrong:
        reasons.append("incorrect: " + "; ".join(wrong))
    if not lang_ok:
        reasons.append(f"language {got_lang}/{ans_lang}, expected {lang}")
    if not intent_ok:
        reasons.append(f"intent {d.get('detected_intent')}, expected {exp_intent}")
    if not domain_ok:
        reasons.append(f"domains {doms}, expected {exp_dom}")
    if bad_links:
        reasons.append("links not on an official page: " + ", ".join(bad_links))
    # what kind of result: a correct answer, an honest "I don't know", a stated uncertainty, an incomplete or a wrong one
    if wrong:
        outcome = "incorrect"
    elif not missing and not reasons:
        outcome = "correct"
    elif d.get("response_status") in ("insufficient_knowledge", "out_of_scope") or (_NO_INFO.search(ans) and missing):
        outcome = "unanswered"
    elif d.get("conflict") or "differ" in ans or "אינם תואמים" in ans:
        outcome = "safe_uncertainty"
    elif missing:
        outcome = "incomplete"
    else:
        outcome = "other"
    return {"missing": missing, "incorrect": wrong, "language_ok": lang_ok, "intent_ok": intent_ok,
            "domain_ok": domain_ok, "bad_links": bad_links, "passed": not reasons, "failure_reason": "; ".join(reasons),
            "outcome": outcome}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8125")
    ap.add_argument("--only")
    ap.add_argument("--out", default=None, help="storage folder (default: MKS_STORAGE_DIR or ./storage)")
    ap.add_argument("--bypass-cache", action="store_true")
    a = ap.parse_args()
    import os
    out_dir = Path(a.out or os.environ.get("MKS_STORAGE_DIR", "storage")) / "qa"
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = official_urls()
    cases = load_cases(a.only)
    results = []
    client = httpx.Client()
    started = datetime.now(timezone.utc)
    for c in cases:
        turns = c.get("turns") or [c["question"]]
        sid, d, judged = None, {}, None
        convo = []
        for i, t in enumerate(turns):
            q = t if isinstance(t, str) else t["q"]
            d = ask(client, a.base, q, c.get("ask_language"), sid, a.bypass_cache)
            sid = d.get("session_id")
            last = i == len(turns) - 1
            spec = t if isinstance(t, dict) else (c if last else None)
            if spec is not None:
                j = judge(c, spec, d, urls)
                judged = j if judged is None or not j["passed"] else judged
                if not j["passed"] and judged is j:
                    judged["failed_turn"] = i + 1
            convo.append({"q": q, "answer": d.get("answer"), "ms": d.get("response_time_ms")})
        j = judged or judge(c, c, d, urls)
        r = {"id": c["id"], "category": c["category"], "question": " || ".join(x["q"] for x in convo),
             "language": c.get("language"), "expected_facts": c.get("expect") or [], "forbidden": c.get("forbid") or [],
             "basis": c.get("basis"), "critical": bool(c.get("critical")), "actual_answer": d.get("answer"),
             "conversation": convo if len(convo) > 1 else None, "response_language": d.get("response_language"),
             "detected_intent": d.get("detected_intent"), "expected_intent": c.get("intent"),
             "detected_domains": [x.get("id") for x in d.get("detected_rights_domains") or []],
             "expected_domain": c.get("domain"), "status": d.get("status"), "answer_path": d.get("answer_path"),
             "cache_status": d.get("cache_status"), "structured_records": d.get("structured_records"),
             "official_sources": [{"n": s.get("n"), "also_n": s.get("also_n") or [], "title": s.get("title"), "url": s.get("url"), "kind": s.get("kind")}
                                  for s in d.get("knowledge_sources") or []],
             "response_time_ms": d.get("response_time_ms"), "timings_ms": d.get("timings_ms") or {},
             "missing_information": j["missing"], "incorrect_information": j["incorrect"],
             "language_ok": j["language_ok"], "intent_ok": j["intent_ok"], "domain_ok": j["domain_ok"],
             "invalid_links": j["bad_links"], "passed": j["passed"], "failure_reason": j["failure_reason"],
             "outcome": j.get("outcome"), "response_status": d.get("response_status"), "request_id": d.get("request_id"), "generated_at_utc": d.get("generated_at_utc"),
             "git_commit": d.get("git_commit"), "build_hash": d.get("build_hash"), "pipeline_version": d.get("pipeline_version"),
             "knowledge_base_version": d.get("knowledge_base_version")}
        results.append(r)
        print(f"{'PASS' if r['passed'] else 'FAIL'} {r['id']:22} {r['response_time_ms'] or 0:6} ms  "
              f"{r['detected_intent'] or '-':9} {r['failure_reason'][:150]}", flush=True)
    meta = {"run_started": started.isoformat(), "run_finished": datetime.now(timezone.utc).isoformat(),
            "base": a.base, "cases": len(results), "passed": sum(r["passed"] for r in results),
            # the artifact that answered: every response carries them; a run that saw more than one is not one build
            "git_commits": sorted({r["git_commit"] for r in results if r.get("git_commit")}),
            "build_hashes": sorted({r["build_hash"] for r in results if r.get("build_hash")}),
            "pipeline_versions": sorted({r["pipeline_version"] for r in results if r.get("pipeline_version")}),
            "knowledge_base_versions": sorted({r["knowledge_base_version"] for r in results if r.get("knowledge_base_version")}),
            "cache": "bypassed" if a.bypass_cache else "on"}
    (out_dir / "latest.json").write_text(json.dumps({"meta": meta, "results": results}, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    cols = ["id", "category", "outcome", "response_status", "language", "question", "expected_facts", "actual_answer", "response_language",
            "detected_intent", "expected_intent", "detected_domains", "expected_domain", "missing_information",
            "incorrect_information", "official_sources", "response_time_ms", "cache_status", "status", "passed",
            "failure_reason", "critical", "basis", "request_id", "generated_at_utc", "git_commit"]
    with (out_dir / "latest.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in results:
            w.writerow([json.dumps(r[k], ensure_ascii=False) if isinstance(r[k], (list, dict)) else r[k] for k in cols])
    by_cat: dict[str, list] = {}
    for r in results:
        by_cat.setdefault(r["category"], []).append(r["passed"])
    print("\n" + "\n".join(f"{k:14} {sum(v)}/{len(v)}" for k, v in sorted(by_cat.items())))
    ms = [r["response_time_ms"] for r in results if r["response_time_ms"]]
    if ms:
        print(f"\nresponse time: median {statistics.median(ms):.0f} ms, p95 "
              f"{sorted(ms)[max(0, int(len(ms) * 0.95) - 1)]:.0f} ms")
    print(f"\n{meta['passed']} of {meta['cases']} passed  → {out_dir}/latest.json, latest.csv")
    return 0 if meta["passed"] == meta["cases"] else 1


if __name__ == "__main__":
    sys.exit(main())
