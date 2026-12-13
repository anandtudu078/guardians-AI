"""Request body size guard.

The intercept endpoint persists the caller's JSON, so an oversized body is a
cheap way to exhaust memory or the audit table. These tests pin both rejection
paths: a declared ``Content-Length`` over the limit and a chunked body with no
length to inspect.
"""

import os

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("GATEWAY_API_KEY", "test-admin-key")

from app.core.body_limit import BodySizeLimitMiddleware  # noqa: E402

LIMIT = 1024


def _client(max_bytes: int = LIMIT) -> TestClient:
    app = FastAPI()

    @app.post("/echo")
    async def echo(request: Request):
        return {"size": len(await request.body())}

    app.add_middleware(BodySizeLimitMiddleware, max_bytes=max_bytes)
    return TestClient(app)


def test_body_within_the_limit_is_forwarded():
    response = _client().post("/echo", content=b"x" * 900)

    assert response.status_code == 200
    assert response.json() == {"size": 900}


def test_declared_content_length_over_the_limit_is_rejected():
    response = _client().post("/echo", content=b"x" * (LIMIT + 1))

    assert response.status_code == 413
    assert "size limit" in response.json()["detail"]


def test_chunked_body_over_the_limit_is_rejected():
    """A streamed body has no Content-Length, so the guard must count it."""
    chunks = iter([b"x" * 600, b"x" * 600])

    response = _client().post("/echo", content=chunks)

    assert response.status_code == 413


def test_chunked_body_within_the_limit_is_forwarded():
    chunks = iter([b"x" * 300, b"x" * 300])

    response = _client().post("/echo", content=chunks)

    assert response.status_code == 200
    assert response.json() == {"size": 600}


def test_zero_limit_disables_the_guard():
    response = _client(max_bytes=0).post("/echo", content=b"x" * (LIMIT * 4))

    assert response.status_code == 200


def test_the_gateway_registers_the_guard():
    from app.main import app

    assert any(
        middleware.cls is BodySizeLimitMiddleware for middleware in app.user_middleware
    )
