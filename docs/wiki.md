# BlueHub — Project Wiki

> Private Voice Communication Platform  
> Project documentation and development reference  
> Version: V0.x Prototype  
> Documentation date: 24 December 2026

---

# 1. Introduction

## What is BlueHub?

BlueHub is a private, self-hosted voice communication platform developed using Python and modern web technologies.

Its primary purpose is to enable private voice communication between two people through a browser-based interface.

Users can access BlueHub using:
- Desktop computers.
- Android smartphones.
- Mobile browsers.
- Internet connections outside the local network.

The project aims to provide greater control over communication infrastructure, privacy, and server ownership.

## Core philosophy

- Privacy first.
- Self-hosted infrastructure.
- Minimal dependencies on third-party platforms.
- Simple user experience.
- Secure communication.
- Expandable architecture.

# 2. Project Objectives

The primary objectives are:

1. Build a functional private voice-calling platform.
2. Allow mobile-to-mobile communication.
3. Allow communication between mobile and desktop.
4. Generate invitation links for private rooms.
5. Establish encrypted voice communication.
6. Maintain control over the server and infrastructure.
7. Eventually operate the platform on dedicated hardware.
8. Build a foundation for future communication features.

# 3. Technology Stack

| Component | Technology |
|---|---|
| Backend | Python |
| Web framework | FastAPI |
| Frontend | HTML, CSS, JavaScript |
| Real-time signalling | WebSocket |
| Voice communication | WebRTC |
| Audio encryption | DTLS-SRTP |
| NAT traversal | STUN |
| Public access | Cloudflare Tunnel / ngrok |
| Development environment | Windows PC |
| Future hardware | Raspberry Pi |

# 4. System Architecture

## Architecture overview

BlueHub uses a hybrid architecture.

The Python server manages rooms and signalling, while WebRTC establishes the audio connection between participants.

### Communication flow

1. User opens the BlueHub webpage.
2. User creates or joins a private room.
3. Server generates or validates an invitation token.
4. Participants connect to the signalling WebSocket.
5. WebRTC exchanges connection information through the server.
6. Participants establish a peer-to-peer audio connection.
7. Audio travels through the WebRTC connection.

### Important distinction

The server handles signalling. Normal voice traffic travels directly between participants when a peer-to-peer connection succeeds.

A TURN relay may be necessary when direct connectivity is unavailable.

## Main components

### Backend — app.py
Responsibilities:
- Start the FastAPI application.
- Manage communication rooms.
- Validate invitation tokens.
- Handle WebSocket connections.
- Exchange WebRTC signalling messages.
- Manage participant connections.

### Frontend — HTML
Responsibilities:
- Display the BlueHub interface.
- Provide room creation and joining.
- Display calling controls.
- Present connection status.

### Frontend — static/call.js
Responsibilities:
- Manage WebSocket communication.
- Create RTCPeerConnection instances.
- Handle SDP offers and answers.
- Exchange ICE candidates.
- Capture microphone audio.
- Manage audio playback.
- Handle connection events.

### Styling — static/style.css
Responsibilities:
- Interface styling.
- Responsive layouts.
- Mobile compatibility.
- Visual identity.

# 5. Core Features

## Implemented or demonstrated

- Python-based server.
- FastAPI application.
- WebSocket signalling.
- WebRTC audio architecture.
- Two-person communication rooms.
- Tokenized invitation links.
- Local server testing.
- Public tunnel access testing.
- Mobile browser interface development.

## Planned features

- Accept and Reject calling controls.
- Call duration timer.
- Improved microphone controls.
- Connection status indicators.
- Token expiration.
- Peer identity verification.
- Signalling rate limiting.
- TURN server integration.
- Multiple independent rooms.
- Improved mobile interface.

# 6. Privacy and Security

Security is a fundamental part of BlueHub.

## Existing security mechanisms

### WebRTC encryption
WebRTC uses DTLS-SRTP to protect media communication.

### HTTPS
Public access should use HTTPS through a properly configured tunnel or deployment.

### Invitation tokens
Room invitation tokens act as credentials for joining a private room.

## Security limitations

The current prototype should not yet be considered a fully verified end-to-end private communication system.

Important remaining work:

- Verify participant identities.
- Introduce expiring invitation tokens.
- Prevent unauthorized room access.
- Implement WebSocket signalling rate limits.
- Validate signalling messages.
- Protect against replay and token abuse.
- Establish an independently verifiable peer connection identity.

**Security target:** BlueHub V1.0 — encrypted voice + independently verifiable peer connection.

# 7. Server Infrastructure

## Current infrastructure

The development server currently runs on a Windows PC.

Public access has been tested using tunnelling software.

### Cloudflare Tunnel
Used to expose the local development server to the internet.

A Quick Tunnel encountered HTTP 429 issues during testing.

### ngrok
Used as an alternative for public testing.

## Future infrastructure

Raspberry Pi is a possible future server platform.

Potential responsibilities:
- Run the Python backend continuously.
- Manage communication rooms.
- Handle signalling.
- Provide a permanent server endpoint.
- Operate independently of the development PC.

The Raspberry Pi deployment is a future plan, not an existing deployment.

# 8. Project Directory Structure

Proposed organized structure:

```text
BlueHub/
│
├── app.py
├── requirements.txt
├── .env
├── README.md
│
├── static/
│   ├── style.css
│   └── call.js
│
├── templates/
│   └── index.html
│
├── docs/
│   ├── README.md
│   ├── ARCHITECTURE.md
│   ├── SECURITY.md
│   ├── ROADMAP.md
│   └── TROUBLESHOOTING.md
│
└── tests/
    └── test_rooms.py
```

This is the proposed organization. It does not imply that every listed file already exists.

# 9. Development Roadmap

## Phase 1 — Foundation
- Python server.
- FastAPI setup.
- Basic webpage.
- Local server testing.

Status: Demonstrated.

## Phase 2 — Communication
- Room creation.
- Invitation links.
- WebSocket signalling.
- WebRTC audio.

Status: Prototype demonstrated.

## Phase 3 — Mobile Experience
- Mobile-to-mobile testing.
- Responsive calling interface.
- Accept and Reject controls.
- Call timer.
- Microphone controls.

Status: In development.

## Phase 4 — Security
- Peer identity verification.
- Expiring tokens.
- Signalling validation.
- Rate limiting.
- Security testing.

Status: Planned.

## Phase 5 — Infrastructure
- Raspberry Pi deployment.
- Persistent server operation.
- Stable public endpoint.
- TURN infrastructure.

Status: Planned.

## Phase 6 — BlueHub V1.0
- Reliable voice communication.
- Verified peer identity.
- Improved privacy.
- Stable mobile experience.
- Production deployment.

Status: Future target.

# 10. Troubleshooting

## Server starts but webpage does not open
- Check whether the FastAPI server is running.
- Verify the host and port.
- Check the browser URL.
- Inspect terminal errors.

## Cloudflare Tunnel does not work
- Check whether cloudflared is installed.
- Verify PATH configuration.
- Check tunnel output.
- Check whether the local server is accessible.

## WebRTC connection fails
- Check browser microphone permissions.
- Inspect WebSocket connectivity.
- Check ICE candidate exchange.
- Check STUN configuration.
- Consider TURN relay requirements.

## Mobile calling does not work
- Verify HTTPS access.
- Check microphone permissions.
- Test both devices on separate networks.
- Inspect browser console errors.

# 11. Development Principles

BlueHub should follow these principles:

1. Keep backend and frontend responsibilities separate.
2. Use modular Python code.
3. Avoid unnecessary third-party dependencies.
4. Never expose private credentials in frontend code.
5. Never commit `.env` files.
6. Validate all room and signalling requests.
7. Test on actual mobile devices.
8. Document every significant architectural change.
9. Do not claim end-to-end security without verification.
10. Maintain backwards compatibility when practical.

# 12. Future Possibilities

Potential future development:

- Text messaging.
- User profiles.
- Contact management.
- Private group communication.
- Voice call history.
- Desktop application.
- Push notifications.
- Multiple server nodes.
- Self-hosted administration dashboard.

These are ideas, not confirmed V1.0 requirements.

# 13. Project Status

| Area | Current status |
|---|---|
| Python backend | Demonstrated |
| FastAPI | Implemented |
| WebSocket | Implemented |
| WebRTC architecture | Demonstrated |
| Two-person rooms | Prototype |
| Invitation links | Prototype |
| Public tunnelling | Tested |
| Mobile experience | In development |
| Peer verification | Planned |
| TURN server | Planned |
| Raspberry Pi | Future |
| Production deployment | Not completed |

# 14. Project Vision

BlueHub is intended to become a privately controlled communication system.

The long-term goal is not simply to create a webpage that makes calls.

It is to build an independent communication infrastructure that the project owner can operate, maintain, secure, and expand.

**BLUEHUB — Your Server. Your Communication. Your Control.**

# BlueHub V2 implementation update

The dashboard lists persistent rooms for authorized members. A user can join through an invitation or enter a room ID to request membership. In both cases the owner approves or rejects the request. Room IDs are not credentials. Room membership is stored separately from live WebSocket connections. WebSockets authenticate the session and verify membership before relaying WebRTC offer, answer, ICE, or video consent messages. Voice starts first; both people must consent before video signalling is allowed.

Install dependencies, migrate the database, and start Uvicorn using the commands in the project README. Keep one worker. Mobile microphone and camera use requires HTTPS.
