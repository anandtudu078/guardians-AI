"""Audit retention enforcement.

The console has always let operators pick a retention window, but nothing read
it, so ``action_audit_logs`` grew forever. This module turns that stored setting
into behaviour: rows older than the window are deleted on a timer.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import delete
from sqlmodel import Session

from app.models.db_models import ActionAuditLog
from app.services import config_store

logger = logging.getLogger(__name__)

DEFAULT_RETENTION_DAYS = 90
MIN_RETENTION_DAYS = 1


def parse_retention_days(raw: Optional[str]) -> int:
    """Coerce the stored string into a sane number of days.

    A blank or malformed value falls back to the default instead of raising:
    a bad setting must not stop retention from running at all.
    """
    try:
        days = int(str(raw).strip())
    except (TypeError, ValueError):
        return DEFAULT_RETENTION_DAYS
    return max(days, MIN_RETENTION_DAYS)


def purge_expired_audit_logs(
    session: Session,
    retention_days: int,
    now: Optional[datetime] = None,
) -> int:
    """Delete audit rows older than the window. Returns the number removed."""
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=retention_days)
    result = session.execute(
        delete(ActionAuditLog).where(ActionAuditLog.created_at < cutoff)
    )
    session.commit()
    return int(result.rowcount or 0)


def sweep(session: Session, now: Optional[datetime] = None) -> int:
    """Apply the retention window currently saved in settings."""
    days = parse_retention_days(config_store.get_settings(session)["retention_days"])
    removed = purge_expired_audit_logs(session, days, now=now)
    if removed:
        logger.info("Retention sweep deleted %s audit row(s) older than %s day(s)", removed, days)
    return removed
