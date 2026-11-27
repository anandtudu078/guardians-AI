from dataclasses import dataclass
from typing import List, Optional

from app.core.database import engine, get_session
from app.core.security import require_admin_key
from app.models.db_models import GatewayApiKey
from app.services import audit, config_store
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlmodel import Session


@dataclass(frozen=True)
class VerifiedKey:
    """Snapshot of a key, safe to read after its database session closes."""

    id: str
    name: str
    scopes: tuple[str, ...]

router = APIRouter(
    prefix="/v1/keys",
    tags=["API Keys"],
    dependencies=[Depends(require_admin_key)],
)


class CreateKeyRequest(BaseModel):
    name: str
    scopes: Optional[List[str]] = None
    expires_in_days: Optional[int] = None


class KeyUpdateRequest(BaseModel):
    enabled: bool


def verify_api_key(
    x_api_key: Optional[str] = Header(default=None),
) -> Optional[VerifiedKey]:
    """Return the matching key's identity when the presented token is valid.

    Returning the record (rather than a bool) is what lets the intercept path
    attribute an audit row to the real ``gateway_api_keys.id`` instead of an
    opaque fingerprint fallback.
    """
    if not x_api_key:
        return None

    # Own short-lived session: callers may already hold one, but this keeps the
    # helper usable as a plain header dependency too.
    with Session(engine) as session:
        record = config_store.verify_api_key_hash(session, x_api_key)
        if record is None:
            return None
        snapshot = _snapshot(record)
        config_store.touch_api_key(session, record)
        return snapshot


def _snapshot(record: GatewayApiKey) -> VerifiedKey:
    """Copy the fields the hot path needs before the session is closed."""
    scopes = tuple(
        scope.strip()
        for scope in (record.scopes or "intercept").split(",")
        if scope.strip()
    )
    return VerifiedKey(id=record.id, name=record.name, scopes=scopes)


@router.get("/")
async def list_api_keys(db: Session = Depends(get_session)):
    return config_store.list_api_keys(db)


@router.post("/")
async def create_api_key(payload: CreateKeyRequest, db: Session = Depends(get_session)):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Key name is required")
    if payload.expires_in_days is not None and payload.expires_in_days <= 0:
        raise HTTPException(
            status_code=400, detail="expires_in_days must be a positive number"
        )
    try:
        created = config_store.create_api_key(
            db,
            name,
            scopes=payload.scopes,
            expires_in_days=payload.expires_in_days,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    audit.record(
        db,
        "key.create",
        target=created["id"],
        detail={
            "name": created["name"],
            "key_prefix": created["key_prefix"],
            "scopes": created["scopes"],
            "expires_at": created["expires_at"],
        },
    )
    return created


@router.patch("/{key_id}")
async def update_api_key(
    key_id: str, payload: KeyUpdateRequest, db: Session = Depends(get_session)
):
    updated = config_store.set_api_key_enabled(db, key_id, payload.enabled)
    if updated is None:
        raise HTTPException(
            status_code=404, detail="API key not found or already revoked"
        )
    audit.record(
        db, "key.update", target=key_id, detail={"enabled": payload.enabled}
    )
    return updated


@router.delete("/{key_id}")
async def revoke_api_key(key_id: str, db: Session = Depends(get_session)):
    if not config_store.revoke_api_key(db, key_id):
        raise HTTPException(status_code=404, detail="API key not found")
    audit.record(db, "key.revoke", target=key_id)
    return {"status": "revoked", "id": key_id}
