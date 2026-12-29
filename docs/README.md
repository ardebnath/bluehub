# BlueHub 2.3

BlueHub is a self-hosted browser app for private two-person rooms and voice or video calls. The Python server manages accounts, room membership, invitations, and WebRTC signalling. Call media is exchanged by the browsers and is not recorded by BlueHub.

## What is included

- Username and six to twelve digit PIN registration. PINs are stored as Argon2id hashes.
- Browser sessions in HttpOnly cookies, CSRF protection for changes, and revocable browser devices.
- Persistent rooms with a two active member limit.
- Room joining by owner-approved invitation request, room ID request, or one-use five-digit code.
- Audio-first WebRTC calls. The other participant must accept before video is enabled.
- A read-only service page at `/admin` on the same server. Any signed-in BlueHub account can view its summaries; no separate admin username or port is used. PINs and credentials are never shown.
- Local account database and operational logs under `clint_data/`, ignored by Git.

## Requirements

- Windows 10/11 or Linux.
- Python 3.11 or newer.
- A current browser. Microphone and camera use on phones requires HTTPS.

## Install and start on Windows

Open PowerShell in `D:\bluehub`:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If script activation is blocked in that terminal, run `Set-ExecutionPolicy -Scope Process Bypass`, then activate the environment again.

Keep existing local data when upgrading from a project-root `rooms.db`. The app now defaults to `clint_data/rooms.db`:

```powershell
New-Item -ItemType Directory -Force .\clint_data | Out-Null
if ((Test-Path .\rooms.db) -and -not (Test-Path .\clint_data\rooms.db)) {
  Copy-Item .\rooms.db .\clint_data\rooms.db
}
```

For a fresh setup, copy `.env.example` to `.env` if you want to edit settings. Defaults work for local use. Apply migrations and start exactly one server:

```powershell
python -m alembic upgrade head
python -m uvicorn app:app --host 127.0.0.1 --port 8000 --workers 1 --ws-max-size 131072
```

Open `http://127.0.0.1:8000/`, create an account, and sign in. Open the admin page at `http://127.0.0.1:8000/admin` or use **Admin overview** in the dashboard. Do not start a second Uvicorn process for the admin page.

Run one worker: active WebSocket connections are held in process memory and are not shared across workers.

## Joining a room

Create a room from the dashboard. The owner can invite someone with an invitation link, create a five-digit one-time code, or share the room ID.

- Invitation links and room ID entry create a request. The room owner approves or rejects it.
- A one-time code joins immediately if the room has capacity. It expires after ten minutes and can be used once.
- A room ID is an identifier, not an access credential.
- Rooms allow two active members. Revoked members no longer count toward capacity.

## Calls

Audio starts first. Each participant must allow microphone access. Use **Turn on walkie-talkie**, then press and hold **Hold to talk** to transmit; releasing the button mutes the microphone again. Turn the mode off to return to a normal open-mic call. During an audio call, one person can request video and the other must accept. Video and audio use browser WebRTC with DTLS-SRTP media encryption. STUN helps browsers establish a direct route; some networks need a configured TURN service.

`localhost` is suitable for local computer testing. Phone camera and microphone features require HTTPS. The project does not currently record calls or upload voice/video to the server.

## Configuration

The project root `.env` file is read at process startup. Existing process environment values take precedence. Restart the server after changing settings.

| Setting | Default | Purpose |
| --- | --- | --- |
| `BLUEHUB_DATA_DIR` | `clint_data/` | Database and local log directory |
| `BLUEHUB_DATABASE_URL` | SQLite in `clint_data/rooms.db` | SQLAlchemy database URL |
| `BLUEHUB_SESSION_SECONDS` | `2592000` | Session lifetime |
| `BLUEHUB_INVITATION_SECONDS` | `604800` | Invitation lifetime |
| `BLUEHUB_COOKIE_SECURE` | `false` | Set to `true` when serving over HTTPS |
| `PUBLIC_BASE_URL` | `http://127.0.0.1:8000` | Base URL in invitation links |
| `BLUEHUB_ALLOWED_ORIGINS` | same origin | Optional comma-separated origin allowlist |
| `BLUEHUB_STUN_URLS` | Google public STUN | Comma-separated STUN URLs |
| `BLUEHUB_TURN_URL` | empty | Optional TURN URL |
| `BLUEHUB_TURN_USERNAME` | empty | TURN username |
| `BLUEHUB_TURN_CREDENTIAL` | empty | TURN credential |

For a public or phone-accessible deployment, configure HTTPS, `PUBLIC_BASE_URL`, the exact allowed origin, and secure cookies. TURN settings are needed on some networks. Do not put permanent TURN credentials in source control.

## Database and local files

Alembic migrations are in `migrations/versions/`. Check the current revision with `python -m alembic current`; update it with `python -m alembic upgrade head`. Back up `clint_data/rooms.db` before schema changes.

The app writes `audit.jsonl`, `traffic.jsonl`, and `errors.jsonl` under `clint_data/`. The admin page reads summaries from these files and the database. PINs, session cookies, invite tokens, and device credentials are not written to those logs. The admin summary is available to every signed-in account, so keep the server private or behind an appropriate access boundary.

## Tests and checks

Run the automated suite from the project directory:

```powershell
python -m unittest discover -s tests -v
```

The tests use a temporary SQLite database. Also test calls on the actual browsers and networks you plan to use; automated tests cannot verify camera permissions or real-world ICE connectivity.

## Known limits

- Signalling state and rate limits are process-local; use one worker.
- Browser device credentials are in local storage, not a hardware-backed keystore.
- Calls are not recorded and no recording feature is implemented.
- Production deployment, automated backups, log rotation, two-phone validation, and independent security review remain operational work.
