"""Logging setup with request correlation.

Every log line carries the request ID assigned by the middleware, so a failed
interception can be traced across the policy refresh, rule engine, and audit
insert. Production emits one JSON object per line for log aggregators; local
development keeps the readable text format.
"""

import json
import logging
from contextvars import ContextVar
from datetime import datetime, timezone

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get()
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", "-"),
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def configure_logging(environment: str) -> None:
    """Install a single root handler; called once during application startup."""
    environment = environment.lower()
    handler = logging.StreamHandler()
    handler.addFilter(RequestIdFilter())

    if environment in {"production", "prod"}:
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s %(levelname)-8s [%(request_id)s] %(name)s: %(message)s"
            )
        )

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
