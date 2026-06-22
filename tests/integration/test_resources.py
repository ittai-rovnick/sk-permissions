import pytest
from uuid import uuid4

@pytest.mark.asyncio
async def test_create_folder(client, test_user, test_workspace):
    """Test creating a folder in a workspace"""
    response = await client.post(
        "/v1/resources",
        json={
            "type": "folder",
            "name": "New Folder",
            "parent_id": str(test_workspace['id']),
            "actor_user_id": str(test_user['id']),
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert data["type"] == "folder"
    assert data["name"] == "New Folder"
    assert data["parent_id"] == str(test_workspace['id'])

@pytest.mark.asyncio
async def test_create_map_in_folder(client, test_user, test_folder):
    """Test creating a map in a folder"""
    response = await client.post(
        "/v1/resources",
        json={
            "type": "map",
            "name": "Field Map",
            "parent_id": str(test_folder['id']),
            "actor_user_id": str(test_user['id']),
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert data["type"] == "map"
    assert data["name"] == "Field Map"

@pytest.mark.asyncio
async def test_update_resource(client, test_user, test_folder):
    """Test updating a resource"""
    response = await client.patch(
        f"/v1/resources/{test_folder['id']}",
        json={
            "name": "Renamed Folder",
            "actor_user_id": str(test_user['id']),
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Renamed Folder"

@pytest.mark.asyncio
async def test_list_resource_grants(client, test_user, test_workspace):
    """Test listing grants on a resource"""
    response = await client.get(
        f"/v1/resources/{test_workspace['id']}/grants"
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data) > 0
    assert data[0]["role"] == "admin"
    assert data[0]["grantee_type"] == "user"

@pytest.mark.asyncio
async def test_restrict_resource(client, test_user, test_folder):
    """Test restricting a resource"""
    response = await client.post(
        f"/v1/resources/{test_folder['id']}/restrict",
        params={"actor_user_id": str(test_user['id'])}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["is_restricted"] is True

@pytest.mark.asyncio
async def test_unrestrict_resource(client, test_user, test_folder):
    """Test unrestricting a resource"""
    # First restrict it
    await client.post(
        f"/v1/resources/{test_folder['id']}/restrict",
        params={"actor_user_id": str(test_user['id'])}
    )

    # Then unrestrict
    response = await client.post(
        f"/v1/resources/{test_folder['id']}/unrestrict",
        params={"actor_user_id": str(test_user['id'])}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["is_restricted"] is False

@pytest.mark.asyncio
async def test_nested_folder(client, test_user, test_folder):
    """Test creating a folder inside another folder"""
    response = await client.post(
        "/v1/resources",
        json={
            "type": "folder",
            "name": "Nested Folder",
            "parent_id": str(test_folder['id']),
            "actor_user_id": str(test_user['id']),
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert data["type"] == "folder"
    assert data["name"] == "Nested Folder"
    assert data["parent_id"] == str(test_folder['id'])

@pytest.mark.asyncio
async def test_nested_group(client, test_user, test_map):
    """Test creating a group inside another group"""
    # First create a group in the map
    group_response = await client.post(
        "/v1/resources",
        json={
            "type": "group",
            "name": "Parent Group",
            "parent_id": str(test_map['id']),
            "actor_user_id": str(test_user['id']),
        }
    )
    assert group_response.status_code == 200
    parent_group = group_response.json()

    # Now create a nested group inside that group
    nested_response = await client.post(
        "/v1/resources",
        json={
            "type": "group",
            "name": "Nested Group",
            "parent_id": parent_group['id'],
            "actor_user_id": str(test_user['id']),
        }
    )

    assert nested_response.status_code == 200
    nested_group = nested_response.json()
    assert nested_group["type"] == "group"
    assert nested_group["name"] == "Nested Group"
    assert nested_group["parent_id"] == parent_group['id']

@pytest.mark.asyncio
async def test_layer_in_map(client, test_user, test_map):
    """Test creating a layer directly in a map (without group)"""
    response = await client.post(
        "/v1/resources",
        json={
            "type": "layer",
            "name": "Direct Layer",
            "parent_id": str(test_map['id']),
            "actor_user_id": str(test_user['id']),
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert data["type"] == "layer"
    assert data["name"] == "Direct Layer"
    assert data["parent_id"] == str(test_map['id'])

@pytest.mark.asyncio
async def test_invalid_hierarchy(client, test_user, test_folder):
    """Test that invalid parent-child hierarchy is rejected"""
    response = await client.post(
        "/v1/resources",
        json={
            "type": "group",
            "name": "Invalid Group",
            "parent_id": str(test_folder['id']),  # Group can only be in Map
            "actor_user_id": str(test_user['id']),
        }
    )

    assert response.status_code == 400
    assert "Cannot create" in response.json()["detail"]
