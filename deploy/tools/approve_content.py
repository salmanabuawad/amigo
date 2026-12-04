"""Approve the pending CONTENT (document versions) of the knowledge sources - run by the administrator.

    python deploy/tools/approve_content.py            # lists what is pending, asks for your name, approves
    python deploy/tools/approve_content.py --source 3 # only one source

Rule candidates and conflicts are not touched (review them in the admin portal). Approved content becomes
searchable at once.
"""
from __future__ import annotations

import argparse

from sqlalchemy import select

from mks.db import session_scope
from mks.lifecycle import decide
from mks.models import ApprovalKind, ApprovalRequest, ApprovalStatus, KnowledgeSource


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=int)
    a = ap.parse_args()
    with session_scope() as db:
        q = select(ApprovalRequest).where(ApprovalRequest.status == ApprovalStatus.pending,
                                          ApprovalRequest.kind == ApprovalKind.document_version)
        if a.source:
            q = q.where(ApprovalRequest.source_id == a.source)
        pending = list(db.scalars(q.order_by(ApprovalRequest.source_id, ApprovalRequest.id)))
        names = {s.id: s.name for s in db.scalars(select(KnowledgeSource))}
        for r in pending:
            print(f"  [{names.get(r.source_id, r.source_id)}] {r.title}")
        if not pending:
            print("nothing pending")
            return
        actor = input(f"\n{len(pending)} items. Your name (recorded as the approver; empty = cancel): ").strip()
        if not actor:
            print("cancelled")
            return
        for r in pending:
            decide(db, r, True, actor, "approved with deploy/tools/approve_content.py")
        print(f"approved {len(pending)}")


if __name__ == "__main__":
    main()
