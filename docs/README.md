# BlueHub V2

BlueHub is a private communication app for two authorized people. It provides permanent rooms, username and PIN accounts, registered browser devices, voice calls, and video upgrades that require the other person’s consent.

## Features

- Username and PIN registration and sign in. PINs use Argon2id hashes.
- Server-side sessions in HttpOnly, SameSite cookies with CSRF checks on changes.
- Browser device credentials can be revoked from the device list.
- Permanent SQLite rooms with owner-controlled invitations and approval.
- A database trigger enforces the two active member limit.
- Authenticated WebSocket signalling and browser-to-browser WebRTC media.
- Audio is the initial call mode. Video requests need explicit acceptance.
- No call recordings. Call rows contain only start/end time and call type.
- Optional manual WebRTC fingerprint comparison. This is a connection safety check, not proof of identity.

## Requirements

- Windows 10/11 or a current Linux system.
- Python 3.11 or newer.
- PowerShell on Windows.
- For phone microphone and camera access, serve BlueHub through HTTPS. Localhost is suitable for PC testing; phones need a trusted HTTPS tunnel or deployment.

## Start on Windows

Open PowerShell in the project directory (`D:\bluehub`). Create and activate a virtual environment:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, allow it for the current terminal only:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
```

Keep the existing database under the private data directory and back it up before migration. This also imports an older project-root `rooms.db` if present:

```powershell
New-Item -ItemType Directory -Force .\clint_data | Out-Null
if ((Test-Path .\rooms.db) -and -not (Test-Path .\clint_data\rooms.db)) {
  Copy-Item .\rooms.db .\clint_data\rooms.db
}
if (Test-Path .\clint_data\rooms.db) {
  Copy-Item .\clint_data\rooms.db .\clint_data\rooms-before-v2.db
}
```

Apply the database migration:

```powershell
python -m alembic upgrade head
```

Start BlueHub:

```powershell
python -m uvicorn app:app --host 127.0.0.1 --port 8000 --workers 1 --ws-max-size 131072
```

Open <http://127.0.0.1:8000>. Register a username and a six to twelve digit PIN, then create a room. Share its invitation with the second person. They register or sign in, request access, and wait for the room owner to approve them. Approved members can sign in later and reopen the room from the dashboard.

You can also request membership by entering the room's 10-character room ID in **Join by room ID** on the dashboard. The room owner sees the request in **Requests to join** and must approve it. A room ID does not grant access by itself.

Keep one Uvicorn worker. Active WebSocket connections are held in process memory, so multiple workers would not share signalling state.

## Environment settings

Settings are read from the project root `.env` file and process environment when each server starts. Process environment values take precedence.

| Variable | Default | Purpose |
| --- | --- | --- |
| `BLUEHUB_DATA_DIR` | `clint_data/` | Local account data, audit logs, and default database directory |
| `BLUEHUB_DATABASE_URL` | SQLite at `clint_data/rooms.db` | SQLAlchemy database URL |
| `BLUEHUB_ADMIN_USERNAME` | unset | Existing BlueHub username allowed to use the separate admin site |
| `BLUEHUB_SESSION_SECONDS` | `2592000` | Session lifetime in seconds |
| `BLUEHUB_INVITATION_SECONDS` | `604800` | Invitation lifetime in seconds |
| `BLUEHUB_COOKIE_SECURE` | `false` | Set to `true` when using HTTPS |
| `PUBLIC_BASE_URL` | `http://127.0.0.1:8000` | Base URL placed in invitation links |
| `BLUEHUB_ALLOWED_ORIGINS` | same origin | Comma-separated exact origin allowlist |
| `BLUEHUB_STUN_URLS` | Google public STUN | Comma-separated STUN URLs |
| `BLUEHUB_TURN_URL` | empty | Optional TURN server URL |
| `BLUEHUB_TURN_USERNAME` | empty | Short-lived TURN username |
| `BLUEHUB_TURN_CREDENTIAL` | empty | Short-lived TURN credential |

For a temporary HTTPS tunnel, set its current origin and base URL before starting the server:

```powershell
$env:PUBLIC_BASE_URL = "https://your-current-name.ngrok-free.app"
$env:BLUEHUB_ALLOWED_ORIGINS = $env:PUBLIC_BASE_URL
$env:BLUEHUB_COOKIE_SECURE = "true"
python -m uvicorn app:app --host 127.0.0.1 --port 8000 --workers 1 --ws-max-size 131072
```

In a second terminal, run `ngrok http 8000`, copy the HTTPS address from ngrok, update the two URL variables, and restart BlueHub. Temporary ngrok URLs can change. Do not put permanent TURN credentials in source files. Keep BlueHub behind HTTPS and a deliberate tunnel or reverse proxy configuration.

## Database migrations

The migration renames the old `rooms` table to `legacy_rooms_v1`, preserving it for inspection. Old `participants` rows represented live sockets only and are not kept. The new `rooms` table stores permanent rooms. Run:

```powershell
python -m alembic upgrade head
python -m alembic current
```

To make a migration after changing SQLAlchemy models:

```powershell
python -m alembic revision --autogenerate -m "describe the schema change"
```

Review generated migrations and keep a database backup before applying schema changes.

## Android phone checks

1. Start BlueHub and ngrok as above.
2. Open the current HTTPS address on both phones.
3. Register two accounts. On phone one, create a room and share the invitation.
4. On phone two, open the link, sign in or register, and request room access.
5. Approve the request on phone one. Both dashboards should list the room.
6. Open the room on both devices. The owner starts the voice call; accept microphone access on both.
7. Check two-way audio, mute, end call, and reopen the room after signing out and back in.
8. During a voice call, request video. The other user can accept or decline. Camera access is requested only after acceptance.

Phones need HTTPS for camera and microphone APIs. Some mobile networks require TURN for WebRTC media. BlueHub provides TURN settings when all three TURN environment variables are configured.

## Tests

Run from the project directory:

```powershell
python -m unittest discover -s tests -v
```

Tests use an isolated temporary SQLite database and cover account hashing, sessions, CSRF, rooms, invitations, capacity enforcement, WebSocket access and signalling, call records, and video consent messages.

## Raspberry Pi notes

Use Raspberry Pi OS Lite 64-bit, Python 3.11+, a virtual environment, and reliable storage. Copy the project and a database backup to the Pi, install `requirements.txt`, set variables through a root-readable systemd environment file, and run one Uvicorn worker behind a TLS tunnel or reverse proxy. Set up systemd restart behavior and scheduled SQLite backups before relying on the Pi as an always-on server. Do not expose the Pi directly to the public internet without a deliberate firewall and HTTPS setup.

## Security and current limits

- Browser device credentials live in local storage. Browser storage is not a hardware-backed keystore; Android Keystore integration needs a native Android client.
- Rate limits are held in process memory and reset when the app restarts.
- Signalling is process-local and requires one server worker.
- Session renewal is available through `/api/auth/renew`; the UI currently asks the user to sign in again when the session expires.
- Calls use standard WebRTC DTLS-SRTP media encryption. Fingerprint comparison requires a separate trusted channel and does not identify a person by itself.
- Video consent gates video SDP relay. Users can turn their local camera off after enabling video.
- Public deployment, independent security review, backup automation, and real Android device testing remain operational tasks.

## Local logs and recordings

The server writes privacy-limited account and security audit events to `clint_data/audit.jsonl`. PINs, passwords, session cookies, invite tokens, and device credentials are excluded. The `clint_data/` directory and common logs, database backups, private keys, and media files are ignored by Git.

BlueHub does not currently record calls. Voice and video travel directly between browsers, so there are no server-side voice or video recording files. Recording needs a separate explicit-consent and storage implementation before it can be enabled.

## Admin site and one-time room code

The room app and the read-only admin site use separate ports. Set the administrator to an existing BlueHub username in the project root `.env` file:

```dotenv
BLUEHUB_ADMIN_USERNAME=ard
```

The username must already have a BlueHub account. PINs are stored as Argon2id hashes and cannot be viewed or recovered from the admin site. If the configured username is not registered, register that username through the normal BlueHub sign-up page first.

Start the room server in the first PowerShell window:

```powershell
Set-Location D:\bluehub
.\.venv\Scripts\Activate.ps1
python -m uvicorn app:app --host 127.0.0.1 --port 8000 --workers 1 --ws-max-size 131072
```

Start the admin server in a second PowerShell window:

```powershell
Set-Location D:\bluehub
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.admin_server:admin_app --host 127.0.0.1 --port 8001 --workers 1
```

Sign in at `http://127.0.0.1:8000`, then open `http://127.0.0.1:8001/`. Use the same host name for both URLs; cookies are scoped to the host, so do not sign in using `localhost` and then open the admin page using `127.0.0.1` (or the reverse). Restart both servers after changing `.env`. The admin site shows account names and event times, aggregate traffic, database counts, and recent errors. It does not expose credentials or PINs.

Room owners can create a one-time five-digit code from a room card. Share it with the other signed-in user, who enters it in **Join with one-time 5-digit code**. Codes expire after ten minutes and can be used once. Joining by room ID remains available and requires owner approval.
