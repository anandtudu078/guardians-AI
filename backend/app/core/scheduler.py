"""In-process periodic jobs.

The retention sweep is a single lightweight DELETE, so it runs inside the API
process instead of requiring a separate worker. When the gateway is scaled to
several replicas each one sweeps on its own timer; the DELETE is idempotent, so
the only cost is redundant work.
"""

import asyncio
import logging

from app.core.config import settings
from app.core.database import engine
from app.services import retention
from sqlmodel import Session

logger = logging.getLogger(__name__)


def run_retention_sweep() -> int:
    """Sweep once, never raising so the timer keeps ticking."""
    try:
        with Session(engine) as session:
            return retention.sweep(session)
    except Exception as exc:
        logger.warning("Retention sweep failed: %s", exc)
        return 0


async def retention_loop() -> None:
    interval = max(1, settings.RETENTION_SWEEP_INTERVAL_MINUTES) * 60
    while True:
        # The sweep is blocking, so keep it off the event loop.
        await asyncio.to_thread(run_retention_sweep)
        await asyncio.sleep(interval)
