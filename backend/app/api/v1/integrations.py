from typing import Optional

from app.core.database import get_session
from app.core.security import require_admin_key
from app.services import audit, config_store
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session

router = APIRouter(
    prefix="/v1/integrations",
    tags=["Integrations"],
    dependencies=[Depends(require_admin_key)],
)


class IntegrationCreate(BaseModel):
    id: str
    name: str
    type: str
    active: bool = True
    endpoint: str
    # Only used when FORWARD_MODE_ENABLED is on and the host is allowlisted.
    forward_url: Optional[str] = None


@router.get("/")
async def list_integrations(db: Session = Depends(get_session)):
    return config_store.list_integrations(db)


@router.post("/")
async def add_integration(
    payload: IntegrationCreate, db: Session = Depends(get_session)
):
    saved = config_store.upsert_integration(db, payload.model_dump(exclude_unset=True))
    audit.record(
        db,
        "integration.upsert",
        target=saved["id"],
        detail={"name": saved["name"], "active": saved["active"]},
    )
    return saved


@router.patch("/{integration_id}/toggle")
async def toggle_integration(integration_id: str, db: Session = Depends(get_session)):
    updated = config_store.toggle_integration(db, integration_id)
    if updated is None:
        raise HTTPException(status_code=404, detail="Integration not found")
    audit.record(
        db,
        "integration.toggle",
        target=integration_id,
        detail={"active": updated["active"]},
    )
    return updated
