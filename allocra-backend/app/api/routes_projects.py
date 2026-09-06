from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_principal
from app.core.database import get_db
from app.core.errors import Forbidden, NotFound, ValidationError
from app.core.security import Principal, Resource, evaluate_capability
from app.models.models import Project, ProjectMembership, Task
from app.services.outbox import emit_event

router = APIRouter(tags=["projects"])


class CreateProjectIn(BaseModel):
    name: str


@router.post("/workspaces/{workspace_id}/projects")
def create_project(workspace_id: str, body: CreateProjectIn, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    result = evaluate_capability(principal, "project.create")
    if not result.allowed:
        raise Forbidden()

    project = Project(workspace_id=workspace_id, name=body.name)
    db.add(project)
    db.flush()
    db.add(ProjectMembership(project_id=project.id, user_id=principal.user_id, role="PROJECT_MANAGER"))
    emit_event(db, "project.created", {"project_id": project.id, "name": project.name}, tenant_id=workspace_id, actor_id=principal.user_id)
    db.commit()
    return {"id": project.id, "name": project.name, "status": project.status}


class CreateTaskIn(BaseModel):
    title: str
    required_level: int = 1
    estimated_hours: float | None = None
    priority: str = "NORMAL"


@router.post("/projects/{project_id}/tasks")
def create_task(project_id: str, body: CreateTaskIn, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise NotFound()

    resource = Resource(project_archived=(project.status == "ARCHIVED"))
    result = evaluate_capability(principal, "task.create", resource=resource)
    if not result.allowed:
        raise Forbidden()

    if not (1 <= body.required_level <= 5):
        raise ValidationError("required_level must be between 1 and 5.")

    task = Task(
        project_id=project_id,
        title=body.title,
        required_level=body.required_level,
        estimated_hours=body.estimated_hours,
        priority=body.priority,
    )
    db.add(task)
    db.flush()
    emit_event(db, "task.created", {"task_id": task.id, "project_id": project_id}, tenant_id=project.workspace_id, actor_id=principal.user_id)
    db.commit()
    return {"id": task.id, "title": task.title, "required_level": task.required_level, "version": task.version}


class EditTaskIn(BaseModel):
    title: str | None = None
    version: int


@router.patch("/tasks/{task_id}")
def edit_task(task_id: str, body: EditTaskIn, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if task is None:
        raise NotFound()
    project = db.get(Project, task.project_id)

    resource = Resource(
        project_archived=(project.status == "ARCHIVED"),
        task_assigned_member_id=task.assigned_member_id,
    )
    result = evaluate_capability(principal, "task.edit", resource=resource)
    if not result.allowed:
        raise Forbidden()

    from app.core.errors import Conflict
    if body.version != task.version:
        raise Conflict("Task was modified by someone else -- refetch and retry.")

    if body.title:
        task.title = body.title
    task.version += 1
    db.commit()
    return {"id": task.id, "title": task.title, "version": task.version}
