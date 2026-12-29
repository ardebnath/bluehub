# BlueHub 2.3 code guide

This guide explains where the code lives, how the pieces connect, and where to make common changes. It describes the current source tree; start with [README.md](README.md) for install and run commands.

## Project map

```text
app.py                         Uvicorn compatibility entry point
app/
  main.py                      Main FastAPI app, HTTP APIs, middleware, WebSocket calls
  admin_server.py              Admin routes included in the main app
  auth.py                      Sessions, CSRF, authentication dependencies
  config.py                    .env and process environment settings
  database.py                  SQLAlchemy engine and database sessions
  models.py                    Database table definitions
  rate_limit.py                In-process request attempt limits
  schemas.py                   Validated API and signalling message shapes
  security.py                  PIN hashing and random token helpers
static/
  index.html                   Sign-in, dashboard, room and call UI
  call.js                      Dashboard, room access, and WebRTC behavior
  admin.html                   Admin summary page markup
  admin.js                     Admin summary API calls and rendering
  style.css                    Shared visual styles
migrations/                    Alembic configuration and schema changes
tests/test_bluehub.py          Automated tests using a temporary SQLite DB
clint_data/                    Local database and JSONL logs; Git-ignored
docs/                          User and developer documentation
```

## How the app starts

Run `python -m uvicorn app:app ...`. The root `app.py` imports `app.main.app`; `app/__init__.py` exports the same ASGI object for compatibility. `app.main` builds the FastAPI application, includes `admin_router` from `app.admin_server`, registers middleware and routes, and serves the UI and static assets.

There is one server on port 8000. `/` serves `static/index.html`; `/admin` serves `static/admin.html`. The admin page’s APIs require a valid BlueHub sign-in session. There is no separate admin username check or second server. Any signed-in account can read the admin summaries.

## Typical request path

```text
Browser form or button
  -> static/call.js
  -> fetch(/api/...)
  -> app/main.py route
  -> auth dependency (when required)
  -> app/database.py session
  -> app/models.py query/update
  -> JSON response
  -> call.js updates the page
```

For an authenticated state change, `call.js` reads the CSRF cookie and sends it in `X-CSRF-Token`. `csrf_protected` checks that token against the current server-side session before the route runs. `current_auth` resolves the HttpOnly session cookie to a live user, device, and session.

## Python modules

### `app/config.py`

Loads simple `KEY=value` lines from the project root `.env`, without replacing values already set in the process environment. It creates the immutable `settings` object used by the rest of the app. Important values include `data_dir`, `database_url`, session lifetime, invitation lifetime, public URL, origin allowlist, and STUN/TURN settings.

When adding a setting, add its default and parsing here, then describe it in `.env.example` and `docs/README.md`.

### `app/database.py`

Builds the SQLAlchemy engine from `settings.database_url`. For SQLite it creates the parent directory and enables foreign keys and a busy timeout. `get_db()` yields one SQLAlchemy session to FastAPI and closes it after the request.

### `app/models.py`

Defines persistent records:

| Model | Purpose |
| --- | --- |
| `User` | Username, Argon2id PIN hash, account status |
| `Device` | Browser device name and revocation state |
| `Session` | Hashed session and CSRF tokens, expiry and revocation |
| `Room` | Persistent room owned by a user |
| `RoomMember` | User membership and role in a room |
| `Invitation` | Hashed invitation token and approval/expiry state |
| `RoomJoinRequest` | Owner-reviewed request made with a room ID |
| `RoomJoinCode` | Hashed five-digit one-use code and expiry |
| `Call` | Call type and start/end status; never media contents |
| `AuditEvent` | Account and security event metadata |

Change the model and add or review an Alembic revision together. Do not edit an existing migration that may already have been applied to a user database.

### `app/security.py` and `app/auth.py`

`security.py` hashes and verifies PINs, creates random tokens, hashes tokens before storage, and generates room IDs. `auth.py` issues and clears browser cookies, resolves `current_auth`, checks CSRF, and validates usernames and PIN format. Route handlers should use these shared helpers instead of implementing their own credential handling.

### `app/schemas.py`

Contains Pydantic models for credentials, room creation, invitation tokens, and WebSocket message variants. Use these schemas to validate client input rather than trusting arbitrary browser JSON.

### `app/rate_limit.py`

Keeps small in-memory attempt windows for sensitive operations. State resets on restart and is not shared across workers, which is why the app currently runs with one worker.

### `app/main.py`

This is the main application and most of the API implementation:

| Code area | What it handles |
| --- | --- |
| App setup and middleware | Origin checks, security headers, traffic and error JSONL logging |
| `audit`, `get_member`, `get_owned_room`, `member_count` | Shared audit and room authorization helpers |
| `/api/auth/*`, `/api/me`, `/api/devices` | Registration, sign-in/out, session renewal, account/device data |
| `/api/rooms` | Room creation and the signed-in user’s room list |
| `/api/rooms/{room_id}/join-codes` and `/api/rooms/join-by-code` | Create and redeem one-time room codes |
| `/api/rooms/{room_id}/invitations`, `/api/invitations/*` | Invitation creation, request, preview, approval, rejection and revocation |
| `/api/rooms/request-access`, `/api/room-join-requests/*` | Room-ID requests and owner decisions |
| `/api/config` | Browser WebRTC ICE server configuration |
| `/ws/{room_id}` | Authenticated room WebSocket and WebRTC signalling |
| `/` and static mount | Main HTML page and shared assets |

Membership-changing routes check ownership or membership on the server. Do not rely on hiding a button in JavaScript as an authorization check.

### `app/admin_server.py`

Despite its filename, this module does not create a server. It defines an `APIRouter` that `app.main` includes. `/admin` serves the admin HTML page. `/api/admin/users` returns usernames, account status, and signup/login/logout event times. `/api/admin/overview` returns counts, traffic aggregates, recent audit events, and recent errors. Both APIs require a normal signed-in session; neither returns PIN hashes or credentials.

### `migrations/`

`migrations/env.py` points Alembic at the URL from `app.config.settings`. Files under `migrations/versions/` describe schema revisions: the base persistent account/room schema, room-ID requests, then five-digit room codes. Run `python -m alembic upgrade head` to apply revisions.

## Browser code

### `static/index.html` and `static/style.css`

`index.html` contains the sign-in/register forms, dashboard, room controls, call controls, and media elements. `style.css` provides shared layout and responsive styles for both the room and admin pages.

### `static/call.js`

This is the main browser controller. It:

1. Sends login or registration requests and stores the browser device credential locally.
2. Loads rooms, pending requests, and devices after sign-in.
3. Creates rooms, requests access by room ID, creates/redeems one-time codes, and handles invitations.
4. Opens the room WebSocket and relays browser WebRTC offers, answers, and ICE candidates.
5. Starts with microphone audio, supports normal mute or press-and-hold walkie-talkie mode, and coordinates peer consent before adding video.
6. Updates call status, reconnect behavior, mute, camera, and hang-up controls.

Use `textContent` for user-provided values when creating UI elements. Do not insert usernames, room names, or server messages as raw HTML.

### `static/admin.html` and `static/admin.js`

`admin.html` contains empty sections for counts, account summaries, traffic, events, and errors. `admin.js` requests `/api/admin/overview` and `/api/admin/users`, then builds text-only rows. It shows a sign-in message when the API returns an unauthenticated response.

## Common change recipes

### Add an HTTP API route

1. Add or update a Pydantic request schema in `app/schemas.py`.
2. Add the route in the appropriate router/module.
3. Add `current_auth` or `csrf_protected` dependencies as required.
4. Enforce ownership and room membership in Python/database logic.
5. Update the browser caller and user-facing docs.
6. Add coverage in `tests/test_bluehub.py` and run the suite.

### Add a database field or table

1. Update `app/models.py`.
2. Create and inspect an Alembic migration.
3. Apply it to a backed-up development DB.
4. Update relevant tests and the database section in the docs.

### Change the UI

Edit the matching HTML/CSS/JavaScript files under `static/`. Keep DOM IDs used by `call.js` and `admin.js` in sync with their HTML, and run `node --check` on changed JavaScript files.

## Data and safety boundaries

The default local database and operational logs are in `clint_data/`. They are ignored by Git. Calls are not recorded. The admin summaries are visible to every signed-in account. WebSocket and rate-limit state are process-local. These facts should remain consistent across code, tests, and docs when the application changes.
