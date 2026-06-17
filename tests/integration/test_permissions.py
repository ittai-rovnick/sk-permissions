import pytest
from uuid import uuid4

@pytest.mark.asyncio
async def test_check_permission_no_access(client, test_user, test_workspace):
    """Test permission check when user has no access"""
    # Create a different user
    other_user_id = uuid4()

    response = await client.get(
        "/v1/permissions/check",
        params={
            "subject_user_id": str(other_user_id),
            "resource_id": str(test_workspace['id']),
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert data["role"] is None
    assert data["can_view"] is False

@pytest.mark.asyncio
async def test_check_permission_with_access(client, test_user, test_workspace):
    """Test permission check when user has access"""
    response = await client.get(
        "/v1/permissions/check",
        params={
            "subject_user_id": str(test_user['id']),
            "resource_id": str(test_workspace['id']),
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "admin"
    assert data["can_view"] is True

@pytest.mark.asyncio
async def test_visible_tree(client, test_user, test_workspace, test_folder):
    """Test visible tree endpoint"""
    response = await client.get(
        "/v1/permissions/visible-tree",
        params={
            "subject_user_id": str(test_user['id']),
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data["tree"]) > 0
    # Should see workspace and folder in tree
    tree = data["tree"][0]
    assert tree["type"] == "workspace"

@pytest.mark.asyncio
async def test_explain_access(client, test_user, test_workspace):
    """Test explain access endpoint"""
    response = await client.get(
        "/v1/permissions/explain",
        params={
            "subject_user_id": str(test_user['id']),
            "resource_id": str(test_workspace['id']),
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert data["effective_role"] == "admin"
    assert len(data["sources"]) > 0
    assert data["sources"][0]["via"] == "direct"

@pytest.mark.asyncio
async def test_resolve_bulk(client, test_user, test_workspace, test_folder):
    """Test bulk resolution"""
    response = await client.post(
        "/v1/permissions/resolve-bulk",
        params={
            "subject_user_id": str(test_user['id']),
            "resource_ids": [str(test_workspace['id']), str(test_folder['id'])],
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data["roles"]) == 2
    assert data["roles"][str(test_workspace['id'])] == "admin"
    # Folder inherits from workspace
    assert data["roles"][str(test_folder['id'])] == "admin"
