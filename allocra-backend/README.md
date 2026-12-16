# Allocra Backend — Closed-Beta Work in Progress

The authoritative product and closed-beta scope is in the repository's
`ALLOCRA_PRD_V5.md`. This backend is **not yet a deployable v5 release**.
Beta uses a clean database; POC data is not copied or migrated. See
`migrations/README.md` for the approved setup if POC tables share a target DB.

## Current implementation

| Subsystem | PRD ref | What's implemented |
|---|---|---|
| Auth/RBAC | §2.7/§3.2 | Identity Platform exchange, HttpOnly access/refresh cookies, hashed rotating refresh tokens with replay revocation, CSRF checks, role/policy foundations, clean beta schema migrations, and forced tenant RLS; production key management and live PostgreSQL CI verification remain |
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
- Beta does not copy or migrate POC data. Do not provision against a database
  containing POC tables without reviewing the documented clean-database setup.
- Chat, realtime, Billing, vouchers, Reports, Analytics, Files, Gantt UI,
  Support, ML, BYOK, visual ingestion, and non-GitHub integrations are deferred
  or out of scope as recorded in the PRD.
- Google Cloud budget resources send alerts; they do not enforce a hard spend cap.

## Authentication configuration

- Set `IDENTITY_PLATFORM_PROJECT_ID` on the API; do not use a frontend `VITE_`
  variable to configure server-side token verification.
- Set `ALLOCRA_SESSION_SECRET` to a random secret of at least 32 bytes, injected
  from Secret Manager in deployed environments.
- Set `CORS_ORIGINS` to the exact frontend origin(s) in production. Credentialed
  requests do not permit wildcard origins.
- The frontend exchanges its Identity Platform ID token at `/auth/session`.
  Allocra access and refresh tokens are then kept in HttpOnly cookies; the
  refresh token is rotated on use and reuse revokes its session. `/auth/csrf`
  bootstraps the readable CSRF token needed for cross-origin credentialed API
  calls.

## Database migrations and isolation

- Production startup never runs `Base.metadata.create_all()`. Reviewed Alembic
  revisions create the beta core and auth/session tables, then enable forced
  RLS and least-privilege app grants. The migration role owns tables; the app
  role is a non-owner without `BYPASSRLS`. Audit grants are SELECT/INSERT only.
- Requests set transaction-local user context and derive workspace context
  from route/query resource IDs and validated membership. Startup verifies the
  migration head, active app role, ownership, and forced RLS on every public
  table except the named `alembic_version` allowlist.
- `.github/workflows/backend-ci.yml` provisions PostgreSQL 16 and tests
  cross-workspace isolation/permissions as `allocra_app`. Passing this CI check
  validates the tested migration and isolation cases, not production launch
  readiness or the full v5 acceptance suite.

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

1. Run and verify the PostgreSQL 16 RLS CI workflow, including role bootstrap,
   migration execution, transaction-local context, and cross-workspace writes.
2. Move session signing to managed key rotation via Cloud KMS.
3. Implement and test permission-filtered text knowledge ingestion/retrieval,
   live Vertex AI Q&A, and actual allocation/Gantt-analysis tool handlers.
4. Implement GitHub App sync and in-app notification delivery.
5. Replace the in-process relay with Pub/Sub publishing and deploy the API and
   worker to Cloud Run. Do not add a realtime service while Chat is deferred.
6. Add complete beta API/DB contracts, security/isolation tests, CI/CD, and
   deployment gates. Apply the selected budget alerts and workspace AI quota;
   do not represent either as a project-wide spend cap.
