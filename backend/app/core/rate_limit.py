"""Per-caller rate limiting for the public interception endpoint.

The gateway is a public HTTP surface that performs a database write per call,
so one runaway agent loop can exhaust the connection pool for every other
agent. Two implementations exist:

* ``SlidingWindowRateLimiter`` keeps timestamps in this process. It is correct
  for local development and for a single worker, but N replicas each get their
  own window, so callers effectively receive N times the configured limit.
* ``DatabaseRateLimiter`` stores one counter row per (caller, minute) in the
  shared configuration database, so the limit holds across every replica.

``RATE_LIMIT_BACKEND`` selects between ``memory``, ``database``, and ``edge``
(an upstream gateway enforces the limit). Production refuses to start with the
in-process backend because it silently multiplies the limit.
"""

import hashlib
import logging
import threading
import time
from collections import deque
from typing import Deque, Dict, Optional

from app.core import metrics
from app.core.config import settings
from app.core.database import engine
from fastapi import Header, HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 60

# Identities are tracked in memory, so a public endpoint with many distinct
# callers would grow the map forever. When it exceeds this size, idle entries
# (no requests inside the current window) are swept on the next hit.
MAX_TRACKED_IDENTITIES = 1024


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
            events = self._events.get(identity)
            if events is None:
                events = deque()
                self._events[identity] = events
            while events and events[0] < cutoff:
                events.popleft()

            if self.limit_per_minute > 0 and len(events) >= self.limit_per_minute:
                return max(1, int(WINDOW_SECONDS - (now - events[0])) or 1)

            events.append(now)
            if len(self._events) > MAX_TRACKED_IDENTITIES:
                self._prune_idle(cutoff, keep=identity)
            return None

    def _prune_idle(self, cutoff: float, *, keep: str) -> None:
        """Drop identities whose last request fell outside the window."""
        stale = [
            key
            for key, events in self._events.items()
            if key != keep and (not events or events[-1] < cutoff)
        ]
        for key in stale:
            del self._events[key]

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


_UPSERT_SQL = text(
    """
    INSERT INTO rate_limit_counters (identity, window_start, count)
    VALUES (:identity, :window_start, 1)
    ON CONFLICT (identity, window_start)
    DO UPDATE SET count = rate_limit_counters.count + 1
    RETURNING count
    """
)

_CLEANUP_SQL = text(
    "DELETE FROM rate_limit_counters WHERE window_start < :cutoff"
)


class DatabaseRateLimiter:
    """Fixed one-minute windows stored in the shared database.

    The counter increment is a single atomic upsert, so concurrent requests
    from different replicas cannot both read the same count and both allow the
    request past the limit. If the database is unavailable the limiter falls
    back to a process-local window rather than failing the agent's call, which
    matches the gateway's fail-open posture for non-audit side effects.
    """

    def __init__(
        self,
        limit_per_minute: int,
        *,
        engine_: Optional[Engine] = None,
        clock=time.time,
    ) -> None:
        self.limit_per_minute = limit_per_minute
        self.engine = engine_ or engine
        self._clock = clock
        self._fallback = SlidingWindowRateLimiter(limit_per_minute)
        self._last_cleanup = 0.0
        self._cleanup_lock = threading.Lock()

    def hit(self, identity: str, now: Optional[float] = None) -> Optional[int]:
        if self.limit_per_minute <= 0:
            return None

        moment = self._clock() if now is None else now
        window_start = int(moment // WINDOW_SECONDS)
        key = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:32]

        try:
            with self.engine.begin() as connection:
                count = connection.execute(
                    _UPSERT_SQL,
                    {"identity": key, "window_start": window_start},
                ).scalar_one()
                self._maybe_cleanup(connection, window_start)
        except Exception as exc:
            logger.warning(
                "Shared rate-limit store unavailable; falling back to the in-process window: %s",
                exc,
            )
            self._fallback.limit_per_minute = self.limit_per_minute
            return self._fallback.hit(identity, now=moment)

        if count > self.limit_per_minute:
            return max(1, WINDOW_SECONDS - int(moment % WINDOW_SECONDS))
        return None

    def _maybe_cleanup(self, connection, window_start: int) -> None:
        """Delete expired windows at most once a minute per process."""
        now = self._clock()
        if now - self._last_cleanup < WINDOW_SECONDS:
            return
        with self._cleanup_lock:
            if now - self._last_cleanup < WINDOW_SECONDS:
                return
            connection.execute(_CLEANUP_SQL, {"cutoff": window_start - 1})
            self._last_cleanup = now


limiter = SlidingWindowRateLimiter(settings.RATE_LIMIT_PER_MINUTE)
database_limiter = DatabaseRateLimiter(settings.RATE_LIMIT_PER_MINUTE)


def _active_limiter():
    backend = settings.RATE_LIMIT_BACKEND
    if backend == "database":
        database_limiter.limit_per_minute = settings.RATE_LIMIT_PER_MINUTE
        return database_limiter
    if backend == "edge":
        return None
    limiter.limit_per_minute = settings.RATE_LIMIT_PER_MINUTE
    return limiter


def enforce_rate_limit(
    request: Request,
    x_api_key: Optional[str] = Header(None, alias="x-api-key"),
) -> None:
    """FastAPI dependency: 429 when a caller exceeds the configured limit."""
    if settings.RATE_LIMIT_PER_MINUTE <= 0:
        return

    active = _active_limiter()
    if active is None:
        # An upstream gateway or CDN is responsible for the limit.
        return

    identity = x_api_key or (
        request.client.host if request.client is not None else "unknown"
    )
    retry_after = active.hit(identity)
    if retry_after is not None:
        metrics.record_rate_limit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded for this agent. Retry after the window resets.",
            headers={"Retry-After": str(retry_after)},
        )
