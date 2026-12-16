"""Database-backed configuration store.

Settings, integrations, API keys, and security policies used to be persisted to
JSON files under ``app/services``. That breaks on any host with an ephemeral or
read-only filesystem (every serverless deploy starts from the image, so admin
changes silently revert) and it cannot be shared between instances. Everything
now lives in Postgres/SQLite through SQLModel.
"""

import hashlib
import math
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlmodel import Session, select

from app.models.db_models import (
    GatewayApiKey,
    GatewaySetting,
    IntegrationTarget,
    SecurityPolicy,
)

DEFAULT_SETTINGS: Dict[str, str] = {
    "org_name": "Guardians AI Production",
    "cluster_region": "ap-south-1 (Mumbai)",
    # Empty by default: alerting is opt-in. A placeholder URL would make every
    # high/critical interception POST to a destination nobody owns.
    "webhook_url": "",
    "retention_days": "90",
}

# Policies drive the hot interception path, where a database round trip per
# request would dominate the advertised sub-millisecond engine time. Cache the
# single policy row for a short TTL. The cache is process-local, so an update is
# also invalidated in-process; other replicas pick it up within the TTL.
POLICY_CACHE_TTL_SECONDS = 5.0

_policy_cache: Optional[tuple[float, Dict[str, Any]]] = None
_policy_cache_lock = threading.Lock()

DEFAULT_POLICIES: Dict[str, Any] = {
    "prompt_injection_guard": True,
    "destructive_blocker": True,
    "financial_threshold": 5000.0,
    "pii_sanitization": True,
}

DEFAULT_INTEGRATIONS: List[Dict[str, Any]] = [
    {
        "id": "shopify",
        "name": "Shopify Storefront",
        "type": "E-commerce Agent",
        "active": True,
        "endpoint": "http://127.0.0.1:8000/v1/intercept/",
        "sort_order": 0,
    },
    {
        "id": "gmail",
        "name": "Google Gmail",
        "type": "Communications Agent",
        "active": True,
        "endpoint": "http://127.0.0.1:8000/v1/intercept/",
        "sort_order": 1,
    },
    {
        "id": "whatsapp",
        "name": "WhatsApp Cloud API",
        "type": "Messaging Agent",
        "active": True,
        "endpoint": "http://127.0.0.1:8000/v1/intercept/",
        "sort_order": 2,
    },
    {
        "id": "webhook",
        "name": "Custom Generic Webhook",
        "type": "n8n / Make.com Node",
        "active": False,
        "endpoint": "http://127.0.0.1:8000/v1/intercept/",
        "sort_order": 3,
    },
]


def hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------- #
# Seeding
# --------------------------------------------------------------------------- #

def seed_defaults(session: Session) -> None:
    """Insert first-run defaults. Idempotent: existing rows are left untouched."""
    if session.exec(select(GatewaySetting)).first() is None:
        session.add(GatewaySetting(**DEFAULT_SETTINGS))
    if session.exec(select(SecurityPolicy)).first() is None:
        session.add(SecurityPolicy(**DEFAULT_POLICIES))
    if session.exec(select(IntegrationTarget)).first() is None:
        for item in DEFAULT_INTEGRATIONS:
            session.add(IntegrationTarget(**item))
    session.commit()
    # A fresh database may not match whatever an earlier read cached.
    invalidate_policy_cache()


# --------------------------------------------------------------------------- #
# Settings
# --------------------------------------------------------------------------- #

def get_settings(session: Session) -> Dict[str, str]:
    record = session.get(GatewaySetting, 1)
    if record is None:
        record = GatewaySetting(**DEFAULT_SETTINGS)
        session.add(record)
        session.commit()
        session.refresh(record)
    return {
        "org_name": record.org_name,
        "cluster_region": record.cluster_region,
        "webhook_url": record.webhook_url,
        "retention_days": record.retention_days,
    }


def save_settings(session: Session, data: Dict[str, Any]) -> Dict[str, str]:
    record = session.get(GatewaySetting, 1)
    if record is None:
        record = GatewaySetting(**DEFAULT_SETTINGS)
        session.add(record)
    for field in ("org_name", "cluster_region", "webhook_url", "retention_days"):
        if field in data:
            setattr(record, field, str(data[field]))
    record.updated_at = _now()
    session.add(record)
    session.commit()
    return get_settings(session)


# --------------------------------------------------------------------------- #
# Integrations
# --------------------------------------------------------------------------- #

def _integration_to_dict(item: IntegrationTarget) -> Dict[str, Any]:
    return {
        "id": item.id,
        "name": item.name,
        "type": item.type,
        "active": item.active,
        "endpoint": item.endpoint,
        "forward_url": item.forward_url,
    }


def get_integration(
    session: Session, integration_id: str
) -> Optional[Dict[str, Any]]:
    """Look up a single connector, used by forward mode and the API."""
    record = session.get(IntegrationTarget, integration_id)
    return _integration_to_dict(record) if record is not None else None


def list_integrations(session: Session) -> List[Dict[str, Any]]:
    def _query():
        return session.exec(
            select(IntegrationTarget).order_by(IntegrationTarget.sort_order.asc())
        ).all()

    items = _query()
    if not items:
        seed_defaults(session)
        items = _query()
    return [_integration_to_dict(item) for item in items]


def upsert_integration(session: Session, data: Dict[str, Any]) -> Dict[str, Any]:
    record = session.get(IntegrationTarget, data["id"])
    if record is None:
        # Newest integrations sort to the top of the console list.
        lowest = session.exec(select(func.min(IntegrationTarget.sort_order))).one()
        record = IntegrationTarget(
            id=data["id"],
            name=data["name"],
            type=data["type"],
            active=bool(data.get("active", True)),
            endpoint=data["endpoint"],
            forward_url=data.get("forward_url") or None,
            sort_order=(lowest - 1) if lowest is not None else 0,
        )
    else:
        record.name = data["name"]
        record.type = data["type"]
        record.active = bool(data.get("active", True))
        record.endpoint = data["endpoint"]
        # Only touch forward_url when the caller supplied it, so saving a
        # connector from the console does not silently clear its destination.
        if "forward_url" in data:
            record.forward_url = data["forward_url"] or None
    record.updated_at = _now()
    session.add(record)
    session.commit()
    session.refresh(record)
    return _integration_to_dict(record)


def toggle_integration(session: Session, integration_id: str) -> Optional[Dict[str, Any]]:
    record = session.get(IntegrationTarget, integration_id)
    if record is None:
        return None
    record.active = not record.active
    record.updated_at = _now()
    session.add(record)
    session.commit()
    session.refresh(record)
    return _integration_to_dict(record)


# --------------------------------------------------------------------------- #
# API keys
# --------------------------------------------------------------------------- #

ALLOWED_SCOPES = frozenset({"intercept"})


def _key_status(record: GatewayApiKey) -> str:
    if record.revoked_at is not None:
        return "revoked"
    if not record.enabled:
        return "disabled"
    if not record.is_active:
        return "expired"
    return "active"


def _key_to_dict(record: GatewayApiKey) -> Dict[str, Any]:
    return {
        "id": record.id,
        "name": record.name,
        "key_prefix": record.key_prefix,
        "scopes": [scope for scope in (record.scopes or "intercept").split(",") if scope],
        "expires_at": record.expires_at.isoformat() if record.expires_at else None,
        "enabled": record.enabled,
        "revoked_at": record.revoked_at.isoformat() if record.revoked_at else None,
        "status": _key_status(record),
        "created_at": record.created_at.isoformat(),
        "last_used": record.last_used,
    }


def list_api_keys(session: Session) -> List[Dict[str, Any]]:
    records = session.exec(
        select(GatewayApiKey).order_by(GatewayApiKey.created_at.desc())
    ).all()
    return [_key_to_dict(record) for record in records]


def create_api_key(
    session: Session,
    name: str,
    *,
    scopes: Optional[List[str]] = None,
    expires_in_days: Optional[int] = None,
) -> Dict[str, Any]:
    unknown = set(scopes or []) - ALLOWED_SCOPES
    if unknown:
        raise ValueError(f"Unknown scopes: {', '.join(sorted(unknown))}")

    raw_secret = secrets.token_hex(16)
    full_key = f"gkey_live_{raw_secret}"
    record = GatewayApiKey(
        id=f"key_{secrets.token_hex(6)}",
        name=name,
        key_prefix=f"{full_key[:14]}...{full_key[-4:]}",
        key_hash=hash_key(full_key),
        scopes=",".join(sorted(scopes or ["intercept"])),
        expires_at=(
            _now() + timedelta(days=expires_in_days)
            if expires_in_days is not None
            else None
        ),
    )
    session.add(record)
    session.commit()
    session.refresh(record)

    payload = _key_to_dict(record)
    payload["secret_key"] = full_key  # Returned only once, never persisted
    return payload


def revoke_api_key(session: Session, key_id: str) -> bool:
    """Soft-revoke a key so its history stays attributable."""
    record = session.get(GatewayApiKey, key_id)
    if record is None or record.revoked_at is not None:
        return False
    record.revoked_at = _now()
    record.enabled = False
    session.add(record)
    session.commit()
    return True


def set_api_key_enabled(session: Session, key_id: str, enabled: bool) -> Optional[Dict[str, Any]]:
    """Enable or disable a key without revoking it permanently."""
    record = session.get(GatewayApiKey, key_id)
    if record is None or record.revoked_at is not None:
        return None
    record.enabled = enabled
    session.add(record)
    session.commit()
    session.refresh(record)
    return _key_to_dict(record)


def verify_api_key_hash(session: Session, raw_key: str) -> Optional[GatewayApiKey]:
    """Return the stored key only when it is still usable."""
    record = session.exec(
        select(GatewayApiKey).where(GatewayApiKey.key_hash == hash_key(raw_key))
    ).first()
    if record is None or not record.is_active:
        return None
    return record


def touch_api_key(
    session: Session, record: GatewayApiKey, *, now: Optional[datetime] = None
) -> None:
    """Record key usage at minute resolution.

    ``last_used`` is display-only, so writing a row on every interception is
    pure overhead. Skipping the update when the stored minute already matches
    keeps the hot path read-only in the common case.
    """
    stamp = (now or _now()).strftime("%Y-%m-%d %H:%M UTC")
    if record.last_used == stamp:
        return
    record.last_used = stamp
    session.add(record)
    session.commit()


# --------------------------------------------------------------------------- #
# Security policies
# --------------------------------------------------------------------------- #

def get_policies(session: Session) -> Dict[str, Any]:
    record = session.get(SecurityPolicy, 1)
    if record is None:
        record = SecurityPolicy(**DEFAULT_POLICIES)
        session.add(record)
        session.commit()
        session.refresh(record)
    return {
        "prompt_injection_guard": record.prompt_injection_guard,
        "destructive_blocker": record.destructive_blocker,
        "financial_threshold": record.financial_threshold,
        "pii_sanitization": record.pii_sanitization,
    }


def invalidate_policy_cache() -> None:
    """Drop the cached policy row so the next read hits the database."""
    global _policy_cache
    with _policy_cache_lock:
        _policy_cache = None


def get_policies_cached(
    session: Session, *, ttl: float = POLICY_CACHE_TTL_SECONDS
) -> Dict[str, Any]:
    """Return the policy row, reusing a recent read inside the TTL.

    The read happens outside the lock so a slow database does not serialize
    concurrent callers. A failed read propagates and leaves the cache untouched.
    """
    global _policy_cache
    now = time.monotonic()
    with _policy_cache_lock:
        cached = _policy_cache
        if cached is not None and now - cached[0] < ttl:
            return dict(cached[1])

    policies = get_policies(session)
    with _policy_cache_lock:
        _policy_cache = (now, dict(policies))
    return dict(policies)


def save_policies(session: Session, data: Dict[str, Any]) -> Dict[str, Any]:
    record = session.get(SecurityPolicy, 1)
    if record is None:
        record = SecurityPolicy(**DEFAULT_POLICIES)
        session.add(record)
    if "prompt_injection_guard" in data:
        record.prompt_injection_guard = bool(data["prompt_injection_guard"])
    if "destructive_blocker" in data:
        record.destructive_blocker = bool(data["destructive_blocker"])
    if "financial_threshold" in data:
        threshold = float(data["financial_threshold"])
        if not math.isfinite(threshold) or threshold < 0:
            raise ValueError("financial_threshold must be a non-negative finite number")
        record.financial_threshold = threshold
    if "pii_sanitization" in data:
        record.pii_sanitization = bool(data["pii_sanitization"])
    record.updated_at = _now()
    session.add(record)
    session.commit()
    invalidate_policy_cache()
    return get_policies(session)
