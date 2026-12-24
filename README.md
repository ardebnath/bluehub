# BlueHub

BlueHub is a small, private voice room for two people. FastAPI hosts the page and room signalling; browsers carry the voice directly over WebRTC audio. The server does not receive or record call audio.

## Features

- Cryptographically random room IDs and 256 bit invitation tokens.
- SQLite room expiry, token hashes, atomic two participant admission, and empty room cleanup.
- WebSocket authentication in the first message, validated signalling, per IP rate limits, and security headers.
- Voice only WebRTC, microphone mute, connection state feedback, ICE restart attempts, and buffered ICE candidates.
- Optional safety code derived from the negotiated SHA 256 DTLS fingerprints. Each person must compare it over another trusted channel and confirm manually.
- Responsive mobile UI with copy and native share actions.

## Architecture and limits

`app.py` serves the app, creates rooms, stores room records in `rooms.db`, and relays only offer, answer, and ICE signalling. `static/call.js` manages browser WebRTC audio. `security/identity.py` contains the matching fingerprint code helper used by tests.

Run one Uvicorn worker. The active WebSocket objects are process local, so multiple workers or multiple server machines would need a shared signalling layer. SQLite persists invitation records through a server restart, but the room is deleted after all participants leave. By default, a room invitation expires after 24 hours.

WebRTC normally encrypts media with DTLS SRTP. That protects the media transport but does not authenticate a participant. The manual fingerprint comparison can help participants notice a changed connection; it is not a complete identity protocol and has not received an independent security review.

## Windows installation

Open the project folder in VS Code, then run these commands in the integrated PowerShell terminal:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process Bypass` in that terminal, then activate again. The environment variable lasts only for that terminal session.

## Configuration

Optional settings use environment variables. The defaults are suitable for local development; configure your public URL before using the service publicly.

```powershell
$env:BLUEHUB_ROOM_TTL_SECONDS = "86400"
$env:BLUEHUB_DATABASE_PATH = "D:\bluehub\rooms.db"
$env:BLUEHUB_STUN_URLS = "stun:stun.l.google.com:19302"
$env:BLUEHUB_ALLOWED_ORIGINS = "https://your-name.ngrok-free.app"
```

`BLUEHUB_ALLOWED_ORIGINS` is a comma separated exact origin allowlist. When it is unset, BlueHub accepts same-origin requests only. Restart Uvicorn after changing settings. Do not commit environment files or TURN credentials.

## Start the server

From the project folder with `.venv` active:

```powershell
python -m uvicorn app:app --host 0.0.0.0 --port 8000 --workers 1 --ws-max-size 131072
```

On the same PC, open `http://127.0.0.1:8000`. Microphone access generally requires HTTPS on phones; use ngrok below for remote testing.

## ngrok and Android

1. Install ngrok and authenticate it using the command from your ngrok account dashboard.
2. Keep BlueHub running, then open a second terminal and run `ngrok http 8000`.
3. Copy the HTTPS forwarding origin shown by ngrok, for example `https://your-name.ngrok-free.app`.
4. Stop and restart BlueHub with that origin configured:

```powershell
$env:BLUEHUB_ALLOWED_ORIGINS = "https://your-name.ngrok-free.app"
python -m uvicorn app:app --host 0.0.0.0 --port 8000 --workers 1 --ws-max-size 131072
```

5. Open the HTTPS ngrok URL on the first phone, create a room, and share the invitation link with one other person. Both phones need the same current ngrok URL. Allow microphone access when prompted. Only two active participants can join.

Treat an invitation link like a password: anyone with it can try to join until the room expires or is removed. Do not post it publicly. The token is placed in the URL fragment, which browsers do not send in the initial HTTP request, and the page removes it from the address bar after reading it.

## TURN for restrictive networks

STUN helps browsers discover a usable network route. Some carrier, office, or school networks require TURN to relay encrypted WebRTC packets. Use a reputable TURN provider that issues short lived credentials. Set its current URL and short lived username and credential in the BlueHub server environment:

```powershell
$env:BLUEHUB_TURN_URL = "turn:turn.example.net:3478?transport=udp"
$env:BLUEHUB_TURN_USERNAME = "short-lived-username"
$env:BLUEHUB_TURN_CREDENTIAL = "short-lived-credential"
```

The browser must receive TURN credentials to use the relay, so use credentials that expire quickly and rotate them. Do not put a provider's permanent account secret in these values or in `static/call.js`. BlueHub does not implement a TURN REST credential signer; configure a provider or service that generates temporary credentials before setting these variables. Restart BlueHub after updating them.

## Tests

Run the backend and fingerprint helper tests:

```powershell
python -m unittest discover -s tests -v
```

These cover room creation, hashed invitation tokens, invalid authentication, expiry, participant limits, signalling relay and validation, disconnect cleanup, rate limiting, security headers, and fingerprint code consistency.

## Manual phone checks

1. Start BlueHub and ngrok, set the public origin, then open the HTTPS URL on two Android phones.
2. On phone one, create a room and use Share invitation. Open it on phone two.
3. Confirm phone one reports a participant waiting, then start the call and allow the microphone on both phones.
4. Speak both ways, mute and unmute, confirm the timer advances, then end the call.
5. Start another call and compare the safety code through a separate trusted channel. Only tap the confirmation button after both displayed codes match.
6. Try the same invitation in a third browser; it should be rejected while two participants are connected. Close one participant and confirm the remaining screen reports the departure.
7. Test Wi Fi to mobile data or briefly disable a network to check the interruption and recovery messages.

## Troubleshooting

- **Microphone blocked:** use the HTTPS ngrok address, allow microphone access for the site, and reload the invitation.
- **No audio on Android:** tap the page after joining, check system media volume, and ensure another app is not holding the microphone.
- **Call does not connect:** both phones may be behind restrictive networks. Configure a TURN service with temporary credentials and retry.
- **Invitation unavailable:** it may be malformed, expired, already have two active participants, or the room may have been removed after everyone left.
- **ngrok URL changed:** update `BLUEHUB_ALLOWED_ORIGINS`, restart BlueHub, and share a newly created room link from the current URL.
- **Local tests fail importing FastAPI:** activate `.venv` and reinstall `requirements.txt`.

## Security notes

The signalling server validates message shapes and room access but is not an account or identity service. Room IDs are not secrets; invitation tokens grant access. Rate limits are in memory and scoped to one server process. Keep the process behind a trusted tunnel or HTTPS reverse proxy, run one worker, use temporary TURN credentials, and keep the host patched. No audio recording, video calling, user accounts, or custom encryption are implemented.
