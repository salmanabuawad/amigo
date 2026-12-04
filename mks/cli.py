"""Command line: schema, bootstrap, users, maintenance.

    python -m mks.cli migrate
    python -m mks.cli bootstrap --admin admin            # default collections + first administrator
    python -m mks.cli create-user NAME --role reviewer
    python -m mks.cli create-client chatbot --collections public
    python -m mks.cli gen-key                             # MKS_ENCRYPTION_KEY
    python -m mks.cli verify-audit
    python -m mks.cli wipe-knowledge                      # reviewed answers, rights registry, graph, answer cache
"""
from __future__ import annotations

import argparse
import secrets
import sys

from cryptography.fernet import Fernet
from sqlalchemy import select

from . import audit
from .db import create_schema, session_scope
from .models import ApiClient, Collection, Role, User, Visibility
from .security.auth import hash_password, new_api_key


def bootstrap(admin: str | None) -> str | None:
    create_schema()
    password = None
    with session_scope() as db:
        for key, name, vis in (("public", "Public knowledge", Visibility.public),
                               ("restricted", "Restricted (staff only)", Visibility.restricted)):
            if not db.scalar(select(Collection).where(Collection.key == key)):
                db.add(Collection(key=key, name=name, visibility=vis))
                audit.record(db, "system", "collection.created", "collection", key, visibility=vis.value)
        if admin and not db.scalar(select(User).where(User.username == admin)):
            password = secrets.token_urlsafe(14)
            u = User(username=admin, display_name="Administrator", role=Role.admin, password_hash=hash_password(password))
            db.add(u)
            db.flush()
            audit.record(db, "system", "user.created", "user", u.id, username=admin, role="admin")
        from . import rights
        made = rights.seed(db)
        if any(made.values()):
            audit.record(db, "system", "rights.seeded", "rights", "registry", **made)
        from . import reviewed_answers
        added = reviewed_answers.seed(db)
        if added:
            audit.record(db, "system", "reviewed_answers.seeded", "reviewed_answers", "file", drafts=added)
    return password


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="mks")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate")
    sub.add_parser("improve", help="nightly: measure answers and search, draft cards from failures (never publishes)")
    b = sub.add_parser("bootstrap")
    b.add_argument("--admin", default="admin")
    u = sub.add_parser("create-user")
    u.add_argument("username")
    u.add_argument("--role", choices=[r.value for r in Role], required=True)
    u.add_argument("--password")
    c = sub.add_parser("create-client")
    c.add_argument("name")
    c.add_argument("--collections", default="public")
    sub.add_parser("gen-key")
    sub.add_parser("verify-audit")
    w = sub.add_parser("wipe-knowledge", help="delete reviewed answers, the rights registry, the graph and cached answers")
    w.add_argument("--yes", action="store_true", help="delete without asking")
    a = ap.parse_args(argv)

    if a.cmd == "improve":
        import json as _json
        from .improve import run
        r = run()
        print(_json.dumps({"tests": {k: v for k, v in r["tests"].items() if k != "rows"}, "search": r["search"], "learn": r["learn"]},
                          ensure_ascii=False, indent=1))
        return
    if a.cmd == "migrate":
        create_schema()
        print("schema up to date")
    elif a.cmd == "bootstrap":
        pw = bootstrap(a.admin)
        print(f"administrator '{a.admin}' created; one-time password: {pw}" if pw else "already bootstrapped")
    elif a.cmd == "create-user":
        pw = a.password or secrets.token_urlsafe(14)
        with session_scope() as db:
            if db.scalar(select(User).where(User.username == a.username)):
                sys.exit("user exists")
            usr = User(username=a.username, role=Role(a.role), password_hash=hash_password(pw))
            db.add(usr)
            db.flush()
            audit.record(db, "cli", "user.created", "user", usr.id, username=a.username, role=a.role)
        print(f"created {a.username} ({a.role}); password: {pw if not a.password else '(as given)'}")
    elif a.cmd == "create-client":
        full, prefix, hashed = new_api_key()
        with session_scope() as db:
            cl = ApiClient(name=a.name, key_prefix=prefix, key_hash=hashed, collections=a.collections.split(","))
            db.add(cl)
            db.flush()
            audit.record(db, "cli", "client.created", "api_client", cl.id, name=a.name)
        print(full)
    elif a.cmd == "gen-key":
        print(Fernet.generate_key().decode())
    elif a.cmd == "verify-audit":
        with session_scope() as db:
            print(audit.verify_chain(db))
    elif a.cmd == "wipe-knowledge":
        print(wipe_knowledge(a.yes))


def wipe_knowledge(yes: bool) -> dict:
    """Delete the answer data seeded from mks/data (reviewed answers, the rights registry, the stored knowledge
    graph) and every cached answer. Sources are removed separately (deploy/tools/wipe_sources.py); users, API
    clients, collections, settings other than the graph, and the audit log are kept."""
    from sqlalchemy import delete, func

    from .appsettings import AppSetting
    from .models import AnswerCache
    from .reviewed_answers import ReviewedAnswer, ReviewedTranslation
    from .rights import RightsDomain, RightsGroup, RightsLink, RightsProvider, RightsTranslation
    tables = (ReviewedTranslation, ReviewedAnswer, RightsLink, RightsTranslation, RightsProvider, RightsDomain,
              RightsGroup, AnswerCache)
    with session_scope() as db:
        counts = {t.__tablename__: db.scalar(select(func.count()).select_from(t)) for t in tables}
        counts["app_settings.knowledge_graph"] = db.scalar(
            select(func.count()).select_from(AppSetting).where(AppSetting.key == "knowledge_graph"))
        if not yes:
            if not sys.stdin.isatty() or input(f"{counts}\nType REMOVE to delete these rows: ").strip() != "REMOVE":
                return {"cancelled": counts}
        for t in tables:
            db.execute(delete(t))
        db.execute(delete(AppSetting).where(AppSetting.key == "knowledge_graph"))
        audit.record(db, "cli", "knowledge.wiped", "knowledge", "all", **counts)
    return {"deleted": counts}


if __name__ == "__main__":
    main()
