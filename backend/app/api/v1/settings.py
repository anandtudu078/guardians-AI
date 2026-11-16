import json
from pathlib import Path
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.security import require_admin_key

router = APIRouter(prefix="/v1/settings", tags=["Settings"])

SETTINGS_FILE = Path(__file__).resolve().parent.parent.parent / "services" / "settings_config.json"

DEFAULT_SETTINGS = {
    "org_name": "Guardians AI Production",
    "cluster_region": "ap-south-1 (Mumbai)",
    "webhook_url": "https://hooks.slack.com/services/T00/B00/XX",
    "retention_days": "90",
}


class SettingsUpdateRequest(BaseModel):
    org_name: str
    cluster_region: str
    webhook_url: str
    retention_days: str


def _load_settings() -> dict:
    if not SETTINGS_FILE.exists():
        _save_settings(DEFAULT_SETTINGS)
        return DEFAULT_SETTINGS
    try:
        return json.loads(SETTINGS_FILE.read_text())
    except Exception:
        return DEFAULT_SETTINGS


def _save_settings(data: dict):
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(data, indent=2))


@router.get("/", dependencies=[Depends(require_admin_key)])
async def get_settings():
    return _load_settings()


@router.post("/", dependencies=[Depends(require_admin_key)])
async def update_settings(payload: SettingsUpdateRequest):
    updated = payload.model_dump()
    _save_settings(updated)
    return {"status": "saved", "settings": updated}