from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.api.v1.endpoints import intercept
from app.core.database import init_db  # Import our database initializer
from app.models.db_models import ActionAuditLog  # Import models so SQLModel registers them
from app.api.v1 import policies, api_keys, integrations
from app.api.v1 import settings as settings_router



app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Startup event to initialize database tables
@app.on_event("startup")
def on_startup():
    init_db()

# Mount our v1 router cleanly ONCE under /v1/intercept
app.include_router(intercept.router, prefix="/v1/intercept", tags=["Guardians Gateway"])
app.include_router(policies.router)
app.include_router(api_keys.router)
app.include_router(integrations.router)
app.include_router(settings_router.router)


@app.get("/", tags=["Root"])
async def root_welcome():
    return {
        "status": "online",
        "project": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "message": "Guardians core interceptor engine is active."
    }

@app.get("/health", tags=["Health"])
async def health_check():
    return {
        "status": "healthy",
        "database": "connected"
    }