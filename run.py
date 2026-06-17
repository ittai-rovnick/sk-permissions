#!/usr/bin/env python3
"""
Permission Service Entry Point

Usage:
    python run.py

Set environment variables to configure:
    DATABASE_URL=postgresql://...
    REDIS_URL=redis://...
    INTERNAL_AUTH_SECRET=your-secret
    DEBUG=true
    HOST=0.0.0.0
    PORT=8000
"""

import uvicorn
from app.core.config import settings
from app.main import app

if __name__ == "__main__":
    uvicorn.run(
        app,
        host=settings.HOST,
        port=settings.PORT,
        debug=settings.DEBUG,
    )
