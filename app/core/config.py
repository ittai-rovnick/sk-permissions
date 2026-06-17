import os
from typing import Optional

class Settings:
    """Application settings from environment"""

    # Database
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql://user:password@localhost/permission_service"
    )

    # Redis
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379")

    # API
    API_TITLE: str = "Permission Service"
    API_VERSION: str = "1.0.0"

    # Auth
    INTERNAL_AUTH_SECRET: str = os.getenv(
        "INTERNAL_AUTH_SECRET",
        "change-me-in-production"
    )

    # App
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))

settings = Settings()
