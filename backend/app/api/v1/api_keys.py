from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlmodel import Session

from app.core.database import engine, get_session
from app.core.security import require_admin_key
from app.services import config_store

router = APIRouter(
    prefix="/v1/keys",
    tags=["API Keys"],
    dependencies=[Depends(require_admin_key)],
)


class CreateKeyRequest(BaseModel):
    name: str


def verify_api_key(x_api_key: Optional[str] = Header(default=None)) -> bool:
    """Return True when the presented key matches a stored key hash.

    Used by /v1/intercept to authenticate agents; also usable as a FastAPI
    dependency on any route that needs a valid agent key.
    """
    if not x_api_key:
        return False

    # Own short-lived session: callers may already hold one, but this keeps the
    # helper usable as a plain header dependency too.
    with Session(engine) as session:
        record = config_store.verify_api_key_hash(session, x_api_key)
        if record is None:
            return False
        config_store.touch_api_key(session, record)
        return True


@router.get("/")
async def list_api_keys(db: Session = Depends(get_session)):
    return config_store.list_api_keys(db)


@router.post("/")
async def create_api_key(payload: CreateKeyRequest, db: Session = Depends(get_session)):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Key name is required")
    return config_store.create_api_key(db, name)


@router.delete("/{key_id}")
async def revoke_api_key(key_id: str, db: Session = Depends(get_session)):
    if not config_store.revoke_api_key(db, key_id):
        raise HTTPException(status_code=404, detail="API key not found")
    return {"status": "revoked", "id": key_id}
