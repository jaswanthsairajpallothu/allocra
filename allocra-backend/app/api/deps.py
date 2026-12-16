import os
from datetime import datetime, timezone

from fastapi import Cookie, Depends, Header, Request
import jwt
from sqlalchemy.orm import Session

from app.core.database import get_db, set_rls_context
from app.core.errors import AuthConfigurationError, AuthRequired
from app.core.security import Principal, PrincipalType
from app.models.models import (
    AllocationRun,
    AuthSession,
    Project,
    ProjectMembership,
    Task,
    WorkspaceMembership,
)


def get_principal(
    request: Request,
    authorization: str | None = Header(default=None),
    access_cookie: str | None = Cookie(default=None, alias="allocra_access"),
    x_demo_user_id: str | None = Header(default=None),
    x_project_id: str | None = Header(default=None),
    x_workspace_id: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> Principal:
    token = access_cookie
    if authorization:
        if not authorization.startswith("Bearer "):
            raise AuthRequired("Authorization must use the Bearer scheme.")
        token = authorization.removeprefix("Bearer ").strip()

    if token:
        allocra_secret = os.getenv("ALLOCRA_SESSION_SECRET")
        if not allocra_secret or len(allocra_secret.encode("utf-8")) < 32:
            raise AuthConfigurationError(
                "Session signing must be configured with a secret of at least 32 bytes."
            )
        try:
            claims = jwt.decode(
                token,
                allocra_secret,
                algorithms=["HS256"],
                issuer="allocra",
                audience="allocra-api",
            )
        except jwt.PyJWTError as error:
            raise AuthRequired("Invalid session token.") from error

        user_id = claims.get("sub")
        session_id = claims.get("sid")
        if (
            claims.get("type") != "access"
            or not isinstance(user_id, str)
            or not isinstance(session_id, str)
        ):
            raise AuthRequired("Invalid session token.")

        set_rls_context(db, user_id)
        session = db.get(AuthSession, session_id)
        if (
            not session
            or session.user_id != user_id
            or session.revoked_at
            or session.expires_at <= datetime.now(timezone.utc).replace(tzinfo=None)
        ):
            raise AuthRequired("Session is invalid or expired.")

        platform_role = "USER"
    elif (
        os.getenv("ENVIRONMENT", "dev").lower() not in {"prod", "production"}
        and os.getenv("ALLOCRA_ALLOW_DEMO_AUTH") == "true"
        and x_demo_user_id
    ):
        user_id = x_demo_user_id
        platform_role = "USER"
    else:
        raise AuthRequired("Authorization is required.")

    workspace_id = (
        request.path_params.get("workspace_id")
        or request.query_params.get("workspace_id")
        or x_workspace_id
    )
    project_id = (
        request.path_params.get("project_id")
        or request.query_params.get("project_id")
        or x_project_id
    )
    task_id = request.path_params.get("task_id")
    allocation_run_id = request.path_params.get("run_id")

    if task_id:
        task = db.get(Task, task_id)
        if task:
            project_id = task.project_id
    if allocation_run_id:
        allocation_run = db.get(AllocationRun, allocation_run_id)
        if allocation_run:
            project_id = allocation_run.project_id
    if project_id:
        project = db.get(Project, project_id)
        if project:
            if workspace_id and workspace_id != project.workspace_id:
                raise AuthRequired("Workspace context does not match the requested project.")
            workspace_id = project.workspace_id

    workspace_role = None
    if workspace_id:
        wm = (
            db.query(WorkspaceMembership)
            .filter_by(workspace_id=workspace_id, user_id=user_id)
            .first()
        )
        if wm:
            set_rls_context(db, user_id, workspace_id)
            workspace_role = wm.role

    project_role = None
    if project_id:
        pm = (
            db.query(ProjectMembership)
            .filter_by(project_id=project_id, user_id=user_id)
            .first()
        )
        project_role = pm.role if pm else None

    return Principal(
        principal_type=PrincipalType.HUMAN,
        user_id=user_id,
        platform_role=platform_role,
        workspace_role=workspace_role,
        project_role=project_role,
    )
