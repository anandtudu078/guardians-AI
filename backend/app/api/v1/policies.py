from fastapi import APIRouter, Depends
from pydantic import BaseModel
from app.services.rule_engine import rule_engine
from app.core.security import require_admin_key

router = APIRouter(prefix="/v1/policies", tags=["Policies"])


class PolicyUpdateRequest(BaseModel):
    prompt_injection_guard: bool
    destructive_blocker: bool
    financial_threshold: float
    pii_sanitization: bool


@router.get("/")
async def get_security_policies():
    return rule_engine.get_policies()


@router.post("/", dependencies=[Depends(require_admin_key)])
async def update_security_policies(payload: PolicyUpdateRequest):
    updated = rule_engine.update_policies(payload.model_dump())
    return {"status": "synchronized", "policies": updated}