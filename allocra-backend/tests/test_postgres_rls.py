import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import DBAPIError

from app.core.db_readiness import verify_migration_head, verify_postgres_rls
from app.core.errors import AuthConfigurationError

MIGRATOR_URL = os.getenv("ALLOCRA_MIGRATOR_DATABASE_URL")
APP_URL = os.getenv("ALLOCRA_APP_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not MIGRATOR_URL or not APP_URL,
    reason="PostgreSQL role URLs are required for RLS integration tests.",
)


def _set_context(connection, user_id: str, workspace_id: str = "") -> None:
    connection.execute(
        text("SELECT set_config('app.user_id', :user_id, true)"),
        {"user_id": user_id},
    )
    connection.execute(
        text("SELECT set_config('app.workspace_id', :workspace_id, true)"),
        {"workspace_id": workspace_id},
    )


def test_allocra_app_cannot_read_or_write_another_workspace():
    migrator = create_engine(MIGRATOR_URL)
    app = create_engine(APP_URL)
    @event.listens_for(app, "begin")
    def _assume_app_role(connection):
        connection.exec_driver_sql("SET LOCAL ROLE allocra_app")

    verify_migration_head(app)
    verify_postgres_rls(app)

    with migrator.begin() as connection:
        connection.exec_driver_sql("SET ROLE allocra_migrator")
        connection.exec_driver_sql("GRANT UPDATE ON audit_logs TO allocra_app")
    try:
        with pytest.raises(AuthConfigurationError, match="audit_logs"):
            verify_postgres_rls(app)
    finally:
        with migrator.begin() as connection:
            connection.exec_driver_sql("SET ROLE allocra_migrator")
            connection.exec_driver_sql("REVOKE UPDATE ON audit_logs FROM allocra_app")
    verify_postgres_rls(app)

    suffix = uuid4().hex
    user_a, user_b = f"user-a-{suffix}", f"user-b-{suffix}"
    workspace_a, workspace_b = f"workspace-a-{suffix}", f"workspace-b-{suffix}"
    project_a, project_b = f"project-a-{suffix}", f"project-b-{suffix}"
    task_a, task_b = f"task-a-{suffix}", f"task-b-{suffix}"

    try:
        with migrator.begin() as connection:
            connection.exec_driver_sql("SET ROLE allocra_migrator")
            for user_id, email in (
                (user_a, f"{user_a}@example.test"),
                (user_b, f"{user_b}@example.test"),
            ):
                _set_context(connection, user_id)
                connection.execute(
                    text("INSERT INTO users (id, email, name) VALUES (:id, :email, :name)"),
                    {"id": user_id, "email": email, "name": user_id},
                )

            for user_id, workspace_id, project_id, task_id in (
                (user_a, workspace_a, project_a, task_a),
                (user_b, workspace_b, project_b, task_b),
            ):
                _set_context(connection, user_id, workspace_id)
                connection.execute(
                    text(
                        "INSERT INTO workspaces "
                        "(id, name, monitoring_mode, plan, owner_user_id, created_at) "
                        "VALUES (:id, :name, 'UNMONITORED', 'FREE', :owner, now())"
                    ),
                    {"id": workspace_id, "name": workspace_id, "owner": user_id},
                )
                connection.execute(
                    text(
                        "INSERT INTO workspace_memberships (id, workspace_id, user_id, role) "
                        "VALUES (:id, :workspace, :user, 'OWNER')"
                    ),
                    {
                        "id": f"membership-{user_id}",
                        "workspace": workspace_id,
                        "user": user_id,
                    },
                )
                connection.execute(
                    text(
                        "INSERT INTO projects (id, workspace_id, name, status, created_at) "
                        "VALUES (:id, :workspace, :name, 'ACTIVE', now())"
                    ),
                    {"id": project_id, "workspace": workspace_id, "name": project_id},
                )
                connection.execute(
                    text(
                        "INSERT INTO tasks "
                        "(id, project_id, title, required_level, priority, version) "
                        "VALUES (:id, :project, :title, 1, 'NORMAL', 1)"
                    ),
                    {"id": task_id, "project": project_id, "title": task_id},
                )

        with app.begin() as connection:
            _set_context(connection, user_a, workspace_a)
            visible_count = connection.execute(
                text("SELECT count(*) FROM tasks WHERE id = :task_id"),
                {"task_id": task_b},
            ).scalar_one()
            assert visible_count == 0

            with pytest.raises(DBAPIError):
                with connection.begin_nested():
                    connection.execute(
                        text(
                            "INSERT INTO workspace_memberships "
                            "(id, workspace_id, user_id, role) "
                            "VALUES (:id, :workspace, :user, 'OWNER')"
                        ),
                        {
                            "id": f"escape-membership-{suffix}",
                            "workspace": workspace_b,
                            "user": user_a,
                        },
                    )

            with pytest.raises(DBAPIError):
                with connection.begin_nested():
                    connection.execute(
                        text(
                            "INSERT INTO tasks "
                            "(id, project_id, title, required_level, priority, version) "
                            "VALUES (:id, :project, 'escape-attempt', 1, 'NORMAL', 1)"
                        ),
                        {"id": f"escape-{suffix}", "project": project_b},
                    )

            with pytest.raises(DBAPIError):
                with connection.begin_nested():
                    connection.execute(
                        text("DELETE FROM audit_logs WHERE actor_id = :user_id"),
                        {"user_id": user_a},
                    )
    finally:
        with migrator.begin() as connection:
            connection.exec_driver_sql("SET ROLE allocra_migrator")
            for user_id, workspace_id, project_id in (
                (user_a, workspace_a, project_a),
                (user_b, workspace_b, project_b),
            ):
                _set_context(connection, user_id, workspace_id)
                connection.execute(
                    text("DELETE FROM tasks WHERE project_id = :project"),
                    {"project": project_id},
                )
                connection.execute(
                    text("DELETE FROM projects WHERE id = :project"),
                    {"project": project_id},
                )
                connection.execute(
                    text("DELETE FROM workspace_memberships WHERE workspace_id = :workspace"),
                    {"workspace": workspace_id},
                )
                connection.execute(
                    text("DELETE FROM workspaces WHERE id = :workspace"),
                    {"workspace": workspace_id},
                )
                connection.execute(
                    text("DELETE FROM users WHERE id = :user"),
                    {"user": user_id},
                )
        app.dispose()
        migrator.dispose()
