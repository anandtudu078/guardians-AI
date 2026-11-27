"""Regression tests for control-plane authentication.

Every control-plane route (audit logs, API keys, integrations, policies,
settings) must require the admin key held in GATEWAY_API_KEY. The integrations
router previously left its GET handler open, exposing configured endpoints to
unauthenticated callers; these tests fail if any of those routes lose their
``require_admin_key`` dependency.
"""

import os

import pytest
from fastapi import HTTPException

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("GATEWAY_API_KEY", "test-admin-key")

from app.api.v1 import (  # noqa: E402
    api_keys,
    control_plane_audit,
    integrations,
    policies,
    settings,
)
from app.api.v1.endpoints import intercept as intercept_endpoint  # noqa: E402
from app.core.config import settings as app_settings  # noqa: E402
from app.core.security import require_admin_key  # noqa: E402


def _route(router, path: str, method: str):
    for route in router.routes:
        if getattr(route, "path", None) == path and method in getattr(route, "methods", set()):
            return route
    raise AssertionError(f"{method} {path} is not registered")


def _requires_admin_key(router, path: str, method: str) -> bool:
    route = _route(router, path, method)
    return any(
        dependency.call is require_admin_key for dependency in route.dependant.dependencies
    )


@pytest.mark.parametrize(
    "router, path, method",
    [
        (integrations.router, "/v1/integrations/", "GET"),
        (integrations.router, "/v1/integrations/", "POST"),
        (integrations.router, "/v1/integrations/{integration_id}/toggle", "PATCH"),
        (settings.router, "/v1/settings/", "GET"),
        (settings.router, "/v1/settings/", "POST"),
        (api_keys.router, "/v1/keys/", "GET"),
        (api_keys.router, "/v1/keys/", "POST"),
        (api_keys.router, "/v1/keys/{key_id}", "DELETE"),
        (api_keys.router, "/v1/keys/{key_id}", "PATCH"),
        (policies.router, "/v1/policies/", "POST"),
        (intercept_endpoint.router, "/audit-logs", "GET"),
        (intercept_endpoint.router, "/audit-logs/summary", "GET"),
        (intercept_endpoint.router, "/audit-logs/export", "GET"),
        (control_plane_audit.router, "/v1/audit/control-plane", "GET"),
    ],
)
def test_control_plane_routes_require_admin_key(router, path, method):
    assert _requires_admin_key(router, path, method), f"{method} {path} is unauthenticated"


def test_policy_read_stays_public_for_the_console():
    assert not _requires_admin_key(policies.router, "/v1/policies/", "GET")


def test_admin_key_is_required_and_compared(monkeypatch):
    monkeypatch.setattr(app_settings, "GATEWAY_API_KEY", "test-admin-key")

    with pytest.raises(HTTPException) as missing:
        require_admin_key(x_api_key=None)
    assert missing.value.status_code == 401

    with pytest.raises(HTTPException) as invalid:
        require_admin_key(x_api_key="wrong-key")
    assert invalid.value.status_code == 403

    assert require_admin_key(x_api_key="test-admin-key") is None
