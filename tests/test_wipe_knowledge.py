"""`python -m mks.cli wipe-knowledge`: the seeded answer data and cached answers go; users and the audit log stay."""
from sqlalchemy import func, select

from mks.appsettings import AppSetting
from mks.cli import wipe_knowledge
from mks.models import AuditLog, User
from mks.reviewed_answers import ReviewedAnswer
from mks.rights import RightsDomain, RightsGroup, RightsLink, RightsProvider
from tests.conftest import make_user
from mks.models import Role


def _count(db, t):
    return db.scalar(select(func.count()).select_from(t))


def test_wipe_knowledge_deletes_seeded_answers_and_keeps_users(db):
    make_user(Role.admin)
    db.add(RightsGroup(id="g1", name_he="קבוצה"))
    db.add(RightsProvider(id="p1", name_he="ספק", group="g1"))
    db.add(RightsDomain(id="d1", name_he="תחום"))
    db.flush()
    db.add(RightsLink(domain_id="d1", provider_id="p1"))
    db.add(ReviewedAnswer(id="ra1", question_he="ש", answer_he="ת", status="approved"))
    db.add(AppSetting(key="knowledge_graph", value={"departments": []}))
    db.commit()
    out = wipe_knowledge(yes=True)
    assert out["deleted"]["reviewed_answers"] == 1 and out["deleted"]["rights_links"] == 1
    db.expire_all()
    for t in (ReviewedAnswer, RightsLink, RightsProvider, RightsDomain, RightsGroup):
        assert _count(db, t) == 0
    assert db.get(AppSetting, "knowledge_graph") is None
    assert _count(db, User) >= 1
    assert db.scalar(select(AuditLog).where(AuditLog.action == "knowledge.wiped")) is not None
