"""Outbound alerting for interceptions the operator asked to hear about.

The gateway's default posture is silence: an interception is recorded and the
agent continues. A critical-risk rewrite is the exception operators want in
their chat tool, so the settings webhook is called for those. Delivery is
best-effort and must never affect the agent's request, so every failure is
logged and swallowed.
"""

import logging
from typing import Any, Dict, Optional

import requests

from app.core.config import settings

logger = logging.getLogger(__name__)

RISK_LEVELS_WORTH_ALERTING = frozenset({"critical", "high"})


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


def deliver(
    webhook_url: Optional[str],
    payload: Dict[str, Any],
    *,
    timeout: Optional[float] = None,
) -> bool:
    """POST the payload. Returns False instead of raising on any failure."""
    if not webhook_url:
        return False

    try:
        response = requests.post(
            webhook_url,
            json=payload,
            timeout=timeout or settings.ALERT_WEBHOOK_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        logger.warning("Alert webhook delivery failed for workflow %s: %s", payload.get("workflow_id"), exc)
        return False

    if response.status_code >= 400:
        logger.warning(
            "Alert webhook rejected the notification for workflow %s: HTTP %s",
            payload.get("workflow_id"),
            response.status_code,
        )
        return False

    return True
