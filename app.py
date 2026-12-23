
import secrets
import string
import asyncio

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

app = FastAPI(title="BlueHub")

rooms = {}
connections = {}
room_locks = {}


def generate_room_id():
    chars = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(chars) for _ in range(8))


@app.get("/")
async def home():
    return FileResponse("static/index.html")


@app.post("/api/rooms")
async def create_room():
    while True:
        room_id = generate_room_id()
        if room_id not in rooms:
            break

    token = secrets.token_urlsafe(32)

    rooms[room_id] = {
        "token": token
    }

    connections[room_id] = []
    room_locks[room_id] = asyncio.Lock()

    return {
        "room_id": room_id,
        "token": token
    }


@app.websocket("/ws/{room_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    room_id: str,
    token: str
):
    room = rooms.get(room_id)

    if not room or not secrets.compare_digest(
        room["token"], token
    ):
        await websocket.close(code=1008)
        return

    lock = room_locks[room_id]

    async with lock:
        if len(connections[room_id]) >= 2:
            await websocket.close(code=1008)
            return

        await websocket.accept()
        connections[room_id].append(websocket)

        # Notify the existing participant
        for client in connections[room_id]:
            if client != websocket:
                await client.send_json({
                    "type": "peer_joined"
                })

    try:
        while True:
            message = await websocket.receive_json()

            # Only allow known signalling message types
            if message.get("type") not in (
                "offer", "answer", "candidate"
            ):
                continue

            # Relay signalling to the other participant
            for client in list(connections[room_id]):
                if client != websocket:
                    await client.send_json(message)

    except WebSocketDisconnect:
        pass

    finally:
        async with lock:
            if websocket in connections[room_id]:
                connections[room_id].remove(websocket)

            for client in list(connections[room_id]):
                try:
                    await client.send_json({
                        "type": "peer_left"
                    })
                except Exception:
                    pass

            if not connections[room_id]:
                rooms.pop(room_id, None)
                connections.pop(room_id, None)
                room_locks.pop(room_id, None)


app.mount(
    "/static",
    StaticFiles(directory="static"),
    name="static"
)
