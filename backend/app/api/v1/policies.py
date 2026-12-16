import logging

from app.core.database import get_session
from app.core.security import require_admin_key
from app.services import audit, config_store
from app.services.rule_engine import rule_engine
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/policies", tags=["Policies"])


class PolicyUpdateRequest(BaseModel):
    prompt_injection_guard: bool
    destructive_blocker: bool
    financial_threshold: float = Field(ge=0, allow_inf_nan=False)
    pii_sanitization: bool


@router.get("/")
async def get_security_policies(db: Session = Depends(get_session)):
    try:
        policies = config_store.get_policies(db)
    except Exception as exc:
        # This is the console's pre-sign-in read path, so serve the engine's
        # in-memory copy instead of failing when Postgres is unreachable.
        logger.warning("Serving cached policies; database read failed: %s", exc)
        policies = rule_engine.get_policies()
    rule_engine.apply_policies(policies)
    return policies


@router.post("/", dependencies=[Depends(require_admin_key)])
async def update_security_policies(
    payload: PolicyUpdateRequest, db: Session = Depends(get_session)
):
    try:
        updated = config_store.save_policies(db, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    rule_engine.apply_policies(updated)
    audit.record(db, "policy.update", detail=updated)
    return {"status": "synchronized", "policies": updated}
