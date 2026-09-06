"""
SQLAlchemy models -- PRD §3.3. Only the entities needed by the four
subsystems we're building end-to-end (RBAC, Allocation, Outbox, AI tools)
get full field treatment here. Everything else (Chat, Gantt persistence,
Billing, Reports, Integrations) is explicitly out of scope for this pass
-- see README -- consistent with the PRD's own honest-scoping stance
rather than faked out with empty tables.
"""
import uuid
from datetime import datetime, timedelta

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _id() -> str:
    return uuid.uuid4().hex[:12]


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    email: Mapped[str] = mapped_column(String, unique=True)
    name: Mapped[str] = mapped_column(String)


class Workspace(Base):
    __tablename__ = "workspaces"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    name: Mapped[str] = mapped_column(String)
    # ED-011: no factory default. Creation is rejected (422) if omitted --
    # enforced at the API layer, NOT here, so the "no default" intent is
    # visible at the boundary rather than papered over by a DB default.
    monitoring_mode: Mapped[str] = mapped_column(String)  # "MONITORED" | "UNMONITORED"
    plan: Mapped[str] = mapped_column(String, default="FREE")  # FREE|PRO|TEAM|ENTERPRISE
    owner_user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class WorkspaceMembership(Base):
    __tablename__ = "workspace_memberships"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id", name="uq_one_identity_per_workspace"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    workspace_id: Mapped[str] = mapped_column(String, ForeignKey("workspaces.id"))
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"))
    role: Mapped[str] = mapped_column(String)  # OWNER | ADMIN | MEMBER


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    workspace_id: Mapped[str] = mapped_column(String, ForeignKey("workspaces.id"))
    name: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="ACTIVE")  # ACTIVE | ARCHIVED
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ProjectMembership(Base):
    __tablename__ = "project_memberships"
    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_one_role_per_project"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    project_id: Mapped[str] = mapped_column(String, ForeignKey("projects.id"))
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"))
    role: Mapped[str] = mapped_column(String)  # PROJECT_MANAGER | PROJECT_LEAD | MEMBER


class ProjectPolicyRevocation(Base):
    """Policy layer can ONLY revoke a role-layer ALLOW (§2.2). There is
    deliberately no 'grant' column/table anywhere in this schema --
    that's not an oversight, it's the invariant made structural."""
    __tablename__ = "project_policy_revocations"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    project_id: Mapped[str] = mapped_column(String, ForeignKey("projects.id"))
    role: Mapped[str] = mapped_column(String)
    capability: Mapped[str] = mapped_column(String)


class Member(Base):
    """Allocation-engine-facing profile, distinct from ProjectMembership
    (a Member can be scored for a project's tasks via Bench even without
    being ON the project yet -- Bench is independent of Project
    membership, §2.6)."""
    __tablename__ = "members"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"))
    workspace_id: Mapped[str] = mapped_column(String, ForeignKey("workspaces.id"))
    status: Mapped[str] = mapped_column(String, default="ACTIVE")  # ACTIVE|ON_LEAVE|REMOVED|ARCHIVED
    is_bench: Mapped[bool] = mapped_column(Boolean, default=False)
    available_hours_per_week: Mapped[float] = mapped_column(Float, nullable=True)
    committed_hours_this_week: Mapped[float] = mapped_column(Float, default=0.0)
    avail_hours_remaining_this_week: Mapped[float] = mapped_column(Float, default=0.0)
    skills: Mapped[dict] = mapped_column(JSON, default=dict)  # {"python": 3, "genai": 4}
    active_task_count: Mapped[int] = mapped_column(Integer, default=0)
    github_last_synced_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    github_open_blocking_prs: Mapped[int] = mapped_column(Integer, default=0)
    github_merged_prs_7d: Mapped[int] = mapped_column(Integer, default=0)
    github_connected: Mapped[bool] = mapped_column(Boolean, default=True)
    ml_adjustment: Mapped[float] = mapped_column(Float, default=0.0)  # bounded [-10,10] elsewhere


class Task(Base):
    __tablename__ = "tasks"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    project_id: Mapped[str] = mapped_column(String, ForeignKey("projects.id"))
    title: Mapped[str] = mapped_column(String)
    required_level: Mapped[int] = mapped_column(Integer, default=1)
    estimated_hours: Mapped[float] = mapped_column(Float, nullable=True)
    priority: Mapped[str] = mapped_column(String, default="NORMAL")  # NORMAL | HIGH
    assigned_member_id: Mapped[str] = mapped_column(String, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)  # optimistic locking, §3.1

    __table_args__ = (
        CheckConstraint("required_level BETWEEN 1 AND 5", name="ck_required_level_range"),
    )


class AllocationRun(Base):
    __tablename__ = "allocation_runs"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    project_id: Mapped[str] = mapped_column(String, ForeignKey("projects.id"))
    status: Mapped[str] = mapped_column(String, default="PENDING")  # PENDING|PARTIAL|COMPLETED|FAILED
    trigger: Mapped[str] = mapped_column(String, default="MANUAL")  # MANUAL|SCHEDULED|AI_REBALANCE
    algorithm_version: Mapped[str] = mapped_column(String, default="v4.0")
    config_version: Mapped[str] = mapped_column(String, default="v1")
    ml_model_version: Mapped[str] = mapped_column(String, default="none")
    requested_by: Mapped[str] = mapped_column(String)
    approved_by: Mapped[str] = mapped_column(String, nullable=True)
    auto_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.utcnow() + timedelta(hours=24)
    )


class Allocation(Base):
    __tablename__ = "allocations"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    run_id: Mapped[str] = mapped_column(String, ForeignKey("allocation_runs.id"))
    task_id: Mapped[str] = mapped_column(String, ForeignKey("tasks.id"))
    member_id: Mapped[str] = mapped_column(String, nullable=True)
    final_score: Mapped[float] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String, default="PROPOSED")  # PROPOSED|APPROVED|SUPERSEDED
    failure_reason: Mapped[str] = mapped_column(String, nullable=True)
    score_breakdown: Mapped[list] = mapped_column(JSON, default=list)  # top 3 candidates
    candidate_snapshot: Mapped[list] = mapped_column(JSON, default=list)  # ED-025: every scored candidate


class OutboxEvent(Base):
    """Transactional outbox, §3.2. Written in the SAME db transaction as
    the domain change it describes -- see services/outbox.py for the
    atomicity guarantee this exists to provide."""
    __tablename__ = "outbox_events"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    event_id: Mapped[str] = mapped_column(String, unique=True, default=lambda: uuid.uuid4().hex)
    event_name: Mapped[str] = mapped_column(String)
    tenant_id: Mapped[str] = mapped_column(String, nullable=True)
    correlation_id: Mapped[str] = mapped_column(String, nullable=True)
    actor_id: Mapped[str] = mapped_column(String, nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    published_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    dead_letter: Mapped[bool] = mapped_column(Boolean, default=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    actor_id: Mapped[str] = mapped_column(String, nullable=True)
    agent_identity: Mapped[bool] = mapped_column(Boolean, default=False)
    capability: Mapped[str] = mapped_column(String, nullable=True)
    resource: Mapped[str] = mapped_column(String, nullable=True)
    decision: Mapped[str] = mapped_column(String)  # ALLOW | DENY
    reason: Mapped[str] = mapped_column(String, nullable=True)
    support_access_request_id: Mapped[str] = mapped_column(String, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class OnboardingSession(Base):
    __tablename__ = "onboarding_sessions"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String, default="IN_PROGRESS")  # IN_PROGRESS|COMPLETED|ABANDONED
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    completed_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
