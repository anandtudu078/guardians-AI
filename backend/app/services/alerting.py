"""Outbound alerting for interceptions the operator asked to hear about.

The gateway's default posture is silence: an interception is recorded and the
agent continues. A critical-risk rewrite is the exception operators want in
their chat tool, so the settings webhook is called for those.

Delivery is best-effort and must never affect the agent's request. Transient
failures (network errors, 429, 5xx) are retried with exponential backoff; a 4xx
means the receiver rejected the request and retrying cannot help. When
``ALERT_WEBHOOK_SECRET`` is configured, every request carries an HMAC-SHA256
signature over ``<timestamp>.<body>`` so the receiver can verify both origin and
freshness.
"""

import hashlib
import hmac
import json
import logging
import time
from typing import Any, Dict, Optional

import requests

from app.core.config import settings

logger = logging.getLogger(__name__)

RISK_LEVELS_WORTH_ALERTING = frozenset({"critical", "high"})

SIGNATURE_HEADER = "X-Guardians-Signature"
TIMESTAMP_HEADER = "X-Guardians-Timestamp"


def should_alert(risk_level: str) -> bool:
    return risk_level.lower() in RISK_LEVELS_WORTH_ALERTING


def build_payload(
    *,
    workflow_id: str,
    action: str,
    risk_level: str,
    reason: str,
    api_key_id: Optional[str],
) -> Dict[str, Any]:
    """Shape a small, log-safe alert body. Parameters are deliberately omitted."""
    return {
        "text": (
            f"Guardians intercepted a {risk_level} risk action: "
            f"{action} in workflow {workflow_id}"
        ),
        "workflow_id": workflow_id,
        "action": action,
        "risk_level": risk_level,
        "reason": reason,
        "api_key_id": api_key_id,
    }


def serialize(payload: Dict[str, Any]) -> bytes:
    """Canonical bytes so the receiver can reproduce the signature."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def signature_headers(
    body: bytes, *, timestamp: str, secret: Optional[str] = None
) -> Dict[str, str]:
    headers = {
        "Content-Type": "application/json",
        TIMESTAMP_HEADER: timestamp,
    }
    if secret:
        digest = hmac.new(
            secret.encode("utf-8"),
            timestamp.encode("utf-8") + b"." + body,
            hashlib.sha256,
        ).hexdigest()
        headers[SIGNATURE_HEADER] = f"sha256={digest}"
    return headers


def _retryable(status_code: int) -> bool:
    return status_code == 429 or status_code >= 500


def deliver(
    webhook_url: Optional[str],
    payload: Dict[str, Any],
    *,
    timeout: Optional[float] = None,
    secret: Optional[str] = None,
    max_attempts: Optional[int] = None,
) -> bool:
    """POST the payload. Returns False instead of raising on any failure."""
    if not webhook_url:
        return False

    body = serialize(payload)
    timestamp = str(int(time.time()))
    headers = signature_headers(
        body,
        timestamp=timestamp,
        secret=secret if secret is not None else settings.ALERT_WEBHOOK_SECRET,
    )
    attempts = max(1, max_attempts or settings.ALERT_WEBHOOK_MAX_ATTEMPTS)
    delay = max(0.0, settings.ALERT_WEBHOOK_RETRY_DELAY_SECONDS)

    last_error = "unknown error"
    for attempt in range(1, attempts + 1):
        try:
            response = requests.post(
                webhook_url,
                data=body,
                headers=headers,
                timeout=timeout or settings.ALERT_WEBHOOK_TIMEOUT_SECONDS,
            )
        except requests.RequestException as exc:
            last_error = str(exc)
        else:
            if response.status_code < 400:
                return True
            if not _retryable(response.status_code):
                logger.warning(
                    "Alert webhook rejected the notification for workflow %s: HTTP %s",
                    payload.get("workflow_id"),
                    response.status_code,
                )
                return False
            last_error = f"HTTP {response.status_code}"

        if attempt < attempts:
            time.sleep(delay * (2 ** (attempt - 1)))

    logger.warning(
        "Alert webhook delivery failed for workflow %s after %s attempt(s): %s",
        payload.get("workflow_id"),
        attempts,
        last_error,
    )
    return False
