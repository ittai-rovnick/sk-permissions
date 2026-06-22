from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from app.core import DatabasePool, CacheClient
from app.middleware import verify_internal_auth
from app.api.v1 import permissions, grants, resources, teams, audit, users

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

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def auth_middleware(request, call_next):
    return await verify_internal_auth(request, call_next)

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
