# BlueHub 2.3 troubleshooting

## Port 8000 is already in use

Run exactly one BlueHub server. The room app and `/admin` page share port 8000; there is no port 8001 admin server. `[WinError 10048]` means another process already owns the port.

1. Check whether `http://127.0.0.1:8000/` already opens. If it does, use that running server and do not start another.
2. To restart it, press **Ctrl+C** in the terminal that started Uvicorn.
3. Start one process from `D:\bluehub`:

```powershell
python -m uvicorn app:app --host 127.0.0.1 --port 8000 --workers 1 --ws-max-size 131072
```

## Admin page says sign in

Open `/admin` on the same host and port as the room app, for example `http://127.0.0.1:8000/admin`. Sign in at the room app first, then reload the admin page. The data APIs use the normal session cookie; no `BLUEHUB_ADMIN_USERNAME` setting is used. `localhost` and `127.0.0.1` are different cookie hosts, so use the same hostname for both pages.

## Database does not open

- The default database is `clint_data/rooms.db`; the app creates the directory as needed.
- For an older install with a project-root `rooms.db`, copy it to `clint_data/rooms.db` before starting if the new path does not already contain a database.
- Apply schema updates with `python -m alembic upgrade head`.
- Keep a backup before migrations and do not delete the only copy of the database.

## Sign-in or session issues

- Usernames are case-insensitive; PINs must be six to twelve digits.
- The browser must accept cookies. The session cookie is HttpOnly and the CSRF cookie is used for changes.
- After changing `.env`, restart Uvicorn. Process environment values override `.env` values.
- Revoked or expired browser sessions require a new sign-in.

## Room ID request is not visible

Room IDs do not grant access by themselves. The other signed-in user submits a request, and the room owner approves or rejects it under **Requests to join**. Refresh the owner dashboard if the request list is stale. A full room cannot accept another active member.

## One-time code does not work

The owner can create a code only while the room has capacity. Codes contain five digits, expire after ten minutes, and work once. Ask the owner to make a fresh code if it expired or was already used. Repeated guesses are rate-limited.

## Call connects without audio

1. Allow microphone access in both browsers and check the selected operating-system input/output devices.
2. Confirm both people are in the same room and the call status shows the peer connected.
3. Test each direction separately and inspect browser console and WebRTC diagnostics for device or ICE errors.
4. Phones require HTTPS. If direct connectivity fails across networks, configure a TURN service.

## Video request fails

Video requires the other participant to accept first. After acceptance, allow camera access. The room page must be served from HTTPS on phones; localhost is a secure context on a development computer.

## Tunnel or public access fails

- Confirm the local app works at `http://127.0.0.1:8000/` first.
- Point the tunnel to local port 8000.
- Set `PUBLIC_BASE_URL` to the public HTTPS origin, include that exact origin in `BLUEHUB_ALLOWED_ORIGINS`, and set `BLUEHUB_COOKIE_SECURE=true` before starting the app.
- Configure TURN when the two networks cannot establish a direct WebRTC route.

A tunnel does not replace TLS configuration, access control, backups, or server hardening.

## Logs

Inspect the Uvicorn terminal and the local files `clint_data/errors.jsonl`, `clint_data/traffic.jsonl`, and `clint_data/audit.jsonl`. Logs omit credentials and PINs but still reveal operational activity; keep the directory private. Call media recordings are not created.
