# BlueHub 2.3 security and privacy notes

## Scope

BlueHub is a self-hosted development application. It has not had an independent security review. Do not treat it as suitable for high-risk or regulated communications without deployment hardening and review.

## Implemented protections

- Account PINs are hashed with Argon2id; the stored value is not reversible.
- Session tokens are stored server-side as hashes and sent in HttpOnly, SameSite cookies. Secure cookies can be enabled with `BLUEHUB_COOKIE_SECURE=true` for HTTPS.
- State-changing HTTP requests check a CSRF token.
- Browser device credentials can be revoked. The browser keeps them in local storage, which is not a hardware-backed keystore.
- Room IDs do not grant access. HTTP room actions and WebSocket signalling check authentication and room membership.
- Database constraints enforce a maximum of two active room members.
- Invitation and one-time join-code values are stored as hashes. Five-digit codes expire after ten minutes and are one-use; attempts are rate-limited in the running process.
- WebRTC media uses DTLS-SRTP. Video signalling is blocked until the other participant accepts the request.
- Audit, traffic, and error logs omit PINs, session cookies, invite tokens, and device credentials.

## Admin summaries

The read-only admin page is `/admin` on the same server. Its data APIs require a normal signed-in BlueHub session, but there is no separate administrator identity check: any signed-in account can view usernames, account event times, traffic summaries, database counts, and recent errors. Keep the server limited to trusted users if this visibility is not appropriate for every account.

## Media and data

Audio and video are exchanged by browsers through WebRTC, directly when possible or through a configured TURN relay. BlueHub does not record calls and does not store voice or video files. SQLite and JSON Lines logs are stored under `clint_data/` by default. That directory is excluded from Git, but operators must still protect it, back it up, and choose a retention policy.

## Deployment requirements and limits

- Use HTTPS for public access and for camera/microphone use on phones. Set secure cookies and an exact allowed-origin list.
- Keep one Uvicorn worker. WebSocket connections and rate-limit state are process-local.
- Configure TURN for networks where direct ICE connectivity fails. Do not commit permanent TURN credentials.
- A tunnel is only a network route; it does not replace access controls, firewall rules, monitoring, or backups.
- Logs currently have no built-in rotation, and rate limits reset when the app restarts.
- The manual fingerprint comparison aid is not a verified identity system.

## Operational checklist

1. Keep `.env`, `clint_data/`, database backups, and TURN credentials private and out of version control.
2. Back up the SQLite database before migrations and verify that backups can be restored.
3. Use HTTPS, exact origins, and `BLUEHUB_COOKIE_SECURE=true` outside localhost development.
4. Review dependencies and server logs regularly.
5. Validate two-device calling and recovery behavior on the actual networks and browsers in use.
6. Arrange independent security review before relying on BlueHub for sensitive communications.

## Reporting a vulnerability

Report suspected vulnerabilities privately to the project maintainer. Include the affected version, reproduction steps, and impact. Do not include real PINs, session cookies, invite codes, or private call data in reports.
