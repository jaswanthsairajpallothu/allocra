from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_principal
from app.core.database import get_db
from app.core.errors import Conflict, Forbidden, NotFound
from app.core.security import Principal
from app.models.models import Channel, ChannelMember, GanttDependency, GanttTask, Message
from app.services.outbox import emit_event

router = APIRouter(tags=["collaboration"])


class CreateChannelIn(BaseModel):
    workspace_id: str
    name: str = Field(min_length=1)


class SendMessageIn(BaseModel):
    body: str = Field(min_length=1)
    client_message_id: str | None = None


class GanttDependencyIn(BaseModel):
    predecessor_id: str
    successor_id: str
    dependency_type: str = Field(pattern="^(FS|SS|FF|SF)$")
    lag_days: int = 0
    auto_propagate: bool = True


@router.post("/channels")
def create_channel(body: CreateChannelIn, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    channel = Channel(workspace_id=body.workspace_id, name=body.name)
    db.add(channel)
    db.flush()
    db.add(ChannelMember(channel_id=channel.id, user_id=principal.user_id))
    emit_event(db, "message.created", {"channel_id": channel.id}, tenant_id=body.workspace_id, actor_id=principal.user_id)
    db.commit()
    return {"id": channel.id, "name": channel.name, "workspace_id": channel.workspace_id}


@router.post("/channels/{channel_id}/messages")
def send_message(channel_id: str, body: SendMessageIn, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    channel = db.get(Channel, channel_id)
    if channel is None:
        raise NotFound()
    member = db.query(ChannelMember).filter_by(channel_id=channel_id, user_id=principal.user_id).first()
    if member is None:
        raise Forbidden()

    channel.last_seq += 1
    message = Message(
        channel_id=channel_id,
        sender_id=principal.user_id,
        sequence_number=channel.last_seq,
        body=body.body,
        client_message_id=body.client_message_id,
    )
    db.add(message)
    db.flush()
    emit_event(db, "message.created", {
        "message_id": message.id,
        "channel_id": channel_id,
        "sequence_number": message.sequence_number,
    }, tenant_id=channel.workspace_id, actor_id=principal.user_id)
    db.commit()
    return {"id": message.id, "sequence_number": message.sequence_number}


@router.get("/channels/{channel_id}/messages")
def replay_messages(channel_id: str, last_received_sequence_number: int = 0,
                    principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    channel = db.get(Channel, channel_id)
    if channel is None:
        raise NotFound()
    member = db.query(ChannelMember).filter_by(channel_id=channel_id, user_id=principal.user_id).first()
    if member is None:
        raise Forbidden()
    cutoff = datetime.utcnow().timestamp() - 86400
    messages = (
        db.query(Message)
        .filter(Message.channel_id == channel_id)
        .filter(Message.sequence_number > last_received_sequence_number)
        .filter(Message.deleted_at.is_(None))
        .order_by(Message.sequence_number.asc())
        .all()
    )
    return [{"id": m.id, "sequence_number": m.sequence_number, "body": m.body,
             "sender_id": m.sender_id} for m in messages]


@router.post("/projects/{project_id}/gantt/dependencies")
def add_gantt_dependency(project_id: str, body: GanttDependencyIn,
                         principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    if body.predecessor_id == body.successor_id:
        raise Conflict("Circular dependency is not allowed.")
    if body.dependency_type == "FS" and body.lag_days < -50:
        raise Conflict("Negative lag exceeds its allowed limit.")
    if body.lag_days < 0 and body.dependency_type != "FS":
        raise Conflict("Negative lag is allowed only for FS dependencies.")

    predecessor = db.get(GanttTask, body.predecessor_id)
    successor = db.get(GanttTask, body.successor_id)
    if predecessor is None or successor is None:
        raise NotFound()
    if predecessor.project_id != project_id or successor.project_id != project_id:
        raise Forbidden()

    dependency = GanttDependency(
        project_id=project_id,
        predecessor_id=body.predecessor_id,
        successor_id=body.successor_id,
        dependency_type=body.dependency_type,
        lag_days=body.lag_days,
        auto_propagate=body.auto_propagate,
    )
    db.add(dependency)
    db.flush()
    emit_event(db, "gantt.task.rescheduled", {
        "project_id": project_id,
        "dependency_id": dependency.id,
    }, tenant_id=None, actor_id=principal.user_id)
    db.commit()
    return {"id": dependency.id, "dependency_type": dependency.dependency_type}
