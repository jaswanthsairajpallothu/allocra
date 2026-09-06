from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_principal
from app.core.database import get_db
from app.core.security import Principal
from app.models.models import OnboardingSession
from app.services.ai_tools import invoke_tool

router = APIRouter(prefix="/ai", tags=["ai"])


class ToolInvokeIn(BaseModel):
    input: dict = {}
    simulate_timeout: bool = False


# Trivial mock executors standing in for real tool implementations --
# ADR-013's "mock" provider tier. Swapping these for real handlers that
# call the actual domain services is the only change needed to go live;
# the authorization path above them is already production-shaped.
_MOCK_EXECUTORS = {
    "search_knowledgebase": lambda inp: {"results": [], "confidence": 0.0},
    "send_message": lambda inp: {"message_id": "demo-msg-1"},
    "move_gantt_task": lambda inp: {"scheduled": True},
    "create_workspace": lambda inp: {"workspace_id": "demo-ws"},
    "create_project": lambda inp: {"project_id": "demo-proj"},
    "create_task": lambda inp: {"task_id": "demo-task"},
    "analyze_gantt": lambda inp: {"critical_path": []},
    "query_github_signals": lambda inp: {"prs": []},
    "generate_report": lambda inp: {"job_id": "demo-job"},
    "run_allocation": lambda inp: {"run_id": "demo-run"},
    "compute_report_metrics": lambda inp: {"metrics": {}},
}


@router.post("/tools/{tool_name}/invoke")
def invoke(tool_name: str, body: ToolInvokeIn, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    session = (
        db.query(OnboardingSession)
        .filter_by(user_id=principal.user_id, status="IN_PROGRESS")
        .first()
    )
    result = invoke_tool(
        tool_name=tool_name,
        principal=principal,
        onboarding_session_status=session.status if session else None,
        tool_input=body.input,
        executor=_MOCK_EXECUTORS.get(tool_name, lambda inp: {}),
        simulate_timeout=body.simulate_timeout,
    )
    return {"status": result.status, "message": result.message, "output": result.output}
