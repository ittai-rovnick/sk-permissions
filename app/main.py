import os
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
from app.core import DatabasePool, CacheClient
from app.api import permissions, grants, resources, teams, audit, users

INTERNAL_AUTH_SECRET = os.getenv("INTERNAL_AUTH_SECRET", "change-me-in-production")

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events"""
    # Startup
    await DatabasePool.init()
    await CacheClient.init()
    yield
    # Shutdown
    await DatabasePool.close()
    await CacheClient.close()

app = FastAPI(
    title="Permission Service",
    description="Geo Platform permission management API",
    version="1.0.0",
    lifespan=lifespan,
)

@app.middleware("http")
async def verify_internal_auth(request: Request, call_next):
    """Verify internal authentication via X-Internal-Auth header"""
    if request.url.path == "/health":
        return await call_next(request)

    auth_header = request.headers.get("X-Internal-Auth")
    if auth_header != INTERNAL_AUTH_SECRET:
        return JSONResponse(
            status_code=401,
            content={"detail": "Invalid or missing X-Internal-Auth header"},
        )

    return await call_next(request)

@app.get("/health")
async def health_check():
    """Health check endpoint with dependency status"""
    health = {"status": "ok", "dependencies": {}}

    # Check database
    try:
        await DatabasePool.fetchval("SELECT 1")
        health["dependencies"]["database"] = "healthy"
    except Exception as e:
        health["status"] = "degraded"
        health["dependencies"]["database"] = f"unhealthy: {str(e)}"

    # Check Redis
    try:
        await CacheClient.get_redis().ping()
        health["dependencies"]["redis"] = "healthy"
    except Exception as e:
        health["status"] = "degraded"
        health["dependencies"]["redis"] = f"unhealthy: {str(e)}"

    return health

# Include routers
app.include_router(
    users.router,
    prefix="/v1/users",
    tags=["users"],
)
app.include_router(
    permissions.router,
    prefix="/v1/permissions",
    tags=["permissions"],
)
app.include_router(
    grants.router,
    prefix="/v1/grants",
    tags=["grants"],
)
app.include_router(
    resources.router,
    prefix="/v1/resources",
    tags=["resources"],
)
app.include_router(
    teams.router,
    prefix="/v1/teams",
    tags=["teams"],
)
app.include_router(
    audit.router,
    prefix="/v1/audit",
    tags=["audit"],
)
