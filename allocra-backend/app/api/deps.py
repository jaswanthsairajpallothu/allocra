"""
NOTE ON AUTH: the real spec is Azure AD B2C + custom JWT (ADR-020). Standing
that up (tenant registration, token issuance, JWKS validation) is
infra/config work, not RBAC-logic work, and it would add nothing to what
this build is meant to demonstrate. This dependency is an explicit,
clearly-labeled stub: it trusts an `X-Demo-User-Id` header and loads that
user's real workspace/project roles from the DB, so every RBAC decision
downstream is still genuine -- only *how the identity got attached to the
request* is faked.
"""
from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AuthRequired
from app.core.security import Principal, PrincipalType
from app.models.models import ProjectMembership, WorkspaceMembership


def get_principal(
    x_demo_user_id: str = Header(None),
    x_project_id: str = Header(None),
    x_workspace_id: str = Header(None),
    db: Session = Depends(get_db),
) -> Principal:
    if not x_demo_user_id:
        raise AuthRequired("Missing X-Demo-User-Id (demo auth stub).")

    workspace_role = None
    if x_workspace_id:
        wm = (
            db.query(WorkspaceMembership)
            .filter_by(workspace_id=x_workspace_id, user_id=x_demo_user_id)
            .first()
        )
        workspace_role = wm.role if wm else None

    project_role = None
    if x_project_id:
        pm = (
            db.query(ProjectMembership)
            .filter_by(project_id=x_project_id, user_id=x_demo_user_id)
            .first()
        )
        project_role = pm.role if pm else None

    return Principal(
        principal_type=PrincipalType.HUMAN,
        user_id=x_demo_user_id,
        platform_role="USER",
        workspace_role=workspace_role,
        project_role=project_role,
    )
