import json
from pathlib import Path
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.security import require_admin_key

router = APIRouter(prefix="/v1/integrations", tags=["Integrations"])

INTEGRATIONS_FILE = Path(__file__).resolve().parent.parent.parent / "services" / "integrations_config.json"

DEFAULT_INTEGRATIONS = [
    {
        "id": "shopify",
        "name": "Shopify Storefront",
        "type": "E-commerce Agent",
        "active": True,
        "endpoint": "http://127.0.0.1:8000/v1/intercept/",
    },
    {
        "id": "gmail",
        "name": "Google Gmail",
        "type": "Communications Agent",
        "active": True,
        "endpoint": "http://127.0.0.1:8000/v1/intercept/",
    },
    {
        "id": "whatsapp",
        "name": "WhatsApp Cloud API",
        "type": "Messaging Agent",
        "active": True,
        "endpoint": "http://127.0.0.1:8000/v1/intercept/",
    },
    {
        "id": "webhook",
        "name": "Custom Generic Webhook",
        "type": "n8n / Make.com Node",
        "active": False,
        "endpoint": "http://127.0.0.1:8000/v1/intercept/",
    },
]


class IntegrationCreate(BaseModel):
    id: str
    name: str
    type: str
    active: bool = True
    endpoint: str


def _load_integrations() -> List[dict]:
    if not INTEGRATIONS_FILE.exists():
        _save_integrations(DEFAULT_INTEGRATIONS)
        return DEFAULT_INTEGRATIONS
    try:
        return json.loads(INTEGRATIONS_FILE.read_text())
    except Exception:
        return DEFAULT_INTEGRATIONS


def _save_integrations(items: List[dict]):
    INTEGRATIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    INTEGRATIONS_FILE.write_text(json.dumps(items, indent=2))


@router.get("/")
async def list_integrations():
    return _load_integrations()


@router.post("/", dependencies=[Depends(require_admin_key)])
async def add_integration(payload: IntegrationCreate):
    items = _load_integrations()
    new_item = payload.model_dump()
    # Replace if ID already exists, else prepend
    items = [i for i in items if i["id"] != new_item["id"]]
    items.insert(0, new_item)
    _save_integrations(items)
    return new_item


@router.patch("/{integration_id}/toggle", dependencies=[Depends(require_admin_key)])
async def toggle_integration(integration_id: str):
    items = _load_integrations()
    updated_item = None
    for item in items:
        if item["id"] == integration_id:
            item["active"] = not item["active"]
            updated_item = item
            break
    if not updated_item:
        raise HTTPException(status_code=404, detail="Integration not found")
    _save_integrations(items)
    return updated_item