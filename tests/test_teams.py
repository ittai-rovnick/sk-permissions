import pytest
from uuid import uuid4

@pytest.mark.asyncio
async def test_create_team(client):
    """Test creating a team"""
    response = await client.post(
        "/v1/teams",
        json={
            "name": "New Team",
            "source": "local",
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "New Team"
    assert data["source"] == "local"

@pytest.mark.asyncio
async def test_list_teams(client, test_team):
    """Test listing teams"""
    response = await client.get("/v1/teams")

    assert response.status_code == 200
    data = response.json()
    assert len(data) > 0
    # Should include test_team
    team_names = [t["name"] for t in data]
    assert test_team["name"] in team_names

@pytest.mark.asyncio
async def test_search_teams(client, test_team):
    """Test searching teams by name"""
    response = await client.get(
        "/v1/teams",
        params={"query": "Test"}
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data) > 0
    assert data[0]["name"] == test_team["name"]

@pytest.mark.asyncio
async def test_add_team_member(client, db, test_team):
    """Test adding a member to a team"""
    user_id = uuid4()

    # Create user
    await db.execute(
        """INSERT INTO users (id, email, display_name) VALUES ($1, 'user@example.com', 'User')""",
        user_id,
    )

    response = await client.post(
        f"/v1/teams/{test_team['id']}/members",
        json={"user_id": str(user_id)}
    )

    assert response.status_code == 200
    assert response.json()["added"] is True

@pytest.mark.asyncio
async def test_list_team_members(client, db, test_team):
    """Test listing team members"""
    user_id = uuid4()

    # Create and add user
    await db.execute(
        """INSERT INTO users (id, email, display_name) VALUES ($1, 'user@example.com', 'User')""",
        user_id,
    )
    await db.execute(
        """INSERT INTO team_members (team_id, user_id) VALUES ($1, $2)""",
        test_team['id'],
        user_id,
    )

    response = await client.get(f"/v1/teams/{test_team['id']}/members")

    assert response.status_code == 200
    data = response.json()
    assert len(data) > 0

@pytest.mark.asyncio
async def test_remove_team_member(client, db, test_team):
    """Test removing a member from a team"""
    user_id = uuid4()

    # Create and add user
    await db.execute(
        """INSERT INTO users (id, email, display_name) VALUES ($1, 'user@example.com', 'User')""",
        user_id,
    )
    await db.execute(
        """INSERT INTO team_members (team_id, user_id) VALUES ($1, $2)""",
        test_team['id'],
        user_id,
    )

    response = await client.delete(
        f"/v1/teams/{test_team['id']}/members/{user_id}"
    )

    assert response.status_code == 200
    assert response.json()["removed"] is True

@pytest.mark.asyncio
async def test_list_team_resources(client, db, test_user, test_team, test_workspace):
    """Test listing resources a team has access to"""
    # Grant team access to workspace
    await db.execute(
        """INSERT INTO permission_grants (resource_id, grantee_type, grantee_id, role, granted_by)
           VALUES ($1, 'team', $2, 'viewer', $3)""",
        test_workspace['id'],
        test_team['id'],
        test_user['id'],
    )

    response = await client.get(f"/v1/teams/{test_team['id']}/resources")

    assert response.status_code == 200
    data = response.json()
    assert len(data) > 0
    assert data[0]["name"] == test_workspace["name"]
