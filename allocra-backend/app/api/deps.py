import os
from datetime import datetime, timezone

from fastapi import Cookie, Depends, Header
import jwt
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AuthConfigurationError, AuthRequired
from app.core.security import Principal, PrincipalType
from app.models.models import AuthSession, ProjectMembership, WorkspaceMembership


def get_principal(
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

    workspace_role = None
    if x_workspace_id:
        wm = (
            db.query(WorkspaceMembership)
            .filter_by(workspace_id=x_workspace_id, user_id=user_id)
            .first()
        )
        workspace_role = wm.role if wm else None

    project_role = None
    if x_project_id:
        pm = (
            db.query(ProjectMembership)
            .filter_by(project_id=x_project_id, user_id=user_id)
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
