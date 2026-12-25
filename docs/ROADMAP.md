# BlueHub 2.3 roadmap

## 2.3 release status

BlueHub 2.3 is the current documented application version. It uses one FastAPI server for rooms and the admin page.

### Shipped

- PIN-based accounts, browser sessions, CSRF checks, and device revocation.
- Persistent two-person rooms and owner-managed membership.
- Invitation requests and room-ID access requests with owner approval.
- One-use five-digit room join codes with ten-minute expiry.
- Authenticated WebSocket signalling and audio-first browser WebRTC calls.
- Explicit peer acceptance before video signalling.
- Same-server read-only admin summaries at `/admin` for signed-in accounts.
- SQLite/Alembic persistence and local audit, traffic, and error logs under `clint_data/`.
- Automated unit tests for core API and signalling behavior.

### Remaining validation and operations

- Validate calls on the supported desktop and Android browsers and across real networks.
- Configure and test HTTPS, origins, secure cookies, and TURN for the intended deployment.
- Add scheduled backups, restore checks, and log rotation.
- Review concurrent room membership and join-code behavior under load.
- Complete independent security review before sensitive or public use.

## Later work (not part of 2.3)

- Native Android client and hardware-backed device credentials.
- Group rooms, text messaging, push notifications, and call recording.
- Multi-process or multi-server signalling.
- Stronger peer identity verification.
- Managed hosting and automated operations.

These items are proposals, not implemented 2.3 features. Call recording in particular requires an explicit-consent design, retention controls, and a separate storage implementation.

## Release practice

Update the app version, migration notes, and all user-facing documentation together. Mark a feature complete only when its implementation and tests are present. Keep secrets and local account data out of source control.
