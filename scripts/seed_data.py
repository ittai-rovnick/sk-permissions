#!/usr/bin/env python3
"""
Seed database with sample data for testing and development.

Usage:
    python scripts/seed_data.py
"""

import asyncio
import sys
from uuid import uuid4
from app.core import DatabasePool, CacheClient
from app.services import UserService, TeamService, ResourceService

async def seed_data():
    """Create sample data"""
    await DatabasePool.init()
    await CacheClient.init()

    try:
        print("🌱 Seeding database...")

        # Create users
        print("\n👥 Creating users...")
        users = []

        # SuperEditor
        super_editor_id = await UserService.create_user(
            email="admin@geo.platform",
            display_name="Admin User",
            system_role="superEditor",
        )
        users.append({"id": super_editor_id, "name": "Admin User", "email": "admin@geo.platform"})
        print(f"  ✓ Admin: {super_editor_id}")

        # Regular users
        regular_user_id = await UserService.create_user(
            email="user@geo.platform",
            display_name="Regular User",
        )
        users.append({"id": regular_user_id, "name": "Regular User", "email": "user@geo.platform"})
        print(f"  ✓ User: {regular_user_id}")

        surveyor_id = await UserService.create_user(
            email="surveyor@geo.platform",
            display_name="Field Surveyor",
        )
        users.append({"id": surveyor_id, "name": "Field Surveyor", "email": "surveyor@geo.platform"})
        print(f"  ✓ Surveyor: {surveyor_id}")

        # Create teams
        print("\n👫 Creating teams...")
        teams = []

        field_team_id = await TeamService.create_team("Field Team", source="local")
        teams.append({"id": field_team_id, "name": "Field Team"})
        print(f"  ✓ Field Team: {field_team_id}")

        office_team_id = await TeamService.create_team("Office Team", source="local")
        teams.append({"id": office_team_id, "name": "Office Team"})
        print(f"  ✓ Office Team: {office_team_id}")

        # Add team members
        await TeamService.add_member(field_team_id, surveyor_id)
        await TeamService.add_member(office_team_id, regular_user_id)
        print("  ✓ Team membership configured")

        # Create resources
        print("\n🗺️  Creating resources...")

        # Workspace
        workspace_id = await ResourceService.create_resource(
            "workspace",
            "Main Geo Project",
            None,
            super_editor_id,
        )
        print(f"  ✓ Workspace: {workspace_id}")

        # Folders
        folder1_id = await ResourceService.create_resource(
            "folder",
            "North Region",
            workspace_id,
            super_editor_id,
        )
        print(f"  ✓ Folder: {folder1_id}")

        folder2_id = await ResourceService.create_resource(
            "folder",
            "South Region",
            workspace_id,
            super_editor_id,
        )
        print(f"  ✓ Folder: {folder2_id}")

        # Maps
        map1_id = await ResourceService.create_resource(
            "map",
            "Survey Map 2024",
            folder1_id,
            super_editor_id,
        )
        print(f"  ✓ Map: {map1_id}")

        # Groups and Layers
        group_id = await ResourceService.create_resource(
            "group",
            "Data Layers",
            map1_id,
            super_editor_id,
        )
        print(f"  ✓ Group: {group_id}")

        layer1_id = await ResourceService.create_resource(
            "layer",
            "Property Boundaries",
            group_id,
            super_editor_id,
        )
        print(f"  ✓ Layer: {layer1_id}")

        print("\n✅ Database seeded successfully!")
        print("\n📊 Summary:")
        print(f"  Users created: {len(users)}")
        print(f"  Teams created: {len(teams)}")
        print(f"  Resources created: 6 (1 workspace, 2 folders, 1 map, 1 group, 1 layer)")

    finally:
        await DatabasePool.close()
        await CacheClient.close()

if __name__ == "__main__":
    asyncio.run(seed_data())
