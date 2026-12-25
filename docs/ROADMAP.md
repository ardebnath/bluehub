# BlueHub — Development Roadmap

## Project Vision

Build a private, reliable, cross-device voice communication platform that can eventually run on self-hosted hardware.

The development approach is incremental: build, test, document, and improve each stage before moving forward.

## Phase 1 — Core Foundation

- [x] Create initial Python server.
- [x] Build initial HTML interface.
- [ ] Organise the project structure.
- [ ] Add configuration management.
- [ ] Add structured server logging.
- [ ] Add basic automated tests.

**Goal:** A stable application foundation.

## Phase 2 — Voice Communication

- [ ] Complete WebSocket signalling.
- [ ] Implement WebRTC offer/answer exchange.
- [ ] Implement ICE candidate exchange.
- [ ] Request microphone permission.
- [ ] Add connect and disconnect controls.
- [ ] Display connection status.
- [ ] Test calls between two devices.

**Goal:** Reliable one-to-one voice calls.

## Phase 3 — Invitations and Mobile Support

- [ ] Generate unique invitation links.
- [ ] Validate invitation tokens on the server.
- [ ] Add invitation expiration.
- [ ] Build a mobile-friendly interface.
- [ ] Improve microphone and audio controls.
- [ ] Test on Android browsers.
- [ ] Test using different internet connections.

**Goal:** Users can invite another person and communicate across devices.

## Phase 4 — Security and Reliability

- [ ] Enforce HTTPS/WSS for public access.
- [ ] Implement secure invitation tokens.
- [ ] Validate all incoming signalling messages.
- [ ] Add rate limiting.
- [ ] Add room access controls.
- [ ] Handle unexpected disconnections.
- [ ] Configure TURN relay support.
- [ ] Review privacy and data retention.
- [ ] Perform security testing.

**Goal:** Make BlueHub safer and more dependable.

## Phase 5 — Self-Hosted Server

- [ ] Research Raspberry Pi hardware compatibility.
- [ ] Select suitable hardware and storage.
- [ ] Install a supported Linux operating system.
- [ ] Deploy the Python backend.
- [ ] Configure network access.
- [ ] Configure HTTPS.
- [ ] Add automatic restart and monitoring.
- [ ] Test server performance.

**Goal:** Run BlueHub independently of the Windows development PC.

## Phase 6 — Advanced Features

- [ ] Group voice rooms.
- [ ] User accounts.
- [ ] Private room management.
- [ ] Contact or friend system.
- [ ] Optional text messaging.
- [ ] Call history, with privacy controls.
- [ ] Administrative dashboard.
- [ ] Improved error reporting.

**Goal:** Expand BlueHub into a complete communication platform.

## Release Milestones

| Version | Target |
|---|---|
| V0.1 | Initial server and web interface |
| V0.2 | Basic one-to-one voice calling |
| V0.3 | Invitation links and mobile support |
| V0.4 | Security and reliability improvements |
| V0.5 | Self-hosted deployment |
| V1.0 | Stable first public release |

## Development Rules

1. Finish and test one phase before moving to the next.
2. Do not mark a feature complete without testing it.
3. Keep secrets and API keys out of GitHub.
4. Document important changes.
5. Test on both mobile and desktop.
6. Prioritise security before public deployment.

**Long-term goal:** A reliable, private communication system that BlueHub can host and maintain independently.

## Current V2 status

Implemented: modular FastAPI app, SQLAlchemy/Alembic, PIN/session/device authentication, persistent rooms, invitation approval, room-ID access requests with owner approval, authenticated signalling, voice call flow, and video consent messages. Remaining validation: test on two physical Android phones, exercise network recovery and camera permissions, run concurrent membership and migration tests, configure production HTTPS/TURN, prepare the Raspberry Pi service and backups, and arrange independent security review.

## Added access and admin features

- [x] Join by room ID with owner approval.
- [x] One-time five-digit room code, ten-minute expiry, single use.
- [x] Configurable admin panel listing account names and signup/login/logout events without exposing PINs.
