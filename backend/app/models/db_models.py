from datetime import datetime, timezone
from typing import Optional, Dict, Any
from sqlmodel import SQLModel, Field, Column, JSON


class ActionAuditLog(SQLModel, table=True):
    """
    Database table model for logging and auditing every autonomous agent action
    intercepted by the Guardians gateway, stored in Supabase PostgreSQL.
    """
    __tablename__ = "action_audit_logs"

    id: Optional[int] = Field(default=None, primary_key=True)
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
        description="Timestamp of interception"
    )