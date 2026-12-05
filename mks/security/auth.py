"""Authentication and role-based access control.

- Administrators: username + password (argon2) -> JWT bearer token.
- Consuming applications (chatbot, future municipal AI apps): API key `mks_<prefix>_<secret>` in `X-API-Key`,
  limited to the collections the key was granted.
"""
from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import ApiClient, Role, User

_ph = PasswordHasher()

# what each role may do; checked by `require(...)`
PERMISSIONS: dict[str, set[Role]] = {
    "dashboard.read": {Role.admin, Role.editor, Role.reviewer, Role.viewer},
    "sources.read": {Role.admin, Role.editor, Role.reviewer, Role.viewer},
    "sources.write": {Role.admin, Role.editor},
    "sources.sync": {Role.admin, Role.editor},
    "sources.remove": {Role.admin},
    "content.preview": {Role.admin, Role.editor, Role.reviewer},
    "content.restricted": {Role.admin, Role.reviewer},  # read restricted collections in the portal
    "approvals.decide": {Role.admin, Role.reviewer},
    "versions.restore": {Role.admin, Role.reviewer},
    "conflicts.resolve": {Role.admin, Role.reviewer},
    "test.answer": {Role.admin, Role.editor, Role.reviewer},
    "audit.read": {Role.admin},
    "users.manage": {Role.admin},
    "collections.manage": {Role.admin},
    "clients.manage": {Role.admin},
    "kiosks.read": {Role.admin, Role.editor, Role.reviewer, Role.viewer},   # KortexD Kiosk management
    "kiosks.manage": {Role.admin},
    "kiosks.power": {Role.admin},                                           # restart a kiosk computer
}


def hash_password(pw: str) -> str:
    return _ph.hash(pw)


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return _ph.verify(hashed, pw)
    except (VerifyMismatchError, Exception):
        return False


def issue_token(user: User) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user.id), "role": user.role.value, "iat": now,
                       "exp": now + timedelta(minutes=s.jwt_ttl_minutes)}, s.jwt_secret, algorithm="HS256")


@dataclass
class Principal:
    kind: str  # user | client
    id: int
    name: str
    role: Role | None = None
    collections: list[str] = field(default_factory=list)

    @property
    def actor(self) -> str:
        return f"{self.kind}:{self.name}"

    def can(self, perm: str) -> bool:
        return self.kind == "user" and self.role in PERMISSIONS.get(perm, set())


def _unauthorized(msg: str = "authentication required") -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, msg, headers={"WWW-Authenticate": "Bearer"})


def current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> Principal:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise _unauthorized()
    try:
        claims = jwt.decode(authorization[7:], get_settings().jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as e:
        raise _unauthorized("invalid or expired token") from e
    user = db.get(User, int(claims["sub"]))
    if not user or not user.active:
        raise _unauthorized("account disabled")
    return Principal("user", user.id, user.username, role=user.role)


def require(perm: str):
    def dep(p: Principal = Depends(current_user)) -> Principal:
        if not p.can(perm):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"missing permission {perm}")
        return p
    return dep


def new_api_key() -> tuple[str, str, str]:
    """Return (full_key, prefix, hash)."""
    prefix = secrets.token_hex(4)
    secret = secrets.token_urlsafe(32)
    full = f"mks_{prefix}_{secret}"
    return full, prefix, _ph.hash(full)


def api_client(x_api_key: str | None = Header(default=None), authorization: str | None = Header(default=None),
               db: Session = Depends(get_db)) -> Principal:
    """Consumer API: an API key, or an administrator token (portal test lab) with access to all collections."""
    if x_api_key:
        parts = x_api_key.split("_")
        if len(parts) >= 3 and parts[0] == "mks":
            for c in db.scalars(select(ApiClient).where(ApiClient.key_prefix == parts[1], ApiClient.active)):
                try:
                    if _ph.verify(c.key_hash, x_api_key):
                        return Principal("client", c.id, c.name, collections=list(c.collections))
                except VerifyMismatchError:
                    continue
        raise _unauthorized("invalid API key")
    p = current_user(authorization, db)
    if not p.can("test.answer"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "missing permission test.answer")
    return p
