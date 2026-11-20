from fastapi import APIRouter, status, HTTPException, Depends, Header
from sqlmodel import Session, select
from typing import Optional, List
import hashlib
from app.schemas.agent import AgentActionPayload, InterceptResponse
from app.services.rule_engine import rule_engine
from app.core.config import settings
from app.core.database import get_session
from app.models.db_models import ActionAuditLog
from app.api.v1.api_keys import verify_api_key
from app.core.security import require_admin_key
from app.services import config_store

router = APIRouter(tags=["Guardians Gateway"])


def _derive_key_identifier(raw_key: Optional[str], verified_result: object) -> Optional[str]:
    """
    Extract the key ID if verify_api_key returns a model/dict, otherwise fall back
    to a deterministic prefix+hash identifier so every authenticated call is indexed.
    """
    if not raw_key:
        return None
    if hasattr(verified_result, "id") and getattr(verified_result, "id") is not None:
        return str(getattr(verified_result, "id"))
    if isinstance(verified_result, dict) and verified_result.get("id") is not None:
        return str(verified_result["id"])
    digest = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:12]
    prefix = raw_key[:12] if len(raw_key) >= 12 else "gkey"
    return f"{prefix}_{digest}"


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
    require_key = settings.REQUIRE_API_KEY
    if require_key and not x_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing required 'x-api-key' header for Guardians Gateway."
        )

    resolved_key_id: Optional[str] = None
    if x_api_key:
        verified = verify_api_key(x_api_key)
        if not verified:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid or revoked 'x-api-key' token."
            )
        resolved_key_id = _derive_key_identifier(x_api_key, verified)

    try:
        # 2. Refresh policies from the shared store so every instance enforces
        # the latest admin configuration. Best-effort: the audit insert below
        # already requires a working database.
        try:
            rule_engine.apply_policies(config_store.get_policies(db))
        except Exception as exc:
            import logging

            logging.getLogger(__name__).warning(
                "Could not refresh security policies from the database: %s", exc
            )

        # 3. Evaluate safety rules via our rule engine service
        result = rule_engine.evaluate(
            action=payload.proposed_action,
            parameters=payload.parameters
        )

        # 4. Determine execution or next step string safely
        execution_detail = result.get("execution") or result.get("next_step")
        sanitized_params = result.get("sanitized_parameters", payload.parameters)

        # 5. Save the immutable audit snapshot into PostgreSQL / Supabase
        audit_entry = ActionAuditLog(
            api_key_id=resolved_key_id,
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

        # 6. Return the response matching our InterceptResponse schema
        return InterceptResponse(
            status=result["status"],
            risk_level=result["risk_level"],
            reason=result["reason"],
            workflow_id=payload.workflow_id,
            action=payload.proposed_action,
            sanitized_parameters=sanitized_params,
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
    api_key_id: Optional[str] = None,
    db: Session = Depends(get_session),
):
    """
    Retrieve recent immutable audit logs for the Next.js frontend dashboard.

    Supports optional filtering by `api_key_id` using the composite
    `(api_key_id, created_at DESC)` index.
    """
    try:
        statement = select(ActionAuditLog)
        if api_key_id:
            statement = statement.where(ActionAuditLog.api_key_id == api_key_id)
        statement = statement.order_by(ActionAuditLog.created_at.desc()).limit(limit)
        logs = db.exec(statement).all()
        return logs
    except Exception as e:
        import logging

        logging.getLogger(__name__).warning("Failed to fetch audit logs: %s", e)
        return []