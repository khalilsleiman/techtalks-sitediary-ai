"""Shared project, member and session prerequisites for a fresh installation."""

from alembic import op

revision = "0001_project_foundation"
down_revision = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE users (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            email text NOT NULL, full_name text NOT NULL, password_hash text NOT NULL,
            is_active boolean NOT NULL DEFAULT true,
            can_create_projects boolean NOT NULL DEFAULT false,
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE UNIQUE INDEX users_email_ci ON users (lower(email));
        CREATE TABLE sessions (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id uuid NOT NULL REFERENCES users(id), token_hash text NOT NULL UNIQUE,
            csrf_token_hash text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
            last_seen_at timestamptz NOT NULL DEFAULT now(), expires_at timestamptz NOT NULL,
            revoked_at timestamptz
        );
        CREATE INDEX sessions_by_user ON sessions(user_id, revoked_at);
        CREATE TABLE projects (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(), name text NOT NULL CHECK (btrim(name) <> ''),
            created_by uuid NOT NULL REFERENCES users(id), created_at timestamptz NOT NULL DEFAULT now(),
            status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','archived'))
        );
        CREATE TABLE project_members (
            project_id uuid NOT NULL REFERENCES projects(id), user_id uuid NOT NULL REFERENCES users(id),
            role text NOT NULL CHECK (role IN ('engineer','contractor')),
            active boolean NOT NULL DEFAULT true, removed_at timestamptz,
            PRIMARY KEY (project_id, user_id)
        );
        CREATE INDEX memberships_by_user ON project_members(user_id, active);
        CREATE TABLE site_areas (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(), project_id uuid NOT NULL REFERENCES projects(id),
            building text NOT NULL CHECK (btrim(building) <> ''), floor text, room text, grid_line text,
            active boolean NOT NULL DEFAULT true, UNIQUE (project_id, id)
        );
    """)


def downgrade() -> None:
    op.execute("DROP TABLE site_areas, project_members, projects, sessions, users")
