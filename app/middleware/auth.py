import os
from fastapi import Request
from fastapi.responses import JSONResponse

INTERNAL_AUTH_SECRET = os.getenv("INTERNAL_AUTH_SECRET", "change-me-in-production")

async def verify_internal_auth(request: Request, call_next):
    """
    Verify internal authentication via X-Internal-Auth header.

    All endpoints except /health require this header.
    """
    if request.url.path == "/health":
        return await call_next(request)

    auth_header = request.headers.get("X-Internal-Auth")
    if auth_header != INTERNAL_AUTH_SECRET:
        return JSONResponse(
            status_code=401,
            content={"detail": "Invalid or missing X-Internal-Auth header"},
        )

    return await call_next(request)
