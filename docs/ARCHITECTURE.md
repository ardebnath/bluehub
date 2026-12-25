# BlueHub — System Architecture

## 1. Overview

BlueHub is a private voice communication platform designed to support real-time audio calls between users on mobile phones and computers.

The system uses a Python backend for room management and signalling, a web-based frontend for the user interface, and WebRTC for real-time audio communication.

The initial development environment is a Windows PC. Raspberry Pi hosting is a possible future deployment option.

## 2. High-Level Architecture

```text
             User A (Mobile / PC)
                     |
                 Browser
                     |
              HTTPS / WSS
                     |
              BlueHub Server
                  (Python)
                     |
             WebSocket Signalling
                     |
              BlueHub Server
                     |
              WebSocket Signalling
                     |
                 Browser
                     |
             User B (Mobile / PC)

       User A  <--- WebRTC Audio --->  User B
                (when possible)
```

The backend coordinates the connection. WebRTC carries the audio between participants when a direct connection is possible. A TURN server may relay media when direct connectivity fails.

## 3. Technology Stack

| Component | Technology |
|---|---|
| Backend | Python |
| Web framework | FastAPI (if used in the current implementation) |
| Frontend | HTML, CSS, JavaScript |
| Signalling | WebSocket |
| Voice communication | WebRTC |
| Media encryption | DTLS-SRTP |
| NAT traversal | STUN / TURN |
| Public access during development | Cloudflare Tunnel |
| Development environment | Windows PC |
| Future hosting | Raspberry Pi |

## 4. Main Components

### Backend
Responsible for:
- Starting the BlueHub server.
- Managing communication rooms.
- Handling WebSocket connections.
- Exchanging WebRTC signalling messages.
- Validating room and invitation requests.

### Frontend
Responsible for:
- Displaying the BlueHub interface.
- Joining and leaving rooms.
- Requesting microphone permission.
- Managing call controls.
- Displaying connection status.

### WebRTC
Responsible for:
- Establishing real-time audio connections.
- Negotiating media sessions.
- Handling network connectivity.
- Encrypting media transport.

### Signalling Server
Responsible for exchanging:
- SDP offers.
- SDP answers.
- ICE candidates.
- Room-related events.

The signalling server does not normally carry the actual audio stream.

## 5. Connection Flow

1. User A opens BlueHub.
2. User A creates or joins a room.
3. The server validates the request.
4. User B joins the same room.
5. The server exchanges signalling messages between both users.
6. WebRTC negotiates the media connection.
7. Users communicate through the audio connection.
8. When a participant leaves, the connection and room state are updated.

## 6. Network Architecture

During development, Cloudflare Tunnel can expose the local development server to the internet.

For production:
- Use HTTPS and secure WebSockets.
- Configure STUN and TURN services.
- Protect room access.
- Apply connection and request limits.
- Monitor server availability.

A public tunnel is a development access method, not a complete production hosting solution.

## 7. Future Architecture

Potential improvements:
- Raspberry Pi deployment.
- Persistent room management.
- User authentication.
- Group audio calls.
- TURN server integration.
- Optional message system.
- Administrative dashboard.
- Better mobile interface.

## 8. Important Implementation Note

This document describes the intended architecture. Verify each component against the actual source code before treating it as implemented.

**BlueHub principle:** The server manages communication; WebRTC handles real-time media.

## BlueHub V2 implementation update

The current backend uses FastAPI, SQLAlchemy, Alembic, and SQLite. Rooms persist across disconnects and restarts. Room IDs are identifiers only. Signed-in users can request access by entering a room ID; the owner approves or rejects this request in the dashboard. Invitation links use the same owner approval rule. Authenticated WebSockets check active membership before relaying signalling. The server keeps active sockets in process memory, so run one Uvicorn worker. Calls use WebRTC DTLS-SRTP and are not recorded.

## Admin view and one-time room codes

An administrator username is configured with `BLUEHUB_ADMIN_USERNAME`. The admin panel lists usernames and signup/login/logout event times. It does not reveal PINs. The owner can issue a one-time five-digit code for a room; it expires after ten minutes and grants membership once. Joining by room ID remains an owner-approved request flow.
