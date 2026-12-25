from __future__ import annotations

import re
from datetime import timedelta

from fastapi import Cookie, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session as DBSession

from .config import settings
from .database import get_db
from .models import Device, Session, User, utcnow
from .security import new_token, token_hash

SESSION_COOKIE = "bluehub_session"
CSRF_COOKIE = "bluehub_csrf"


def issue_session(response: Response, db: DBSession, device: Device) -> str:
    raw = new_token()
    csrf = new_token()
    db.add(
        Session(
            device_id=device.id,
            token_hash=token_hash(raw),
            csrf_hash=token_hash(csrf),
            expires_at=utcnow() + timedelta(seconds=settings.session_seconds),
        )
    )
    device.last_seen = utcnow()
    response.set_cookie(
        SESSION_COOKIE,
        raw,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        max_age=settings.session_seconds,
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="strict",
        max_age=settings.session_seconds,
        path="/",
    )
    response.headers["X-CSRF-Token"] = csrf
    return csrf


def clear_session(response: Response) -> None:
    response.delete_cookie(
        SESSION_COOKIE,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )
    response.delete_cookie(
        CSRF_COOKIE,
        path="/",
        httponly=False,
        secure=settings.cookie_secure,
        samesite="strict",
    )


def current_auth(
    request: Request, db: DBSession = Depends(get_db)
) -> tuple[User, Device, Session]:
    raw = request.cookies.get(SESSION_COOKIE)
    if not raw:
        raise HTTPException(401, "Authentication required")
    auth = db.execute(
        select(Session, Device, User)
        .join(Device, Session.device_id == Device.id)
        .join(User, Device.user_id == User.id)
        .where(
            Session.token_hash == token_hash(raw),
            Session.revoked_at.is_(None),
            Device.revoked_at.is_(None),
            User.account_status == "active",
        )
    ).first()
    if auth is None:
        raise HTTPException(401, "Authentication required")
    session, device, user = auth
    if session.expires_at.replace(tzinfo=utcnow().tzinfo) <= utcnow():
        session.revoked_at = utcnow()
        db.commit()
        raise HTTPException(401, "Authentication required")
    return user, device, session


def csrf_protected(
    request: Request, auth=Depends(current_auth), db: DBSession = Depends(get_db)
):
    user, device, session = auth
    supplied = request.headers.get("x-csrf-token", "")
    cookie = request.cookies.get(CSRF_COOKIE, "")
    if (
        not supplied
        or not cookie
        or supplied != cookie
        or token_hash(supplied) != session.csrf_hash
    ):
        raise HTTPException(403, "CSRF validation failed")
    return auth


def validate_username(username: str) -> str:
    value = username.strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", value):
        raise HTTPException(
            422, "Username must be 3–32 letters, numbers, dots, dashes, or underscores"
        )
    return value.casefold()


def validate_pin(pin: str) -> None:
    if not re.fullmatch(r"[0-9]{6,12}", pin):
        raise HTTPException(422, "PIN must contain 6–12 digits")
