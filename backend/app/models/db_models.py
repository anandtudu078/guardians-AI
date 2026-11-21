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

    status: str = Field(description="'auto_approved', 'paused_for_approval', or 'blocked'")
    risk_level: str = Field(description="'standard' or 'high'")
    reason: str = Field(description="Explanation of the safety rule evaluation")
    latency_ms: float = Field(description="Evaluation latency in milliseconds")

    # Use timezone-aware UTC datetime to satisfy modern psycopg drivers
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Timestamp of interception",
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
    created_at: datetime = Field(default_factory=_utcnow)
    last_used: str = Field(default="Never")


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