"""Test fixtures: a real PostgreSQL + pgvector (bundled with `pgserver`, or MKS_TEST_DATABASE_URL), the deterministic
hash embedder and a scripted local LLM."""
from __future__ import annotations

import atexit
import os
import shutil
import tempfile

from cryptography.fernet import Fernet

_tmp = tempfile.mkdtemp(prefix="mks-test-")
# Registered before pgserver's own atexit hook, so it runs after Postgres has stopped (atexit is LIFO).
atexit.register(shutil.rmtree, _tmp, ignore_errors=True)
os.environ.update({
    "MKS_ENVIRONMENT": "test",
    "MKS_EMBEDDING_MODEL": "hash",
    "MKS_EMBEDDING_DIM": "1024",
    "MKS_STORAGE_DIR": os.path.join(_tmp, "storage"),
    "MKS_JWT_SECRET": "test-secret-test-secret-test-secret-42",
    "MKS_ENCRYPTION_KEY": Fernet.generate_key().decode(),
    "MKS_LLM_BASE_URL": "http://127.0.0.1:9/v1",
    "MKS_CRAWL_DELAY_S": "0",
    "MKS_RETRIEVAL_MIN_SCORE": "0.05",
    "MKS_CONFLICT_LLM_CONFIRM": "true",
    "MKS_ANSWER_CACHE": "false",
})

if "MKS_TEST_DATABASE_URL" not in os.environ:
    import pgserver

    _pg = pgserver.get_server(os.path.join(_tmp, "pg"), cleanup_mode="stop")
    _pg.psql("CREATE DATABASE mks_test;")
    _uri = _pg.get_uri("mks_test")
    os.environ["MKS_TEST_DATABASE_URL"] = _uri.replace("postgresql://", "postgresql+psycopg://", 1)
os.environ["MKS_DATABASE_URL"] = os.environ["MKS_TEST_DATABASE_URL"]

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from mks.ai import local as local_ai  # noqa: E402
from mks.cli import bootstrap  # noqa: E402
from mks.db import Base, SessionLocal, get_engine  # noqa: E402
from mks.models import Role, User  # noqa: E402
from mks.security.auth import hash_password  # noqa: E402

PASSWORD = "Test-Passw0rd-123!"


class FakeLLM:
    """Scripted local model: answers from the context; JSON tasks return empty results unless scripted."""

    enabled = True

    def __init__(self):
        self.calls: list[list[dict]] = []
        self.json_replies: list = []
        self.down = False

    def chat(self, messages, **kw):
        if self.down:
            raise local_ai.LLMUnavailable("down")
        self.calls.append(messages)
        user = messages[-1]["content"]
        if "Return ONLY JSON" in messages[0]["content"] and "supporting sentence" in messages[0]["content"]:
            import json
            quote = "Residential parking permits are issued by the parking department. Bring your car registration and ID card."
            return json.dumps({"status":"answered", "claims":[{"text":quote,"source":1,"quote":quote}],"question":""})
        if "strict evidence auditor" in messages[0]["content"]:
            return '{"claims":[{"n":1,"supported":true}]}'
        if "standalone search question" in messages[0]["content"]:
            return "What documents are needed for a parking permit?"
        if "Translate" in messages[0]["content"]:
            return "[translated] " + user
        return "ANSWER based on: " + user[:200]

    def stream(self, messages, **kw):
        if self.down:
            raise local_ai.LLMUnavailable("down")
        text = self.chat(messages)
        for i in range(0, len(text), 20):
            yield text[i:i + 20]

    def chat_json(self, messages, **kw):
        if self.down:
            raise local_ai.LLMUnavailable("down")
        self.calls.append(messages)
        if self.json_replies:
            return self.json_replies.pop(0)
        if "contradict" in messages[0]["content"]:
            return {"contradiction": True, "description": "different figures"}
        raise local_ai.LLMUnavailable("not scripted")


@pytest.fixture(scope="session", autouse=True)
def schema():
    bootstrap(None)
    yield
    get_engine().dispose()


@pytest.fixture(autouse=True)
def clean(schema):
    tables = [t.name for t in Base.metadata.sorted_tables if t.name != "collections"]
    with get_engine().begin() as c:
        c.execute(text("TRUNCATE " + ", ".join(tables) + " RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
def llm():
    f = FakeLLM()
    local_ai.set_llm(f)
    yield f
    local_ai.set_llm(None)


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


def make_user(role: Role, name: str | None = None) -> User:
    s = SessionLocal()
    u = User(username=name or role.value, role=role, password_hash=hash_password(PASSWORD))
    s.add(u)
    s.commit()
    s.close()
    return u


@pytest.fixture
def client(llm):
    from mks.api.app import create_app

    return TestClient(create_app())


def login(client: TestClient, role: Role) -> dict:
    make_user(role)
    r = client.post("/api/auth/login", json={"username": role.value, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture
def admin(client):
    return login(client, Role.admin)
