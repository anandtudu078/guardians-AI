from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class AgentActionPayload(BaseModel):
    """
    Schema for validating incoming action payloads sent by an AI agent
    before the Guardians gateway evaluates them against safety rules.
    """
    workflow_id: str = Field(
        ...,
        description="Unique identifier for the agent workflow or session executing the action."
    )
    proposed_action: str = Field(
        ...,
        description="The specific action type the agent wants to perform, e.g., 'issue_refund' or 'delete_user'."
    )
    parameters: Dict[str, Any] = Field(
        ...,
        description="The raw parameters/arguments required for the action (e.g., order_id, amount)."
    )
    agent_metadata: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Optional tracking or debugging metadata from the agent runtime."
    )

class InterceptResponse(BaseModel):
    """
    Schema for the response returned by our safety engine.
    """
    status: str = Field(
        ..., description="Result status: 'auto_approved' or 'sanitized_and_continued'."
    )
    risk_level: str = Field(
        ..., description="Evaluated risk level: 'standard', 'high', or 'critical'."
    )
    reason: str = Field(..., description="Explanation of why the action was permitted, paused, or blocked.")
    workflow_id: str
    action: str
    sanitized_parameters: Dict[str, Any] = Field(
        ...,
        description="The rewritten parameters the agent should execute instead of its original input.",
    )
    latency_ms: float = Field(..., description="Time taken by the gateway to evaluate the rule in milliseconds.")
    target_order: Optional[str] = Field(
        default=None,
        description="Order ID a refund or transfer action targets, when resolved.",
    )
    execution: Optional[str] = Field(default=None, description="Details on state saving or execution routing.")
    forwarded_to: Optional[str] = Field(
        default=None,
        description="Connector URL the sanitized payload was POSTed to, when forward mode is enabled and succeeded.",
    )