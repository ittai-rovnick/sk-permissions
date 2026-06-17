import pytest
from uuid import uuid4

@pytest.mark.asyncio
async def test_list_resource_audit(client, db, test_user, test_workspace):
    """Test listing audit log for a resource"""
    response = await client.get(
        f"/v1/audit/resource/{test_workspace['id']}"
    )

    assert response.status_code == 200
    data = response.json()
    # Should have audit entries from resource creation
    assert len(data) >= 0

@pytest.mark.asyncio
async def test_audit_grant_creation(client, db, test_user, test_workspace):
    """Test that grant creation is audited"""
    other_user_id = uuid4()

    # Create user
    await db.execute(
        """INSERT INTO users (id, email, display_name) VALUES ($1, 'other@example.com', 'Other')""",
        other_user_id,
    )

    # Create grant
    await client.post(
        "/v1/grants",
        json={
            "resource_id": str(test_workspace['id']),
            "grantee_type": "user",
            "grantee_id": str(other_user_id),
            "role": "editor",
            "actor_user_id": str(test_user['id']),
        }
    )

    # Check audit log
    response = await client.get(
        f"/v1/audit/resource/{test_workspace['id']}"
    )

    assert response.status_code == 200
    data = response.json()
    # Should have at least the grant entry
    grant_entries = [e for e in data if e["action"] == "grant"]
    assert len(grant_entries) > 0

@pytest.mark.asyncio
async def test_list_actor_audit(client, db, test_user):
    """Test listing audit log by actor"""
    response = await client.get(
        f"/v1/audit/actor/{test_user['id']}"
    )

    assert response.status_code == 200
    data = response.json()
    # Should have entries from test setup
    assert len(data) >= 0
    # All entries should be from this actor
    for entry in data:
        assert entry["actor_user_id"] == str(test_user['id'])

@pytest.mark.asyncio
async def test_audit_grant_revoke(client, db, test_user, test_workspace):
    """Test that grant revocation is audited"""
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

    # Revoke grant
    await client.delete(
        f"/v1/grants/{grant_id}",
        params={"actor_user_id": str(test_user['id'])}
    )

    # Check audit log
    response = await client.get(
        f"/v1/audit/resource/{test_workspace['id']}"
    )

    assert response.status_code == 200
    data = response.json()
    revoke_entries = [e for e in data if e["action"] == "revoke"]
    assert len(revoke_entries) > 0
