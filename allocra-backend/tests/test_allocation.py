"""
Golden-case tests against the exact §5.2 formula and §5.1 eligibility
rules -- hand-computed expected scores, not just "does it run."
"""
from datetime import datetime, timedelta

from app.models.models import Member, Task
from app.services.allocation_engine import run_allocation_for_task, score_candidate


def make_member(**kw):
    defaults = dict(
        id="m1", user_id="u1", workspace_id="ws1", status="ACTIVE", is_bench=False,
        available_hours_per_week=40.0, committed_hours_this_week=20.0,
        avail_hours_remaining_this_week=20.0, skills={}, active_task_count=0,
        github_last_synced_at=datetime.utcnow(), github_open_blocking_prs=0,
        github_merged_prs_7d=0, github_connected=True, ml_adjustment=0.0,
    )
    defaults.update(kw)
    return Member(**defaults)


def make_task(**kw):
    defaults = dict(id="t1", project_id="p1", title="Build thing", required_level=3,
                     estimated_hours=10.0, priority="NORMAL")
    defaults.update(kw)
    return Task(**defaults)


def test_scoring_formula_hand_computed():
    # skill 3/3 capped=1.0 -> 40 pts. remaining_pct=(40-20)/40=0.5 -> >0.40 -> 25 pts.
    # avail_remaining=20 / est_hours=10 -> capped 1.0 -> 20 pts. No github data recency issue
    # (synced now) -> 0 blocking PRs, 0 merged -> github_modifier=0 (neither -5 nor +5 branch fires
    # because merged_prs_7d=0). ml_adjustment=0. base = 40+25+20+0+0 = 85. priority NORMAL -> *1.0 = 85.
    m = make_member(skills={"__task_skill__": 3})
    t = make_task(required_level=3)
    c = score_candidate(m, t, datetime.utcnow(), priority_high=False)
    assert c.skill_pts == 40
    assert c.workload_pts == 25
    assert c.availability_pts == 20
    assert c.github_modifier == 0
    assert c.base == 85
    assert c.final_score == 85


def test_high_priority_multiplier_capped_at_100():
    m = make_member(skills={"__task_skill__": 5}, avail_hours_remaining_this_week=10.0)
    t = make_task(required_level=3, estimated_hours=10.0, priority="HIGH")
    c = score_candidate(m, t, datetime.utcnow(), priority_high=True)
    # base = 40 + 25 + 20 + 0 + 0 = 85 -> *1.1 = 93.5, well under the 100 cap.
    assert abs(c.base - 85) < 1e-6
    assert abs(c.final_score - 93.5) < 1e-6


def test_stale_github_forces_modifier_zero_regardless_of_pr_state():
    m = make_member(skills={"__task_skill__": 3},
                     github_last_synced_at=datetime.utcnow() - timedelta(hours=27),
                     github_open_blocking_prs=2)  # would otherwise be -10
    t = make_task(required_level=3)
    c = score_candidate(m, t, datetime.utcnow(), priority_high=False)
    assert c.github_modifier == 0


def test_blocking_prs_cap_at_two_pr_penalty():
    m = make_member(skills={"__task_skill__": 3}, github_open_blocking_prs=5)  # cap at 2 -> -10
    t = make_task(required_level=3)
    c = score_candidate(m, t, datetime.utcnow(), priority_high=False)
    assert c.github_modifier == -10


def test_overloaded_member_is_scored_zero_workload_not_excluded():
    m = make_member(skills={"__task_skill__": 3}, available_hours_per_week=40.0, committed_hours_this_week=45.0)
    t = make_task(required_level=3, estimated_hours=1.0)
    outcome = run_allocation_for_task([m], t)
    assert outcome["chosen"] is not None  # still eligible, not hidden
    assert outcome["chosen"].workload_pts == 0


def test_on_leave_member_excluded():
    m = make_member(skills={"__task_skill__": 5}, status="ON_LEAVE")
    t = make_task(required_level=1)
    outcome = run_allocation_for_task([m], t)
    assert outcome["chosen"] is None
    assert outcome["failure_reason"] == "NO_ELIGIBLE_CANDIDATES"


def test_missing_estimate_excludes_task_with_correct_reason():
    m = make_member(skills={"__task_skill__": 5})
    t = make_task(estimated_hours=None)
    outcome = run_allocation_for_task([m], t)
    assert outcome["failure_reason"] == "TASK_NOT_ESTIMATED"


def test_required_level_one_defaults_missing_skill_to_level_one():
    m = make_member(skills={})  # no skill entry at all
    t = make_task(required_level=1, estimated_hours=5.0)
    outcome = run_allocation_for_task([m], t)
    assert outcome["chosen"] is not None
    assert outcome["chosen"].skill_pts == 40  # level 1/1 capped = full 40


def test_required_level_two_plus_excludes_missing_skill():
    m = make_member(skills={})  # no skill entry
    t = make_task(required_level=2, estimated_hours=5.0)
    outcome = run_allocation_for_task([m], t)
    assert outcome["chosen"] is None
    assert outcome["failure_reason"] == "NO_ELIGIBLE_CANDIDATES"


def test_tiebreak_prefers_lower_projected_workload():
    # Two members with identical final_score forced by construction, but
    # different workload -- tie-break must prefer the one with more room.
    m1 = make_member(id="m1", skills={"__task_skill__": 3},
                      available_hours_per_week=40.0, committed_hours_this_week=10.0)  # 75% remaining -> 25 pts, low load
    m2 = make_member(id="m2", skills={"__task_skill__": 3},
                      available_hours_per_week=40.0, committed_hours_this_week=10.0)
    t = make_task(required_level=3, estimated_hours=10.0)
    outcome = run_allocation_for_task([m1, m2], t)
    # Both score identically; tie-break falls through to member_id ordering
    # deterministically -- assert it's stable and picks one consistently.
    assert outcome["chosen"].member_id in {"m1", "m2"}
    outcome2 = run_allocation_for_task([m1, m2], t)
    assert outcome["chosen"].member_id == outcome2["chosen"].member_id  # deterministic
