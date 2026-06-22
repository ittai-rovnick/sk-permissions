import pytest
import asyncio
import os
from uuid import uuid4
from httpx import AsyncClient
from app.main import app
from app.core import DatabasePool, CacheClient

# Use test database URL from environment or default
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql://permission_user:permission_password@localhost/permission_service_test"
)
TEST_REDIS_URL = os.getenv(
    "TEST_REDIS_URL",
    "redis://localhost:6379/1"
)

@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

@pytest.fixture
async def client():
    """Create test client with authentication"""
    async with AsyncClient(app=app, base_url="http://test") as ac:
        ac.headers.update({"X-Internal-Auth": "change-me-in-production"})
        yield ac

@pytest.fixture
async def db():
    """Database connection for tests"""
    # Use test database
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL
    os.environ["REDIS_URL"] = TEST_REDIS_URL

    await DatabasePool.init()
    await CacheClient.init()

    yield DatabasePool

    # Cleanup
    await DatabasePool.close()
    await CacheClient.close()

@pytest.fixture
async def test_user(db):
    """Create a test user"""
    user_id = uuid4()
    await db.execute(
        """INSERT INTO users (id, email, display_name, system_role)
           VALUES ($1, 'test@example.com', 'Test User', 'superEditor')""",
        user_id,
    )
    return {"id": user_id, "email": "test@example.com"}

@pytest.fixture
async def test_workspace(db, test_user):
    """Create a test workspace"""
    workspace_id = uuid4()
    await db.execute(
        """INSERT INTO resources (id, type, name)
           VALUES ($1, 'workspace', 'Test Workspace')""",
        workspace_id,
    )

    await db.execute(
        """INSERT INTO permission_grants (resource_id, grantee_type, grantee_id, role, granted_by)
           VALUES ($1, 'user', $2, 'admin', $2)""",
        workspace_id,
        test_user['id'],
    )

    return {"id": workspace_id, "type": "workspace", "name": "Test Workspace"}

@pytest.fixture
async def test_folder(db, test_user, test_workspace):
    """Create a test folder"""
    folder_id = uuid4()
    await db.execute(
        """INSERT INTO resources (id, type, parent_id, name)
           VALUES ($1, 'folder', $2, 'Test Folder')""",
        folder_id,
        test_workspace['id'],
    )

    return {"id": folder_id, "type": "folder", "name": "Test Folder", "parent_id": test_workspace['id']}

@pytest.fixture
async def test_map(db, test_user, test_folder):
    """Create a test map"""
    map_id = uuid4()
    await db.execute(
        """INSERT INTO resources (id, type, parent_id, name)
           VALUES ($1, 'map', $2, 'Test Map')""",
        map_id,
        test_folder['id'],
    )

    await db.execute(
        """INSERT INTO permission_grants (resource_id, grantee_type, grantee_id, role, granted_by)
           VALUES ($1, 'user', $2, 'admin', $2)""",
        map_id,
        test_user['id'],
    )

    return {"id": map_id, "type": "map", "name": "Test Map", "parent_id": test_folder['id']}

@pytest.fixture
async def test_team(db):
    """Create a test team"""
    team_id = uuid4()
    await db.execute(
        """INSERT INTO teams (id, name, source)
           VALUES ($1, 'Test Team', 'local')""",
        team_id,
    )
    return {"id": team_id, "name": "Test Team"}
