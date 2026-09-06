# Allocra Backend — Engineering Subset (RBAC / Allocation / Outbox / Agentic AI)

## What this is, honestly

The full Allocra v4 PRD spans ~19 domains and 47 subsidiary engineering
decisions — a multi-quarter build for a team. Building all of it shallowly
would produce no defensible depth anywhere. Instead, this repo builds
**four subsystems to full spec fidelity**, chosen because they're the ones
that actually demonstrate systems-design and applied-AI judgment rather
than CRUD:

| Subsystem | PRD ref | What's implemented |
|---|---|---|
| Four-principal RBAC engine | §2.2 | Platform/Role/Policy 3-layer eval, revoke-only policy layer, hard capability ceilings, object-level checks, System + Support principals |
| Deterministic allocation engine | §5 | Exact scoring formula, two-phase eligibility, tie-break order, self-approval, reproducibility snapshot (ED-025) |
| Transactional outbox | §3.2 | Same-transaction atomicity, consumer dedup on `event_id`, poison-event dead-lettering that never blocks siblings |
| Agentic AI tool layer | §4.2–4.4 | All 11 tool contracts, AI-delegated principal bounded by both human ceiling AND tool contract, uniform failure model (denial ≠ fake success) |

**Explicitly out of scope** (stubbed or omitted, not faked): Chat/Gantt/
Billing/Reporting/Integrations/Analytics/ML persistence and business logic,
real Azure AD B2C auth (replaced by a labeled `X-Demo-User-Id` header
stub), real Gemini/Azure model calls (mock executors only), Cosmos DB /
Redis (SQLite stands in with equivalent transactional semantics for what
we actually rely on). This mirrors the PRD's own stance in §17: five real
blockers, honestly scoped, rest is closed.

## Run it

```bash
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
./venv/bin/uvicorn app.main:app --reload
# http://localhost:8000/docs for interactive API
```

## Test it

```bash
./venv/bin/pytest tests/ -v
```

33 tests, all passing, covering: every RBAC rule the PRD calls load-bearing
(Owner-exclusive rights, hard ceilings, revoke-only policy, archived-project
read-only, object-level task ownership, System/Support principal scoping),
hand-computed allocation scoring golden cases, outbox atomicity + dead-letter
behavior, and AI tool permission enforcement (including the "denial must
never look like success" property).

## Where to go next, in priority order

1. `openapi.yaml` generation from these routes (FastAPI gives you this for free via `/openapi.json`) — closes FGR-001 for this subset.
2. Real Postgres + Alembic migrations (swap `app/core/database.py`'s URL — no other code changes needed).
3. Real Gemini/Azure OpenAI provider classes implementing `ai_tools.py`'s executor interface, with the fallback-on-timeout logic from ADR-013.
4. The remaining 6 Chat entities (§06.1) if Chat is next in your scope decision — nothing here blocks that.
