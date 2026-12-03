"""Draft answer cards for the question bank's common services (AMIGO_FULL_CORPUS_REVIEW: related services with at least
--min questions). Each service gets one general card for its questions that no specific reviewed answer covers, a draft written by the local model from today's knowledge base, through the
same evidence-checked pipeline the residents' answers use, with the official pages it cited. Nothing is approved here:
staff review every card (admin portal → Reviewed answers).

    python deploy/tools/draft_cards.py [--min 4] [--limit N]
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import time
from pathlib import Path

from mks import conversation as C
from mks import reviewed_answers as RA
from mks.db import session_scope
from mks.rights import QUESTIONS_FILE

_NOTICE = re.compile(r"\n*\s*המידע חלקי[^\n]*$")


def services(min_q: int) -> list[tuple[str, list[dict]]]:
    bank = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))["questions"]
    svc: dict[str, list[dict]] = collections.defaultdict(list)
    for q in bank:
        s = q.get("service") or {}
        if s.get("he") and s.get("verified_in_research"):
            svc[s["he"]].append(q)
    prio = {"P1": 0, "P2": 1, "P3": 2}
    out = [(k, sorted(v, key=lambda q: prio.get(q.get("priority"), 3))) for k, v in svc.items() if len(v) >= min_q]
    return sorted(out, key=lambda kv: -len(kv[1]))


def card_id(service: str) -> str:
    import hashlib
    return "C-" + hashlib.sha256(service.encode()).hexdigest()[:8].upper()


def draft(db, service: str, qs: list[dict]) -> dict | None:
    """The pipeline's answer to the service's main Hebrew question, as a card (or None when it has no answer)."""
    general = f"{service}: מה זה, מי זכאי ואיך מגישים בקשה?"
    for text in [general] + [(q["texts"].get("he") or [""])[0] for q in qs[:1]]:
        if not text:
            continue
        sources, done = [], None
        for ev in C.chat_events(db, text, language="he", history=[], collections=["public"], caller="cards", mode="voice"):
            if ev["type"] == "sources":
                sources = ev.get("sources") or []
            elif ev["type"] == "done":
                done = ev
        if done and done.get("status") in ("answered", "partial") and done.get("answer"):
            body = _NOTICE.sub("", re.sub(r"\s*\[\d+(?:,\s*\d+)*\]", "", done["answer"])).strip()
            cited = {int(n) for n in re.findall(r"\[(\d+)\]", done["answer"])}
            refs = [{"url": s["url"], "downloaded_at": "2026-12-03", "source_id": None}
                    for s in sources if s.get("url") and (not cited or s.get("n") in cited)]
            if body and refs:
                return {"question_he": service, "answer_he": body, "source_refs": refs[:3], "partial": done["status"] == "partial"}
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    todo = services(a.min)[: a.limit or None]
    made = failed = 0
    t0 = time.time()
    for service, qs in todo:
        qids = [q["id"] for q in qs]
        with session_scope() as db:
            # questions a specific card already answers keep that card; the general card takes the rest of the service
            taken = {q for x in db.query(RA.ReviewedAnswer).all() for q in (x.question_ids or []) if x.id != card_id(service)}
            qids = [q for q in qids if q not in taken]
            qs = [q for q in qs if q["id"] in qids]
            if len(qids) < 2:
                print(f"covered  {service}", flush=True)
                continue
            if db.get(RA.ReviewedAnswer, card_id(service)) is not None:
                continue
            d = draft(db, service, qs)
            if d is None:
                failed += 1
                print(f"no answer  {service}", flush=True)
                continue
            db.add(RA.ReviewedAnswer(id=card_id(service), question_he=d["question_he"], answer_he=d["answer_he"],
                                     agency=None, source_refs=d["source_refs"], question_ids=qids,
                                     domain=qs[0].get("domain"), status="draft", origin="model_draft",
                                     updated_by="system:draft-cards"))
            made += 1
            print(f"draft  {card_id(service)}  {service} ({len(qids)} questions){' [partial]' if d['partial'] else ''}  "
                  f"{time.time() - t0:.0f}s", flush=True)
    print(f"TOTAL new drafts {made}, no answer {failed}")


if __name__ == "__main__":
    main()
