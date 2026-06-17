import os
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
from db import DatabasePool
from cache import CacheClient
from routes import permissions, grants, resources, teams, audit

# Internal auth middleware
INTERNAL_AUTH_SECRET = os.getenv("INTERNAL_AUTH_SECRET", "change-me-in-production")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await DatabasePool.init()
    await CacheClient.init()
    yield
    # Shutdown
    await DatabasePool.close()
    await CacheClient.close()

app = FastAPI(
    title="Permission Service",
    version="1.0.0",
    lifespan=lifespan,
)

@app.middleware("http")
async def verify_internal_auth(request: Request, call_next):
    """Verify internal authentication via X-Internal-Auth header"""
    # Skip auth for health check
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
    """Health check endpoint"""
    return {"status": "ok"}

# Include routers
app.include_router(permissions.router, prefix="/v1/permissions", tags=["permissions"])
app.include_router(grants.router, prefix="/v1/grants", tags=["grants"])
app.include_router(resources.router, prefix="/v1/resources", tags=["resources"])
app.include_router(teams.router, prefix="/v1/teams", tags=["teams"])
app.include_router(audit.router, prefix="/v1/audit", tags=["audit"])

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
