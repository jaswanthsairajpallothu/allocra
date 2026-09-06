"""
Capability tables -- PRD §2.2 (role layer) and §16 (access control matrix).
We implement a representative, correctly-behaved SUBSET of the 41
permissions in §16 (full enumeration lives in the Contract Pack per the
PRD's own note that it's authoritative on the exact table, not this
document). The subset below is chosen to exercise every RBAC *rule*
the spec cares about: workspace-exclusive Owner rights, Owner/Admin
parity elsewhere, project-role ceilings, and the "policy can only
revoke, never grant" invariant.
"""

WORKSPACE_ROLES = {"OWNER", "ADMIN", "MEMBER"}  # MEMBER = ordinary workspace member
PROJECT_ROLES = {"PROJECT_MANAGER", "PROJECT_LEAD", "MEMBER"}
PLATFORM_ROLES = {"SUPER_ADMIN", "SUPPORT_ADMIN", "USER"}

# Owner-EXCLUSIVE capabilities (§2.4) -- Admin is denied these even though
# Admin otherwise has "identical operational privileges to Owner."
OWNER_ONLY = {
    "workspace.owner.transfer",
    "workspace.delete",
    "workspace.billing.manage",
    "workspace.admin.assign",
    "workspace.export.full",
    "workspace.audit.read_raw",
    "workspace.monitoring.configure",  # per §2.4: Owner/Admin can *waive own*
                                        # monitoring, but only Owner configures
                                        # workspace-wide policy
    "ai.execute_destructive",          # reserved ceiling, §4.2 -- inert in v4,
                                        # zero tools actually exercise it
}

# Capabilities Owner and Admin share (identical operational privileges,
# minus the Owner-exclusive set above and minus lateral-admin-collusion,
# §2.4: Admin cannot assign/remove another Admin).
WORKSPACE_SHARED = {
    "workspace.member.invite",
    "workspace.member.remove",
    "bench.flag.others",
    "project.create",
    "project.roles.manage",
}

# Any workspace member, regardless of role, can flag *themselves* to Bench
# (§2.6) -- this is the one workspace-scope capability MEMBER holds.
WORKSPACE_ANY_MEMBER = {
    "bench.flag.self",
}

# Project-scope capabilities and their role ceiling (§2.5, §16).
# Workspace OWNER/ADMIN administer every project by default (they assign
# PM/Lead in the first place) so they inherit the PROJECT_MANAGER ceiling
# unless explicitly narrower -- this mirrors real product behavior, not
# a shortcut: an Owner who has never touched a project can still approve
# an allocation on it.
PROJECT_CAPABILITIES = {
    "task.create": {"PROJECT_MANAGER", "PROJECT_LEAD"},
    "task.edit": {"PROJECT_MANAGER", "PROJECT_LEAD", "MEMBER"},  # MEMBER: object-level restricted to own assignment
    "task.delete": {"PROJECT_MANAGER"},
    "allocation.run": {"PROJECT_MANAGER"},
    "allocation.approve": {"PROJECT_MANAGER"},  # NEVER MEMBER -- hard ceiling,
                                                 # cannot be policy-granted (§2.2)
    "gantt.reschedule": {"PROJECT_MANAGER", "PROJECT_LEAD"},
    "report.request": {"PROJECT_MANAGER"},
}

# Capabilities that can NEVER be reached by MEMBER under any policy
# override -- enforced structurally, not just by omission, so a bug in
# policy-application code can't silently create a privilege escalation.
HARD_CEILINGS = {
    "allocation.approve": {"PROJECT_MANAGER"},
}

# System-principal whitelists (§2.2, §4.3.2) -- each autonomous job type
# is wired to exactly the tools it needs and nothing else.
SYSTEM_PRINCIPAL_SCOPES = {
    "risk-monitoring-cron": {"search_knowledgebase", "send_message"},
    "billing-worker": {"subscription.transition"},
}

# Support Admin scopes (§2.6) -- read-only, no export, ever.
SUPPORT_SCOPES = {"read_workspace", "read_project", "read_messages", "read_logs", "read_billing"}
