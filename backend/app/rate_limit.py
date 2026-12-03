"""Small per-process limiter for sensitive endpoints without adding a dependency."""

from collections import defaultdict, deque
from threading import Lock
from time import monotonic

from fastapi import HTTPException, Request


class SlidingWindowLimiter:
    """Track request timestamps in bounded per-key sliding windows."""

    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, *, limit: int, window_seconds: int) -> None:
        """Record a request or reject it when its window has reached the limit."""
        now = monotonic()
        cutoff = now - window_seconds
        with self._lock:
            if len(self._events) > 5000:
                stale_before = now - 3600
                for old_key, old_events in list(self._events.items()):
                    if not old_events or old_events[-1] <= stale_before:
                        self._events.pop(old_key, None)
            events = self._events[key]
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= limit:
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Please wait and try again.",
                )
            events.append(now)

    def clear(self) -> None:
        """Clear development/test counters when the app fixture is reset."""
        with self._lock:
            self._events.clear()


limiter = SlidingWindowLimiter()


def limit_request(
    request: Request,
    scope: str,
    identifier: str,
    *,
    limit: int,
    window_seconds: int,
) -> None:
    """Apply a limit by route, source address and account identifier."""
    source = (
        request.client.host
        if request.client
        else "unknown"
    )
    limiter.check(
        f"{scope}:{source}:{identifier.strip().casefold()}",
        limit=limit,
        window_seconds=window_seconds,
    )
    # A second bucket slows password/OTP spraying across many account names.
    limiter.check(
        f"{scope}:source:{source}",
        limit=max(60, limit * 6),
        window_seconds=window_seconds,
    )
