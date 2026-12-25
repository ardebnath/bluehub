"""Read-only BlueHub administrator site, intended for a separate port."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DBSession

from .auth import current_auth
from .config import BASE_DIR, settings
from .database import get_db
from .models import AuditEvent, Call, Room, Session, User

admin_app = FastAPI(title="BlueHub Admin", docs_url=None, redoc_url=None)
admin_app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


def require_admin(auth):
    user, _device, _session = auth
    if not settings.admin_username or user.username != settings.admin_username:
        raise HTTPException(404, "Not found")
    return user


def read_json_lines(path: Path, limit: int = 5000) -> list[dict]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]
    result = []
    for line in lines:
        try:
            value = json.loads(line)
            if isinstance(value, dict):
                result.append(value)
        except json.JSONDecodeError:
            continue
    return result


@admin_app.get("/")
@admin_app.get("/admin")
def admin_home():
    return FileResponse(BASE_DIR / "static" / "admin.html")


@admin_app.get("/api/admin/users")
def admin_users(auth=Depends(current_auth), db: DBSession = Depends(get_db)):
    require_admin(auth)
    users = db.scalars(select(User).order_by(User.created_at)).all()
    result = []
    for account in users:
        events = db.execute(
            select(AuditEvent.event_type, AuditEvent.timestamp)
            .where(AuditEvent.user_id == account.id)
            .order_by(AuditEvent.timestamp.desc())
            .limit(100)
        ).all()
        result.append(
            {
                "username": account.username,
                "created_at": account.created_at.isoformat(),
                "status": account.account_status,
                "events": [
                    {"event": name, "timestamp": at.isoformat()}
                    for name, at in events
                    if name in {"account_registered", "login", "logout"}
                ],
            }
        )
    return {"users": result, "note": "PINs and credentials are not available."}


@admin_app.get("/api/admin/overview")
def admin_overview(auth=Depends(current_auth), db: DBSession = Depends(get_db)):
    require_admin(auth)
    counts = {
        "users": db.scalar(select(func.count()).select_from(User)) or 0,
        "rooms": db.scalar(select(func.count()).select_from(Room)) or 0,
        "active_sessions": db.scalar(
            select(func.count())
            .select_from(Session)
            .where(
                Session.revoked_at.is_(None),
                Session.expires_at > func.current_timestamp(),
            )
        )
        or 0,
        "calls": db.scalar(select(func.count()).select_from(Call)) or 0,
    }
    traffic = read_json_lines(settings.data_dir / "traffic.jsonl")
    totals = Counter(
        f"{row.get('method', '?')} {row.get('path', '?')} {row.get('status', '?')}"
        for row in traffic
    )
    events = db.execute(
        select(AuditEvent, User.username)
        .outerjoin(User, AuditEvent.user_id == User.id)
        .order_by(AuditEvent.timestamp.desc())
        .limit(100)
    ).all()
    return {
        "counts": counts,
        "traffic": [
            {"request": key, "count": value} for key, value in totals.most_common(50)
        ],
        "events": [
            {
                "username": username or "deleted account",
                "event": event.event_type,
                "time": event.timestamp.isoformat(),
            }
            for event, username in events
        ],
        "errors": read_json_lines(settings.data_dir / "errors.jsonl", limit=50),
        "storage_path": str(settings.data_dir),
    }
