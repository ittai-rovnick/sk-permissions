import pytest
from uuid import uuid4

@pytest.mark.asyncio
async def test_create_grant(client, db, test_user, test_workspace, test_folder):
    """Test creating a permission grant"""
    other_user_id = uuid4()

    # Create the other user in database
    await db.execute(
        """INSERT INTO users (id, email, display_name)
           VALUES ($1, 'other@example.com', 'Other User')""",
        other_user_id,
    )

    response = await client.post(
        "/v1/grants",
        json={
            "resource_id": str(test_folder['id']),
            "grantee_type": "user",
            "grantee_id": str(other_user_id),
            "role": "editor",
            "actor_user_id": str(test_user['id']),
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "editor"
    assert data["grantee_id"] == str(other_user_id)

@pytest.mark.asyncio
async def test_manager_cannot_grant_admin(client, db, test_user, test_workspace):
    """Test that Manager cannot grant Admin role"""
    manager_id = uuid4()
    other_user_id = uuid4()

    # Create manager user and grant Manager role on workspace
    await db.execute(
        """INSERT INTO users (id, email, display_name) VALUES ($1, 'manager@example.com', 'Manager')""",
        manager_id,
    )
    await db.execute(
        """INSERT INTO permission_grants (resource_id, grantee_type, grantee_id, role, granted_by)
           VALUES ($1, 'user', $2, 'manager', $3)""",
        test_workspace['id'],
        manager_id,
        test_user['id'],
    )

    # Create other user
    await db.execute(
        """INSERT INTO users (id, email, display_name) VALUES ($1, 'other@example.com', 'Other')""",
        other_user_id,
    )

    # Manager tries to grant Admin (should fail)
    response = await client.post(
        "/v1/grants",
        json={
            "resource_id": str(test_workspace['id']),
            "grantee_type": "user",
            "grantee_id": str(other_user_id),
            "role": "admin",
            "actor_user_id": str(manager_id),
        }
    )

    assert response.status_code == 403

@pytest.mark.asyncio
async def test_grant_to_team(client, db, test_user, test_workspace, test_team):
    """Test granting permission to a team"""
    response = await client.post(
        "/v1/grants",
        json={
            "resource_id": str(test_workspace['id']),
            "grantee_type": "team",
            "grantee_id": str(test_team['id']),
            "role": "viewer",
            "actor_user_id": str(test_user['id']),
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert data["grantee_type"] == "team"
    assert data["role"] == "viewer"

@pytest.mark.asyncio
async def test_update_grant(client, db, test_user, test_workspace, test_folder):
    """Test updating a grant role"""
    other_user_id = uuid4()

    # Create user
    await db.execute(
        """INSERT INTO users (id, email, display_name) VALUES ($1, 'other@example.com', 'Other')""",
        other_user_id,
    )

    # Create initial grant as viewer
    grant_response = await client.post(
        "/v1/grants",
        json={
            "resource_id": str(test_folder['id']),
            "grantee_type": "user",
            "grantee_id": str(other_user_id),
            "role": "viewer",
            "actor_user_id": str(test_user['id']),
        }
    )
    assert grant_response.json()["role"] == "viewer"

    # Update to editor by posting again with same grantee
    update_response = await client.post(
        "/v1/grants",
        json={
            "resource_id": str(test_folder['id']),
            "grantee_type": "user",
            "grantee_id": str(other_user_id),
            "role": "editor",
            "actor_user_id": str(test_user['id']),
        }
    )

    assert update_response.status_code == 200
    assert update_response.json()["role"] == "editor"

@pytest.mark.asyncio
async def test_delete_grant(client, db, test_user, test_workspace):
    """Test deleting a permission grant"""
    other_user_id = uuid4()

    # Create user
    await db.execute(
        """INSERT INTO users (id, email, display_name) VALUES ($1, 'other@example.com', 'Other')""",
        other_user_id,
    )

    # Create grant
    grant_response = await client.post(
        "/v1/grants",
        json={
            "resource_id": str(test_workspace['id']),
            "grantee_type": "user",
            "grantee_id": str(other_user_id),
            "role": "editor",
            "actor_user_id": str(test_user['id']),
        }
    )
    grant_id = grant_response.json()["id"]

    # Delete grant
    delete_response = await client.delete(
        f"/v1/grants/{grant_id}",
        params={"actor_user_id": str(test_user['id'])}
    )

    assert delete_response.status_code == 200
    assert delete_response.json()["deleted"] is True

@pytest.mark.asyncio
async def test_list_grants(client, test_workspace):
    """Test listing grants on a resource"""
    response = await client.get(
        f"/v1/grants/resource/{test_workspace['id']}"
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data) > 0
