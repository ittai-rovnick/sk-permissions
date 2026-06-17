#!/usr/bin/env python3
"""
Initialize the database by running migrations.

Usage:
    python scripts/init_db.py

This script reads the SQL migration file and applies it to the database.
"""

import asyncio
import sys
from pathlib import Path
from app.core import DatabasePool
from app.core.logging import get_logger

logger = get_logger(__name__)

async def init_database():
    """Initialize database with schema"""
    await DatabasePool.init()

    try:
        # Read migration file
        migration_file = Path(__file__).parent.parent / "migrations" / "001_initial_schema.sql"

        if not migration_file.exists():
            logger.error(f"Migration file not found: {migration_file}")
            return False

        with open(migration_file, 'r') as f:
            sql = f.read()

        logger.info(f"Applying migration: {migration_file}")

        # Execute migrations
        await DatabasePool.execute(sql)

        logger.info("✅ Database initialized successfully")
        return True

    except Exception as e:
        logger.error(f"❌ Failed to initialize database: {e}")
        return False

    finally:
        await DatabasePool.close()

if __name__ == "__main__":
    success = asyncio.run(init_database())
    sys.exit(0 if success else 1)
