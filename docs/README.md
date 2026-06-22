# Permission Service

A standalone FastAPI service for managing permissions in the Geo Platform. Provides granular, role-based access control (RBAC) with visibility management for geographic resources.

## Architecture

```
app/
├── core/              # Core infrastructure
│   ├── db.py         # Database connection pool
│   ├── cache.py      # Redis caching
│   └── config.py     # Configuration management
├── services/          # Business logic (classes)
│   ├── resolver.py   # Permission resolution
│   ├── authz.py      # Authorization checks
│   ├── resource_service.py
│   ├── grant_service.py
│   └── team_service.py
├── api/               # API endpoints (routers)
│   ├── permissions.py
│   ├── grants.py
│   ├── resources.py
│   ├── teams.py
│   └── audit.py
├── schemas/           # Pydantic request/response models
│   ├── permissions.py
│   ├── grants.py
│   ├── resources.py
│   ├── teams.py
│   ├── audit.py
│   └── users.py
└── main.py           # FastAPI application

migrations/
└── 001_initial_schema.sql  # Database schema

run.py                # Application entry point
requirements.txt      # Python dependencies
```

## Setup

### 1. Environment

Copy `.env.example` to `.env` and configure:

```bash
cp .env.example .env
# Edit .env with your database/redis URLs
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Database Setup

```bash
# Apply migrations to your PostgreSQL database
psql -d permission_service -f migrations/001_initial_schema.sql
```

### 4. Run

```bash
python run.py
```

Server starts on `http://localhost:8000` by default.

## API Overview

All endpoints require `X-Internal-Auth` header with the shared secret.

### Permissions (Read)
- `GET /v1/permissions/check` - Check user access
- `POST /v1/permissions/resolve-bulk` - Resolve roles for multiple resources
- `GET /v1/permissions/visible-tree` - Get path-filtered resource tree
- `GET /v1/permissions/explain` - Explain user's access
- `GET /v1/permissions/lookup` - Manager/Admin lookup another user's access

### Grants (Write)
- `POST /v1/grants` - Create/update grant
- `DELETE /v1/grants/{id}` - Revoke grant
- `GET /v1/grants/resource/{id}` - List grants on resource

### Resources
- `POST /v1/resources` - Create resource
- `PATCH /v1/resources/{id}` - Update resource
- `POST /v1/resources/{id}/move` - Move resource
- `DELETE /v1/resources/{id}` - Delete resource
- `POST /v1/resources/{id}/restrict` - Mark restricted
- `POST /v1/resources/{id}/unrestrict` - Remove restriction

### Teams
- `POST /v1/teams` - Create team
- `GET /v1/teams` - List teams
- `POST /v1/teams/{id}/members` - Add member
- `DELETE /v1/teams/{id}/members/{user_id}` - Remove member
- `GET /v1/teams/{id}/members` - List members
- `GET /v1/teams/{id}/resources` - List team resources

### Audit
- `GET /v1/audit/resource/{id}` - List resource audit
- `GET /v1/audit/actor/{id}` - List actor's changes

## Resource Hierarchy

The service supports a flexible **5-level hierarchy** with nesting at multiple levels:

```
Workspace
  ├── Folder (can contain nested folders, maps, and layers)
  │   ├── Folder (nested - any depth)
  │   ├── Map
  │   │   ├── Group (can contain nested groups and layers)
  │   │   │   ├── Group (nested - any depth)
  │   │   │   └── Layer
  │   │   └── Layer (direct child of map)
  │   └── Layer (direct child of folder)
  ├── Map
  └── Layer (direct child of workspace)
```

**Key rules:**
- Folders can nest indefinitely
- Groups can nest indefinitely (within maps)
- Layers are leaf nodes (cannot have children)
- Layers can be children of maps, groups, or folders

## Key Concepts

### Roles (per-resource)
- **Admin**: Full control, can grant/revoke any role
- **Manager**: Can manage editors/viewers only, cannot touch admins
- **Editor**: Can edit content
- **Viewer**: Read-only access

### System Roles
- **SuperEditor**: Can do anything everywhere
- **SuperViewer**: Can see everything, read-only globally

### Visibility
- Everything is invisible by default
- Users see: resources they're granted on + ancestors (path up) + descendants
- Siblings are hidden unless explicitly granted
- "Restricted" resources only visible to whitelisted users

### Inheritance
- Roles inherit down the parent chain by default
- Can break inheritance on any resource
- Restriction cascades down and is inherited by new children

## Performance

- 300s TTL cache for role resolution
- Materialized `ltree` path for fast ancestry queries
- Bulk operations for high-concurrency map opens
- Targeted cache invalidation on grant changes

## Development

### Running Tests
```bash
# Setup test database
createdb permission_service_test
psql -d permission_service_test -f migrations/001_initial_schema.sql

# Run tests
pytest
```

### Code Organization

- **Services**: Business logic, authorization, cache management
- **Routers**: HTTP endpoints, request validation, response serialization
- **Schemas**: Pydantic models for request/response
- **Core**: Database, cache, and configuration

This separation makes the code testable and maintainable.
