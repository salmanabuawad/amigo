"""Command line: schema, bootstrap, users, maintenance.

    python -m mks.cli migrate
    python -m mks.cli bootstrap --admin admin            # default collections + first administrator
    python -m mks.cli create-user NAME --role reviewer
    python -m mks.cli create-client chatbot --collections public
    python -m mks.cli gen-key                             # MKS_ENCRYPTION_KEY
    python -m mks.cli verify-audit
    python -m mks.cli wipe-knowledge                      # reviewed answers, rights registry, graph, answer cache
    python -m mks.cli voice-prewarm                       # the fixed phrases, spoken once and kept on disk
    python -m mks.cli set-elevenlabs-key                  # the ElevenLabs API key, stored encrypted
    python -m mks.cli set-runpod-key [--clear]            # the RunPod API key, stored encrypted (deploy/pc/set_runpod_key.sh)
    python -m mks.cli purge-knowledge                     # everything above plus all sources and their history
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
    sp = sub.add_parser("set-password", help="set a user's password (asked for twice, never shown or stored in history)")
    sp.add_argument("username", nargs="?", default="admin")
    sub.add_parser("kiosk-keygen", help="create the KortexD Kiosk release signing key (once); prints the public key")
    kr = sub.add_parser("kiosk-release", help="register a signed KortexD Kiosk release (setup.exe + package.zip)")
    kr.add_argument("version")
    kr.add_argument("--setup", required=True)
    kr.add_argument("--package", required=True)
    kr.add_argument("--channel", default="stable", choices=["stable", "pilot"])
    kr.add_argument("--notes", default="")
    kr.add_argument("--base-url", default="https://amigo.kortexd.com/kiosk/releases")
    ke = sub.add_parser("kiosk-enroll", help="create a one-time kiosk enrollment code")
    ke.add_argument("--label", default="")
    ke.add_argument("--hours", type=int, default=48)
    c = sub.add_parser("create-client")
    c.add_argument("name")
    c.add_argument("--collections", default="public")
    sub.add_parser("gen-key")
    sub.add_parser("verify-audit")
    w = sub.add_parser("wipe-knowledge", help="delete reviewed answers, the rights registry, the graph and cached answers")
    w.add_argument("--yes", action="store_true", help="delete without asking")
    sub.add_parser("voice-prewarm", help="speak every fixed phrase once in advance (stored on disk; no ElevenLabs call later)")
    sub.add_parser("set-elevenlabs-key", help="store the ElevenLabs API key in the database (encrypted; asked for, never shown)")
    rp = sub.add_parser("set-runpod-key", help="store the RunPod API key in the database (encrypted; asked for, never shown)")
    rp.add_argument("--clear", action="store_true", help="remove the stored key")
    pg = sub.add_parser("purge-knowledge", help="permanently delete all sources, documents and their history")
    pg.add_argument("--yes", action="store_true", help="delete without asking")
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
    elif a.cmd == "set-password":
        import getpass
        with session_scope() as db:
            usr = db.scalar(select(User).where(User.username == a.username))
            if not usr:
                sys.exit(f"no user '{a.username}'")
            pw = getpass.getpass(f"New password for {a.username} (at least 12 characters): ")
            if len(pw) < 12:
                sys.exit("too short: at least 12 characters")
            if getpass.getpass("Again: ") != pw:
                sys.exit("the two entries differ; nothing changed")
            usr.password_hash = hash_password(pw)
            usr.active = True
            audit.record(db, "cli", "user.password_changed", "user", usr.id, username=a.username)
        print(f"password of '{a.username}' changed")
    elif a.cmd == "kiosk-keygen":
        from . import kiosk
        print(kiosk.generate_key())
    elif a.cmd == "kiosk-release":
        from pathlib import Path as _P

        from . import kiosk
        files = {"setup": _P(a.setup), "package": _P(a.package)}
        data = kiosk.build_manifest(a.version, a.channel, files, a.base_url, a.notes)
        sig = kiosk.sign(data)
        assert kiosk.verify(data, sig, kiosk.public_pem())
        with session_scope() as db:
            if db.get(kiosk.KioskRelease, a.version):
                sys.exit(f"release {a.version} exists (versions are immutable)")
            db.add(kiosk.KioskRelease(version=a.version, channel=a.channel, manifest=data.decode(), signature=sig,
                                      notes=a.notes, published_by="cli"))
            audit.record(db, "cli", "kiosk.release_published", "kiosk_release", a.version, channel=a.channel)
        print(data.decode())
    elif a.cmd == "kiosk-enroll":
        from datetime import timedelta as _td

        from . import kiosk
        code = kiosk.new_enrollment_code()
        with session_scope() as db:
            e = kiosk.KioskEnrollment(code_hmac=kiosk.code_hmac(code), label=a.label, created_by="cli", defaults={},
                                      expires_at=kiosk.utcnow() + _td(hours=a.hours))
            db.add(e)
            db.flush()
            audit.record(db, "cli", "kiosk.enrollment_created", "kiosk_enrollment", e.id, label=a.label)
        print(code)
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
    elif a.cmd == "voice-prewarm":
        print(voice_prewarm())
    elif a.cmd == "set-elevenlabs-key":
        import getpass
        from . import appsettings
        k = getpass.getpass("ElevenLabs API key: ").strip()
        with session_scope() as db:
            v = appsettings.put(db, "elevenlabs", {"api_key": k} if k else {"clear_api_key": True}, "cli")
            audit.record(db, "cli", "settings.updated", "setting", "elevenlabs", value=appsettings.public_view("elevenlabs", v))
        print("ElevenLabs key saved (encrypted)." if k else "ElevenLabs key cleared.")
    elif a.cmd == "set-runpod-key":
        print(set_runpod_key(a.clear))
    elif a.cmd == "purge-knowledge":
        print(purge_knowledge(a.yes))



def voice_prewarm() -> dict:
    """Speak every fixed phrase of the resident app once, in both audio formats, so it is served from disk: the
    opening, the "no answer" and error messages, greetings (mks/data/spoken_phrases.json, made by
    web/resident/scripts/spoken-phrases.mjs) and the waiting phrase. Already stored phrases cost nothing."""
    import json
    from pathlib import Path

    from fastapi import HTTPException

    from . import speech
    from .api.routers import public
    phrases = json.loads((Path(__file__).parent / "data" / "spoken_phrases.json").read_text(encoding="utf-8"))
    done = failed = 0
    for lang in speech.LANGUAGES:
        if not speech.tts_chain(lang):
            continue
        for text in list(dict.fromkeys(phrases.get(lang, []) + [public.WAITING.get(lang, "")])):
            if not text:
                continue
            for fmt in ("ogg", "mp3"):
                try:
                    public._synth(text, lang, fmt)
                    done += 1
                except (HTTPException, Exception):  # noqa: BLE001 - the others still count
                    failed += 1
    return {"phrases_ready": done, "failed": failed}


# Every table that holds knowledge or its history, children first. Users, API clients, collections, settings,
# the welcome / avatar / voice tables and the audit log are not in it.
PURGE_TABLES = ("chunks", "conflicts", "eligibility_rules", "approval_requests", "processing_errors", "sync_runs",
                "document_versions", "documents", "stored_files", "knowledge_sources", "jobs", "answer_cache",
                "knowledge_gaps", "reviewed_answer_translations", "reviewed_answers", "rights_links",
                "rights_translations", "rights_providers", "rights_domains", "rights_groups")
ENGINE_TABLES = ("amigo_rights", "amigo_rights_versions")      # the layered engine's index and its version history
PURGE_DIRS = ("files", "tts-cache", "reports")                  # under MKS_STORAGE_DIR


def purge_knowledge(yes: bool) -> dict:
    """Permanently delete every knowledge source and all of its history: documents, versions, chunks, stored files,
    rules, approvals, conflicts, sync runs, jobs, errors, knowledge gaps, cached answers (and spoken ones), reviewed
    answers, the rights registry, the stored graph and the engine's index with its versions. Ids restart at 1.
    Stop the worker first. The audit log is kept and records the purge."""
    import shutil
    from pathlib import Path

    from sqlalchemy import delete, func, text

    from .appsettings import AppSetting
    from .config import get_settings
    storage = Path(get_settings().storage_dir)
    with session_scope() as db:
        present = set(db.scalars(text("select tablename from pg_tables where schemaname = current_schema()")))
        tables = [t for t in PURGE_TABLES + ENGINE_TABLES if t in present]
        counts = {t: db.scalar(text(f'select count(*) from "{t}"')) for t in tables}
        counts["app_settings.knowledge_graph"] = db.scalar(
            select(func.count()).select_from(AppSetting).where(AppSetting.key == "knowledge_graph"))
        dirs = [storage / d for d in PURGE_DIRS if (storage / d).exists()]
        counts["files on disk"] = sum(1 for d in dirs for p in d.rglob("*") if p.is_file())
        if not yes:
            if not sys.stdin.isatty() or input(
                    f"{counts}\nThis cannot be undone. Type PURGE to delete all of it: ").strip() != "PURGE":
                return {"cancelled": counts}
        if tables:
            db.execute(text("SET LOCAL lock_timeout = '30s'"))   # a busy API / worker: fail, never hang
            db.execute(text("TRUNCATE " + ", ".join(f'"{t}"' for t in tables) + " RESTART IDENTITY"))
        db.execute(delete(AppSetting).where(AppSetting.key == "knowledge_graph"))
        audit.record(db, "cli", "knowledge.purged", "knowledge", "all", **counts)
    for d in dirs:
        shutil.rmtree(d)
    return {"deleted": counts}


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


def set_runpod_key(clear: bool = False, key: str | None = None) -> str:
    """Store (or with clear=True remove) the RunPod API key: asked for without echo, kept Fernet-encrypted in the
    database (the same setting as the portal's Settings -> Integrations), never printed."""
    from . import appsettings
    if clear:
        body = {"clear_api_key": True}
    else:
        if key is None:
            import getpass
            key = getpass.getpass("RunPod API key (input hidden): ")
        key = key.strip()
        if not key:
            return "No key entered: nothing changed."
        body = {"api_key": key}
    with session_scope() as db:
        v = appsettings.put(db, "runpod", body, "cli")
        audit.record(db, "cli", "settings.updated", "setting", "runpod", value=appsettings.public_view("runpod", v))
    return "RunPod key removed." if clear else "RunPod key saved (encrypted)."


if __name__ == "__main__":
    main()

