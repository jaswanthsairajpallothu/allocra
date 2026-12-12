import os
from fastapi import Depends, Header
from google.auth.transport import requests
from google.oauth2 import id_token
import jwt
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AuthRequired
from app.core.security import Principal, PrincipalType
from app.models.models import ProjectMembership, WorkspaceMembership


def get_principal(
    authorization: str = Header(None),
    x_demo_user_id: str = Header(None),
    x_project_id: str = Header(None),
    x_workspace_id: str = Header(None),
    db: Session = Depends(get_db),
) -> Principal:
    user_id = None
    platform_role = "USER"

    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1]
        allocra_secret = os.getenv("ALLOCRA_SESSION_SECRET")
        try:
            claims = jwt.decode(token, allocra_secret, algorithms=["HS256"])
            user_id = claims.get("sub")
            platform_role = claims.get("platform_role", "USER")
        except jwt.PyJWTError:
            if os.getenv("ENVIRONMENT", "dev") == "dev":
                try:
                    claims = id_token.verify_firebase_token(
                        token,
                        requests.Request(),
                        audience=os.getenv("VITE_FIREBASE_PROJECT_ID"),
                    )
                    user_id = claims.get("sub")
                except Exception:
                    raise AuthRequired("Invalid session or identity token.")
            else:
                raise AuthRequired("Invalid session token.")
    elif os.getenv("ALLOCRA_ALLOW_DEMO_AUTH") == "true" and x_demo_user_id:
        user_id = x_demo_user_id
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
