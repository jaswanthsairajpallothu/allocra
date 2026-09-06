"""
Proves the core safety property of the agentic layer: an AI-delegated
tool call is authorized through the exact same RBAC path a human REST
call would use. A denied tool call must look like a normal 403, never a
fabricated success -- this is the property that makes prompt injection
a nuisance instead of a privilege-escalation vector.
"""
from app.core.security import Principal, PrincipalType
from app.services.ai_tools import invoke_tool


def member_principal():
    return Principal(principal_type=PrincipalType.HUMAN, user_id="alice",
                      platform_role="USER", workspace_role="MEMBER", project_role="MEMBER")


def pm_principal():
    return Principal(principal_type=PrincipalType.HUMAN, user_id="pm1",
                      platform_role="USER", workspace_role="MEMBER", project_role="PROJECT_MANAGER")


def test_read_only_tool_needs_no_permission_and_executes():
    r = invoke_tool("search_knowledgebase", member_principal(), None, {"query": "x"},
                     executor=lambda inp: {"results": []})
    assert r.status == "EXECUTED"


def test_member_denied_high_impact_tool_gets_permission_denied_not_fake_success():
    r = invoke_tool("move_gantt_task", member_principal(), None, {"task_id": "t1"},
                     executor=lambda inp: {"scheduled": True})
    # gantt.reschedule is not in MEMBER's ceiling -> DENIED, and DENIED
    # always wins over EXPLICIT_CONFIRM approval mode -- permission is
    # checked before approval routing.
    assert r.status == "DENIED"
    assert "permission" in r.message.lower()


def test_pm_gets_pending_approval_not_auto_execution_for_explicit_confirm_tool():
    r = invoke_tool("move_gantt_task", pm_principal(), None, {"task_id": "t1"},
                     executor=lambda inp: {"scheduled": True})
    assert r.status == "PENDING_APPROVAL"


def test_malformed_input_never_silently_coerced():
    r = invoke_tool("search_knowledgebase", member_principal(), None, "not-a-dict",  # type: ignore
                     executor=lambda inp: {"results": []})
    assert r.status == "TOOL_INPUT_INVALID"


def test_timeout_surfaces_explicitly_never_claims_success():
    r = invoke_tool("send_message", member_principal(), None, {"text": "hi"},
                     executor=lambda inp: {"message_id": "m1"}, simulate_timeout=True)
    assert r.status == "TOOL_TIMEOUT"


def test_onboarding_scoped_tool_falls_back_to_ordinary_rbac_outside_session():
    # create_task requires task.create; MEMBER's project_role="MEMBER" doesn't
    # have it, and with no active onboarding session it's just ordinary RBAC.
    r = invoke_tool("create_task", member_principal(), onboarding_session_status=None,
                     tool_input={"title": "x"}, executor=lambda inp: {"task_id": "t1"})
    assert r.status == "DENIED"


def test_pm_can_create_task_via_ai_tool_same_as_rest():
    r = invoke_tool("create_task", pm_principal(), onboarding_session_status=None,
                     tool_input={"title": "x"}, executor=lambda inp: {"task_id": "t1"})
    assert r.status == "EXECUTED"
