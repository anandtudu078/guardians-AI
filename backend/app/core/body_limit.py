"""Request body size guard.

``/v1/intercept/`` accepts an arbitrary JSON ``parameters`` object and persists
it, so an agent (or an unauthenticated caller, while key enforcement is off) can
post a multi-megabyte body that is traversed recursively and written to a JSON
column. Rate limiting caps request count, not size, so a single oversized body
is enough to exhaust memory or the database.

The guard is an ASGI middleware rather than an endpoint dependency because the
body is already parsed by the time a dependency runs. A declared
``Content-Length`` over the limit is rejected without reading anything; a
chunked body has no length to inspect, so it is buffered while counted and
aborted as soon as it crosses the limit.
"""

import json
from typing import Awaitable, Callable, List, Optional

Scope = dict
Message = dict

Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

TOO_LARGE_DETAIL = "Request body exceeds the configured size limit."


def _header(scope: Scope, name: bytes) -> Optional[bytes]:
    for key, value in scope.get("headers", []):
        if key.lower() == name:
            return value
    return None


def _declared_length(scope: Scope) -> Optional[int]:
    raw = _header(scope, b"content-length")
    if raw is None:
        return None
    try:
        length = int(raw)
    except ValueError:
        return None
    return length if length >= 0 else None


async def _send_too_large(send: Send, max_bytes: int) -> None:
    body = json.dumps(
        {"detail": f"{TOO_LARGE_DETAIL} The maximum is {max_bytes} bytes."}
    ).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode("ascii")),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class BodySizeLimitMiddleware:
    """Reject HTTP request bodies larger than ``max_bytes`` with a 413."""

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # A non-positive limit disables the guard, matching RATE_LIMIT_PER_MINUTE.
        if scope["type"] != "http" or self.max_bytes <= 0:
            await self.app(scope, receive, send)
            return

        declared = _declared_length(scope)
        if declared is not None:
            if declared > self.max_bytes:
                await _send_too_large(send, self.max_bytes)
                return
            # The declared length is within budget; stream it straight through.
            await self.app(scope, receive, send)
            return

        # No usable Content-Length (chunked upload). Buffer while counting so an
        # unbounded stream cannot bypass the limit.
        buffered: List[Message] = []
        total = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                # The client is gone; there is no one to answer.
                return
            buffered.append(message)
            total += len(message.get("body", b""))
            if total > self.max_bytes:
                await _send_too_large(send, self.max_bytes)
                return
            if not message.get("more_body", False):
                break

        index = 0

        async def replay() -> Message:
            nonlocal index
            if index < len(buffered):
                message = buffered[index]
                index += 1
                return message
            return {"type": "http.request", "body": b"", "more_body": False}

        await self.app(scope, replay, send)
