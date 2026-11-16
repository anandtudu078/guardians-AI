from fastapi import APIRouter, status, HTTPException, Depends, Header
from sqlmodel import Session, select
from typing import Optional, List
import os
from app.schemas.agent import AgentActionPayload, InterceptResponse
from app.services.rule_engine import rule_engine
from app.core.database import get_session
from app.models.db_models import ActionAuditLog
from app.api.v1.api_keys import verify_api_key
from app.core.security import require_admin_key

router = APIRouter(tags=["Guardians Gateway"])


@router.post("/", response_model=InterceptResponse, status_code=status.HTTP_200_OK)
async def intercept_agent_action(
        payload: AgentActionPayload,
        db: Session = Depends(get_session),
        x_api_key: Optional[str] = Header(None, alias="x-api-key")
):
    """
    Intercept an autonomous agent's proposed action, validate its schema and API key,
    evaluate deterministic safety rules via rule_engine, record an immutable
    audit log in Supabase, and decide whether to approve or sanitize mid-flight.
    """
    # 1. API Key Verification (Enforced if REQUIRE_API_KEY=true or if x-api-key is provided)
    require_key = os.getenv("REQUIRE_API_KEY", "false").lower() == "true"
    if require_key and not x_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing required 'x-api-key' header for Guardians Gateway."
        )

    if x_api_key:
        if not verify_api_key(x_api_key):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid or revoked 'x-api-key' token."
            )

    try:
        # 2. Evaluate safety rules via our rule engine service
        result = rule_engine.evaluate(
            action=payload.proposed_action,
            parameters=payload.parameters
        )

        # 3. Determine execution or next step string safely
        execution_detail = result.get("execution") or result.get("next_step")
        sanitized_params = result.get("sanitized_parameters", payload.parameters)

        # 4. Save the immutable audit snapshot into PostgreSQL / Supabase
        audit_entry = ActionAuditLog(
            workflow_id=payload.workflow_id,
            proposed_action=payload.proposed_action,
            parameters=sanitized_params,
            status=result["status"],
            risk_level=result["risk_level"],
            reason=result["reason"],
            latency_ms=result["latency_ms"]
        )
        db.add(audit_entry)
        db.commit()
        db.refresh(audit_entry)

        # 5. Return the response matching our InterceptResponse schema
        return InterceptResponse(
            status=result["status"],
            risk_level=result["risk_level"],
            reason=result["reason"],
            workflow_id=payload.workflow_id,
            action=payload.proposed_action,
            latency_ms=result["latency_ms"],
            execution=execution_detail
        )

    except HTTPException as he:
        db.rollback()
        raise he
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Guardians Gateway Database Error: {str(e)}"
        )


@router.get(
    "/audit-logs",
    response_model=List[ActionAuditLog],
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_admin_key)],
)
async def get_audit_logs(
    limit: int = 20,
    db: Session = Depends(get_session),
):
    """
    Retrieve recent immutable audit logs for the Next.js frontend dashboard.

    Audit rows carry workflow IDs and customer order references, so they sit
    behind the same admin key as the rest of the control plane.
    """
    try:
        statement = select(ActionAuditLog).order_by(ActionAuditLog.id.desc()).limit(limit)
        logs = db.exec(statement).all()
        return logs
    except Exception as e:
        # Keep the dashboard functional if the audit table/database is unavailable
        # (e.g. first run or misconfigured local DB) instead of surfacing a 500.
        import logging

        logging.getLogger(__name__).warning("Failed to fetch audit logs: %s", e)
        return []