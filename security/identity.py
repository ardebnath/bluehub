"""Helpers for the manually compared WebRTC DTLS fingerprint safety code.

This is a comparison aid, not an identity protocol. Both browser peers hash the
same sorted set of SHA-256 fingerprints from their negotiated descriptions.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable

FINGERPRINT_LINE = re.compile(r"^a=fingerprint:(sha-256)\s+([0-9A-F:]+)\s*$", re.IGNORECASE)


def fingerprints_from_sdp(sdp: str) -> tuple[str, ...]:
    if not isinstance(sdp, str) or not sdp:
        raise ValueError("SDP description is missing")
    values: set[str] = set()
    for line in sdp.splitlines():
        match = FINGERPRINT_LINE.fullmatch(line.strip())
        if not match:
            continue
        fingerprint = match.group(2).replace(":", "").upper()
        if not re.fullmatch(r"(?:[0-9A-F]{2}){32}", fingerprint):
            raise ValueError("Invalid SHA-256 DTLS fingerprint")
        values.add(f"sha-256:{fingerprint}")
    if not values:
        raise ValueError("No SHA-256 DTLS fingerprint found")
    return tuple(sorted(values))


def verification_code(local_sdp: str, remote_sdp: str) -> str:
    """Return the same 128-bit display code regardless of peer order."""
    combined: Iterable[str] = sorted((*fingerprints_from_sdp(local_sdp), *fingerprints_from_sdp(remote_sdp)))
    payload = "BlueHub-Safety-Code-v1|" + "|".join(combined)
    digest = hashlib.sha256(payload.encode("utf-8")).digest()[:16].hex().upper()
    return "-".join(digest[index:index + 4] for index in range(0, len(digest), 4))
