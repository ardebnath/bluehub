from __future__ import annotations

import asyncio
import json
import logging
import re
import secrets
from datetime import timedelta
from typing import Any

from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DBSession

from .auth import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    clear_session,
    current_auth,
    csrf_protected,
    issue_session,
    validate_pin,
    validate_username,
)
from .admin_server import admin_router
from .config import BASE_DIR, settings
from .database import SessionLocal, get_db
from .models import (
    AuditEvent,
    Call,
    Device,
    Invitation,
    Room,
    RoomJoinCode,
    RoomJoinRequest,
    RoomMember,
    Session,
    User,
    utcnow,
)
from .rate_limit import allow
from .schemas import Credentials, InviteToken, RoomCreate, signal_adapter
from .security import hash_pin, new_token, random_room_id, token_hash, verify_pin

app = FastAPI(title="BlueHub", version="2.3.0", docs_url=None, redoc_url=None)
app.include_router(admin_router)
logger = logging.getLogger("bluehub.audit")
connections: dict[str, dict[int, WebSocket]] = {}
connection_loops: dict[str, dict[int, Any]] = {}
video_pending: dict[str, int] = {}
video_accepted: set[str] = set()
active_calls: dict[str, int] = {}


def client_key(request: Request | WebSocket) -> str:
    return request.client.host if request.client else "unknown"


def origin_allowed(origin: str | None, scheme: str, host: str | None) -> bool:
    if not origin:
        return True
    if settings.allowed_origins:
        return origin in settings.allowed_origins
    normalized = {"ws": "http", "wss": "https"}.get(scheme, scheme)
    return bool(host and origin == f"{normalized}://{host}")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    if not origin_allowed(
        request.headers.get("origin"), request.url.scheme, request.headers.get("host")
    ):
        return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
    try:
        response = await call_next(request)
    except Exception as error:
        safe_error = {
            "timestamp": utcnow().isoformat(),
            "method": request.method,
            "path": request.url.path,
            "error": type(error).__name__,
        }
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        with (settings.data_dir / "errors.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(safe_error, separators=(",", ":")) + "\n")
        raise
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    with (settings.data_dir / "traffic.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(
            json.dumps(
                {
                    "time": utcnow().isoformat(),
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                },
                separators=(",", ":"),
            )
            + "\n"
        )
    response.headers.update(
        {
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "DENY",
            "Permissions-Policy": "camera=(self), microphone=(self)",
            "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self' ws: wss:; media-src 'self' blob:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
            "Cache-Control": (
                "no-store" if request.url.path.startswith("/api/") else "no-cache"
            ),
        }
    )
    return response


def csrf_pair(
    csrf_cookie: str | None, csrf_header: str | None, session: Session
) -> bool:
    return bool(
        csrf_cookie
        and csrf_header
        and secrets.compare_digest(csrf_cookie, csrf_header)
        and secrets.compare_digest(token_hash(csrf_header), session.csrf_hash)
    )


def audit(
    db: DBSession,
    user_id: int | None,
    event_type: str,
    metadata: dict[str, Any] | None = None,
) -> None:
    # Metadata is deliberately limited to non-sensitive identifiers and status.
    db.add(
        AuditEvent(
            user_id=user_id,
            event_type=event_type,
            metadata_json=json.dumps(metadata or {}, separators=(",", ":")),
        )
    )
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    with (settings.data_dir / "audit.jsonl").open("a", encoding="utf-8") as log_file:
        log_file.write(
            json.dumps(
                {
                    "timestamp": utcnow().isoformat(),
                    "user_id": user_id,
                    "event": event_type,
                    "details": metadata or {},
                },
                separators=(",", ":"),
            )
            + "\n"
        )


def get_member(db: DBSession, room_id: str, user_id: int) -> RoomMember | None:
    return db.scalar(
        select(RoomMember).where(
            RoomMember.room_id == room_id,
            RoomMember.user_id == user_id,
            RoomMember.revoked_at.is_(None),
        )
    )


def get_owned_room(db: DBSession, room_id: str, user_id: int) -> Room:
    room = db.get(Room, room_id)
    if not room or room.owner_id != user_id or room.room_status != "active":
        raise HTTPException(404, "Room not found")
    return room


def member_count(db: DBSession, room_id: str) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(RoomMember)
            .where(RoomMember.room_id == room_id, RoomMember.revoked_at.is_(None))
        )
        or 0
    )


@app.post("/api/auth/register", status_code=201)
async def register(
    payload: Credentials,
    request: Request,
    response: Response,
    db: DBSession = Depends(get_db),
):
    if not await allow((client_key(request), "register"), 5, 900):
        raise HTTPException(429, "Too many attempts. Try again later.")
    username = validate_username(payload.username)
    validate_pin(payload.pin)
    if db.scalar(select(User.id).where(User.username == username)):
        raise HTTPException(409, "Unable to create account with those details")
    user = User(username=username, pin_hash=hash_pin(payload.pin))
    db.add(user)
    try:
        db.flush()
        credential = new_token()
        device = Device(
            user_id=user.id,
            device_name=payload.device_name.strip(),
            credential_hash=token_hash(credential),
            last_seen=utcnow(),
        )
        db.add(device)
        db.flush()
        issue_session(response, db, device)
        audit(db, user.id, "account_registered")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Unable to create account with those details")
    return {
        "user": {"id": user.id, "username": user.username},
        "device_credential": credential,
    }


@app.post("/api/auth/login")
async def login(
    payload: Credentials,
    request: Request,
    response: Response,
    db: DBSession = Depends(get_db),
):
    username = payload.username.strip().casefold()
    if not await allow((client_key(request), f"login:{username[:32]}"), 5, 900):
        raise HTTPException(429, "Unable to sign in. Check your details or try later.")
    user = db.scalar(select(User).where(User.username == username))
    if (
        not user
        or user.account_status != "active"
        or not verify_pin(user.pin_hash, payload.pin)
    ):
        raise HTTPException(401, "Unable to sign in. Check your details or try later.")
    credential = payload.device_credential
    device = None
    if credential:
        device = db.scalar(
            select(Device).where(
                Device.user_id == user.id,
                Device.credential_hash == token_hash(credential),
                Device.revoked_at.is_(None),
            )
        )
    new_credential = None
    if device is None:
        new_credential = new_token()
        device = Device(
            user_id=user.id,
            device_name=payload.device_name.strip(),
            credential_hash=token_hash(new_credential),
            last_seen=utcnow(),
        )
        db.add(device)
        db.flush()
    issue_session(response, db, device)
    audit(db, user.id, "login")
    db.commit()
    result = {"user": {"id": user.id, "username": user.username}}
    if new_credential:
        result["device_credential"] = new_credential
    return result


@app.post("/api/auth/logout")
def logout(
    response: Response, auth=Depends(csrf_protected), db: DBSession = Depends(get_db)
):
    user, _device, session = auth
    session.revoked_at = utcnow()
    audit(db, user.id, "logout")
    db.commit()
    clear_session(response)
    return {"ok": True}


@app.post("/api/auth/renew")
def renew_session(
    response: Response, auth=Depends(csrf_protected), db: DBSession = Depends(get_db)
):
    user, device, old_session = auth
    old_session.revoked_at = utcnow()
    csrf_token = issue_session(response, db, device)
    audit(db, user.id, "session_renewed")
    db.commit()
    return {"ok": True, "csrf_token": csrf_token}


@app.get("/api/me")
def me(auth=Depends(current_auth)):
    user, device, session = auth
    return {
        "user": {"id": user.id, "username": user.username},
        "device_id": device.id,
        "session_expires_at": session.expires_at.isoformat(),
    }


@app.get("/api/devices")
def devices(auth=Depends(current_auth), db: DBSession = Depends(get_db)):
    user, current, _session = auth
    rows = db.scalars(
        select(Device).where(Device.user_id == user.id).order_by(Device.created_at)
    ).all()
    return {
        "devices": [
            {
                "id": item.id,
                "name": item.device_name,
                "created_at": item.created_at.isoformat(),
                "last_seen": item.last_seen.isoformat() if item.last_seen else None,
                "revoked": item.revoked_at is not None,
                "current": item.id == current.id,
            }
            for item in rows
        ]
    }


@app.delete("/api/devices/{device_id}")
def revoke_device(
    device_id: int, auth=Depends(csrf_protected), db: DBSession = Depends(get_db)
):
    user, _current, _session = auth
    device = db.scalar(
        select(Device).where(
            Device.id == device_id,
            Device.user_id == user.id,
            Device.revoked_at.is_(None),
        )
    )
    if not device:
        raise HTTPException(404, "Device not found")
    device.revoked_at = utcnow()
    sessions = db.scalars(
        select(Session).where(
            Session.device_id == device.id, Session.revoked_at.is_(None)
        )
    ).all()
    for item in sessions:
        item.revoked_at = utcnow()
    audit(db, user.id, "device_revoked", {"device_id": device.id})
    db.commit()
    return {"ok": True}


@app.post("/api/rooms", status_code=201)
async def create_room(
    payload: RoomCreate,
    request: Request,
    auth=Depends(csrf_protected),
    db: DBSession = Depends(get_db),
):
    user, _device, _session = auth
    if not await allow((str(user.id), "room_create"), 10, 3600):
        raise HTTPException(429, "Too many room requests. Try again later.")
    name = payload.room_name.strip()
    if not name:
        raise HTTPException(422, "Room name is required")
    for _ in range(10):
        room_id = random_room_id()
        if not db.get(Room, room_id):
            break
    else:
        raise HTTPException(503, "Unable to create room")
    room = Room(id=room_id, room_name=name, owner_id=user.id)
    db.add(room)
    db.flush()
    db.add(RoomMember(room_id=room_id, user_id=user.id, role="owner"))
    audit(db, user.id, "room_created", {"room_id": room_id})
    db.commit()
    return {
        "room": {
            "id": room.id,
            "name": room.room_name,
            "created_at": room.created_at.isoformat(),
        }
    }


@app.get("/api/rooms")
def list_rooms(auth=Depends(current_auth), db: DBSession = Depends(get_db)):
    user, _device, _session = auth
    rooms = db.scalars(
        select(Room)
        .join(RoomMember, RoomMember.room_id == Room.id)
        .where(
            RoomMember.user_id == user.id,
            RoomMember.revoked_at.is_(None),
            Room.room_status == "active",
        )
        .order_by(Room.updated_at.desc())
    ).all()
    result = []
    for room in rooms:
        members = db.execute(
            select(User.username, RoomMember.role)
            .join(RoomMember, RoomMember.user_id == User.id)
            .where(RoomMember.room_id == room.id, RoomMember.revoked_at.is_(None))
        ).all()
        active_user_ids = set(connections.get(room.id, {}))
        member_rows = db.execute(
            select(User.username, User.id, RoomMember.role)
            .join(RoomMember, RoomMember.user_id == User.id)
            .where(RoomMember.room_id == room.id, RoomMember.revoked_at.is_(None))
        ).all()
        result.append(
            {
                "id": room.id,
                "name": room.room_name,
                "owner": room.owner_id == user.id,
                "created_at": room.created_at.isoformat(),
                "members": [
                    {
                        "id": member_id,
                        "username": username,
                        "role": role,
                        "online": member_id in active_user_ids,
                    }
                    for username, member_id, role in member_rows
                ],
                "online_count": len(active_user_ids),
            }
        )
    return {"rooms": result}


@app.delete("/api/rooms/{room_id}")
async def delete_room(
    room_id: str, auth=Depends(csrf_protected), db: DBSession = Depends(get_db)
):
    user, _device, _session = auth
    room = get_owned_room(db, room_id, user.id)
    for socket in list(connections.get(room_id, {}).values()):
        try:
            await socket.close(code=1008, reason="Room deleted")
        except Exception:
            pass
    audit(db, user.id, "room_deleted", {"room_id": room.id})
    db.delete(room)
    db.commit()
    return {"ok": True}


@app.post("/api/rooms/{room_id}/join-codes", status_code=201)
def create_one_time_join_code(
    room_id: str,
    auth=Depends(csrf_protected),
    db: DBSession = Depends(get_db),
):
    user, _device, _session = auth
    room = get_owned_room(db, room_id, user.id)
    if member_count(db, room_id) >= 2:
        raise HTTPException(409, "This room already has two active members")
    now = utcnow()
    db.execute(
        delete(RoomJoinCode).where(
            (RoomJoinCode.used_at.is_not(None)) | (RoomJoinCode.expires_at <= now)
        )
    )
    db.commit()
    for _attempt in range(10):
        code = f"{secrets.randbelow(100000):05d}"
        db.add(
            RoomJoinCode(
                room_id=room.id,
                code_hash=token_hash(code),
                created_by=user.id,
                expires_at=now + timedelta(minutes=10),
            )
        )
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            continue
        audit(db, user.id, "one_time_room_code_created", {"room_id": room.id})
        db.commit()
        return {"code": code, "expires_in_seconds": 600}
    raise HTTPException(503, "Could not create a unique room code. Try again.")


@app.post("/api/rooms/join-by-code")
async def join_room_by_one_time_code(
    payload: dict[str, str],
    request: Request,
    auth=Depends(csrf_protected),
    db: DBSession = Depends(get_db),
):
    user, _device, _session = auth
    code = payload.get("code", "")
    if not re.fullmatch(r"[0-9]{5}", code):
        raise HTTPException(404, "Code unavailable")
    if not await allow((str(user.id), "room_code_attempt"), 5, 600):
        raise HTTPException(429, "Too many code attempts. Try again later.")
    join_code = db.scalar(
        select(RoomJoinCode).where(
            RoomJoinCode.code_hash == token_hash(code),
            RoomJoinCode.used_at.is_(None),
            RoomJoinCode.expires_at > utcnow(),
        )
    )
    if not join_code:
        raise HTTPException(404, "Code unavailable")
    if get_member(db, join_code.room_id, user.id):
        raise HTTPException(409, "You already have access to this room")
    if member_count(db, join_code.room_id) >= 2:
        raise HTTPException(409, "This room already has two active members")
    join_code.used_at = utcnow()
    db.add(RoomMember(room_id=join_code.room_id, user_id=user.id, role="member"))
    audit(db, user.id, "room_joined_by_code", {"room_id": join_code.room_id})
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This room already has two active members")
    room = db.get(Room, join_code.room_id)
    return {"room": {"id": room.id, "name": room.room_name}}


@app.post("/api/rooms/{room_id}/invitations", status_code=201)
def create_invitation(
    room_id: str,
    request: Request,
    auth=Depends(csrf_protected),
    db: DBSession = Depends(get_db),
):
    user, _device, _session = auth
    room = get_owned_room(db, room_id, user.id)
    if member_count(db, room_id) >= 2:
        raise HTTPException(409, "This room already has two active members")
    raw = new_token()
    invite = Invitation(
        room_id=room.id,
        token_hash=token_hash(raw),
        created_by=user.id,
        expires_at=utcnow() + timedelta(seconds=settings.invitation_seconds),
    )
    db.add(invite)
    audit(db, user.id, "invitation_created", {"room_id": room_id})
    db.commit()
    return {
        "invitation_id": invite.id,
        "expires_at": invite.expires_at.isoformat(),
        "url": f"{settings.public_base_url}/#invite={raw}",
    }


@app.post("/api/invitations/preview")
async def invitation_preview(
    payload: InviteToken,
    request: Request,
    auth=Depends(current_auth),
    db: DBSession = Depends(get_db),
):
    user, _device, _session = auth
    if not await allow((client_key(request), f"invite_preview:{user.id}"), 20, 600):
        raise HTTPException(429, "Too many invitation attempts")
    invite = db.scalar(
        select(Invitation).where(
            Invitation.token_hash == token_hash(payload.token),
            Invitation.status.in_(("open", "pending")),
            Invitation.revoked_at.is_(None),
            Invitation.used_at.is_(None),
        )
    )
    if not invite or invite.expires_at.replace(tzinfo=utcnow().tzinfo) <= utcnow():
        raise HTTPException(404, "Invitation unavailable")
    room = db.get(Room, invite.room_id)
    if not room or room.room_status != "active" or room.owner_id == user.id:
        raise HTTPException(404, "Invitation unavailable")
    if get_member(db, room.id, user.id):
        return {"room_name": room.room_name, "status": "member", "room_id": room.id}
    return {"room_name": room.room_name, "status": invite.status}


@app.post("/api/invitations/request")
async def request_invitation(
    payload: InviteToken,
    request: Request,
    auth=Depends(csrf_protected),
    db: DBSession = Depends(get_db),
):
    user, _device, _session = auth
    if not await allow((str(user.id), "invite_request"), 10, 600):
        raise HTTPException(429, "Too many invitation requests")
    invite = db.scalar(
        select(Invitation).where(
            Invitation.token_hash == token_hash(payload.token),
            Invitation.status == "open",
            Invitation.revoked_at.is_(None),
            Invitation.used_at.is_(None),
        )
    )
    if not invite or invite.expires_at.replace(tzinfo=utcnow().tzinfo) <= utcnow():
        raise HTTPException(404, "Invitation unavailable")
    room = db.get(Room, invite.room_id)
    if not room or room.owner_id == user.id:
        raise HTTPException(404, "Invitation unavailable")
    if get_member(db, room.id, user.id):
        raise HTTPException(409, "You already have access to this room")
    if member_count(db, room.id) >= 2:
        raise HTTPException(409, "This room already has two active members")
    invite.requested_by = user.id
    invite.status = "pending"
    audit(db, user.id, "invitation_requested", {"room_id": room.id})
    db.commit()
    return {"status": "pending", "room_name": room.room_name}


@app.get("/api/invitations/pending")
def pending_invitations(auth=Depends(current_auth), db: DBSession = Depends(get_db)):
    user, _device, _session = auth
    rows = db.execute(
        select(Invitation, Room, User)
        .join(Room, Invitation.room_id == Room.id)
        .join(User, Invitation.requested_by == User.id)
        .where(
            Room.owner_id == user.id,
            Invitation.status == "pending",
            Invitation.revoked_at.is_(None),
            Invitation.expires_at > utcnow(),
        )
    ).all()
    result = [
        {
            "kind": "invitation",
            "id": item.id,
            "room_id": room.id,
            "room_name": room.room_name,
            "username": requester.username,
            "expires_at": item.expires_at.isoformat(),
        }
        for item, room, requester in rows
    ]
    room_requests = db.execute(
        select(RoomJoinRequest, Room, User)
        .join(Room, RoomJoinRequest.room_id == Room.id)
        .join(User, RoomJoinRequest.user_id == User.id)
        .where(Room.owner_id == user.id, RoomJoinRequest.status == "pending")
    ).all()
    result.extend(
        {
            "kind": "room_id",
            "id": request.id,
            "room_id": room.id,
            "room_name": room.room_name,
            "username": requester.username,
        }
        for request, room, requester in room_requests
    )
    return {"invitations": result}


@app.post("/api/rooms/request-access")
async def request_room_access_by_id(
    payload: dict[str, str],
    request: Request,
    auth=Depends(csrf_protected),
    db: DBSession = Depends(get_db),
):
    user, _device, _session = auth
    room_id = payload.get("room_id", "").strip().upper()
    if not re.fullmatch(r"[A-Z2-9]{10}", room_id):
        raise HTTPException(404, "Room unavailable")
    if not await allow((str(user.id), "room_id_request"), 10, 600):
        raise HTTPException(429, "Too many room requests. Try again later.")
    room = db.get(Room, room_id)
    if not room or room.room_status != "active" or room.owner_id == user.id:
        raise HTTPException(404, "Room unavailable")
    if get_member(db, room_id, user.id):
        raise HTTPException(409, "You already have access to this room")
    join_request = db.scalar(
        select(RoomJoinRequest).where(
            RoomJoinRequest.room_id == room_id,
            RoomJoinRequest.user_id == user.id,
        )
    )
    if join_request and join_request.status == "pending":
        return {"status": "pending", "room_name": room.room_name}
    if member_count(db, room_id) >= 2:
        raise HTTPException(409, "This room already has two active members")
    if join_request:
        join_request.status = "pending"
        join_request.created_at = utcnow()
        join_request.handled_at = None
    else:
        db.add(RoomJoinRequest(room_id=room_id, user_id=user.id))
    audit(db, user.id, "room_id_access_requested", {"room_id": room_id})
    db.commit()
    return {"status": "pending", "room_name": room.room_name}


@app.post("/api/room-join-requests/{request_id}/approve")
def approve_room_id_request(
    request_id: int,
    auth=Depends(csrf_protected),
    db: DBSession = Depends(get_db),
):
    user, _device, _session = auth
    join_request = db.get(RoomJoinRequest, request_id)
    if not join_request or join_request.status != "pending":
        raise HTTPException(404, "Room request unavailable")
    room = get_owned_room(db, join_request.room_id, user.id)
    if member_count(db, room.id) >= 2:
        raise HTTPException(409, "Room membership is full")
    db.add(RoomMember(room_id=room.id, user_id=join_request.user_id, role="member"))
    join_request.status = "approved"
    join_request.handled_at = utcnow()
    audit(db, user.id, "room_id_request_approved", {"room_id": room.id})
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Room membership is full")
    return {"ok": True}


@app.post("/api/room-join-requests/{request_id}/reject")
def reject_room_id_request(
    request_id: int,
    auth=Depends(csrf_protected),
    db: DBSession = Depends(get_db),
):
    user, _device, _session = auth
    join_request = db.get(RoomJoinRequest, request_id)
    if not join_request or join_request.status != "pending":
        raise HTTPException(404, "Room request unavailable")
    get_owned_room(db, join_request.room_id, user.id)
    join_request.status = "rejected"
    join_request.handled_at = utcnow()
    db.commit()
    return {"ok": True}


@app.post("/api/invitations/{invitation_id}/approve")
def approve_invitation(
    invitation_id: int, auth=Depends(csrf_protected), db: DBSession = Depends(get_db)
):
    user, _device, _session = auth
    invite = db.get(Invitation, invitation_id)
    if (
        not invite
        or invite.status != "pending"
        or invite.revoked_at
        or invite.expires_at.replace(tzinfo=utcnow().tzinfo) <= utcnow()
    ):
        raise HTTPException(404, "Invitation request unavailable")
    room = get_owned_room(db, invite.room_id, user.id)
    if not invite.requested_by or member_count(db, room.id) >= 2:
        raise HTTPException(409, "Room membership is full")
    membership = db.scalar(
        select(RoomMember).where(
            RoomMember.room_id == room.id, RoomMember.user_id == invite.requested_by
        )
    )
    if membership:
        membership.revoked_at = None
        membership.authorized_at = utcnow()
        membership.role = "member"
    else:
        membership = RoomMember(
            room_id=room.id, user_id=invite.requested_by, role="member"
        )
        db.add(membership)
    invite.status = "approved"
    invite.used_at = utcnow()
    audit(
        db,
        user.id,
        "member_approved",
        {"room_id": room.id, "member_id": invite.requested_by},
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Room membership is full")
    return {"ok": True}


@app.post("/api/invitations/{invitation_id}/reject")
def reject_invitation(
    invitation_id: int, auth=Depends(csrf_protected), db: DBSession = Depends(get_db)
):
    user, _device, _session = auth
    invite = db.get(Invitation, invitation_id)
    if not invite or invite.status != "pending":
        raise HTTPException(404, "Invitation request unavailable")
    get_owned_room(db, invite.room_id, user.id)
    invite.status = "rejected"
    invite.revoked_at = utcnow()
    audit(db, user.id, "invitation_rejected", {"room_id": invite.room_id})
    db.commit()
    return {"ok": True}


@app.delete("/api/invitations/{invitation_id}")
def revoke_invitation(
    invitation_id: int, auth=Depends(csrf_protected), db: DBSession = Depends(get_db)
):
    user, _device, _session = auth
    invite = db.get(Invitation, invitation_id)
    if not invite or invite.status not in ("open", "pending"):
        raise HTTPException(404, "Invitation not found")
    get_owned_room(db, invite.room_id, user.id)
    invite.status = "revoked"
    invite.revoked_at = utcnow()
    audit(db, user.id, "invitation_revoked", {"room_id": invite.room_id})
    db.commit()
    return {"ok": True}


@app.delete("/api/rooms/{room_id}/members/{member_id}")
async def revoke_member(
    room_id: str,
    member_id: int,
    auth=Depends(csrf_protected),
    db: DBSession = Depends(get_db),
):
    user, _device, _session = auth
    get_owned_room(db, room_id, user.id)
    if member_id == user.id:
        raise HTTPException(400, "The room owner cannot revoke their own membership")
    member = get_member(db, room_id, member_id)
    if not member:
        raise HTTPException(404, "Member not found")
    member.revoked_at = utcnow()
    audit(db, user.id, "member_revoked", {"room_id": room_id, "member_id": member_id})
    db.commit()
    socket = connections.get(room_id, {}).get(member_id)
    if socket:
        await socket.close(code=1008, reason="Room access revoked")
    return {"ok": True}


@app.get("/api/config")
def ice_config():
    servers: list[dict[str, Any]] = [{"urls": url} for url in settings.stun_urls]
    if settings.turn_url and settings.turn_username and settings.turn_credential:
        servers.append(
            {
                "urls": settings.turn_url,
                "username": settings.turn_username,
                "credential": settings.turn_credential,
            }
        )
    return {"ice_servers": servers}


async def websocket_user(websocket: WebSocket) -> int | None:
    raw = websocket.cookies.get(SESSION_COOKIE)
    if not raw:
        return None
    with SessionLocal() as db:
        row = db.execute(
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
        if not row:
            return None
        session, _device, user = row
        if session.expires_at.replace(tzinfo=utcnow().tzinfo) <= utcnow():
            return None
        return user.id


def video_in_sdp(message: dict[str, Any]) -> bool:
    description = message.get("offer") or message.get("answer")
    return (
        isinstance(description, dict)
        and isinstance(description.get("sdp"), str)
        and re.search(r"(?m)^m=video ", description["sdp"]) is not None
    )


async def send_to_peer(room_id: str, user_id: int, message: dict[str, Any]) -> None:
    peer = connections.get(room_id, {}).get(user_id)
    peer_loop = connection_loops.get(room_id, {}).get(user_id)
    if peer is None or peer_loop is None:
        return
    try:
        current_loop = asyncio.get_running_loop()
        if current_loop is peer_loop:
            await peer.send_json(message)
        else:
            concurrent_future = asyncio.run_coroutine_threadsafe(
                peer.send_json(message), peer_loop
            )
            await asyncio.wrap_future(concurrent_future)
    except Exception:
        pass


@app.websocket("/ws/{room_id}")
async def signalling(websocket: WebSocket, room_id: str):
    origin = websocket.headers.get("origin")
    if not origin_allowed(origin, websocket.url.scheme, websocket.headers.get("host")):
        await websocket.close(code=1008, reason="Origin not allowed")
        return
    if not re.fullmatch(r"[A-Z2-9]{10}", room_id):
        await websocket.close(code=1008, reason="Room unavailable")
        return
    if not await allow((client_key(websocket), "websocket"), 30, 60):
        await websocket.close(code=1013, reason="Connection limit reached")
        return
    user_id = await websocket_user(websocket)
    if user_id is None:
        await websocket.close(code=1008, reason="Authentication required")
        return
    with SessionLocal() as db:
        if not get_member(db, room_id, user_id):
            await websocket.close(code=1008, reason="Room unavailable")
            return
    current = connections.setdefault(room_id, {})
    if user_id in current or len(current) >= 2:
        await websocket.close(code=1008, reason="Room full")
        return
    await websocket.accept()
    current[user_id] = websocket
    connection_loops.setdefault(room_id, {})[user_id] = asyncio.get_running_loop()
    for peer_id, peer in list(current.items()):
        if peer_id != user_id:
            try:
                await send_to_peer(
                    room_id, peer_id, {"type": "peer_joined", "should_call": False}
                )
                await websocket.send_json({"type": "peer_joined", "should_call": True})
            except Exception:
                pass
    if len(current) == 1:
        await websocket.send_json({"type": "peer_waiting"})
    try:
        while True:
            raw = await websocket.receive_text()
            if len(raw.encode("utf-8")) > settings.max_message_bytes:
                await websocket.close(code=1009, reason="Message too large")
                break
            try:
                message = signal_adapter.validate_json(raw).model_dump(
                    exclude_none=False
                )
            except (ValidationError, ValueError):
                await websocket.close(code=1008, reason="Invalid signalling message")
                break
            if not await allow((f"{room_id}:{user_id}", "signal"), 180, 60):
                await websocket.close(code=1013, reason="Signalling rate limit reached")
                break
            peers = [
                ws
                for pid, ws in list(connections.get(room_id, {}).items())
                if pid != user_id
            ]
            kind = message["type"]
            if kind == "call_start":
                if room_id not in active_calls:
                    with SessionLocal() as db:
                        call = Call(room_id=room_id, call_type="audio")
                        db.add(call)
                        db.commit()
                        active_calls[room_id] = call.id
                outgoing = {"type": "call_started"}
            elif kind == "call_end":
                call_id = active_calls.pop(room_id, None)
                if call_id:
                    with SessionLocal() as db:
                        call = db.get(Call, call_id)
                        if call and not call.ended_at:
                            call.ended_at, call.call_status = utcnow(), "ended"
                            db.commit()
                video_pending.pop(room_id, None)
                video_accepted.discard(room_id)
                outgoing = {"type": "call_ended"}
            elif kind == "video_request":
                pending_user_id = video_pending.get(room_id)
                if pending_user_id is not None and pending_user_id != user_id:
                    video_accepted.add(room_id)
                    video_pending.pop(room_id, None)
                    outgoing = {"type": "video_response", "accepted": True}
                    await websocket.send_json(outgoing)
                else:
                    video_pending[room_id] = user_id
                    outgoing = {"type": "video_request"}
            elif kind == "video_response":
                if room_id not in video_pending or video_pending[room_id] == user_id:
                    continue
                if message["accepted"]:
                    video_accepted.add(room_id)
                    call_id = active_calls.get(room_id)
                    if call_id:
                        with SessionLocal() as db:
                            call = db.get(Call, call_id)
                            if call:
                                call.call_type = "video"
                                db.commit()
                outgoing = {"type": "video_response", "accepted": message["accepted"]}
                video_pending.pop(room_id, None)
            elif kind == "video_camera_off":
                outgoing = {"type": "video_camera_off"}
            elif (
                kind in {"offer", "answer"}
                and video_in_sdp(message)
                and room_id not in video_accepted
            ):
                await websocket.close(code=1008, reason="Video has not been accepted")
                break
            else:
                outgoing = message
            for peer in peers:
                peer_id = next(
                    (
                        pid
                        for pid, candidate in connections.get(room_id, {}).items()
                        if candidate is peer
                    ),
                    None,
                )
                if peer_id is not None:
                    await send_to_peer(room_id, peer_id, outgoing)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        room_peers = connections.get(room_id, {})
        if room_peers.get(user_id) is websocket:
            room_peers.pop(user_id, None)
        connection_loops.get(room_id, {}).pop(user_id, None)
        if room_id in active_calls:
            call_id = active_calls.pop(room_id)
            with SessionLocal() as db:
                call = db.get(Call, call_id)
                if call and not call.ended_at:
                    call.ended_at, call.call_status = utcnow(), "disconnected"
                    db.commit()
        video_pending.pop(room_id, None)
        video_accepted.discard(room_id)
        for peer in list(room_peers.values()):
            peer_id = next(
                (pid for pid, candidate in room_peers.items() if candidate is peer),
                None,
            )
            if peer_id is not None:
                await send_to_peer(room_id, peer_id, {"type": "peer_left"})
        if not room_peers:
            connections.pop(room_id, None)
            connection_loops.pop(room_id, None)


@app.get("/")
def home():
    return FileResponse(BASE_DIR / "static" / "index.html")


app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
