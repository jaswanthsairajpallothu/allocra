from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_principal
from app.core.database import get_db
from app.core.errors import ValidationError
from app.core.security import Principal
from app.models.models import User, Workspace, WorkspaceMembership
from app.services.outbox import emit_event

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


class CreateWorkspaceIn(BaseModel):
    name: str
    monitoring_mode: str | None = None  # deliberately optional in the schema so we can 422 with our own message


@router.post("")
def create_workspace(body: CreateWorkspaceIn, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    # ED-011: no factory default -- omission is a 422, never a guessed value.
    if body.monitoring_mode not in {"MONITORED", "UNMONITORED"}:
        raise ValidationError("monitoring_mode is required and must be MONITORED or UNMONITORED.")

    user = db.get(User, principal.user_id)
    if user is None:
        user = User(id=principal.user_id, email=f"{principal.user_id}@demo.local", name=principal.user_id)
        db.add(user)
        db.flush()

    ws = Workspace(name=body.name, monitoring_mode=body.monitoring_mode, owner_user_id=user.id)
    db.add(ws)
    db.flush()

    db.add(WorkspaceMembership(workspace_id=ws.id, user_id=user.id, role="OWNER"))

    emit_event(
        db,
        event_name="workspace.created",
        payload={"workspace_id": ws.id, "name": ws.name},
        tenant_id=ws.id,
        actor_id=user.id,
    )
    db.commit()
    return {"id": ws.id, "name": ws.name, "monitoring_mode": ws.monitoring_mode, "plan": ws.plan}
