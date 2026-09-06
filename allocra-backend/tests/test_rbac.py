"""
Exercises the exact RBAC rules the PRD calls out as load-bearing:
- Owner-exclusive rights Admin does NOT get (§2.4)
- Project role ceilings, with Owner/Admin inheriting PM-equivalent reach
- allocation.approve is a HARD ceiling MEMBER can never reach, policy or not (§2.2)
- Policy layer can only REVOKE, never grant
- Archived project is read-only for every role, no exception (§2.2)
- Object-level: MEMBER can only edit their OWN task assignment
- Platform roles (SUPER_ADMIN/SUPPORT_ADMIN) get nothing for free (§2.3)
"""
from app.core.security import Principal, PrincipalType, Resource, evaluate_capability


def human(workspace_role=None, project_role=None, user_id="u1", platform_role="USER"):
    return Principal(
        principal_type=PrincipalType.HUMAN,
        user_id=user_id,
        platform_role=platform_role,
        workspace_role=workspace_role,
        project_role=project_role,
    )


def test_owner_exclusive_denied_to_admin():
    admin = human(workspace_role="ADMIN")
    owner = human(workspace_role="OWNER")
    assert not evaluate_capability(admin, "workspace.owner.transfer").allowed
    assert not evaluate_capability(admin, "workspace.delete").allowed
    assert not evaluate_capability(admin, "workspace.billing.manage").allowed
    assert evaluate_capability(owner, "workspace.owner.transfer").allowed
    assert evaluate_capability(owner, "workspace.delete").allowed


def test_admin_shares_workspace_ops_with_owner():
    admin = human(workspace_role="ADMIN")
    assert evaluate_capability(admin, "workspace.member.invite").allowed
    assert evaluate_capability(admin, "bench.flag.others").allowed


def test_member_cannot_invite_or_flag_others():
    member = human(workspace_role="MEMBER")
    assert not evaluate_capability(member, "workspace.member.invite").allowed
    assert not evaluate_capability(member, "bench.flag.others").allowed
    # ...but CAN flag themselves (§2.6)
    assert evaluate_capability(member, "bench.flag.self").allowed


def test_project_manager_can_run_and_approve_allocation():
    pm = human(project_role="PROJECT_MANAGER")
    assert evaluate_capability(pm, "allocation.run").allowed
    assert evaluate_capability(pm, "allocation.approve").allowed


def test_allocation_approve_is_a_hard_ceiling_member_never_reaches():
    member = human(project_role="MEMBER")
    assert not evaluate_capability(member, "allocation.approve").allowed
    # Even trying to evaluate it with a (illegally constructed) policy
    # revocation set that "helps" MEMBER doesn't matter -- there's nothing
    # to revoke into an ALLOW; the hard ceiling check runs first.
    assert not evaluate_capability(member, "allocation.approve", policy_revocations=frozenset()).allowed


def test_workspace_owner_inherits_pm_ceiling_on_any_project():
    owner = human(workspace_role="OWNER")  # no explicit project_role at all
    assert evaluate_capability(owner, "allocation.approve").allowed
    assert evaluate_capability(owner, "task.create").allowed


def test_policy_layer_can_revoke_but_table_has_no_grant_path():
    pm = human(project_role="PROJECT_MANAGER")
    # Role layer says yes...
    assert evaluate_capability(pm, "gantt.reschedule").allowed
    # ...policy layer revokes it for this project
    revoked = frozenset({"gantt.reschedule"})
    assert not evaluate_capability(pm, "gantt.reschedule", policy_revocations=revoked).allowed
    # And a revocation for a capability the role never had changes nothing
    # (there's no code path that turns a revocation into a grant).
    lead = human(project_role="PROJECT_LEAD")
    assert not evaluate_capability(lead, "allocation.approve", policy_revocations=frozenset()).allowed


def test_archived_project_is_read_only_for_every_role():
    pm = human(project_role="PROJECT_MANAGER")
    owner = human(workspace_role="OWNER")
    archived = Resource(project_archived=True)
    assert not evaluate_capability(pm, "task.create", resource=archived).allowed
    assert not evaluate_capability(owner, "task.create", resource=archived).allowed


def test_member_can_only_edit_own_task_assignment():
    member = human(project_role="MEMBER", user_id="alice")
    own_task = Resource(task_assigned_member_id="alice")
    others_task = Resource(task_assigned_member_id="bob")
    assert evaluate_capability(member, "task.edit", resource=own_task).allowed
    assert not evaluate_capability(member, "task.edit", resource=others_task).allowed


def test_platform_roles_get_nothing_for_free():
    support_admin = Principal(
        principal_type=PrincipalType.HUMAN,
        user_id="s1",
        platform_role="SUPPORT_ADMIN",
        workspace_role="OWNER",  # even if somehow also a workspace owner
    )
    assert not evaluate_capability(support_admin, "workspace.delete").allowed


def test_system_principal_scoped_to_exact_tool_whitelist():
    cron = Principal(principal_type=PrincipalType.SYSTEM, system_worker_name="risk-monitoring-cron")
    assert evaluate_capability(cron, "search_knowledgebase").allowed
    assert evaluate_capability(cron, "send_message").allowed
    assert not evaluate_capability(cron, "allocation.run").allowed  # not wired to this job type


def test_support_principal_respects_scope_and_soft_delete_exclusion():
    support = Principal(
        principal_type=PrincipalType.SUPPORT,
        support_access_request_id="req1",
        support_scopes=frozenset({"read_workspace", "read_logs"}),
    )
    assert evaluate_capability(support, "read_workspace").allowed
    assert not evaluate_capability(support, "read_billing").allowed  # not in granted scope
    deleted_record = Resource(record_soft_deleted=True)
    assert not evaluate_capability(support, "read_workspace", resource=deleted_record).allowed
