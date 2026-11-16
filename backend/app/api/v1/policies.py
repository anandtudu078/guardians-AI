from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session

from app.core.database import get_session
from app.core.security import require_admin_key
from app.services import config_store
from app.services.rule_engine import rule_engine

router = APIRouter(prefix="/v1/policies", tags=["Policies"])


class PolicyUpdateRequest(BaseModel):
    prompt_injection_guard: bool
    destructive_blocker: bool
    financial_threshold: float
    pii_sanitization: bool


@router.get("/")
async def get_security_policies(db: Session = Depends(get_session)):
    policies = config_store.get_policies(db)
    rule_engine.apply_policies(policies)
    return policies


@router.post("/", dependencies=[Depends(require_admin_key)])
async def update_security_policies(
    payload: PolicyUpdateRequest, db: Session = Depends(get_session)
):
    updated = config_store.save_policies(db, payload.model_dump())
    rule_engine.apply_policies(updated)
    return {"status": "synchronized", "policies": updated}
