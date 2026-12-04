"""Test fixtures: a real PostgreSQL (bundled with `pgserver`, or MKS_TEST_DATABASE_URL). No AI anywhere."""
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
    "MKS_STORAGE_DIR": os.path.join(_tmp, "storage"),
    "MKS_JWT_SECRET": "test-secret-test-secret-test-secret-42",
    "MKS_ENCRYPTION_KEY": Fernet.generate_key().decode(),
    "MKS_CRAWL_DELAY_S": "0",
    "MKS_LLM_ENABLED": "false",      # answers are quoted in tests (the model is tested on its own)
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

from mks.cli import bootstrap  # noqa: E402
from mks.db import Base, SessionLocal, get_engine  # noqa: E402
from mks.models import Role, User  # noqa: E402
from mks.security.auth import hash_password  # noqa: E402

PASSWORD = "Test-Passw0rd-123!"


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
def client():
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


# ------------------------------------------------------------------------------------------ small rights / answers data
# The shipped mks/data files are empty while the knowledge base is rebuilt: the registry, question-bank and
# reviewed-answer tests use this small, self-contained data set instead.
KB_PROVIDERS = {
    "schema_version": "1.0", "status": "proposed_unverified", "languages": ["he", "en", "fr", "es", "ru", "am"],
    "groups": [{"id": "public", "name_he": "גופים ציבוריים"}, {"id": "netanya", "name_he": "עיריית נתניה"}],
    "providers": [
        {"id": "aliyah", "name_he": "משרד העלייה והקליטה", "services_summary_he": "סל קליטה, סיוע בשכר דירה, מענקים",
         "group": "public", "verification_status": "pending", "official_source_url": None, "verified_at": None},
        {"id": "housing", "name_he": "משרד הבינוי והשיכון", "services_summary_he": "סיוע בשכר דירה, דיור ציבורי",
         "group": "public", "verification_status": "pending", "official_source_url": None, "verified_at": None},
        {"id": "btl", "name_he": "ביטוח לאומי", "services_summary_he": "קצבאות, דמי אבטלה",
         "group": "public", "verification_status": "pending", "official_source_url": None, "verified_at": None},
        {"id": "tax", "name_he": "רשות המסים", "services_summary_he": "נקודות זיכוי במס הכנסה",
         "group": "public", "verification_status": "pending", "official_source_url": None, "verified_at": None},
        {"id": "netanya_arnona", "name_he": "מחלקת ארנונה", "services_summary_he": "הנחות בארנונה", "group": "netanya",
         "parent_id": "netanya", "verification_status": "pending", "official_source_url": None, "verified_at": None},
    ],
    "secondary_entities_he": ["רשות האוכלוסין וההגירה", "עמותת מעוף"],
}
KB_DOMAINS = {
    "schema_version": "2.0", "status": "proposed_unverified",
    "general_patterns": {"he": ["אילו זכויות"], "en": ["what rights"], "fr": ["quels droits"], "es": ["qué derechos"],
                         "ru": ["какие у меня права"], "am": ["ምን መብቶች"]},
    "organization_codes": {"MOIA": "aliyah", "PIBA": "support_01"},
    "organization_overrides": [],
    "domains": [
        {"id": "1", "name_he": "סיוע כספי", "keywords": {"en": ["financial assistance", "grant"], "he": ["מענק"]},
         "links": [{"provider": "aliyah", "role": "grants", "entitlements_he": ["מענקים"]},
                   {"provider": "btl", "role": "grants", "entitlements_he": ["קצבאות"]}]},
        {"id": "2", "name_he": "דיור", "keywords": {"en": ["rent", "housing"], "he": ["שכר דירה", "דיור"],
                                                     "ru": ["аренд"], "es": ["alquiler"]},
         "links": [{"provider": "housing", "role": "grants", "entitlements_he": ["סיוע בשכר דירה"]},
                   {"provider": "aliyah", "role": "assists", "entitlements_he": ["סיוע בשכר דירה"]}]},
        {"id": "3", "name_he": "ארנונה", "keywords": {"en": ["arnona", "municipal tax"], "he": ["ארנונה"],
                                                       "ru": ["арнон", "муниципальный налог"]},
         "links": [{"provider": "netanya_arnona", "role": "grants", "entitlements_he": ["הנחות בארנונה"]}]},
        {"id": "8", "name_he": "בריאות", "keywords": {"en": ["health fund"]},
         "links": [{"provider": "btl", "role": "assists", "entitlements_he": []}]},
        {"id": "10", "name_he": "מיסים", "keywords": {"en": ["tax"], "ru": ["налог"], "he": ["מס הכנסה"]},
         "links": [{"provider": "tax", "role": "grants", "entitlements_he": ["נקודות זיכוי במס הכנסה"]}]},
    ],
}
KB_QUESTIONS = {
    "domains": [{"id": d["id"], "name_he": d["name_he"]} for d in KB_DOMAINS["domains"]],
    "questions": [
        {"id": "ABS-0001", "domain": "1", "category": "ABS",
         "texts": {"he": ["מי זכאי לסל קליטה כעולה חדש?"],
                   "en": ["Who is entitled to the absorption basket as a new immigrant?"]},
         "organization": {"code": "MOIA", "status": "verified"},
         "service": {"he": "סל קליטה", "en": "Absorption basket", "verified_in_research": True},
         "references": [{"url": "https://www.gov.il/he/service/absorption-basket"}], "independent_verification_date": None},
        {"id": "IDC-0001", "domain": "1", "category": "IDC", "texts": {"he": ["איך מוציאים תעודת זהות לעולה חדש?"]},
         "organization": {"code": "PIBA", "status": "verified"}, "references": [], "independent_verification_date": None},
        {"id": "ARN-0001", "domain": "3", "category": "ARN",
         "texts": {"ru": ["Положена ли мне скидка на арнону как новому репатрианту?"]},
         "organization": {"code": "NETANYA", "status": "verified"}, "references": [], "independent_verification_date": None},
        {"id": "PRO-0001", "domain": None, "category": "PRO", "texts": {"he": ["מה מגיע לי כעולה חדש בנתניה?"]},
         "organization": {}, "references": [], "independent_verification_date": None},
    ],
}
KB_ANSWERS = {
    "answers": [
        {"id": "A-ARN-0001", "question_he": "האם עולה חדש זכאי להנחה בארנונה?",
         "answer_he": "עולים חדשים בנתניה זכאים להנחה בארנונה בשנה הראשונה.",
         "source_refs": [{"url": "https://www.netanya.muni.il/arnona", "downloaded_at": "2026-12-03"}],
         "question_ids": ["ARN-0001"], "domain_id": 3, "independent_verification_date": None},
        {"id": "A-HEB-0002", "question_he": "איפה אפשר ללמוד עברית באולפן?",
         "answer_he": "אולפנים פועלים במרכז הקליטה של נתניה.",
         "source_refs": [{"url": "https://www.gov.il/he/service/ulpan", "downloaded_at": "2026-12-03"}],
         "question_ids": [], "domain_id": None, "independent_verification_date": None},
    ],
    "aliases": [{"lang": "en", "answer_id": "A-ARN-0001", "text": "do new immigrants get an arnona discount"},
                {"lang": "he", "answer_id": "A-ARN-0001", "text": "הנחה בארנונה לעולים חדשים"}],
}


@pytest.fixture
def kb_files(tmp_path, monkeypatch):
    """Point the registry, the question bank and the reviewed answers at the small data set above."""
    import json

    from mks import reviewed_answers as RA
    from mks import rights as R
    files = {}
    for name, data in (("providers", KB_PROVIDERS), ("domains", KB_DOMAINS), ("questions", KB_QUESTIONS),
                       ("answers", KB_ANSWERS)):
        files[name] = tmp_path / f"{name}.json"
        files[name].write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(R, "PROVIDERS_FILE", files["providers"])
    monkeypatch.setattr(R, "DOMAINS_FILE", files["domains"])
    monkeypatch.setattr(R, "QUESTIONS_FILE", files["questions"])
    monkeypatch.setattr(R, "_bank", None)
    monkeypatch.setattr(RA, "DATA_FILE", files["answers"])
    monkeypatch.setattr(RA, "_alias_index", None)
    monkeypatch.setattr(RA, "_qtext_index", None)
    return files
