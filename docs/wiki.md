# BlueHub 2.3 quick reference

## Start the app

From `D:\bluehub`, activate `.venv`, run `python -m alembic upgrade head`, and start one process:

```powershell
python -m uvicorn app:app --host 127.0.0.1 --port 8000 --workers 1 --ws-max-size 131072
```

The room app is `/`; the signed-in admin summary is `/admin` on the same port. Do not run a second admin server.

## User flows

### Accounts

Register with a username and six to twelve digit PIN. Sign in on each browser. Sessions use cookies; device credentials are revocable and browser-local.

### Rooms

Create a room and share an invitation, its room ID, or an owner-generated one-time code. Invitation and room-ID requests require owner approval. One-time codes expire after ten minutes and work once. Rooms have a two active member limit.

### Calls
 k
Open the same room from both accounts. Allow microphone access to call. Video begins only after the other person accepts a request. Phone microphone/camera access requires HTTPS; some network paths need TURN.

### Admin

Open `/admin` while signed in. It shows account names and event times, traffic summaries, database counts, and recent errors. There is no separate admin username check. Any signed-in account can see these summaries. PINs and credentials are not displayed.

## Configuration

Settings come from the project root `.env` file or process environment. See [README.md](README.md) for the complete variable list. The data directory defaults to `clint_data/`, including `rooms.db`, `audit.jsonl`, `traffic.jsonl`, and `errors.jsonl`.

## Main source map

| Path | Purpose |
| --- | --- |
| `app/main.py` | HTTP APIs, middleware, WebSocket and WebRTC signalling |
| `app/admin_server.py` | Same-server admin routes |
| `app/auth.py`, `app/security.py` | Sessions, CSRF, PIN and token handling |
| `app/models.py`, `app/database.py` | Persistent models and database setup |
| `static/call.js` | Dashboard and call behavior |
| `static/admin.js` | Admin summary rendering |
| `migrations/versions/` | Database schema history |
| `tests/test_bluehub.py` | Automated API and signalling tests |

## Limits

Signalling and rate limiting are process-local, so run one worker. BlueHub does not record calls. Production deployment, automated backups, log rotation, and independent security review remain operational work. See [ARCHITECTURE.md](ARCHITECTURE.md), [security.md](security.md), and [TROUBLESHOOTING.md](TROUBLESHOOTING.md) for details.
