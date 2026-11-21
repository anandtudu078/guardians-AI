"""Per-caller rate limiting for the public interception endpoint.

The gateway is a public HTTP surface that performs a database write per call,
so one runaway agent loop can exhaust the connection pool for every other
agent. Limits are enforced in-process with a sliding one-minute window, keyed
by API key when present and by client address otherwise.

This is intentionally dependency-free: a single process sees the whole window,
and the default limit is generous. Deployments that run several replicas can
put a shared limiter at the edge later without changing this contract.
"""

import threading
import time
from collections import deque
from typing import Deque, Dict, Optional

from app.core.config import settings
from fastapi import Header, HTTPException, Request, status

WINDOW_SECONDS = 60


class SlidingWindowRateLimiter:
    """Tracks request timestamps per identity inside a rolling window."""

    def __init__(self, limit_per_minute: int) -> None:
        self.limit_per_minute = limit_per_minute
        self._events: Dict[str, Deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, identity: str, now: Optional[float] = None) -> Optional[int]:
        """Record a request. Returns None when allowed, else seconds to wait."""
        now = time.monotonic() if now is None else now
        cutoff = now - WINDOW_SECONDS

        with self._lock:
            events = self._events.setdefault(identity, deque())
            while events and events[0] < cutoff:
                events.popleft()

            if self.limit_per_minute > 0 and len(events) >= self.limit_per_minute:
                return max(1, int(WINDOW_SECONDS - (now - events[0])) or 1)

            events.append(now)
            return None

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


limiter = SlidingWindowRateLimiter(settings.RATE_LIMIT_PER_MINUTE)


def enforce_rate_limit(
    request: Request,
    x_api_key: Optional[str] = Header(None, alias="x-api-key"),
) -> None:
    """FastAPI dependency: 429 when a caller exceeds the configured limit."""
    # Read the limit per request so configuration and tests can change it live.
    limiter.limit_per_minute = settings.RATE_LIMIT_PER_MINUTE
    if settings.RATE_LIMIT_PER_MINUTE <= 0:
        return

    identity = x_api_key or (
        request.client.host if request.client is not None else "unknown"
    )
    retry_after = limiter.hit(identity)
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded for this agent. Retry after the window resets.",
            headers={"Retry-After": str(retry_after)},
        )
