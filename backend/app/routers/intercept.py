from fastapi import APIRouter, Depends, HTTPException
from app.api.deps import verify_api_key
from app.schemas.intercept import AgentActionRequest
from app.services.rule_engine import evaluate_action
from app.core.supabase import supabase

router = APIRouter(prefix="/v1/intercept", tags=["Interceptor"])


@router.post("/")
async def intercept_agent_action(
        request: AgentActionRequest,
        api_key: str = Depends(verify_api_key)
):
    # 1. Run the rule engine evaluation
    evaluation = evaluate_action(request.action_type, request.payload)

    # 2. Prepare the audit log record
    audit_record = {
        "workflow_id": request.workflow_id,
        "action_type": request.action_type,
        "payload": request.payload,
        "status": evaluation["status"],
        "risk_level": evaluation["risk_level"],
        "reason": evaluation["reason"],
        "latency_ms": evaluation["latency_ms"]
    }

    # 3. Insert into Supabase PostgreSQL table (action_audit_logs)
    try:
        response = supabase.table("action_audit_logs").insert(audit_record).execute()
    except Exception as e:
        # Non-blocking log failure error handling so agent execution isn't halted if DB lags
        print(f"Supabase logging warning: {str(e)}")

    # 4. Return response to the agent/n8n workflow
    return {
        **audit_record
    }