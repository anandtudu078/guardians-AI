"""Read endpoint for the operator (control-plane) audit trail."""

import logging
from typing import Annotated, List

from app.core.database import get_session
from app.core.security import require_admin_key
from app.models.db_models import ControlPlaneAudit
from app.services import audit
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlmodel import Session

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/v1/audit",
    tags=["Control Plane Audit"],
    dependencies=[Depends(require_admin_key)],
)


@router.get(
    "/control-plane",
    response_model=List[ControlPlaneAudit],
    status_code=status.HTTP_200_OK,
)
async def list_control_plane_audit(
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_session),
):
    try:
        return audit.list_entries(db, limit=limit, offset=offset)
    except Exception:
        logger.exception("Failed to fetch control-plane audit entries")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Audit log store is unavailable.",
        )
