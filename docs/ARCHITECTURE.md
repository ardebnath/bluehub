# BlueHub 2.3 architecture

## Runtime overview

BlueHub uses one FastAPI application process. It serves the web UI, JSON APIs, WebSocket signalling, static assets, and the admin summary page. Run one Uvicorn worker because active WebSocket and call state is kept in memory.

```text
Browser A ── HTTP / WebSocket ──┐
                                ├── FastAPI app ── SQLite + local JSONL logs
Browser B ── HTTP / WebSocket ──┘
     └──────── WebRTC media (direct or TURN relay) ────────┘
```

The server authenticates users, checks room membership, and relays WebRTC negotiation messages. Browsers carry audio and video media using WebRTC. BlueHub does not record or store call media.

## Main parts

| Part | Location | Responsibility |
| --- | --- | --- |
| ASGI entry point | `app.py`, `app/main.py` | HTTP routes, WebSockets, middleware, call signalling |
| Admin routes | `app/admin_server.py` | `/admin` UI route and signed-in read-only summaries |
| Authentication | `app/auth.py`, `app/security.py` | PIN verification, browser sessions, CSRF, token hashes |
| Persistence | `app/models.py`, `app/database.py` | SQLAlchemy models, SQLite engine, session access |
| Configuration | `app/config.py` | `.env` and process environment settings |
| Browser UI | `static/` | Sign-in, dashboard, room calls, admin page |
| Schema history | `migrations/versions/` | Alembic revisions 0001 through 0003 |
| Local data | `clint_data/` | SQLite database and JSON Lines logs; excluded from Git |

## Authentication and room access

Registration stores an Argon2id hash of the user PIN. A successful sign-in creates an HttpOnly session cookie, a CSRF cookie, and a browser device credential. State-changing HTTP requests require CSRF validation. Users can revoke registered devices.

Rooms persist in SQLite and have an owner plus at most two active members. Access can be requested by an invitation or room ID and must be approved by the owner. A five-digit code can be created by the owner; it is stored as a hash, expires after ten minutes, and grants one membership once. Room IDs alone do not authorize access.

## Call flow

1. Two authorized members open the same room.
2. The server authenticates each WebSocket and checks active membership.
3. Browsers exchange WebRTC offer, answer, and ICE messages through the server.
4. Browsers establish an encrypted media path directly when possible or through TURN when configured and needed.
5. Audio is the initial mode. A participant’s video request must be accepted by the other participant before video negotiation is relayed.

Call rows store call type and start/end status. They do not contain media.

## Admin page

`/admin` is served by the same app on port 8000. Its data APIs require a valid BlueHub session; there is no separate admin username check. Any signed-in account can see account, event, traffic, database-count, and error summaries. PINs and device credentials are not returned. Keep the app private or apply an external access boundary if account users should not see these summaries.

## Data and logs

By default the database is `clint_data/rooms.db`. The app writes `audit.jsonl`, `traffic.jsonl`, and `errors.jsonl` beside it. Database rows are authoritative for users, rooms, sessions, membership, invitations, join codes, and calls. The JSONL files provide local operational summaries and are not a backup strategy.

## Scaling and deployment boundary

One worker is required for the current in-memory WebSocket state and rate limiter. HTTPS is required for phone camera/microphone use; public access also needs deliberate TLS, origin, cookie, firewall, TURN, backup, and monitoring configuration. A temporary tunnel provides a route to the local app but does not provide production hardening.
