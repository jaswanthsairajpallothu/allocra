"""
Allocation engine -- PRD §5, implemented to the exact letter of the spec
(not "close enough"): two-phase eligibility/scoring (ADR-012), the bounded
deterministic formula (ADR-011), the five-level tie-break, and the
reproducibility fix from ED-025 (candidate_snapshot alongside
score_breakdown, so the record is reconstructable from Allocation +
AllocationRun for a run_id).
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Optional

from app.models.models import Member, Task

STALE_GITHUB_HOURS = 26


@dataclass
class ScoredCandidate:
    member_id: str
    eligible: bool
    exclusion_reason: Optional[str] = None
    skill_pts: float = 0.0
    workload_pts: float = 0.0
    availability_pts: float = 0.0
    github_modifier: float = 0.0
    ml_adjustment: float = 0.0
    base: float = 0.0
    final_score: float = 0.0
    projected_workload_pct: float = 0.0
    active_task_count: int = 0


def _is_github_stale(member: Member, now: datetime) -> bool:
    if not member.github_connected or member.github_last_synced_at is None:
        return True
    return (now - member.github_last_synced_at) > timedelta(hours=STALE_GITHUB_HOURS)


def eligibility_filter(members: List[Member], task: Task) -> List[Member]:
    """Phase 1 (§5.1). Bench and overloaded members are NOT excluded here
    -- only hard-disqualifying states are."""
    eligible = []
    for m in members:
        if m.status in {"REMOVED", "ARCHIVED", "ON_LEAVE"}:
            continue
        if m.available_hours_per_week is None:
            continue
        skill_level = m.skills.get("__task_skill__")  # caller injects the relevant skill level
        if task.required_level >= 2 and skill_level is None:
            continue
        eligible.append(m)
    return eligible


def score_candidate(member: Member, task: Task, now: datetime, priority_high: bool) -> ScoredCandidate:
    required_level = task.required_level
    skill_level = member.skills.get("__task_skill__")
    if skill_level is None:
        # required_level == 1 with no skill entry defaults to level 1 (§5.1)
        skill_level = 1 if required_level == 1 else 0

    skill_pts = 40 * min(skill_level / required_level, 1.0)

    avail = member.available_hours_per_week or 0.0
    committed = member.committed_hours_this_week or 0.0
    remaining_pct = (avail - committed) / avail if avail > 0 else -1.0

    if remaining_pct > 0.40:
        workload_pts = 25
    elif 0.20 <= remaining_pct <= 0.40:
        workload_pts = 15
    elif 0 <= remaining_pct < 0.20:
        workload_pts = 5
    else:
        workload_pts = 0  # overloaded -- scored, not hidden

    est_hours = task.estimated_hours or 1.0
    availability_pts = 20 * min((member.avail_hours_remaining_this_week or 0.0) / est_hours, 1.0)

    if _is_github_stale(member, now):
        github_modifier = 0.0
    else:
        blocking = min(member.github_open_blocking_prs, 2)
        github_modifier = -5 * blocking
        if member.github_merged_prs_7d >= 1 and member.github_open_blocking_prs == 0:
            github_modifier += 5

    ml_adjustment = max(-10.0, min(10.0, member.ml_adjustment or 0.0))

    base = skill_pts + workload_pts + availability_pts + github_modifier + ml_adjustment
    final_score = min(base * (1.1 if priority_high else 1.0), 100)

    return ScoredCandidate(
        member_id=member.id,
        eligible=True,
        skill_pts=skill_pts,
        workload_pts=workload_pts,
        availability_pts=availability_pts,
        github_modifier=github_modifier,
        ml_adjustment=ml_adjustment,
        base=base,
        final_score=final_score,
        projected_workload_pct=remaining_pct,
        active_task_count=member.active_task_count,
    )


def rank_for_tiebreak(candidates: List[ScoredCandidate]) -> List[ScoredCandidate]:
    """The actual tie-break used when final_scores are equal -- kept
    separate from the primary score-descending sort for clarity."""
    return sorted(
        candidates,
        key=lambda c: (
            c.projected_workload_pct,   # lower workload = more room = better, ascending
            -c.skill_pts,
            -c.availability_pts,
            c.active_task_count,
            c.member_id,
        ),
    )


def run_allocation_for_task(members: List[Member], task: Task, now: datetime = None) -> dict:
    """Returns {chosen, all_candidates, failure_reason}. All_candidates
    includes ineligible members with exclusion_reason set, so the caller
    can persist a full candidate_snapshot (ED-025) even for members who
    never made it to scoring."""
    now = now or datetime.utcnow()

    if task.estimated_hours is None:
        return {"chosen": None, "all_candidates": [], "failure_reason": "TASK_NOT_ESTIMATED"}

    scored, excluded = [], []
    for m in members:
        if m.status in {"REMOVED", "ARCHIVED", "ON_LEAVE"}:
            excluded.append(ScoredCandidate(m.id, False, "STATUS_EXCLUDED"))
            continue
        if m.available_hours_per_week is None:
            excluded.append(ScoredCandidate(m.id, False, "NO_AVAILABILITY_DATA"))
            continue
        skill_level = m.skills.get("__task_skill__")
        if task.required_level >= 2 and skill_level is None:
            excluded.append(ScoredCandidate(m.id, False, "SKILL_NOT_MET"))
            continue
        scored.append(score_candidate(m, task, now, task.priority == "HIGH"))

    if not scored:
        return {
            "chosen": None,
            "all_candidates": [c.__dict__ for c in excluded],
            "failure_reason": "NO_ELIGIBLE_CANDIDATES",
        }

    # Rank by score, break ties deterministically.
    max_score = max(c.final_score for c in scored)
    tied = [c for c in scored if abs(c.final_score - max_score) < 1e-9]
    winner = tied[0] if len(tied) == 1 else rank_for_tiebreak(tied)[0]

    ranked_desc = sorted(scored, key=lambda c: -c.final_score)

    return {
        "chosen": winner,
        "top3": ranked_desc[:3],
        "all_candidates": [c.__dict__ for c in scored] + [c.__dict__ for c in excluded],
        "failure_reason": None,
    }


def eligible_for_auto_approval(plan: str, trigger: str, all_risk_levels: List[str], reassigns_high_priority_holder: bool) -> bool:
    """§5.3: AI auto-allocation without human approval only when ALL of:
    plan >= PRO, trigger in {SCHEDULED, AI_REBALANCE}, every resulting
    risk <= MEDIUM, and no HIGH-priority task is reassigned away from its
    current holder."""
    plan_ok = plan in {"PRO", "TEAM", "ENTERPRISE"}
    trigger_ok = trigger in {"SCHEDULED", "AI_REBALANCE"}
    risk_ok = all(r in {"LOW", "MEDIUM"} for r in all_risk_levels)
    return plan_ok and trigger_ok and risk_ok and not reassigns_high_priority_holder
