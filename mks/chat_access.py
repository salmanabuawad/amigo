"""Who may use the resident chat (text and voice) — owner 2026-12-09: "whole chat kiosk-only".

Setting chat_access.kiosk_only (default off). When on, the public chat and voice endpoints answer only:
  * a KortexD kiosk: its screen sends the short-lived chat token its background service obtained with the device
    credential (header X-Kiosk-Chat; mks/kiosk.py chat_token);
  * signed-in portal staff: the portal's sign-in also sets the cookie amigo_staff (HttpOnly, Secure, SameSite=Strict,
    only for /api/public), so the owner can still test the chat at /switch.
Everyone else gets 403 "kiosk_only", and the resident app shows that AMIGO is available at the kiosks. The external
QA endpoint (/api/qa, /test) is not affected.
"""
from __future__ import annotations

import jwt
from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

STAFF_COOKIE = "amigo_staff"


def kiosk_only() -> bool:
    from . import appsettings
    try:
        return bool(appsettings.get("chat_access").get("kiosk_only"))
    except Exception:  # noqa: BLE001 - an unreadable setting leaves the chat open, as before the setting existed
        return False


def staff(db: Session, token: str | None) -> bool:
    if not token:
        return False
    from .config import get_settings
    from .models import User
    try:
        claims = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return False
    user = db.get(User, int(claims.get("sub", 0)))
    return bool(user and user.active)


def allowed(request: Request, db: Session) -> bool:
    if not kiosk_only():
        return True
    from . import kiosk as K
    if K.chat_token_kiosk(db, request.headers.get("x-kiosk-chat")):
        return True
    return staff(db, request.cookies.get(STAFF_COOKIE))


def require(request: Request, db: Session) -> None:
    if not allowed(request, db):
        raise HTTPException(403, {"code": "kiosk_only", "message": "AMIGO's resident chat is available at the kiosks."})
