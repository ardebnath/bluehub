
import secrets
import string
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

app = FastAPI(title="BlueHub Voice Server")

# Temporary room storage
rooms = {}

# Connected devices
connections = {}


def generate_room_id():
    characters = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(characters) for _ in range(8))


@app.get("/")
async def home():
    return FileResponse("static/index.html")


@app.post("/api/rooms")
async def create_room():

    room_id = generate_room_id()
    token = secrets.token_urlsafe(32)

    rooms[room_id] = {
        "token": token,
        "created": True
    }

    connections[room_id] = []

    return {
        "room_id": room_id,
        "token": token,
        "message": "BlueHub room created"
    }


@app.websocket("/ws/{room_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    room_id: str,
    token: str
):

    # Validate invitation token
    room = rooms.get(room_id)

    if not room or not secrets.compare_digest(
        room["token"], token
    ):
        await websocket.close(code=1008)
        return

    # Maximum two participants
    if len(connections[room_id]) >= 2:
        await websocket.close(code=1008)
        return

    await websocket.accept()

    connections[room_id].append(websocket)

    # Tell the other participant someone joined
    for client in connections[room_id]:
        if client != websocket:
            await client.send_json({
                "type": "peer_joined"
            })

    try:
        while True:

            message = await websocket.receive_json()

            # Relay WebRTC signalling messages
            for client in connections[room_id]:

                if client != websocket:
                    await client.send_json(message)

    except WebSocketDisconnect:
        pass

    finally:

        if websocket in connections[room_id]:
            connections[room_id].remove(websocket)

        for client in connections[room_id]:
            try:
                await client.send_json({
                    "type": "peer_left"
                })
            except Exception:
                pass


# Serve mobile web interface
app.mount(
    "/static",
    StaticFiles(directory="static"),
    name="static"
)
