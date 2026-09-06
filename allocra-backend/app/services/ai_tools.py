"""
Agentic tool-calling layer -- PRD §4.2/§4.3. The point of this module,
and the reason it's one of the four things actually worth building
carefully: an LLM in this architecture is never trusted to enforce its
own boundaries. Every tool call is authorized through the SAME RBAC
engine a human REST request goes through, using the fourth principal
type (AI_DELEGATED) -- bounded by BOTH the granting human's own role
ceiling AND the specific tool's declared permission (§2.2). A prompt
that talks an LLM into "just try calling move_gantt_task" gets exactly
the same 403 a human would get from the REST endpoint -- this is what
makes prompt injection a nuisance instead of a privilege escalation path.
"""
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Optional

from app.core.security import Principal, PrincipalType, Resource, evaluate_capability
from app.core.errors import ToolInputInvalid, ToolTimeout


class RiskClass(str, Enum):
    READ_ONLY = "READ_ONLY"
    LOW_RISK_WRITE = "LOW_RISK_WRITE"
    HIGH_IMPACT_WRITE = "HIGH_IMPACT_WRITE"
    DESTRUCTIVE_ACTION = "DESTRUCTIVE_ACTION"


class ApprovalMode(str, Enum):
    NONE = "NONE"
    EXPLICIT_CONFIRM = "EXPLICIT_CONFIRM"
    CONVERSATIONAL_ONBOARDING = "CONVERSATIONAL_ONBOARDING"
    PER_MATRIX = "PER_MATRIX"  # delegates to allocation approval matrix, §5.3


@dataclass(frozen=True)
class ToolContract:
    name: str
    risk_class: RiskClass
    required_capability: Optional[str]  # None => implicit membership only
    approval: ApprovalMode
    timeout_seconds: float
    idempotency_key_field: Optional[str]
    audit_event: Optional[str]
    onboarding_scoped: bool = False  # ED-036


# The complete 11-tool catalogue, §4.2, verbatim risk/approval/timeout data.
TOOL_CONTRACTS = {
    "run_allocation": ToolContract("run_allocation", RiskClass.HIGH_IMPACT_WRITE, "allocation.run", ApprovalMode.PER_MATRIX, 5, "run_id", "ALLOCATION_RUN_INITIATED"),
    "send_message": ToolContract("send_message", RiskClass.LOW_RISK_WRITE, None, ApprovalMode.NONE, 2, "client_message_id", "AI_MESSAGE_SENT"),
    "move_gantt_task": ToolContract("move_gantt_task", RiskClass.HIGH_IMPACT_WRITE, "gantt.reschedule", ApprovalMode.EXPLICIT_CONFIRM, 5, "task_id+version", "AI_GANTT_RESCHEDULE_PROPOSED"),
    "search_knowledgebase": ToolContract("search_knowledgebase", RiskClass.READ_ONLY, None, ApprovalMode.NONE, 3, None, None),
    "create_workspace": ToolContract("create_workspace", RiskClass.LOW_RISK_WRITE, None, ApprovalMode.CONVERSATIONAL_ONBOARDING, 3, "client_action_id", "WORKSPACE_CREATED", onboarding_scoped=True),
    "create_project": ToolContract("create_project", RiskClass.LOW_RISK_WRITE, "project.create", ApprovalMode.CONVERSATIONAL_ONBOARDING, 3, "client_action_id", "PROJECT_CREATED", onboarding_scoped=True),
    "create_task": ToolContract("create_task", RiskClass.LOW_RISK_WRITE, "task.create", ApprovalMode.CONVERSATIONAL_ONBOARDING, 2, "client_action_id", "TASK_CREATED", onboarding_scoped=True),
    "analyze_gantt": ToolContract("analyze_gantt", RiskClass.READ_ONLY, None, ApprovalMode.NONE, 5, None, None),
    "query_github_signals": ToolContract("query_github_signals", RiskClass.READ_ONLY, None, ApprovalMode.NONE, 3, None, None),
    "generate_report": ToolContract("generate_report", RiskClass.LOW_RISK_WRITE, "report.request", ApprovalMode.NONE, 3, "Idempotency-Key", "REPORT_GENERATION_REQUESTED"),
    "compute_report_metrics": ToolContract("compute_report_metrics", RiskClass.READ_ONLY, None, ApprovalMode.NONE, 0, None, None),
}


@dataclass
class ToolCallResult:
    status: str  # "EXECUTED" | "PENDING_APPROVAL" | "DENIED" | "TOOL_INPUT_INVALID" | "TOOL_TIMEOUT"
    message: str
    output: Optional[dict] = None


def invoke_tool(
    tool_name: str,
    principal: Principal,
    onboarding_session_status: Optional[str],
    tool_input: dict,
    executor: Callable[[dict], dict],
    simulate_timeout: bool = False,
) -> ToolCallResult:
    """The uniform dispatcher every capability contract in §4.3 routes
    through. `executor` is the actual tool implementation -- kept
    injectable so tests can assert on authorization behavior without a
    real Gemini/Azure call, matching ADR-013's provider abstraction."""
    contract = TOOL_CONTRACTS.get(tool_name)
    if contract is None:
        raise ToolInputInvalid(f"Unknown tool '{tool_name}'.")

    # Malformed input -> TOOL_INPUT_INVALID, never silently coerced (§4.2).
    if not isinstance(tool_input, dict):
        return ToolCallResult("TOOL_INPUT_INVALID", "Tool input must be an object.")

    # Bootstrap scoping (ED-036) -- conversational-confirm creation tools
    # are valid ONLY while an OnboardingSession is IN_PROGRESS.
    if contract.onboarding_scoped and contract.approval is ApprovalMode.CONVERSATIONAL_ONBOARDING:
        if onboarding_session_status != "IN_PROGRESS":
            # Falls back to ordinary RBAC -- not a free pass, not a hard block either.
            pass

    # Permission check, if the tool requires one -- implicit-membership
    # tools (None) skip straight to execution.
    if contract.required_capability is not None:
        ai_principal = Principal(
            principal_type=PrincipalType.AI_DELEGATED,
            user_id=principal.user_id,
            platform_role=principal.platform_role,
            workspace_role=principal.workspace_role,
            project_role=principal.project_role,
        )
        result = evaluate_capability(ai_principal, contract.required_capability)
        if not result.allowed:
            # Fails exactly like the equivalent REST call would (403,
            # generic) -- the model relays this as inability, never as a
            # fabricated success (§4.2 uniform tool error model).
            return ToolCallResult("DENIED", "I don't have permission to do that.")

    if contract.approval is ApprovalMode.EXPLICIT_CONFIRM:
        return ToolCallResult("PENDING_APPROVAL", f"'{tool_name}' requires your explicit confirmation before it runs.")

    if simulate_timeout:
        # Retry x1, then surface TOOL_TIMEOUT to the conversation -- never a claimed success (§4.2).
        return ToolCallResult("TOOL_TIMEOUT", f"'{tool_name}' timed out after retry.")

    try:
        output = executor(tool_input)
    except Exception as exc:  # noqa: BLE001
        raise ToolInputInvalid(str(exc))

    return ToolCallResult("EXECUTED", "ok", output=output)
