# Allocra Backend — Closed-Beta Work in Progress

The authoritative product and closed-beta scope is in the repository's
`ALLOCRA_PRD_V5.md`. This backend is **not yet a deployable v5 release**.
Existing POC tables and records must remain untouched.

## Current implementation

| Subsystem | PRD ref | What's implemented |
|---|---|---|
| RBAC | §3.2 | Role/policy evaluation foundations and unit tests; production Identity Platform session and tenant enforcement remain incomplete |
| Allocation | §5 | Deterministic scoring and API foundation; production database, locking, large-run worker, and SLO validation remain incomplete |
| Outbox | §2.4 | Same-transaction outbox model; relay is in-process and is not yet a Pub/Sub publisher |
| AI tools | §4 | Tool authorization contracts; tool executors are mocks, not production Vertex/domain implementations |
| Voucher/collaboration | §3.7/§6 | Initial schema/API foundations; vouchers are deferred for beta and Chat is out of scope |

## Approved beta boundaries

- Free, closed beta, India only, resources in `asia-south1`.
- Separate dev and prod Google Cloud projects. The selected budget policy is
  INR 150/month in billing alerts per project (60%, 80%, 90%, 100%) plus a
  200-credit monthly AI quota per workspace; no project-wide hard spend cap was
  selected. Distinct project IDs and the billing account ID have been supplied;
  verify the projects exist and are linked to that billing account before apply.
- No migration or modification of existing POC data/tables.
- Chat, realtime, Billing, vouchers, Reports, Analytics, Files, Gantt UI,
  Support, ML, BYOK, visual ingestion, and non-GitHub integrations are deferred
  or out of scope as recorded in the PRD.
- Google Cloud budget resources send alerts; they do not enforce a hard spend cap.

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

Run the test suite against the current tree. Passing unit tests validate only
the implemented subset; they do not constitute the PRD's 20 end-to-end flows,
tenant-isolation validation, integration tests, failure-injection suite, or
production acceptance.

## Remaining beta-critical work

1. Complete secure Identity Platform sign-in exchange, rotating refresh sessions,
   and production cookie/session handling.
2. Replace startup `create_all()` with reviewed Alembic migrations; implement
   PostgreSQL RLS and tenant context without touching POC tables.
3. Implement and test permission-filtered text knowledge ingestion/retrieval,
   live Vertex AI Q&A, and actual allocation/Gantt-analysis tool handlers.
4. Implement GitHub App sync and in-app notification delivery.
5. Replace the in-process relay with Pub/Sub publishing and deploy the API and
   worker to Cloud Run. Do not add a realtime service while Chat is deferred.
6. Add complete beta API/DB contracts, security/isolation tests, CI/CD, and
   deployment gates. Apply the selected budget alerts and workspace AI quota;
   do not represent either as a project-wide spend cap.
