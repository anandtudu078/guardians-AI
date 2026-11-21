import hashlib
import logging
from typing import List, Optional

from app.api.v1.api_keys import verify_api_key
from app.core.config import settings
from app.core.database import get_session
from app.core.rate_limit import enforce_rate_limit
from app.core.security import require_admin_key
from app.models.db_models import ActionAuditLog
from app.schemas.agent import AgentActionPayload, InterceptResponse
from app.services import config_store
from app.services.rule_engine import rule_engine
from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlmodel import Session, select

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Guardians Gateway"])


def _safe_rollback(db: Session) -> None:
    """Roll back without masking the error that triggered the rollback."""
    try:
        db.rollback()
    except Exception:
        logger.debug("Rollback after a failed transaction also failed", exc_info=True)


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
        x_api_key: Optional[str] = Header(None, alias="x-api-key"),
        _rate_limit: None = Depends(enforce_rate_limit),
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
            logger.warning(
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
        try:
            db.add(audit_entry)
            db.commit()
            db.refresh(audit_entry)
        except Exception:
            # The decision is already computed and safe to execute. Freezing the
            # agent because the audit write failed would violate the zero-pause
            # contract, so fail open unless the operator opted into strict mode.
            _safe_rollback(db)
            logger.exception(
                "Audit persistence failed for workflow %s; returning the decision",
                payload.workflow_id,
            )
            if settings.AUDIT_FAIL_CLOSED:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Audit log store is unavailable; refusing to continue.",
                )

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
        _safe_rollback(db)
        raise he
    except Exception:
        _safe_rollback(db)
        logger.exception(
            "Unhandled error while intercepting workflow %s", payload.workflow_id
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Guardians Gateway encountered an internal error.",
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
    except Exception:
        logger.exception("Failed to fetch audit logs")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Audit log store is unavailable.",
        )