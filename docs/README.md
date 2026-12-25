# BlueHub V2 documentation index

This folder describes the current application. The install, migration, configuration, ngrok, and startup commands are in the project [README](../README.md).

## Join a room by ID

Sign in and use **Join by room ID** on the dashboard. Enter the room's 10-character ID. The owner receives a request under **Requests to join** and must approve it. The ID is not an access credential, and unauthorized users cannot open the room or its signalling socket.

The invitation link remains another way to request access. Both paths result in persistent membership after owner approval.

## Guides

- [System architecture](ARCHITECTURE.md)
- [Security and privacy](security.md)
- [Troubleshooting](TROUBLESHOOTING.md)
- [Development roadmap](ROADMAP.md)
- [Project wiki](wiki.md)

The app uses FastAPI, SQLAlchemy, Alembic, and SQLite. Keep one Uvicorn worker because active WebSocket connections are process-local. Calls use browser WebRTC; BlueHub does not record media. Android device testing and independent security review are still needed before production use.


## Room ID access

From the signed-in dashboard, enter the room's 10-character ID under **Join by room ID** and request access. The owner approves from **Requests to join**. The room ID alone grants no access. For setup commands and environment variables, use the project [README](../README.md).
