# BlueHub release notes

## 2.3

- Consolidated the room app and admin page into one Uvicorn server on port 8000.
- Replaced the separate admin username setting with the normal signed-in BlueHub session. The `/admin` summaries are available to any signed-in account.
- Standardized local SQLite and JSON Lines storage under `clint_data/` and ignored that directory in Git.
- Documented persistent two-member rooms, owner-approved room-ID and invitation requests, and one-use five-digit room codes.
- Documented audio-first WebRTC calling, peer-approved video, deployment requirements, and the fact that calls are not recorded.
- Updated the architecture, security notes, wiki, setup guide, roadmap, and troubleshooting instructions to match the 2.3 implementation.

## Earlier versions

Older draft documentation was removed because it described prototype behavior and separate admin-server setup that no longer applies. The current setup and behavior are described in [README.md](README.md).
