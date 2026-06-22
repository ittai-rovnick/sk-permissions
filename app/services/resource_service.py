from uuid import UUID
from typing import Optional
from fastapi import HTTPException
from app.core import DatabasePool, CacheClient
from .resolver import Resolver

class ResourceService:
    """Business logic for resource management"""

    # Valid resource types and parent-child relationships
    VALID_TYPES = {"workspace", "folder", "map", "group", "layer"}

    VALID_CHILDREN = {
        None: {"workspace", "folder", "map", "group", "layer"},
        "workspace": {"folder", "map", "layer"},
        "folder": {"folder", "map", "layer"},
        "map": {"group", "layer"},
        "group": {"group", "layer"},
        "layer": set(),
    }

    @staticmethod
    def validate_resource_type(resource_type: str):
        """Validate resource type"""
        if resource_type not in ResourceService.VALID_TYPES:
            raise HTTPException(
                400,
                f"Invalid resource type. Must be one of {ResourceService.VALID_TYPES}"
            )

    @staticmethod
    def validate_parent_child_hierarchy(parent_type: Optional[str], child_type: str):
        """Validate that a child can be created under a parent"""
        if child_type not in ResourceService.VALID_CHILDREN.get(parent_type, set()):
            raise HTTPException(
                400,
                f"Cannot create {child_type} under {parent_type}",
            )

    @staticmethod
    async def create_resource(
        resource_type: str,
        name: str,
        parent_id: Optional[UUID],
        actor_user_id: UUID,
        is_restricted: Optional[bool] = False,
    ) -> UUID:
        """Create a new resource"""
        ResourceService.validate_resource_type(resource_type)

        # Only SuperEditor can create workspaces
        if resource_type == "workspace":
            actor_row = await DatabasePool.fetchrow(
                "SELECT system_role FROM users WHERE id = $1",
                actor_user_id,
            )
            if not actor_row or actor_row['system_role'] != "superEditor":
                raise HTTPException(403, "Only SuperEditor can create workspaces")

        # Verify parent exists and check hierarchy
        parent_type = None
        parent_restricted = False
        if parent_id:
            parent = await DatabasePool.fetchrow(
                "SELECT type, is_restricted FROM resources WHERE id = $1",
                parent_id,
            )
            if not parent:
                raise HTTPException(404, "Parent resource not found")

            parent_type = parent['type']
            parent_restricted = parent['is_restricted']
            ResourceService.validate_parent_child_hierarchy(parent_type, resource_type)

            # Verify actor has Admin on parent
            actor_role = await Resolver.resolve(actor_user_id, parent_id)
            if actor_role != "admin":
                raise HTTPException(403, "Must be Admin on parent resource to create child")

        # Create resource
        async with DatabasePool.get_pool().acquire() as conn:
            async with conn.transaction():
                resource_id = await conn.fetchval(
                    """INSERT INTO resources
                       (type, parent_id, name, is_restricted, inherits_from_parent)
                       VALUES ($1, $2, $3, $4, $5)
                       RETURNING id""",
                    resource_type,
                    parent_id,
                    name,
                    is_restricted or parent_restricted,
                    True,
                )

                # For workspaces, grant SuperEditor as Admin
                if resource_type == "workspace":
                    await conn.execute(
                        """INSERT INTO permission_grants
                           (resource_id, grantee_type, grantee_id, role, granted_by)
                           VALUES ($1, 'user', $2, 'admin', $2)""",
                        resource_id,
                        actor_user_id,
                    )

                    await conn.execute(
                        """INSERT INTO permission_audit_log
                           (actor_user_id, resource_id, grantee_type, grantee_id, role, action)
                           VALUES ($1, $2, 'user', $3, 'admin', 'grant')""",
                        actor_user_id,
                        resource_id,
                        actor_user_id,
                    )

        return resource_id

    @staticmethod
    async def move_resource(
        resource_id: UUID,
        new_parent_id: Optional[UUID],
        actor_user_id: UUID,
    ):
        """Move a resource to a new parent"""
        resource = await DatabasePool.fetchrow(
            "SELECT * FROM resources WHERE id = $1",
            resource_id,
        )
        if not resource:
            raise HTTPException(404, "Resource not found")

        if resource['type'] == "workspace":
            raise HTTPException(400, "Cannot move workspaces")

        # Verify actor is Admin
        actor_role = await Resolver.resolve(actor_user_id, resource_id)
        if actor_role != "admin":
            raise HTTPException(403, "Must be Admin to move resource")

        # Verify new parent
        new_parent_type = None
        if new_parent_id:
            new_parent = await DatabasePool.fetchrow(
                "SELECT type FROM resources WHERE id = $1",
                new_parent_id,
            )
            if not new_parent:
                raise HTTPException(404, "New parent not found")
            new_parent_type = new_parent['type']
            ResourceService.validate_parent_child_hierarchy(new_parent_type, resource['type'])

        # Move in transaction
        async with DatabasePool.get_pool().acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    "UPDATE resources SET parent_id = $1 WHERE id = $2",
                    new_parent_id,
                    resource_id,
                )

                # Trigger recalculates path, but update descendants
                updated_resource = await conn.fetchrow(
                    "SELECT path FROM resources WHERE id = $1",
                    resource_id,
                )
                new_self_path = updated_resource['path']
                old_self_path = resource['path']

                if old_self_path != new_self_path:
                    old_nlevel = len(str(old_self_path).split("."))
                    await conn.execute(
                        """UPDATE resources
                           SET path = $1::ltree || subpath(path, $2 - 1)
                           WHERE path <@ $3 AND id <> $4""",
                        new_self_path,
                        old_nlevel,
                        old_self_path,
                        resource_id,
                    )

    @staticmethod
    async def delete_resource(resource_id: UUID, actor_user_id: UUID):
        """Delete a resource (cascades to children)"""
        resource = await DatabasePool.fetchrow(
            "SELECT * FROM resources WHERE id = $1",
            resource_id,
        )
        if not resource:
            raise HTTPException(404, "Resource not found")

        actor_role = await Resolver.resolve(actor_user_id, resource_id)
        if actor_role != "admin":
            raise HTTPException(403, "Must be Admin to delete resource")

        await DatabasePool.execute(
            "DELETE FROM resources WHERE id = $1",
            resource_id,
        )

        # Flush cache
        await CacheClient.get_redis().flushdb()

    @staticmethod
    async def restrict_resource(resource_id: UUID, actor_user_id: UUID):
        """Mark a resource as restricted"""
        resource = await DatabasePool.fetchrow(
            "SELECT * FROM resources WHERE id = $1",
            resource_id,
        )
        if not resource:
            raise HTTPException(404, "Resource not found")

        if resource['type'] == "layer":
            raise HTTPException(400, "Layers cannot be restricted")

        actor_role = await Resolver.resolve(actor_user_id, resource_id)
        if actor_role != "admin":
            raise HTTPException(403, "Must be Admin to restrict resource")

        async with DatabasePool.get_pool().acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    """UPDATE resources
                       SET is_restricted = TRUE
                       WHERE id = $1 OR path <@ $2""",
                    resource_id,
                    resource['path'],
                )

                await conn.execute(
                    """INSERT INTO permission_audit_log
                       (actor_user_id, resource_id, grantee_type, grantee_id, role, action)
                       VALUES ($1, $2, 'user', $1, NULL, 'restrict')""",
                    actor_user_id,
                    resource_id,
                )

        await CacheClient.get_redis().flushdb()

    @staticmethod
    async def unrestrict_resource(resource_id: UUID, actor_user_id: UUID):
        """Remove restricted flag from a resource"""
        resource = await DatabasePool.fetchrow(
            "SELECT * FROM resources WHERE id = $1",
            resource_id,
        )
        if not resource:
            raise HTTPException(404, "Resource not found")

        actor_role = await Resolver.resolve(actor_user_id, resource_id)
        if actor_role != "admin":
            raise HTTPException(403, "Must be Admin to unrestrict resource")

        async with DatabasePool.get_pool().acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    "UPDATE resources SET is_restricted = FALSE WHERE id = $1",
                    resource_id,
                )

                await conn.execute(
                    """INSERT INTO permission_audit_log
                       (actor_user_id, resource_id, grantee_type, grantee_id, role, action)
                       VALUES ($1, $2, 'user', $1, NULL, 'unrestrict')""",
                    actor_user_id,
                    resource_id,
                )

        await CacheClient.get_redis().flushdb()
