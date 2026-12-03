"""Nightly self-improvement (mks improve): measure, and turn yesterday's failures into drafts for staff.

1. Measure: the fixed question test (20 questions in six languages) and search accuracy over the question bank
   (does the official page a bank question cites come up?), saved as a dated report (storage/reports/improve-*.json).
2. Learn: residents' questions of the last day that got no verified answer are matched to the question bank's service
   (by meaning); a service without an answer card gets a draft card, written from today's knowledge base by the same
   evidence-checked pipeline (deploy/tools/draft_cards.py).
Nothing is published: every card waits for staff approval (admin portal → Reviewed answers).
"""
from __future__ import annotations

import json
import logging
import random
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select, text

from .config import get_settings
from .db import session_scope

log = logging.getLogger("mks.improve")

TEST_SET = [
    ("he", "האם מגיעה לי הנחה בארנונה כעולה חדש?"), ("he", "איך מקבלים סיוע בשכר דירה?"), ("he", "האם אפשר ללמוד באולפן בחינם?"),
    ("en", "What is the absorption basket and who gets it?"), ("en", "How do I convert my foreign driving license?"),
    ("en", "Can I get an arnona discount in Netanya?"), ("fr", "Ai-je droit à une réduction d'arnona ?"),
    ("fr", "Comment s'inscrire à l'oulpan ?"), ("fr", "Quels avantages fiscaux pour les nouveaux immigrants ?"),
    ("es", "¿Qué es la canasta de absorción?"), ("es", "¿Cómo convalido mi licencia de conducir?"),
    ("es", "¿Hay ayuda para el alquiler para nuevos inmigrantes?"), ("ru", "Положена ли мне скидка на арнону?"),
    ("ru", "Что такое корзина абсорбции?"), ("ru", "Как получить помощь в оплате аренды?"),
    ("am", "የአርኖና ቅናሽ ማግኘት እችላለሁ?"), ("am", "የመቋቋሚያ ቅርጫት ምንድነው?"), ("am", "ዕብራይስጥ በነጻ መማር እችላለሁ?"),
]
OFF_TOPIC = [("en", "What is the weather tomorrow?"), ("he", "מי ניצח במשחק אתמול?")]
FAILED = ("insufficient_evidence", "evidence_audit_rejected", "invalid_evidence_contract", "empty_clarification",
          "no_approved_evidence", "answer_language_mismatch", "unanswered")


def run_tests() -> dict:
    from . import conversation as C
    rows = []
    s = get_settings()
    cache, s.answer_cache = s.answer_cache, False          # measure the pipeline, not the cache
    try:
        for lang, q in TEST_SET + OFF_TOPIC:
            t, st = time.time(), "error"
            try:
                with session_scope() as db:
                    for ev in C.chat_events(db, q, language=lang, history=[], collections=["public"], caller="improve",
                                            mode="voice"):
                        if ev["type"] == "done":
                            st = ev["status"]
            except Exception as e:  # noqa: BLE001
                st = f"error {type(e).__name__}"
            rows.append({"lang": lang, "q": q, "status": st, "seconds": round(time.time() - t, 1)})
    finally:
        s.answer_cache = cache
    real = rows[:len(TEST_SET)]
    return {"answered_or_clarified": sum(r["status"] in ("answered", "partial", "clarify") for r in real),
            "questions": len(real), "off_topic_refused": sum(r["status"] == "no_knowledge" for r in rows[len(TEST_SET):]),
            "median_seconds": sorted(r["seconds"] for r in real)[len(real) // 2], "rows": rows}


def search_accuracy(sample: int = 120) -> dict:
    from .conversation import hebrew_terms
    from .knowledge_graph import norm_url
    from .retrieval import retrieve
    from .rights import QUESTIONS_FILE
    bank = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))["questions"]
    with session_scope() as db:
        kb = {norm_url(u) for (u,) in db.execute(text("select url from documents where status='active' and url is not null"))}
        cands = [q for q in bank if q["texts"].get("he") and any(norm_url(r["url"]) in kb for r in q["references"])]
        random.seed(7)
        pick = random.sample(cands, min(sample, len(cands)))
        first = top5 = 0
        for q in pick:
            refs = {norm_url(r["url"]) for r in q["references"]}
            qt = q["texts"]["he"][0]
            urls = [norm_url(h.url) for h in retrieve(db, f"{qt} {hebrew_terms(qt)}".strip(), collections=["public"], k=5,
                                                      language="he", strict_freshness=True)]
            first += bool(urls) and urls[0] in refs
            top5 += bool(refs & set(urls))
    n = max(1, len(pick))
    return {"sample": len(pick), "right_page_first": round(first / n, 3), "right_page_top5": round(top5 / n, 3),
            "bank_questions_with_page_in_kb": len(cands)}


def learn(max_cards: int = 10) -> dict:
    """Yesterday's failed questions → their bank service → a draft card when the service has none."""
    import sys
    from . import rights as R
    from .reviewed_answers import ReviewedAnswer
    tools = Path(__file__).resolve().parents[1] / "deploy" / "tools"
    sys.path.insert(0, str(tools))
    import draft_cards as D  # noqa: PLC0415
    since = datetime.now(timezone.utc) - timedelta(days=1)
    with session_scope() as db:
        gaps = db.execute(text("select question, language, occurrences from knowledge_gaps where last_seen >= :s "
                               "and category = any(:c) and reported_by not in ('improve','bench','debug','cards') "
                               "order by occurrences desc limit 200"), {"s": since, "c": list(FAILED)}).fetchall()
    R.load_semantic(block=True)
    sb = R.semantic_bank() or R.bank()
    by_service = {k: v for k, v in D.services(1)}
    wanted: Counter = Counter()
    for question, lang, occ in gaps:
        hits = sb.search(question, k=3) if sb else []
        if hits and hits[0][1] >= (0.75 if R.semantic_bank() else 0.5):
            svc = (sb.questions[hits[0][0]].get("service") or {}).get("he")
            if svc in by_service:
                wanted[svc] += occ
    made, tried = [], 0
    for svc, _ in wanted.most_common():
        if tried >= max_cards:
            break
        with session_scope() as db:
            if db.get(ReviewedAnswer, D.card_id(svc)) is not None:
                continue
            taken = {q for x in db.scalars(select(ReviewedAnswer)) for q in (x.question_ids or [])}
            qs = [q for q in by_service[svc] if q["id"] not in taken]
            if not qs:
                continue
            tried += 1
            d = D.draft(db, svc, qs)
            if d:
                db.add(ReviewedAnswer(id=D.card_id(svc), question_he=svc, answer_he=d["answer_he"], source_refs=d["source_refs"],
                                      question_ids=[q["id"] for q in qs], domain=qs[0].get("domain"), status="draft",
                                      origin="nightly_draft", updated_by="system:improve"))
                made.append(svc)
    return {"failed_questions": len(gaps), "services_wanted": len(wanted), "drafted": made}


def run() -> dict:
    started = datetime.now(timezone.utc)
    report = {"started": started.isoformat(), "tests": run_tests(), "search": search_accuracy(), "learn": learn()}
    report["finished"] = datetime.now(timezone.utc).isoformat()
    out = Path(get_settings().storage_dir) / "reports" / f"improve-{started:%Y-%m-%d}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    with session_scope() as db:
        from . import audit
        audit.record(db, "system:improve", "improve.run", "report", out.name,
                     tests=f"{report['tests']['answered_or_clarified']}/{report['tests']['questions']}",
                     search_first=report["search"]["right_page_first"], drafted=len(report["learn"]["drafted"]))
    return report
