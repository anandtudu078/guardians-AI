import asyncio
import logging
import uuid
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy import text

from app.api.v1 import api_keys, control_plane_audit, integrations, policies
from app.api.v1 import settings as settings_router
from app.api.v1.endpoints import intercept
from app.core import metrics
from app.core.body_limit import BodySizeLimitMiddleware
from app.core.config import settings
from app.core.database import engine, init_db  # Import our database initializer
from app.core.logging import configure_logging, request_id_ctx
from app.core.scheduler import retention_loop


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging(settings.ENVIRONMENT)
    try:
        init_db()
    except Exception as exc:
        # Don't block the server from starting if the database is temporarily
        # unreachable (e.g. misconfigured host/network on first deploy). /health
        # will report unhealthy until connectivity is restored.
        logging.getLogger(__name__).exception(
            "Database initialization failed at startup; continuing without it: %s", exc
        )

    retention_task = None
    if settings.RETENTION_SWEEP_ENABLED:
        retention_task = asyncio.create_task(retention_loop())

    try:
        yield
    finally:
        if retention_task is not None:
            retention_task.cancel()
            with suppress(asyncio.CancelledError):
                await retention_task


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

@app.middleware("http")
async def attach_request_id(request: Request, call_next):
    """Correlate every log line and response with a single request."""
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    token = request_id_ctx.set(request_id)
    try:
        response = await call_next(request)
        response.headers["x-request-id"] = request_id
        return response
    finally:
        request_id_ctx.reset(token)


# Registered before CORS so that CORS stays the outermost layer: a browser
# receiving the 413 can still read it.
app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.MAX_REQUEST_BODY_BYTES)

CORS_ORIGINS = [
    origin.strip() for origin in settings.CORS_ORIGINS.split(",") if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    # Wildcards and credentials are incompatible; only enable credentials when
    # the operator configured explicit origins.
    allow_credentials="*" not in CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount our v1 router cleanly ONCE under /v1/intercept
app.include_router(intercept.router, prefix="/v1/intercept", tags=["Guardians Gateway"])
app.include_router(policies.router)
app.include_router(api_keys.router)
app.include_router(integrations.router)
app.include_router(settings_router.router)
app.include_router(control_plane_audit.router)


@app.get("/", tags=["Root"])
async def root_welcome():
    return {
        "status": "online",
        "project": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "message": "Guardians core interceptor engine is active."
    }

@app.get("/metrics", tags=["Metrics"], include_in_schema=False)
async def metrics_endpoint():
    """Prometheus scrape endpoint. Contains counters only, never payload data."""
    return PlainTextResponse(metrics.render(), media_type="text/plain; version=0.0.4")


@app.get("/health", tags=["Health"])
def health_check():
    """Readiness probe: reports unhealthy instead of lying when Postgres is unreachable."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "database": "unreachable",
                "error": type(exc).__name__,
            },
        )

    return {
        "status": "healthy",
        "database": "connected"
    }