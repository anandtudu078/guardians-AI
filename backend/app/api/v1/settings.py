from app.core.database import get_session
from app.core.security import require_admin_key
from app.services import audit, config_store
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session

router = APIRouter(prefix="/v1/settings", tags=["Settings"])


class SettingsUpdateRequest(BaseModel):
    org_name: str
    cluster_region: str
    webhook_url: str
    retention_days: str


@router.get("/", dependencies=[Depends(require_admin_key)])
async def get_settings(db: Session = Depends(get_session)):
    return config_store.get_settings(db)


@router.post("/", dependencies=[Depends(require_admin_key)])
async def update_settings(
    payload: SettingsUpdateRequest, db: Session = Depends(get_session)
):
    previous = config_store.get_settings(db)
    updated = config_store.save_settings(db, payload.model_dump())
    changed = [
        field
        for field in ("org_name", "cluster_region", "webhook_url", "retention_days")
        if str(previous.get(field)) != str(updated.get(field))
    ]
    # The webhook URL itself is not copied into the audit trail.
    audit.record(
        db,
        "settings.update",
        detail={
            "changed": changed,
            "retention_days": updated.get("retention_days"),
        },
    )
    return {"status": "saved", "settings": updated}
