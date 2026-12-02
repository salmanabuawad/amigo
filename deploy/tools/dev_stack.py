"""Throwaway local stack for UI work: PostgreSQL + pgvector (pgserver) in a temp folder, schema, admin user,
a few sample sources, and the API on a port of your choice. Hash embedder, LLM off: nothing touches production.

    ~/.local/share/amigo-kms/venv/bin/python deploy/tools/dev_stack.py --port 8766      # Ctrl+C stops everything
Login: admin / dev-admin-123
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8766)
    a = ap.parse_args()
    import pgserver
    tmp = tempfile.mkdtemp(prefix="amigo-dev-")
    pg = pgserver.get_server(os.path.join(tmp, "pg"), cleanup_mode="stop")
    pg.psql("CREATE DATABASE mks;")
    os.environ.update({
        "MKS_DATABASE_URL": pg.get_uri("mks").replace("postgresql://", "postgresql+psycopg://", 1),
        "MKS_STORAGE_DIR": os.path.join(tmp, "storage"), "MKS_EMBEDDING_MODEL": "hash", "MKS_LLM_ENABLED": "false",
        "MKS_JWT_SECRET": "dev-secret-dev-secret-dev-secret-0001", "MKS_ENVIRONMENT": "test",
        "MKS_RETRIEVAL_MIN_SCORE": "0.05",
    })
    from cryptography.fernet import Fernet
    os.environ["MKS_ENCRYPTION_KEY"] = Fernet.generate_key().decode()
    from sqlalchemy import select

    from mks.cli import bootstrap
    from mks.db import session_scope
    from mks.models import Role, User
    from mks.security.auth import hash_password
    bootstrap(None)
    with session_scope() as db:
        if not db.scalar(select(User).where(User.username == "admin")):
            db.add(User(username="admin", display_name="Dev admin", role=Role.admin,
                        password_hash=hash_password("dev-admin-123")))
    from fastapi.testclient import TestClient

    from mks.api.app import create_app
    from mks.worker import drain
    c = TestClient(create_app())
    tok = c.post("/api/auth/login", json={"username": "admin", "password": "dev-admin-123"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    for name, lvl, cats, title, text in [
        ("כל זכות – פורטל עולים (dev)", 5, ["עולים", "זכויות"], "סל קליטה", "כל עולה זכאי לסל קליטה הכולל דמי מחיה למשך 6 חודשים."),
        ("ביטוח לאומי – עולים (dev)", 2, ["עולים"], "רישום לקופת חולים", "עולה חדש נרשם לקופת חולים בשדה התעופה או בסניף הדואר."),
        ("עיריית נתניה (dev)", 4, ["עולים"], "אולפן בנתניה", "האולפן העירוני בנתניה פתוח לעולים חדשים. ההרשמה במחלקת הקליטה."),
    ]:
        c.post("/api/admin/sources", headers=h, json={"name": name, "type": "manual", "authority_level": lvl,
               "categories": cats, "approval_policy": "none", "config": {"entries": [{"title": title, "text": text}]}})
    drain()
    import uvicorn
    print(f"dev stack ready: http://127.0.0.1:{a.port}/  (admin portal /admin, admin / dev-admin-123)", flush=True)
    uvicorn.run(create_app(), host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
