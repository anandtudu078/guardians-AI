"""Opt-in forwarding of a sanitized payload to a connector.

By default the gateway is a decision point: it returns ``sanitized_parameters``
and the agent executes them. Forward mode flips that for operators who want the
gateway to execute too. Because the destination comes from console-editable
configuration, this is only safe behind all three of:

1. ``FORWARD_MODE_ENABLED`` — off unless the operator opts in.
2. ``FORWARD_ALLOWED_HOSTS`` — the destination host must be listed, which stops
   a compromised console row from turning the gateway into an SSRF proxy.
3. ``https`` — plaintext forwarding is only tolerated for loopback in local dev.

Every refusal returns a reason instead of raising, so a misconfiguration can
never fail an agent's request.
"""

import ipaddress
import logging
from dataclasses import dataclass
from typing import Any, Dict, Optional
from urllib.parse import urlparse

import requests

from app.core.config import settings

logger = logging.getLogger(__name__)

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


@dataclass
class ForwardResult:
    forwarded: bool
    target: Optional[str] = None
    status_code: Optional[int] = None
    error: Optional[str] = None


def _is_loopback(host: str) -> bool:
    if host in LOOPBACK_HOSTS:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def validate_target(forward_url: Optional[str]) -> Optional[str]:
    """Return a refusal reason, or None when the URL may be forwarded to."""
    if not forward_url:
        return "no forward_url configured"

    parsed = urlparse(forward_url)
    if parsed.scheme not in {"http", "https"}:
        return f"unsupported scheme {parsed.scheme!r}"

    host = (parsed.hostname or "").lower()
    if not host:
        return "missing host"

    if parsed.scheme == "http" and not _is_loopback(host):
        return "plaintext http is only allowed for loopback destinations"

    allowed = settings.forward_allowed_hosts
    if not allowed:
        return "FORWARD_ALLOWED_HOSTS is empty"
    if host not in allowed:
        return f"host {host!r} is not in FORWARD_ALLOWED_HOSTS"

    return None


def forward_sanitized_payload(
    forward_url: Optional[str],
    payload: Dict[str, Any],
    *,
    timeout: Optional[float] = None,
) -> ForwardResult:
    """POST the sanitized payload to the connector, never raising."""
    if not settings.FORWARD_MODE_ENABLED:
        return ForwardResult(forwarded=False, error="forward mode disabled")

    refusal = validate_target(forward_url)
    if refusal is not None:
        logger.warning("Refusing to forward an intercepted action: %s", refusal)
        return ForwardResult(forwarded=False, target=forward_url, error=refusal)

    try:
        response = requests.post(
            forward_url,
            json=payload,
            timeout=timeout or settings.FORWARD_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        logger.warning("Forwarding to %s failed: %s", forward_url, exc)
        return ForwardResult(forwarded=False, target=forward_url, error=str(exc))

    if response.status_code >= 400:
        return ForwardResult(
            forwarded=False,
            target=forward_url,
            status_code=response.status_code,
            error=f"connector returned HTTP {response.status_code}",
        )

    return ForwardResult(forwarded=True, target=forward_url, status_code=response.status_code)
