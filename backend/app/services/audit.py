"""Best-effort control-plane audit writes.

Every privileged mutation records what changed. The audit write happens after
the mutation has committed, so a failure here is logged and swallowed rather
than turning a successful change into an error the operator would retry (which
would apply it twice).
"""

import logging
from typing import Any, Dict, Optional

from sqlmodel import Session, select

from app.models.db_models import ControlPlaneAudit

logger = logging.getLogger(__name__)


def record(
    session: Session,
    action: str,
    *,
    target: str = "",
    detail: Optional[Dict[str, Any]] = None,
    actor: str = "admin",
) -> None:
    """Append one operator action. Never raises."""
    try:
        session.add(
            ControlPlaneAudit(
                action=action,
                target=target,
                actor=actor,
                detail=detail or {},
            )
        )
        session.commit()
    except Exception:
        logger.exception("Could not persist control-plane audit entry %s", action)
        try:
            session.rollback()
        except Exception:
            logger.debug("Rollback after a failed audit write also failed", exc_info=True)


def list_entries(session: Session, *, limit: int = 20, offset: int = 0):
    statement = (
        select(ControlPlaneAudit)
        .order_by(ControlPlaneAudit.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    return session.exec(statement).all()
