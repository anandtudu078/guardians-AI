import asyncio
import csv
import hashlib
import io
import json
import logging
from datetime import datetime, timezone
from typing import Annotated, Any, Callable, Dict, List, Optional, Set

from app.api.v1.api_keys import verify_api_key
from app.core import metrics
from app.core.config import settings
from app.core.database import get_session
from app.core.rate_limit import enforce_rate_limit
from app.core.security import require_admin_key
from app.models.db_models import ActionAuditLog
from app.schemas.agent import AgentActionPayload, InterceptResponse
from app.services import alerting, config_store, forwarding
from app.services.rule_engine import rule_engine
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import func, or_
from sqlmodel import Session, select

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Guardians Gateway"])

# Alerts must not delay the response, but the tasks must stay referenced until
# they finish or the event loop may garbage-collect them mid-flight.
_background_tasks: Set[asyncio.Task] = set()


def _fire_and_forget(func: Callable[..., Any], *args: Any) -> None:
    """Run a blocking side effect off the request thread, ignoring failures."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        # Called outside an event loop (unit tests); there is nowhere to schedule.
        logger.debug("No running event loop; skipping background call to %s", func)
        return

    task = loop.create_task(asyncio.to_thread(func, *args))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


def _requested_integration(db: Session, payload: AgentActionPayload) -> Optional[Dict[str, Any]]:
    """Resolve ``agent_metadata.integration_id`` to an active connector."""
    metadata = payload.agent_metadata or {}
    integration_id = metadata.get("integration_id")
    if not integration_id:
        return None

    try:
        integration = config_store.get_integration(db, str(integration_id))
    except Exception:
        logger.warning("Could not look up integration %s", integration_id, exc_info=True)
        return None

    if not integration or not integration.get("active"):
        return None
    return integration


async def _forward_if_requested(
    db: Session, payload: AgentActionPayload, sanitized: Dict[str, Any]
) -> Optional[str]:
    """Forward the sanitized payload when the operator opted in. Never raises.

    The connector call is blocking (``requests``), so run it in a worker thread:
    doing it inline would freeze the event loop for every other agent for the
    duration of ``FORWARD_TIMEOUT_SECONDS``.
    """
    if not settings.FORWARD_MODE_ENABLED:
        return None

    integration = _requested_integration(db, payload)
    if integration is None:
        return None

    result = await asyncio.to_thread(
        forwarding.forward_sanitized_payload,
        integration.get("forward_url"),
        {
            "workflow_id": payload.workflow_id,
            "action": payload.proposed_action,
            "sanitized_parameters": sanitized,
        },
    )
    return result.target if result.forwarded else None


def _alert_if_needed(
    db: Session, payload: AgentActionPayload, outcome: Dict[str, Any], api_key_id: Optional[str]
) -> None:
    """Notify the configured webhook about high/critical outcomes."""
    risk_level = outcome.get("risk_level", "")
    if not alerting.should_alert(risk_level):
        return

    try:
        webhook_url = config_store.get_settings(db).get("webhook_url")
    except Exception:
        logger.warning("Could not read the alert webhook setting", exc_info=True)
        return

    body = alerting.build_payload(
        workflow_id=payload.workflow_id,
        action=payload.proposed_action,
        risk_level=risk_level,
        reason=outcome.get("reason", ""),
        api_key_id=api_key_id,
    )
    _fire_and_forget(alerting.deliver, webhook_url, body)


def _safe_rollback(db: Session) -> None:
    """Roll back without masking the error that triggered the rollback."""
    try:
        db.rollback()
    except Exception:
        logger.debug("Rollback after a failed transaction also failed", exc_info=True)


def _require_scope(verified: object, scope: str) -> None:
    """Reject a valid key that was minted without this capability."""
    scopes = getattr(verified, "scopes", None)
    if scopes and scope not in scopes:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"This API key is not scoped for '{scope}' calls.",
        )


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
        _require_scope(verified, "intercept")

    try:
        # 2. Refresh policies from the shared store so every instance enforces
        # the latest admin configuration. Best-effort: the audit insert below
        # already requires a working database.
        try:
            rule_engine.apply_policies(config_store.get_policies_cached(db))
        except Exception as exc:
            logger.warning(
                "Could not refresh security policies from the database: %s", exc
            )

        # 3. Evaluate safety rules via our rule engine service
        result = rule_engine.evaluate(
            action=payload.proposed_action,
            parameters=payload.parameters
        )
        metrics.record_interception(
            result["status"], result["risk_level"], result["latency_ms"]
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
            metrics.record_audit_write_failure()
            logger.exception(
                "Audit persistence failed for workflow %s; returning the decision",
                payload.workflow_id,
            )
            if settings.AUDIT_FAIL_CLOSED:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Audit log store is unavailable; refusing to continue.",
                )

        # 6. Side effects that must never fail the request: optional execution of
        # the sanitized payload, and alerting on high/critical outcomes.
        forwarded_to = await _forward_if_requested(db, payload, sanitized_params)
        if forwarded_to:
            metrics.record_forward()
        _alert_if_needed(db, payload, result, resolved_key_id)

        # 7. Return the response matching our InterceptResponse schema
        return InterceptResponse(
            status=result["status"],
            risk_level=result["risk_level"],
            reason=result["reason"],
            workflow_id=payload.workflow_id,
            action=payload.proposed_action,
            sanitized_parameters=sanitized_params,
            latency_ms=result["latency_ms"],
            target_order=result.get("target_order"),
            execution=execution_detail,
            forwarded_to=forwarded_to,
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


def _audit_conditions(
    *,
    api_key_id: Optional[str] = None,
    workflow_id: Optional[str] = None,
    risk_level: Optional[str] = None,
    audit_status: Optional[str] = None,
    since: Optional[datetime] = None,
    until: Optional[datetime] = None,
    search: Optional[str] = None,
) -> List[Any]:
    """Build the shared WHERE clauses for list, summary, and export."""
    conditions: List[Any] = []
    if api_key_id:
        conditions.append(ActionAuditLog.api_key_id == api_key_id)
    if workflow_id:
        conditions.append(ActionAuditLog.workflow_id == workflow_id)
    if risk_level:
        conditions.append(ActionAuditLog.risk_level == risk_level.lower())
    if audit_status:
        conditions.append(ActionAuditLog.status == audit_status.lower())
    if since:
        conditions.append(ActionAuditLog.created_at >= since)
    if until:
        conditions.append(ActionAuditLog.created_at <= until)
    if search:
        needle = f"%{search.lower()}%"
        conditions.append(
            or_(
                func.lower(ActionAuditLog.workflow_id).like(needle),
                func.lower(ActionAuditLog.proposed_action).like(needle),
                func.lower(ActionAuditLog.reason).like(needle),
            )
        )
    return conditions


def _filtered(statement, conditions: List[Any]):
    return statement.where(*conditions) if conditions else statement


# Spreadsheet applications evaluate a cell that starts with one of these
# characters as a formula. Audit rows carry caller-controlled values
# (``workflow_id``, ``proposed_action``, ``reason``), so an export opened in
# Excel or Sheets could run ``=HYPERLINK(...)`` or a DDE payload.
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(value: Any) -> Any:
    """Neutralize a value that a spreadsheet would treat as a formula."""
    if isinstance(value, str) and value.startswith(_CSV_FORMULA_PREFIXES):
        return "'" + value
    return value


@router.get(
    "/audit-logs",
    response_model=List[ActionAuditLog],
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_admin_key)],
)
async def get_audit_logs(
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    api_key_id: Optional[str] = None,
    workflow_id: Optional[str] = None,
    risk_level: Optional[str] = None,
    audit_status: Annotated[Optional[str], Query(alias="status")] = None,
    since: Optional[datetime] = None,
    until: Optional[datetime] = None,
    q: Annotated[Optional[str], Query(max_length=200)] = None,
    db: Session = Depends(get_session),
):
    """
    Retrieve immutable audit logs with filtering and offset pagination.

    Filters map onto the existing composite indexes: ``api_key_id`` and
    ``workflow_id`` are indexed with ``created_at``, so the newest-first order
    stays cheap even on a large audit table.
    """
    try:
        conditions = _audit_conditions(
            api_key_id=api_key_id,
            workflow_id=workflow_id,
            risk_level=risk_level,
            audit_status=audit_status,
            since=since,
            until=until,
            search=q,
        )
        statement = _filtered(select(ActionAuditLog), conditions)
        statement = (
            statement.order_by(ActionAuditLog.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return db.exec(statement).all()
    except Exception:
        logger.exception("Failed to fetch audit logs")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Audit log store is unavailable.",
        )


@router.get(
    "/audit-logs/summary",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_admin_key)],
)
async def get_audit_summary(
    api_key_id: Optional[str] = None,
    workflow_id: Optional[str] = None,
    risk_level: Optional[str] = None,
    audit_status: Annotated[Optional[str], Query(alias="status")] = None,
    since: Optional[datetime] = None,
    until: Optional[datetime] = None,
    q: Annotated[Optional[str], Query(max_length=200)] = None,
    db: Session = Depends(get_session),
):
    """Server-side totals so the KPI cards do not describe only the current page."""
    try:
        conditions = _audit_conditions(
            api_key_id=api_key_id,
            workflow_id=workflow_id,
            risk_level=risk_level,
            audit_status=audit_status,
            since=since,
            until=until,
            search=q,
        )
        total = db.exec(
            _filtered(select(func.count()).select_from(ActionAuditLog), conditions)
        ).one() or 0
        sanitized = db.exec(
            _filtered(
                select(func.count())
                .select_from(ActionAuditLog)
                .where(ActionAuditLog.status == "sanitized_and_continued"),
                conditions,
            )
        ).one() or 0
        blocked = db.exec(
            _filtered(
                select(func.count())
                .select_from(ActionAuditLog)
                .where(ActionAuditLog.status == "blocked"),
                conditions,
            )
        ).one() or 0
        average = db.exec(
            _filtered(select(func.avg(ActionAuditLog.latency_ms)), conditions)
        ).one()
        by_risk = {
            level: count
            for level, count in db.exec(
                _filtered(
                    select(ActionAuditLog.risk_level, func.count()).group_by(
                        ActionAuditLog.risk_level
                    ),
                    conditions,
                )
            ).all()
        }
        by_status = {
            value: count
            for value, count in db.exec(
                _filtered(
                    select(ActionAuditLog.status, func.count()).group_by(
                        ActionAuditLog.status
                    ),
                    conditions,
                )
            ).all()
        }
    except Exception:
        logger.exception("Failed to summarize audit logs")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Audit log store is unavailable.",
        )

    total = int(total)
    blocked = int(blocked)
    return {
        "total": total,
        "sanitized": int(sanitized),
        "blocked": blocked,
        "continuity_rate": (
            round(((total - blocked) / total) * 100, 1) if total else 100.0
        ),
        "avg_latency_ms": round(float(average or 0.0), 3),
        "by_risk": by_risk,
        "by_status": by_status,
    }


@router.get(
    "/audit-logs/export",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_admin_key)],
)
async def export_audit_logs(
    api_key_id: Optional[str] = None,
    workflow_id: Optional[str] = None,
    risk_level: Optional[str] = None,
    audit_status: Annotated[Optional[str], Query(alias="status")] = None,
    since: Optional[datetime] = None,
    until: Optional[datetime] = None,
    q: Annotated[Optional[str], Query(max_length=200)] = None,
    db: Session = Depends(get_session),
):
    """Download the filtered audit trail as CSV (capped at 10k rows)."""
    try:
        conditions = _audit_conditions(
            api_key_id=api_key_id,
            workflow_id=workflow_id,
            risk_level=risk_level,
            audit_status=audit_status,
            since=since,
            until=until,
            search=q,
        )
        statement = _filtered(select(ActionAuditLog), conditions)
        rows = db.exec(
            statement.order_by(ActionAuditLog.created_at.desc()).limit(10_000)
        ).all()
    except Exception:
        logger.exception("Failed to export audit logs")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Audit log store is unavailable.",
        )

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "id",
            "created_at",
            "workflow_id",
            "proposed_action",
            "status",
            "risk_level",
            "reason",
            "latency_ms",
            "api_key_id",
            "sanitized_parameters",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row.id,
                row.created_at.isoformat() if row.created_at else "",
                _csv_safe(row.workflow_id),
                _csv_safe(row.proposed_action),
                _csv_safe(row.status),
                _csv_safe(row.risk_level),
                _csv_safe(row.reason),
                row.latency_ms,
                _csv_safe(row.api_key_id or ""),
                # JSON always starts with '{', so it cannot begin a formula;
                # nested strings are data, not spreadsheet formulas.
                json.dumps(row.parameters or {}, sort_keys=True),
            ]
        )

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="guardians-audit-{stamp}.csv"'
        },
    )