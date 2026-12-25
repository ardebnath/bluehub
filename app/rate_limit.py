from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque

_events: dict[tuple[str, str], deque[float]] = defaultdict(deque)
_lock = asyncio.Lock()


async def allow(key: tuple[str, str], limit: int, seconds: int) -> bool:
    now = time.monotonic()
    async with _lock:
        bucket = _events[key]
        while bucket and now - bucket[0] >= seconds:
            bucket.popleft()
        if len(bucket) >= limit:
            return False
        bucket.append(now)
        if len(_events) > 10000:
            for stale in list(_events)[:1000]:
                if not _events[stale] or now - _events[stale][-1] > 3600:
                    _events.pop(stale, None)
        return True


def reset_for_tests() -> None:
    _events.clear()
