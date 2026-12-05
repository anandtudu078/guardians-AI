from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import Index
from sqlmodel import JSON, Column, Field, SQLModel


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ActionAuditLog(SQLModel, table=True):
    """
    Database table model for logging and auditing every autonomous agent action
    intercepted by the Guardians gateway, stored in Supabase PostgreSQL.
    """
    __tablename__ = "action_audit_logs"
    __table_args__ = (
        Index("idx_action_audit_logs_key_created_at", "api_key_id", "created_at"),
        Index("idx_action_audit_logs_workflow_created_at", "workflow_id", "created_at"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    api_key_id: Optional[str] = Field(
        default=None,
        index=True,
        description="The gateway API key ID that authenticated this request",
    )
    workflow_id: str = Field(index=True, description="The agent workflow session ID")
    proposed_action: str = Field(description="The action requested by the agent")

    # Store complex JSON parameters and metadata cleanly using PostgreSQL JSON columns
    parameters: Dict[str, Any] = Field(default={}, sa_column=Column(JSON))

    status: str = Field(description="'auto_approved' or 'sanitized_and_continued'")
    risk_level: str = Field(description="'standard', 'high', or 'critical'")
    reason: str = Field(description="Explanation of the safety rule evaluation")
    latency_ms: float = Field(description="Evaluation latency in milliseconds")

    # Use timezone-aware UTC datetime to satisfy modern psycopg drivers
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Timestamp of interception",
    )


class RateLimitCounter(SQLModel, table=True):
    """Fixed-window request counters shared by every gateway replica.

    The in-process limiter only sees one worker's traffic, so N replicas let N
    times the configured requests through. A row per (caller, minute) in the
    shared database makes the limit hold across the whole deployment.
    """
    __tablename__ = "rate_limit_counters"

    identity: str = Field(primary_key=True, description="SHA-256 of the API key or client address")
    window_start: int = Field(primary_key=True, description="Unix minute (epoch seconds // 60)")
    count: int = Field(default=0)


class ControlPlaneAudit(SQLModel, table=True):
    """Append-only record of operator actions in the control plane.

    The gateway already audits agent traffic; this table answers the other
    half of the incident question: who turned a guard off, minted a key, or
    changed the alert webhook, and when.
    """
    __tablename__ = "control_plane_audit_logs"

    id: Optional[int] = Field(default=None, primary_key=True)
    action: str = Field(index=True, description="e.g. policy.update, key.create")
    target: str = Field(default="", description="Key ID, integration ID, or empty")
    actor: str = Field(default="admin")
    detail: Dict[str, Any] = Field(default={}, sa_column=Column(JSON))
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        index=True,
    )


class GatewaySetting(SQLModel, table=True):
    """
    Single-row table holding the console's organisation settings.

    These used to live in ``services/settings_config.json``, which is lost on
    every redeploy of an ephemeral or serverless backend.
    """
    __tablename__ = "gateway_settings"

    id: int = Field(default=1, primary_key=True)
    org_name: str
    cluster_region: str
    webhook_url: str
    retention_days: str
    updated_at: datetime = Field(default_factory=_utcnow)


class GatewayApiKey(SQLModel, table=True):
    """
    Hashed agent API keys. Only the SHA-256 hash is stored, so a database leak
    does not hand over usable gateway credentials.
    """
    __tablename__ = "gateway_api_keys"

    id: str = Field(primary_key=True)
    name: str
    key_prefix: str = Field(description="Masked key for display, never the secret")
    key_hash: str = Field(index=True, description="SHA-256 of the full key")
    scopes: str = Field(default="intercept", description="Comma-separated capabilities")
    expires_at: Optional[datetime] = Field(default=None)
    enabled: bool = Field(default=True)
    revoked_at: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(default_factory=_utcnow)
    last_used: str = Field(default="Never")

    @property
    def is_active(self) -> bool:
        """A key is usable only while enabled, unrevoked, and unexpired."""
        if not self.enabled or self.revoked_at is not None:
            return False
        if self.expires_at is None:
            return True
        expires = self.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        return expires > datetime.now(timezone.utc)


class IntegrationTarget(SQLModel, table=True):
    """An agent/connector endpoint registered with the gateway."""
    __tablename__ = "integration_targets"

    id: str = Field(primary_key=True)
    name: str
    type: str
    active: bool = Field(default=True)
    endpoint: str = Field(description="Intercept URL agents call for this connector")
    forward_url: Optional[str] = Field(
        default=None,
        description="Destination the gateway POSTs the sanitized payload to, when forward mode is on",
    )
    sort_order: int = Field(default=0, description="Ordering tie-breaker for seeded rows")
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)


class SecurityPolicy(SQLModel, table=True):
    """
    Single-row table holding the rule engine's live policy configuration so it
    survives restarts and is shared by every gateway instance.
    """
    __tablename__ = "security_policies"

    id: int = Field(default=1, primary_key=True)
    prompt_injection_guard: bool = Field(default=True)
    destructive_blocker: bool = Field(default=True)
    financial_threshold: float = Field(default=5000.0)
    pii_sanitization: bool = Field(default=True)
    updated_at: datetime = Field(default_factory=_utcnow)