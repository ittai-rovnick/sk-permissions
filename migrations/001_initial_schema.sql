-- Create extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS ltree;

-- RESOURCES: all five types in one tree
CREATE TABLE resources (
    id                   UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    type                 TEXT NOT NULL CHECK (type IN ('workspace','folder','map','group','layer')),
    parent_id            UUID REFERENCES resources(id) ON DELETE CASCADE,
    name                 TEXT NOT NULL,
    path                 LTREE NOT NULL,
    inherits_from_parent BOOLEAN NOT NULL DEFAULT TRUE,
    is_restricted        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_resources_parent    ON resources(parent_id);
CREATE INDEX idx_resources_path_gist ON resources USING GIST (path);
CREATE INDEX idx_resources_type      ON resources(type);

-- USERS (projection of Entra identities)
CREATE TABLE users (
    id           UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    entra_oid    TEXT UNIQUE,
    email        TEXT NOT NULL,
    display_name TEXT NOT NULL,
    system_role  TEXT CHECK (system_role IN ('superEditor','superViewer')),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_users_entra ON users(entra_oid);

-- TEAMS (people), local or Entra-synced
CREATE TABLE teams (
    id             UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name           TEXT NOT NULL,
    source         TEXT NOT NULL DEFAULT 'local' CHECK (source IN ('local','entra')),
    entra_group_id TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE team_members (
    team_id UUID NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    PRIMARY KEY (team_id, user_id)
);

CREATE INDEX idx_team_members_user ON team_members(user_id);

-- GRANTS: role + visibility together, to a user OR a team, on a resource
CREATE TABLE permission_grants (
    id           UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    resource_id  UUID NOT NULL REFERENCES resources(id) ON DELETE CASCADE,
    grantee_type TEXT NOT NULL CHECK (grantee_type IN ('user','team')),
    grantee_id   UUID NOT NULL,
    role         TEXT NOT NULL CHECK (role IN ('admin','manager','editor','viewer')),
    granted_by   UUID NOT NULL REFERENCES users(id),
    granted_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (resource_id, grantee_type, grantee_id)
);

CREATE INDEX idx_grants_resource ON permission_grants(resource_id);
CREATE INDEX idx_grants_grantee  ON permission_grants(grantee_type, grantee_id);

-- AUDIT LOG (append-only)
CREATE TABLE permission_audit_log (
    id            BIGSERIAL PRIMARY KEY,
    actor_user_id UUID NOT NULL REFERENCES users(id),
    resource_id   UUID NOT NULL REFERENCES resources(id),
    grantee_type  TEXT NOT NULL CHECK (grantee_type IN ('user','team')),
    grantee_id    UUID NOT NULL,
    role          TEXT,
    action        TEXT NOT NULL CHECK (action IN ('grant','revoke','role_change','restrict','unrestrict')),
    occurred_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_audit_resource ON permission_audit_log(resource_id, occurred_at DESC);
CREATE INDEX idx_audit_actor    ON permission_audit_log(actor_user_id, occurred_at DESC);

-- Helper: numeric role ordering for "highest wins"
CREATE OR REPLACE FUNCTION role_rank(r TEXT) RETURNS INT AS $$
  SELECT CASE r WHEN 'admin' THEN 4 WHEN 'manager' THEN 3
                WHEN 'editor' THEN 2 WHEN 'viewer' THEN 1 ELSE 0 END;
$$ LANGUAGE sql IMMUTABLE;

-- Path maintenance trigger
CREATE OR REPLACE FUNCTION set_resource_path() RETURNS TRIGGER AS $$
DECLARE
    parent_path LTREE;
    self_label  TEXT := replace(NEW.id::text, '-', '');
BEGIN
    IF NEW.parent_id IS NULL THEN
        NEW.path := self_label::ltree;
    ELSE
        SELECT path INTO parent_path FROM resources WHERE id = NEW.parent_id;
        NEW.path := parent_path || self_label::ltree;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_resource_path
    BEFORE INSERT OR UPDATE OF parent_id ON resources
    FOR EACH ROW EXECUTE FUNCTION set_resource_path();
