"""Enable forced tenant RLS and application-role grants on beta tables.

Revision ID: 20261216_02
Revises: 20261216_01
Create Date: 2026-12-16
"""
from alembic import op

revision = "20261216_02"
down_revision = "20261216_01"
branch_labels = None
depends_on = None

USER_ID = "NULLIF(current_setting('app.user_id', true), '')"
WORKSPACE_ID = "NULLIF(current_setting('app.workspace_id', true), '')"
MEMBER_WORKSPACES = (
    "SELECT workspace_id FROM workspace_memberships "
    f"WHERE user_id = {USER_ID}"
)
ACCESSIBLE_PROJECTS = "SELECT id FROM projects"
ACCESSIBLE_TASKS = "SELECT id FROM tasks"
ACCESSIBLE_RUNS = "SELECT id FROM allocation_runs"

TABLE_POLICIES = {
    "users": f"id = {USER_ID}",
    "workspaces": (
        f"owner_user_id = {USER_ID} OR id = {WORKSPACE_ID} "
        f"OR id IN ({MEMBER_WORKSPACES})"
    ),
    "workspace_memberships": (
        f"user_id = {USER_ID} OR workspace_id = {WORKSPACE_ID}",
        f"workspace_id = {WORKSPACE_ID}",
    ),
    "projects": (
        f"workspace_id = {WORKSPACE_ID} "
        f"OR workspace_id IN ({MEMBER_WORKSPACES})"
    ),
    "project_memberships": (
        f"user_id = {USER_ID} OR project_id IN ({ACCESSIBLE_PROJECTS})",
        f"project_id IN ({ACCESSIBLE_PROJECTS})",
    ),
    "project_policy_revocations": f"project_id IN ({ACCESSIBLE_PROJECTS})",
    "members": (
        f"workspace_id = {WORKSPACE_ID} "
        f"OR workspace_id IN ({MEMBER_WORKSPACES})"
    ),
    "tasks": f"project_id IN ({ACCESSIBLE_PROJECTS})",
    "allocation_runs": f"project_id IN ({ACCESSIBLE_PROJECTS})",
    "allocations": (
        f"task_id IN ({ACCESSIBLE_TASKS}) "
        f"AND run_id IN ({ACCESSIBLE_RUNS})"
    ),
    "outbox_events": (
        f"(actor_id = {USER_ID} AND "
        f"(tenant_id IS NULL OR tenant_id = {WORKSPACE_ID} "
        f"OR tenant_id IN ({MEMBER_WORKSPACES}))) "
        f"OR tenant_id = {WORKSPACE_ID} OR tenant_id IN ({MEMBER_WORKSPACES})"
    ),
    "audit_logs": (
        f"workspace_id = {WORKSPACE_ID} "
        f"OR workspace_id IN ({MEMBER_WORKSPACES}) "
        f"OR (workspace_id IS NULL AND actor_id = {USER_ID})"
    ),
    "onboarding_sessions": f"user_id = {USER_ID}",
    "auth_sessions": f"user_id = {USER_ID}",
    "refresh_tokens": (
        "session_id IN ("
        f"SELECT id FROM auth_sessions WHERE user_id = {USER_ID}"
        ")"
    ),
}


def upgrade() -> None:
    for table_name, policy in TABLE_POLICIES.items():
        select_predicate, write_predicate = (
            policy if isinstance(policy, tuple) else (policy, policy)
        )
        op.execute(f'ALTER TABLE "{table_name}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table_name}" FORCE ROW LEVEL SECURITY')
        op.execute(
            f'CREATE POLICY "{table_name}_tenant_read" ON "{table_name}" '
            f"FOR SELECT USING ({select_predicate})"
        )
        op.execute(
            f'CREATE POLICY "{table_name}_tenant_write" ON "{table_name}" '
            f"FOR ALL USING ({write_predicate}) WITH CHECK ({write_predicate})"
        )
        op.execute(f'ALTER TABLE "{table_name}" OWNER TO allocra_migrator')
        if table_name == "audit_logs":
            op.execute(f'REVOKE ALL ON TABLE "{table_name}" FROM allocra_app')
            op.execute(f'GRANT SELECT, INSERT ON TABLE "{table_name}" TO allocra_app')
        else:
            op.execute(
                f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "{table_name}" '
                "TO allocra_app"
            )

    op.execute("GRANT SELECT ON TABLE alembic_version TO allocra_app")
    op.execute(
        "ALTER DEFAULT PRIVILEGES FOR ROLE allocra_migrator IN SCHEMA public "
        "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO allocra_app"
    )


def downgrade() -> None:
    raise RuntimeError(
        "Allocra production migrations are forward-only; restore from backup instead."
    )
