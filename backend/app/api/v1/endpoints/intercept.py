from fastapi import APIRouter, status, HTTPException, Depends
from sqlmodel import Session
from app.schemas.agent import AgentActionPayload, InterceptResponse
from app.services.rule_engine import rule_engine
from app.core.database import get_session
from app.models.db_models import ActionAuditLog

router = APIRouter(prefix="/intercept", tags=["Guardians Gateway"])


@router.post("/", response_model=InterceptResponse, status_code=status.HTTP_200_OK)
async def intercept_agent_action(
        payload: AgentActionPayload,
        db: Session = Depends(get_session)
):
    """
    Intercept an autonomous agent's proposed action, validate its schema,
    evaluate deterministic safety rules, record an audit log in Supabase,
    and decide whether to approve or pause.
    """
    try:
        # 1. Evaluate safety rules via our rule engine service
        result = rule_engine.evaluate(
            action=payload.proposed_action,
            parameters=payload.parameters
        )

        # 2. Determine execution or next step string
        execution_detail = result.get("execution") or result.get("next_step")

        # 3. Save the immutable audit snapshot into PostgreSQL / Supabase
        audit_entry = ActionAuditLog(
            workflow_id=payload.workflow_id,
            proposed_action=payload.proposed_action,
            parameters=payload.parameters,
            status=result["status"],
            risk_level=result["risk_level"],
            reason=result["reason"],
            latency_ms=result["latency_ms"]
        )
        db.add(audit_entry)
        db.commit()
        db.refresh(audit_entry)

        # 4. Return the response matching our InterceptResponse schema
        return InterceptResponse(
            status=result["status"],
            risk_level=result["risk_level"],
            reason=result["reason"],
            workflow_id=payload.workflow_id,
            action=payload.proposed_action,
            latency_ms=result["latency_ms"],
            execution=execution_detail
        )

    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Guardians Gateway Database Error: {str(e)}"
        )