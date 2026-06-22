# Permission Service — Development Guide

This is a **FastAPI-based Permission Service** for the Geo Platform. It manages granular, role-based access control (RBAC) for geographic resources with visibility management.

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Start with Docker Compose (PostgreSQL + Redis + API)
docker-compose up -d

# Initialize database
python scripts/init_db.py

# Seed with sample data (optional)
python scripts/seed_data.py

# Run server
python run.py
```

Visit `http://localhost:8000/docs` for interactive API docs.

## Architecture

**Separation of Concerns:**
- **Core** (`app/core/`): Database, cache, configuration, logging
- **Services** (`app/services/`): Business logic (resolver, authz, resource/grant/team/user management)
- **API** (`app/api/`): HTTP routers, request/response handling
- **Schemas** (`app/schemas/`): Pydantic request/response models
- **Utils** (`app/utils/`): Error classes, validators

**No god objects.** Each service class handles one domain. Routers call services. Services call database. Database is dependency-injected.

## Key Concepts

### Permissions = ROLE + VISIBILITY

**ROLE** (what you can do):
- `admin`: Full control, can grant/revoke any role
- `manager`: Can manage editors/viewers only, cannot touch admins
- `editor`: Can edit content
- `viewer`: Read-only

**VISIBILITY** (whether you can see it):
- Everything invisible by default (whitelist-only)
- You see: your grants + ancestors (path up) + descendants
- You DON'T see: siblings unless explicitly granted

### Resource Hierarchy

The service supports a **flexible 5-level hierarchy** with nesting support:

```
Workspace
  ├── Folder (can nest, can contain maps and layers)
  │   ├── Folder (nested)
  │   ├── Map
  │   │   ├── Group (can nest, can contain layers)
  │   │   │   ├── Group (nested)
  │   │   │   └── Layer
  │   │   └── Layer (direct)
  │   └── Layer (direct)
  ├── Map
  └── Layer (direct)
```

**Validation Rules:**
- Workspace → Folder, Map, or Layer
- Folder → Folder (nested), Map, or Layer
- Map → Group or Layer
- Group → Group (nested) or Layer
- Layer → (leaf node)

All in one `resources` table, differentiated by `type`. Path is materialized via `ltree` for fast queries.

### SuperEditor & SuperViewer

- **SuperEditor**: Can do anything, everywhere. Bypasses all checks.
- **SuperViewer**: Can see anything, read-only globally.

### Teams

Groups of users. Permissions granted to teams (not just individuals). Teams can be:
- **Local**: Fully managed in-app
- **Entra**: Read-only, synced from Microsoft Entra ID

## Development Tasks

### Adding a New Endpoint

1. **Define schema** in `app/schemas/{domain}.py`
2. **Write service logic** in `app/services/{domain}_service.py`
3. **Create router** in `app/api/{domain}.py`
4. **Include router** in `app/main.py`
5. **Write tests** in `tests/test_{domain}.py`

### Running Tests

```bash
pytest tests/ -v
# or
make test
```

Test database is separate (see `conftest.py` for fixtures).

### Debugging

- Server logs go to stdout
- Set `DEBUG=true` in `.env` for verbose mode
- Use `/health` endpoint to check DB/Redis connectivity

## Database

### Migrations

Schema is in `migrations/001_initial_schema.sql`. To apply:

```bash
python scripts/init_db.py
# or manually
psql -d permission_service -f migrations/001_initial_schema.sql
```

### Key Tables

- `resources` — All 5 types (workspace/folder/map/group/layer), plus `path` (ltree), `inherits_from_parent`, `is_restricted`
- `users` — Identity projection from Entra, plus system roles
- `teams` — Groups of users (local or Entra-synced)
- `team_members` — Membership (user ↔ team)
- `permission_grants` — Role assignments (resource ↔ user/team ↔ role)
- `permission_audit_log` — Append-only log of all permission changes

### Path Maintenance

The `path` column uses PostgreSQL's `ltree` type. A trigger (`trg_resource_path`) maintains it automatically on INSERT/UPDATE.

**Example:**
```
Workspace (id=abc123) → path = 'abc123'
Folder (id=def456)    → path = 'abc123.def456'
Map (id=ghi789)       → path = 'abc123.def456.ghi789'
```

This enables fast ancestor/descendant queries using `<@` and `@>` operators.

## Caching

**Two-tier Redis cache:**
1. **Permission cache** (`perm:{user_id}:{resource_id}`): Role resolution, 300s TTL
2. **Visible set cache** (`visible:{user_id}:{workspace_id}`): Filtered tree (future use)

**Invalidation:** On grant/revoke, we invalidate:
- Affected users' caches
- Their workspace's visible-set cache

No global flushes. Targeted invalidation only.

## Authorization Checks

**Enforced in every write:**
- `can_actor_assign()` — Can actor assign this role to this grantee?
  - Admin can assign any role
  - Manager can only assign editor/viewer, can't touch admins
  - Others can't assign anything
- `resolve()` — What role does user have on this resource?
- `get_visible_resources()` — What can user see?

All in `app/services/authz.py` and `app/services/resolver.py`.

## Entra Integration

To sync users/teams from Entra ID, call:

```python
from app.services.entra_sync import EntaraSyncService

results = await EntaraSyncService.full_entra_sync(
    users_from_entra=[...],  # From Microsoft Graph API
    groups_from_entra=[...]
)
```

Sync is **idempotent** — safe to run on a schedule (e.g., hourly). Creates/updates users and team memberships, never deletes.

## Internal API Contract

The Geo Platform API calls Permission Service with:

```http
GET /v1/permissions/check?subject_user_id=X&resource_id=Y
    X-Internal-Auth: {INTERNAL_AUTH_SECRET}
```

All endpoints require this header. See `app/main.py` middleware.

## Common Errors

| Code | Meaning |
|------|---------|
| 400 | Invalid request (bad hierarchy, invalid role, etc.) |
| 401 | Missing/invalid `X-Internal-Auth` header |
| 403 | Permission denied (not authorized to do this) |
| 404 | Resource/user/team not found |
| 409 | Conflict (user email already exists, etc.) |

## Performance Expectations

- **Permission check** (`/v1/permissions/check`): <50ms (cached) or <200ms (uncached, with DB climb)
- **Visible tree** (`/v1/permissions/visible-tree`): 100–500ms depending on tree size
- **Bulk resolution** (`/v1/permissions/resolve-bulk`): Parallelized per resource
- **Map open** (N layers): One bulk call, not N single checks

## Notes for Future Maintainers

1. **Never modify the handoff docs** (`PERMISSION_SYSTEM_DESIGN.md`, `PERMISSION_API_IMPLEMENTATION.md`). They're frozen specs. Update CLAUDE.md instead.
2. **Restriction cascades down.** If you mark a folder restricted, all descendants are automatically restricted. This is by design.
3. **Inheritance can break.** `inherits_from_parent=false` stops the climb. The next grant up the chain is used as the source.
4. **Visibility is separate from role.** Even if you can't see a resource, you still have the role on it if you were granted it. Visibility just hides it from your tree view.
5. **No negative permissions.** Only grants exist. To revoke, delete the grant. This keeps the model simple.
6. **All timestamps are UTC.** Check `created_at`, `updated_at`, `granted_at`, `occurred_at` — all are `TIMESTAMPTZ`.
7. **Team membership is live.** If a user is removed from a Team, their permissions granted via that Team are immediately gone (no cache delay). Direct grants are unaffected.

## Troubleshooting

**Database connection fails:**
- Check `DATABASE_URL` in `.env`
- Ensure PostgreSQL is running: `docker-compose ps`
- Verify `ltree` extension exists: `psql -d permission_service -c "CREATE EXTENSION IF NOT EXISTS ltree;"`

**Redis connection fails:**
- Check `REDIS_URL` in `.env`
- Ensure Redis is running: `docker-compose ps`

**Tests fail:**
- Ensure test database exists: `createdb permission_service_test`
- Run migrations on test DB
- Check `conftest.py` for fixture setup

## Useful Commands

```bash
# Watch the logs
docker-compose logs -f api

# Reset database (careful!)
docker-compose down -v
docker-compose up -d
python scripts/init_db.py

# Direct database access
docker-compose exec postgres psql -U permission_user -d permission_service

# Check cache
docker-compose exec redis redis-cli
> KEYS perm:*
> FLUSHDB
```

## Links

- **Spec:** See `PERMISSION_SYSTEM_DESIGN.md` for conceptual design
- **API Spec:** See `PERMISSION_API_IMPLEMENTATION.md` for endpoint details
- **FastAPI Docs:** http://localhost:8000/docs (interactive, auto-generated from code)
