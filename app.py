"""BlueHub's small, single-process FastAPI signalling server."""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
import secrets
import sqlite3
import time
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("BLUEHUB_DATABASE_PATH", str(BASE_DIR / "rooms.db")))
ROOM_TTL_SECONDS = max(300, int(os.getenv("BLUEHUB_ROOM_TTL_SECONDS", "86400")))
STUN_URLS = [value.strip() for value in os.getenv("BLUEHUB_STUN_URLS", "stun:stun.l.google.com:19302").split(",") if value.strip()]
TURN_URL = os.getenv("BLUEHUB_TURN_URL", "").strip()
TURN_USERNAME = os.getenv("BLUEHUB_TURN_USERNAME", "").strip()
TURN_CREDENTIAL = os.getenv("BLUEHUB_TURN_CREDENTIAL", "").strip()
ALLOWED_ORIGINS = {value.strip() for value in os.getenv("BLUEHUB_ALLOWED_ORIGINS", "").split(",") if value.strip()}
ROOM_PATTERN = re.compile(r"^[A-Z2-9]{10}$")
TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9_-]{40,64}$")


def database() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 10000")
    return connection


@contextmanager
def db_session():
    connection = database()
    try:
        yield connection
    finally:
        connection.close()


def initialize_database(clear_stale_participants: bool = False) -> None:
    with db_session() as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("""CREATE TABLE IF NOT EXISTS rooms (
            room_id TEXT PRIMARY KEY,
            token_hash TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL
        )""")
        connection.execute("""CREATE TABLE IF NOT EXISTS participants (
            room_id TEXT NOT NULL REFERENCES rooms(room_id) ON DELETE CASCADE,
            connection_id TEXT NOT NULL,
            PRIMARY KEY(room_id, connection_id)
        )""")
        connection.execute("CREATE INDEX IF NOT EXISTS rooms_expiry ON rooms(expires_at)")
        connection.execute("DELETE FROM rooms WHERE expires_at <= ?", (int(time.time()),))
        if clear_stale_participants:
            connection.execute("DELETE FROM participants")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # BlueHub runs as one Uvicorn worker. Participants are process-local sockets,
    # so rows left by a prior process cannot represent live clients.
    initialize_database(clear_stale_participants=True)
    yield


app = FastAPI(title="BlueHub", version="1.0.0", lifespan=lifespan, docs_url=None, redoc_url=None)
room_connections: dict[str, list[WebSocket]] = {}
room_locks: dict[str, asyncio.Lock] = {}
rate_buckets: dict[tuple[str, str], list[float]] = {}
rate_lock = asyncio.Lock()


def client_key(request: Request | WebSocket) -> str:
    # Forwarded headers are deliberately ignored; clients cannot choose their
    # rate-limit identity unless a trusted proxy layer is configured separately.
    return request.client.host if request.client else "unknown"


async def rate_allowed(key: tuple[str, str], limit: int, window: int) -> bool:
    now = time.monotonic()
    async with rate_lock:
        recent = [stamp for stamp in rate_buckets.get(key, []) if now - stamp < window]
        if len(recent) >= limit:
            rate_buckets[key] = recent
            return False
        recent.append(now)
        rate_buckets[key] = recent
        if len(rate_buckets) > 4096:
            for old_key in list(rate_buckets)[:1024]:
                if not rate_buckets[old_key] or now - rate_buckets[old_key][-1] >= 3600:
                    rate_buckets.pop(old_key, None)
        return True


def origin_allowed(origin: str | None, scheme: str, host: str | None) -> bool:
    if not origin:
        return True
    if ALLOWED_ORIGINS:
        return origin in ALLOWED_ORIGINS
    normalized_scheme = {"ws": "http", "wss": "https"}.get(scheme, scheme)
    return bool(host and origin == f"{normalized_scheme}://{host}")


def clean_expired_rooms(connection: sqlite3.Connection) -> None:
    connection.execute("DELETE FROM rooms WHERE expires_at <= ?", (int(time.time()),))


@app.middleware("http")
async def security_headers(request: Request, call_next):
    origin = request.headers.get("origin")
    if not origin_allowed(origin, request.url.scheme, request.headers.get("host")):
        return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
    response = await call_next(request)
    response.headers.update({
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "X-Frame-Options": "DENY",
        "Permissions-Policy": "camera=(), microphone=(self)",
        "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self' ws: wss:; media-src 'self' blob:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
        "Cache-Control": "no-store" if request.url.path.startswith("/api/") else "no-cache",
    })
    return response


@app.get("/api/config")
async def get_config():
    servers: list[dict[str, Any]] = [{"urls": url} for url in STUN_URLS]
    if TURN_URL and TURN_USERNAME and TURN_CREDENTIAL:
        servers.append({"urls": TURN_URL, "username": TURN_USERNAME, "credential": TURN_CREDENTIAL})
    return {"ice_servers": servers}


@app.post("/api/rooms", status_code=201)
async def create_room(request: Request):
    if not await rate_allowed((client_key(request), "create"), 5, 600):
        return JSONResponse({"detail": "Too many room requests. Try again later."}, status_code=429)
    initialize_database()
    now = int(time.time())
    expires = now + ROOM_TTL_SECONDS
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
    with db_session() as connection:
        connection.execute("BEGIN IMMEDIATE")
        clean_expired_rooms(connection)
        for _ in range(8):
            room_id = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(10))
            try:
                connection.execute("INSERT INTO rooms(room_id, token_hash, created_at, expires_at) VALUES (?, ?, ?, ?)", (room_id, token_hash, now, expires))
                break
            except sqlite3.IntegrityError:
                continue
        else:
            connection.rollback()
            return JSONResponse({"detail": "Could not allocate a room. Try again."}, status_code=503)
        connection.commit()
    return {"room_id": room_id, "token": token, "expires_at": datetime.fromtimestamp(expires, timezone.utc).isoformat()}


def valid_signal(message: Any) -> bool:
    if not isinstance(message, dict) or message.get("type") not in {"offer", "answer", "candidate"}:
        return False
    kind = message["type"]
    if kind in {"offer", "answer"}:
        description = message.get(kind)
        return isinstance(description, dict) and description.get("type") == kind and isinstance(description.get("sdp"), str) and 0 < len(description["sdp"]) <= 65536
    candidate = message.get("candidate")
    if candidate is None:
        return True  # end-of-candidates marker
    return (
        isinstance(candidate, dict)
        and isinstance(candidate.get("candidate"), str)
        and len(candidate["candidate"]) <= 2048
        and (candidate.get("sdpMid") is None or isinstance(candidate.get("sdpMid"), str))
        and (candidate.get("sdpMLineIndex") is None or isinstance(candidate.get("sdpMLineIndex"), int))
    )


async def send_to_peers(room_id: str, sender: WebSocket, message: dict[str, Any]) -> None:
    for client in list(room_connections.get(room_id, [])):
        if client is sender:
            continue
        try:
            await client.send_json(message)
        except Exception:
            pass


@app.websocket("/ws/{room_id}")
async def websocket_endpoint(websocket: WebSocket, room_id: str):
    if not origin_allowed(websocket.headers.get("origin"), websocket.url.scheme, websocket.headers.get("host")):
        await websocket.close(code=1008, reason="Origin not allowed")
        return
    await websocket.accept()
    if not await rate_allowed((client_key(websocket), "connect"), 20, 60):
        await websocket.close(code=1013, reason="Connection limit reached")
        return
    if not ROOM_PATTERN.fullmatch(room_id):
        await websocket.close(code=1008, reason="Room unavailable")
        return
    try:
        auth = await asyncio.wait_for(websocket.receive_json(), timeout=8)
    except (asyncio.TimeoutError, WebSocketDisconnect, ValueError):
        await websocket.close(code=1008, reason="Room unavailable")
        return
    token = auth.get("token") if isinstance(auth, dict) and auth.get("type") == "auth" else None
    if not isinstance(token, str) or not TOKEN_PATTERN.fullmatch(token):
        await websocket.close(code=1008, reason="Room unavailable")
        return
    token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
    connection_id = secrets.token_hex(16)
    lock = room_locks.setdefault(room_id, asyncio.Lock())
    async with lock:
        admitted = False
        with db_session() as connection:
            connection.execute("BEGIN IMMEDIATE")
            clean_expired_rooms(connection)
            room = connection.execute("SELECT token_hash, expires_at FROM rooms WHERE room_id = ?", (room_id,)).fetchone()
            if room and secrets.compare_digest(room["token_hash"], token_hash):
                count = connection.execute("SELECT COUNT(*) FROM participants WHERE room_id = ?", (room_id,)).fetchone()[0]
                if count < 2:
                    connection.execute("INSERT INTO participants(room_id, connection_id) VALUES (?, ?)", (room_id, connection_id))
                    admitted = True
                    room_expires_at = room["expires_at"]
            connection.commit()
        if not admitted:
            await websocket.close(code=1008, reason="Room unavailable or full")
            return
        clients = room_connections.setdefault(room_id, [])
        was_waiting = len(clients) == 1
        clients.append(websocket)
        if was_waiting:
            await send_to_peers(room_id, websocket, {"type": "peer_joined", "should_call": True})
            await websocket.send_json({"type": "peer_joined", "should_call": False})
    try:
        while True:
            remaining = room_expires_at - int(time.time())
            if remaining <= 0:
                await websocket.close(code=1008, reason="Room expired")
                break
            try:
                message = await asyncio.wait_for(websocket.receive_json(), timeout=remaining)
            except asyncio.TimeoutError:
                await websocket.close(code=1008, reason="Room expired")
                break
            if not valid_signal(message):
                await websocket.close(code=1008, reason="Invalid signalling message")
                break
            await send_to_peers(room_id, websocket, message)
    except (WebSocketDisconnect, ValueError):
        pass
    finally:
        async with lock:
            clients = room_connections.get(room_id, [])
            if websocket in clients:
                clients.remove(websocket)
            with db_session() as connection:
                connection.execute("DELETE FROM participants WHERE room_id = ? AND connection_id = ?", (room_id, connection_id))
                clean_expired_rooms(connection)
                remaining = connection.execute("SELECT COUNT(*) FROM participants WHERE room_id = ?", (room_id,)).fetchone()[0]
                if remaining == 0:
                    connection.execute("DELETE FROM rooms WHERE room_id = ?", (room_id,))
            await send_to_peers(room_id, websocket, {"type": "peer_left"})
            if not clients:
                room_connections.pop(room_id, None)
                room_locks.pop(room_id, None)


@app.get("/")
async def home():
    return FileResponse(BASE_DIR / "static" / "index.html")


app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
