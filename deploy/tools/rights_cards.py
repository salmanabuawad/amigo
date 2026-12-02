"""Build rights cards (structured eligibility rules) from the priority official pages; each card waits for an
administrator's approval (Approvals in the admin portal) before Amigo uses it.

    set -a; . ~/.config/amigo-kms/kms.env; set +a
    ~/.local/share/amigo-kms/venv/bin/python deploy/tools/rights_cards.py [--sources 17,18,13,14,15,16] [--limit 200]

Idempotent: a page version that already has a card is skipped. Runs on the local model (a few seconds per page).
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sqlalchemy import select  # noqa: E402

from mks.ai.rights import extract_card, parse_date  # noqa: E402
from mks.content import version_text  # noqa: E402
from mks.db import SessionLocal  # noqa: E402
from mks.models import (ApprovalKind, Document, DocStatus, DocumentVersion, EligibilityRule,  # noqa: E402
                        KnowledgeSource, RuleStatus)
from mks.pipeline import request_approval  # noqa: E402

from mks.ai.rights import CUES  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", default="", help="source ids (default: every enabled source)")
    ap.add_argument("--limit", type=int, default=300)
    ap.add_argument("--match", default="", help="only pages whose title or URL matches this regex")
    a = ap.parse_args()
    db = SessionLocal()
    q = (select(Document, DocumentVersion, KnowledgeSource).join(DocumentVersion, DocumentVersion.id == Document.current_version_id)
         .join(KnowledgeSource, KnowledgeSource.id == Document.source_id)
         .where(Document.status == DocStatus.active, KnowledgeSource.enabled, Document.duplicate_of_id.is_(None)))
    if a.sources:
        q = q.where(Document.source_id.in_([int(x) for x in a.sources.split(",")]))
    done = set(db.scalars(select(EligibilityRule.version_id).where(EligibilityRule.extraction_method == "card")))
    made = seen = 0
    for doc, ver, src in db.execute(q.order_by(Document.id)).all():
        if ver.id in done or seen >= a.limit:
            continue
        if a.match and not re.search(a.match, f"{doc.title} {doc.url or ''}", re.I):
            continue
        text = version_text(ver)
        if len(text) < 200 or not CUES.search(doc.title + " " + text[:3000]):
            continue
        seen += 1
        card = extract_card(text, doc.title)
        if not card:
            print(f"  -  #{doc.id} {doc.title[:70]}")
            continue
        eff = parse_date(card.get("effective_date", "")) or doc.effective_date
        card["effective_date"] = eff.isoformat() if eff else ""
        card["source_url"] = doc.url
        rule = EligibilityRule(source_id=src.id, document_id=doc.id, version_id=ver.id, depends_on_source_ids=[],
                               benefit=card["benefit"][:400], rule_text=card["quote"][:2000], conditions=card,
                               language="he", extraction_method="card", status=RuleStatus.pending_approval,
                               status_reason="")
        db.add(rule)
        db.flush()
        request_approval(db, ApprovalKind.eligibility_rule, rule.id, source_id=src.id, document_id=doc.id,
                         title=f"Rights card: {card['benefit'][:120]}", reasons=[f"rights card from {doc.title}"])
        db.commit()
        made += 1
        print(f"  ✓  #{doc.id} {card['benefit'][:70]}")
    print(f"{made} cards from {seen} pages (pending approval)")


if __name__ == "__main__":
    main()
