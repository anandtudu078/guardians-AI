import json
import secrets
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel

from app.core.security import require_admin_key

router = APIRouter(
    prefix="/v1/keys",
    tags=["API Keys"],
    dependencies=[Depends(require_admin_key)],
)

KEYS_FILE = Path(__file__).resolve().parent.parent.parent / "services" / "api_keys.json"


class CreateKeyRequest(BaseModel):
    name: str


def _hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def _load_keys() -> list:
    if not KEYS_FILE.exists():
        # Seed one default key entry for display
        default_keys = [
            {
                "id": "default_1",
                "name": "Default Production Agent Key",
                "key_prefix": "gkey_live_9f83...12a",
                "key_hash": "",
                "created_at": "2026-01-01T00:00:00+00:00",
                "last_used": "Active",
            }
        ]
        _save_keys(default_keys)
        return default_keys
    try:
        return json.loads(KEYS_FILE.read_text())
    except Exception:
        return []


def _save_keys(keys: list):
    KEYS_FILE.parent.mkdir(parents=True, exist_ok=True)
    KEYS_FILE.write_text(json.dumps(keys, indent=2))


def verify_api_key(x_api_key: Optional[str] = Header(default=None)) -> bool:
    """Helper you can attach to /v1/intercept/ whenever you want strict key enforcement."""
    if not x_api_key:
        return False
    hashed = _hash_key(x_api_key)
    keys = _load_keys()
    for k in keys:
        if k.get("key_hash") == hashed:
            k["last_used"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            _save_keys(keys)
            return True
    return False


@router.get("/")
async def list_api_keys():
    keys = _load_keys()
    # Never expose key_hash to the frontend
    return [
        {
            "id": k["id"],
            "name": k["name"],
            "key_prefix": k["key_prefix"],
            "created_at": k["created_at"],
            "last_used": k["last_used"],
        }
        for k in keys
    ]


@router.post("/")
async def create_api_key(payload: CreateKeyRequest):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Key name is required")

    raw_secret = secrets.token_hex(16)
    full_key = f"gkey_live_{raw_secret}"
    prefix = f"{full_key[:14]}...{full_key[-4:]}"

    new_record = {
        "id": f"key_{secrets.token_hex(6)}",
        "name": name,
        "key_prefix": prefix,
        "key_hash": _hash_key(full_key),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "last_used": "Never",
    }

    keys = _load_keys()
    keys.insert(0, new_record)
    _save_keys(keys)

    return {
        "id": new_record["id"],
        "name": new_record["name"],
        "key_prefix": new_record["key_prefix"],
        "created_at": new_record["created_at"],
        "last_used": new_record["last_used"],
        "secret_key": full_key,  # Returned ONLY once on creation
    }


@router.delete("/{key_id}")
async def revoke_api_key(key_id: str):
    keys = _load_keys()
    filtered = [k for k in keys if k["id"] != key_id]
    if len(filtered) == len(keys):
        raise HTTPException(status_code=404, detail="API key not found")
    _save_keys(filtered)
    return {"status": "revoked", "id": key_id}