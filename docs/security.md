# BlueHub Security Policy

**Project:** BlueHub  
**Document:** Security Policy  
**Version:** 1.0  
**Status:** Development

---

## 1. Security Overview

BlueHub is a private, self-hosted voice communication platform designed to provide secure communication between connected participants.

Security and privacy are fundamental design requirements.

The project aims to protect:
- Voice communication.
- Room access.
- Invitation links.
- Signalling connections.
- Server credentials.
- Participant identities.

**Important:** BlueHub is currently a development prototype. It has not undergone an independent security audit.

## 2. Security Architecture

### 2.1 WebRTC Encryption

BlueHub uses WebRTC for real-time audio communication.

WebRTC provides:
- DTLS for securing connection establishment.
- SRTP for encrypting audio media.
- Secure key negotiation for media sessions.

These protections apply when the WebRTC connection is correctly configured.

### 2.2 HTTPS

All public communication should use HTTPS.

HTTPS protects:
- Webpage access.
- API communication.
- WebSocket signalling when using WSS.
- Invitation and room-related requests.

Unencrypted public HTTP connections must not be used in production.

### 2.3 WebSocket Security

The signalling server must validate incoming WebSocket connections.

Required protections:
- Authenticate room access.
- Validate incoming messages.
- Restrict unauthorized connections.
- Apply connection limits.
- Prevent room impersonation.
- Handle disconnected participants safely.

## 3. Invitation Link Security

Invitation links provide access to private communication rooms.

Required security measures:

1. Generate cryptographically secure random tokens.
2. Avoid predictable room identifiers.
3. Implement token expiration.
4. Validate tokens on the server.
5. Prevent unauthorized room access.
6. Avoid exposing tokens in application logs.
7. Revoke compromised invitations.

Invitation links should be treated as sensitive credentials.

## 4. Server Security

The BlueHub server must follow these requirements:

- Never expose secret API keys in frontend JavaScript.
- Store credentials in environment variables.
- Never upload `.env` files to GitHub.
- Keep Python dependencies updated.
- Restrict administrative access.
- Validate all client input.
- Use appropriate firewall rules.
- Monitor unexpected server activity.

## 5. Privacy Policy Principles

BlueHub follows these intended privacy principles:

- No unnecessary collection of personal information.
- No unnecessary storage of voice recordings.
- No public exposure of private room information.
- No sharing of private communication data with unrelated services.
- Minimal server-side retention.

Actual data collection and retention must be verified against the implemented application.

## 6. Threat Model

Potential threats include:

| Threat | Required protection |
|---|---|
| Unauthorized room access | Secure invitation tokens |
| Token theft | Expiration and revocation |
| Man-in-the-middle attacks | HTTPS and WebRTC security |
| Signalling abuse | Validation and rate limiting |
| Server compromise | Server hardening |
| Credential exposure | Environment variables |
| Room impersonation | Participant authentication |
| Denial of service | Connection and request limits |

## 7. End-to-End Encryption Considerations

WebRTC encrypts media transport, but this alone does not prove independently verified end-to-end identity.

BlueHub must eventually implement a verifiable peer identity mechanism.

Future security improvements:
- Cryptographic participant identities.
- Fingerprint verification.
- Secure session establishment.
- Protection against signalling-server impersonation.
- Independent security review.

## 8. Responsible Disclosure

If you discover a security vulnerability:

1. Do not exploit it against other users.
2. Do not access private communication sessions.
3. Document the vulnerability.
4. Report it privately to the project maintainer.
5. Allow time for investigation and remediation.

Avoid publicly disclosing exploitable vulnerabilities before a fix is available.

## 9. Security Development Roadmap

### Current development
- HTTPS testing.
- WebRTC encryption.
- WebSocket signalling.
- Invitation-based room access.

### Planned improvements
- [ ] Cryptographically secure invitation tokens.
- [ ] Invitation expiration.
- [ ] Token revocation.
- [ ] WebSocket authentication.
- [ ] Signalling rate limiting.
- [ ] Input validation.
- [ ] Peer identity verification.
- [ ] Security event logging.
- [ ] Dependency vulnerability checks.
- [ ] Independent security audit.

## 10. Production Security Requirements

BlueHub must not be considered production-ready until:

- All public connections use HTTPS/WSS.
- Room authorization is verified.
- Invitation tokens are secure and revocable.
- Signalling input is validated.
- Rate limiting is implemented.
- Credentials are protected.
- Peer identity verification is addressed.
- Security testing is completed.

## 11. Disclaimer

BlueHub is an actively developed software project.

No guarantee of absolute security is provided. Users should not rely on the current prototype for highly sensitive or confidential communications.

Security claims must reflect tested and verified implementation.

---

**BlueHub Security Principle**

*Private by design. Secure by implementation. Verified by testing.*

## BlueHub V2 implementation update

PINs use Argon2id hashes. Browser sessions use HttpOnly, SameSite cookies with CSRF checks for state-changing HTTP requests. Device credentials are revocable and stored by the browser in local storage, which is not hardware-backed. Room IDs do not grant access. Both invitation-based requests and room-ID requests require owner approval; WebSocket signalling checks the authorized membership. Room capacity is two active members, enforced by SQLite triggers. Rate limits are process-local. HTTPS/WSS and temporary TURN credentials are required for public phone testing. The manual DTLS fingerprint code is a comparison aid, not permanent identity proof.

## Client data folder

`clint_data/` is a private local data directory and is excluded from Git. The app writes a JSON Lines audit log there. It does not currently create voice or video recordings; browser media is not uploaded to the server.

## Admin and room access PINs

Configure `BLUEHUB_ADMIN_USERNAME` to enable the admin account/event panel. The panel only returns usernames and event timestamps. Account PINs are Argon2 hashes and are never returned. One-time room codes contain five digits, expire after ten minutes, are hashed in SQLite, and grant one membership once. Keep the Uvicorn host private or behind HTTPS because the code space is intentionally small and attempt limits apply.
