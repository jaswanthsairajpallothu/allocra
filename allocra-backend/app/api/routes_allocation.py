from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_principal
from app.core.database import get_db
from app.core.errors import AllocationFailed, Conflict, Forbidden, NotFound
from app.core.security import Principal, evaluate_capability
from app.models.models import Allocation, AllocationRun, Member, Project, Task
from app.services.allocation_engine import run_allocation_for_task
from app.services.outbox import emit_event

router = APIRouter(tags=["allocation"])


@router.post("/projects/{project_id}/allocate")
def allocate(project_id: str, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise NotFound()

    result = evaluate_capability(principal, "allocation.run")
    if not result.allowed:
        raise Forbidden()

    tasks = db.query(Task).filter_by(project_id=project_id).filter(Task.assigned_member_id.is_(None)).all()
    if not tasks:
        raise AllocationFailed("No unassigned tasks to allocate.")

    members = db.query(Member).filter_by(workspace_id=project.workspace_id).all()

    run = AllocationRun(project_id=project_id, requested_by=principal.user_id, trigger="MANUAL")
    db.add(run)
    db.flush()

    any_success, any_failure = False, False
    for task in tasks:
        outcome = run_allocation_for_task(members, task)
        if outcome["chosen"] is None:
            any_failure = True
            db.add(Allocation(
                run_id=run.id, task_id=task.id, member_id=None,
                failure_reason=outcome["failure_reason"],
                candidate_snapshot=outcome["all_candidates"],
            ))
        else:
            any_success = True
            winner = outcome["chosen"]
            db.add(Allocation(
                run_id=run.id, task_id=task.id, member_id=winner.member_id,
                final_score=winner.final_score, status="PROPOSED",
                score_breakdown=[c.__dict__ for c in outcome["top3"]],
                candidate_snapshot=outcome["all_candidates"],
            ))

    run.status = "COMPLETED" if any_success and not any_failure else ("PARTIAL" if any_success else "FAILED")
    emit_event(db, "allocation.run.completed", {"run_id": run.id, "status": run.status}, tenant_id=project.workspace_id, actor_id=principal.user_id)
    db.commit()

    allocations = db.query(Allocation).filter_by(run_id=run.id).all()
    return {
        "run_id": run.id,
        "status": run.status,
        "allocations": [
            {"task_id": a.task_id, "member_id": a.member_id, "final_score": a.final_score, "failure_reason": a.failure_reason}
            for a in allocations
        ],
    }


@router.post("/allocation-runs/{run_id}/approve")
def approve_run(run_id: str, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    run = db.get(AllocationRun, run_id)
    if run is None:
        raise NotFound()

    result = evaluate_capability(principal, "allocation.approve")
    if not result.allowed:
        raise Forbidden()

    from datetime import datetime
    if datetime.utcnow() > run.expires_at:
        raise Conflict("Approval window (24h) has expired; proposal discarded.")

    # Self-approval IS allowed (§5.3) -- no four-eyes rule anywhere else in
    # this spec either. We record it plainly rather than hide it.
    run.approved_by = principal.user_id
    for a in db.query(Allocation).filter_by(run_id=run.id):
        if a.member_id:
            a.status = "APPROVED"
    db.commit()
    return {"run_id": run.id, "approved_by": run.approved_by, "self_approved": run.approved_by == run.requested_by}
