from datetime import datetime, timezone
from typing import Optional, Dict, Any
from sqlalchemy import Index
from sqlmodel import SQLModel, Field, Column, JSON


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