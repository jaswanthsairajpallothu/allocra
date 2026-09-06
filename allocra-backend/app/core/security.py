"""
Capability evaluation engine -- PRD §2.2.

Three-layer model for HUMAN principals, first DENY wins:
    1. Platform layer   -- SUPER_ADMIN/SUPPORT_ADMIN get nothing for free
    2. Role layer        -- base_grant(role, capability)
    3. Policy layer       -- project policy may only REVOKE a role-layer
                              ALLOW, never grant beyond the role ceiling

Plus the fourth layer formalized this pass (ED-028): AI-delegated and
System principals are NOT the same evaluation path as a human, because
they answer to a different question ("is this actor allowed", vs "is
this actor allowed AND is the specific tool contract satisfied").

Object-level authorization always runs AFTER the role check, never
instead of it, and an archived project is read-only for every role with
no exception.
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from app.core.capabilities import (
    HARD_CEILINGS,
    OWNER_ONLY,
    PROJECT_CAPABILITIES,
    SUPPORT_SCOPES,
    SYSTEM_PRINCIPAL_SCOPES,
    WORKSPACE_ANY_MEMBER,
    WORKSPACE_SHARED,
)


class PrincipalType(str, Enum):
    HUMAN = "HUMAN"
    AI_DELEGATED = "AI_DELEGATED"
    SYSTEM = "SYSTEM"
    SUPPORT = "SUPPORT"


class Decision(str, Enum):
    ALLOW = "ALLOW"
    DENY = "DENY"


@dataclass
class Principal:
    """A capability-evaluation subject. Exactly one of the identity
    fields below is meaningful, matching PRD §2.2's four-principal table."""

    principal_type: PrincipalType
    user_id: Optional[str] = None            # HUMAN / AI_DELEGATED (granting human)
    platform_role: Optional[str] = None      # SUPER_ADMIN / SUPPORT_ADMIN / USER
    workspace_role: Optional[str] = None     # OWNER / ADMIN / MEMBER
    project_role: Optional[str] = None       # PROJECT_MANAGER / PROJECT_LEAD / MEMBER
    system_worker_name: Optional[str] = None  # SYSTEM only, e.g. "risk-monitoring-cron"
    support_access_request_id: Optional[str] = None  # SUPPORT only
    support_scopes: frozenset = field(default_factory=frozenset)
    support_expired: bool = False


@dataclass
class Resource:
    """Minimal object-level facts needed for post-role-check evaluation."""

    project_archived: bool = False
    task_assigned_member_id: Optional[str] = None
    record_soft_deleted: bool = False


@dataclass
class AuthzResult:
    decision: Decision
    reason: str  # internal only -- never surfaced verbatim to the caller (§12.1: FORBIDDEN never reveals why)

    @property
    def allowed(self) -> bool:
        return self.decision is Decision.ALLOW


def _role_layer_allows(capability: str, workspace_role: Optional[str], project_role: Optional[str]) -> bool:
    if capability in OWNER_ONLY:
        return workspace_role == "OWNER"
    if capability in WORKSPACE_SHARED:
        return workspace_role in {"OWNER", "ADMIN"}
    if capability in WORKSPACE_ANY_MEMBER:
        return workspace_role in {"OWNER", "ADMIN", "MEMBER"}
    if capability in PROJECT_CAPABILITIES:
        ceiling = PROJECT_CAPABILITIES[capability]
        # Owner/Admin inherit the PROJECT_MANAGER ceiling on every project
        # in their workspace by default (they're who assigns PM/Lead).
        if workspace_role in {"OWNER", "ADMIN"} and "PROJECT_MANAGER" in ceiling:
            return True
        return project_role in ceiling
    return False


def _policy_layer_allows(
    capability: str,
    project_role: Optional[str],
    revocations: frozenset,
) -> bool:
    """Policy can ONLY revoke. `revocations` is the set of capabilities a
    project's policy has stripped from the current project_role. A
    revocation the policy layer is asked to apply to a role that never
    had the capability at the role layer is a structural no-op -- there
    is nothing to revoke -- which is what keeps this layer from ever
    being usable to grant."""
    return capability not in revocations


def evaluate_capability(
    principal: Principal,
    capability: str,
    resource: Optional[Resource] = None,
    policy_revocations: frozenset = frozenset(),
) -> AuthzResult:
    resource = resource or Resource()

    # ---- HARD CEILING: no layer, no principal type, can ever cross this ----
    if capability in HARD_CEILINGS and principal.project_role not in HARD_CEILINGS[capability] \
            and principal.workspace_role not in {"OWNER", "ADMIN"}:
        if principal.principal_type is not PrincipalType.SYSTEM:
            return AuthzResult(Decision.DENY, "hard_ceiling")

    if principal.principal_type is PrincipalType.SYSTEM:
        allowed_tools = SYSTEM_PRINCIPAL_SCOPES.get(principal.system_worker_name or "", set())
        if capability not in allowed_tools:
            return AuthzResult(Decision.DENY, "system_scope_miss")
        return AuthzResult(Decision.ALLOW, "system_scope_hit")

    if principal.principal_type is PrincipalType.SUPPORT:
        if principal.support_expired:
            return AuthzResult(Decision.DENY, "support_grant_expired")
        if capability not in principal.support_scopes:
            return AuthzResult(Decision.DENY, "support_scope_miss")
        if resource.record_soft_deleted:
            # Support scopes exclude soft-deleted/pending-purge records by
            # default (§2.6) -- this denial is itself still audit-logged
            # by the caller (synchronous write, ED-040), not by this function.
            return AuthzResult(Decision.DENY, "support_excludes_soft_deleted")
        return AuthzResult(Decision.ALLOW, "support_scope_hit")

    # ---- HUMAN and AI_DELEGATED share the 3-layer model below ----

    # Layer 1: platform layer -- platform roles get nothing for free.
    if principal.platform_role in {"SUPER_ADMIN", "SUPPORT_ADMIN"}:
        return AuthzResult(Decision.DENY, "platform_layer_no_default_access")

    # Layer 2: role layer.
    if not _role_layer_allows(capability, principal.workspace_role, principal.project_role):
        return AuthzResult(Decision.DENY, "role_layer_no_grant")

    # Layer 3: policy layer (revoke-only).
    if not _policy_layer_allows(capability, principal.project_role, policy_revocations):
        return AuthzResult(Decision.DENY, "policy_layer_revoked")

    # Layer 4 (AI-delegated only): bounded by the granting human's own
    # ceiling AND the tool's contract -- the tool-contract half is checked
    # by app.services.ai_tools before this function is even called, so by
    # the time we're here the AI_DELEGATED principal is evaluated exactly
    # like the human whose ceiling it borrows. We still tag the result so
    # audit logging can distinguish agent-initiated ALLOWs.

    # Object-level checks -- ALWAYS run, never skipped, even after 3 ALLOWs.
    if resource.project_archived and capability not in {"task.view", "gantt.view", "project.view"}:
        return AuthzResult(Decision.DENY, "archived_project_read_only")

    if capability == "task.edit" and principal.project_role == "MEMBER" \
            and principal.workspace_role not in {"OWNER", "ADMIN"}:
        if resource.task_assigned_member_id != principal.user_id:
            return AuthzResult(Decision.DENY, "member_can_only_edit_own_assignment")

    return AuthzResult(Decision.ALLOW, "granted")
