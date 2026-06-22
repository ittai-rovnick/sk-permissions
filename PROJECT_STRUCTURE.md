# Project Structure

Clean, organized folder structure for the Permission Service.

## Directory Layout

```
sk-permissions/
├── app/                              # Main application package
│   ├── __init__.py
│   ├── main.py                       # FastAPI application factory
│   ├── constants.py                  # Application constants & enums
│   │
│   ├── api/                          # HTTP API routers
│   │   ├── __init__.py
│   │   └── v1/                       # API v1 endpoints
│   │       ├── __init__.py
│   │       ├── permissions.py        # Permission check, resolve, explain
│   │       ├── grants.py             # Grant CRUD
│   │       ├── resources.py          # Resource CRUD + move + restrict
│   │       ├── teams.py              # Team management
│   │       ├── users.py              # User management
│   │       └── audit.py              # Audit log queries
│   │
│   ├── core/                         # Infrastructure & core services
│   │   ├── __init__.py
│   │   ├── config.py                 # Configuration management
│   │   ├── db.py                     # Database connection pool (asyncpg)
│   │   ├── cache.py                  # Redis caching client
│   │   └── logging.py                # Structured logging
│   │
│   ├── services/                     # Business logic layer
│   │   ├── __init__.py
│   │   ├── authz.py                  # Authorization checks & role ranking
│   │   ├── resolver.py               # Permission resolution engine
│   │   ├── resource_service.py       # Resource management logic
│   │   ├── grant_service.py          # Grant management logic
│   │   ├── team_service.py           # Team management logic
│   │   ├── user_service.py           # User management logic
│   │   └── entra_sync.py             # Entra ID sync service
│   │
│   ├── schemas/                      # Pydantic request/response models
│   │   ├── __init__.py
│   │   ├── permissions.py            # Permission models
│   │   ├── grants.py                 # Grant models
│   │   ├── resources.py              # Resource models
│   │   ├── teams.py                  # Team models
│   │   ├── users.py                  # User models
│   │   └── audit.py                  # Audit models
│   │
│   ├── middleware/                   # HTTP middleware
│   │   ├── __init__.py
│   │   └── auth.py                   # Internal auth verification
│   │
│   └── utils/                        # Utility functions & helpers
│       ├── __init__.py
│       ├── errors.py                 # Custom exception classes
│       └── validators.py             # Input validation functions
│
├── tests/                            # Test suite
│   ├── __init__.py
│   ├── conftest.py                   # Pytest fixtures & configuration
│   ├── integration/                  # Integration tests
│   │   ├── __init__.py
│   │   ├── test_permissions.py
│   │   ├── test_grants.py
│   │   ├── test_resources.py
│   │   ├── test_teams.py
│   │   ├── test_audit.py
│   │   └── test_users.py
│   └── unit/                         # Unit tests (future)
│       └── __init__.py
│
├── scripts/                          # Admin utilities
│   ├── __init__.py
│   ├── init_db.py                    # Database initialization
│   └── seed_data.py                  # Sample data generation
│
├── migrations/                       # Database migrations
│   └── 001_initial_schema.sql        # Initial schema with ltree
│
├── docs/                             # Documentation
│   ├── README.md                     # Quick start & overview
│   ├── CLAUDE.md                     # Development guide
│   ├── DEPLOYMENT.md                 # Production deployment
│   ├── COVERAGE.md                   # Requirement coverage
│   └── IMPLEMENTATION_SUMMARY.md     # Project summary
│
├── run.py                            # Application entry point
├── requirements.txt                  # Python dependencies
├── pytest.ini                        # Pytest configuration
├── Dockerfile                        # Container image
├── docker-compose.yml                # Local dev environment
├── Makefile                          # Development commands
├── .env.example                      # Environment template
├── .gitignore                        # Git ignore rules
└── PROJECT_STRUCTURE.md              # This file
```

## Key Principles

### Separation of Concerns
- **api/**: HTTP request handling only, delegates to services
- **services/**: Business logic, authorization, data access, hierarchy validation
- **core/**: Infrastructure (database, cache, config)
- **schemas/**: Data validation via Pydantic
- **utils/**: Reusable helpers (errors, validators, hierarchy rules)
- **middleware/**: Cross-cutting concerns (auth)

### Layered Architecture
```
HTTP Request
    ↓
Middleware (auth)
    ↓
Router (api/v1/)
    ↓
Service (services/)
    ↓
Database (core/db) / Cache (core/cache)
    ↓
Response
```

### No God Objects
Each service class has a single responsibility:
- `resolver.py` — permission resolution only
- `authz.py` — authorization checks only
- `resource_service.py` — resource operations only
- etc.

### Testability
- Services are stateless and dependency-injected
- Core (DB, cache) is mockable
- Tests in `integration/` (with real DB) and `unit/` (with mocks)

## File Purposes

### app/main.py
- FastAPI application factory
- Middleware registration
- Router registration
- Startup/shutdown events

### app/constants.py
- Resource types, roles, role ranks
- Validation constants
- Cache TTL settings

### app/api/v1/
- HTTP endpoint definitions
- Request/response serialization
- Input validation via Pydantic

### app/services/
- Business logic (no HTTP details)
- Authorization enforcement
- Database queries and transformations
- Cache management

### app/core/
- Database connection pooling
- Redis cache client
- Configuration loading
- Logging setup

### tests/
- `conftest.py`: Fixtures (users, teams, resources)
- `integration/`: Tests with real database
- `unit/`: Tests with mocks (future)

## Imports

When importing within the package:
```python
# ✓ Good: from app.services import Resolver
# ✓ Good: from app.core import DatabasePool
# ✗ Bad: from services import Resolver  (relative imports)
```

Always use absolute imports from the `app` package root.

## Adding a New Feature

1. **Schema**: Define request/response in `app/schemas/{domain}.py`
2. **Service**: Add business logic in `app/services/{domain}_service.py`
3. **Router**: Add endpoint in `app/api/v1/{domain}.py`
4. **Tests**: Add integration tests in `tests/integration/test_{domain}.py`
5. **Register**: Import router in `app/main.py` and `app.include_router()`

## Running Tests

```bash
# All tests
pytest tests/

# Integration only
pytest tests/integration/

# Unit only
pytest tests/unit/

# Specific file
pytest tests/integration/test_permissions.py

# Verbose
pytest tests/ -v
```

## Development Commands

```bash
make install          # Install dependencies
make dev              # Start with docker-compose
make test             # Run tests
make lint             # Check code style
make format           # Format code
make clean            # Clean cache
make init-db          # Initialize database
make seed             # Seed sample data
```

---

**Last updated:** 2026-06-17
