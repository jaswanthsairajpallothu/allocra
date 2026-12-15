# Allocra v5.0 Change Map

## Source of truth

The [v5 PRD](./ALLOCRA_PRD_V5.md), including
the owner's 15 December 2026 closed-beta amendment, governs conflicts. Existing
POC records and manually created POC tables remain untouched.

## Approved closed-beta scope

- **MUST:** Auth, Users, Workspaces, Members, Projects, Tasks, Allocation,
  permission-filtered AI Q&A, `run_allocation`, read-only `analyze_gantt`, and
  append-only Postgres Audit.
- **SHOULD:** text-only Knowledge ingestion, GitHub App, in-app notifications.
- **Deferred:** Chat, Reports, Analytics, Billing, Files, Gantt UI, and other
  integrations. Vouchers are deferred with Billing despite being listed as MUST.
- **OUT:** Support, ML, BYOK, visual ingestion.
- Free, closed beta, India only. No payments. Cloud resources only in
  `asia-south1`, with separate dev and prod projects; never provision in
  `asia-south2`. No realtime service until Chat returns to scope.
- Monitoring remains moot until Chat returns; then default `UNMONITORED`,
  changes non-retroactive. Retention and strict-erasure requirements deferred.
- AI processing has no India-residency constraint; fallback remains Google-only.
- DR targets are single-region, one Cloud SQL instance, 7-day PITR, daily backup,
  and single-region Storage. No cross-region replica.
- Cloud Run min instances: dev 0, prod 1. No Memorystore Standard; use Basic or
  a cheaper alternative. The selected budget policy is INR 150/month per
  project, with alerts at 60%, 80%, 90%, and 100%; these are alerts, not a
  project-wide hard spend cap.
- AI quota: 200 free-tier credits per workspace per month. The owner selected
  this workspace cap plus project budget alerts, without a project-wide hard
  cap.
- Beta capacity planning: 20 workspaces, 200+ users in the first month, and 20
  concurrent users. Task volume is estimated at 10+ tasks per project, with no
  upper bound supplied. Cloud SQL availability is zonal; machine and disk
  sizing remain pending capacity review.

## Platform decisions applied

| Area | v4 / prior state | v5 target |
|---|---|---|
| Cloud | Azure / demo / SQLite | Google Cloud, dev/prod in `asia-south1` only |
| Data | PostgreSQL + SQLite compatibility subset | Cloud SQL PostgreSQL, Redis, Cloud Storage |
| Event bus | In-process outbox relay | Postgres outbox to Google Pub/Sub |
| Auth | Clerk / demo header | Google Identity Platform, Allocra JWT + refresh sessions |
| AI | mock executors / provider names | Vertex AI logical model configuration |
| Language | mixed docs | Python 3.12+ FastAPI; frontend remains React/TypeScript |
| Files | Blob / missing object layer | Cloud Storage signed URLs |

## Repository surfaces

### Backend

- Replace demo identity dependencies with Identity Platform verification and
  Allocra session management.
- Add Identity Platform token verification and Allocra access/refresh session minting.
- Exchange Identity Platform sign-in for HttpOnly cookie sessions; rotate hashed
  refresh tokens, revoke on replay, and enforce CSRF for cookie-authenticated
  mutations. Production key rotation and session-table migrations remain open.
- Implement launch-scope domains first; keep voucher and Billing work deferred.
- Retain task dependency data structures without shipping Gantt UI.
- Add PostgreSQL RLS startup validation and per-request tenant context.
- Add Redis or cheaper approved adapters only where launch functionality requires them.
- Add Pub/Sub relay/consumer adapters behind existing outbox event contracts.
- Add Knowledge text ingestion, GitHub App, and in-app notification paths.
- Add Alembic migrations and a forward-only migration policy.
- Preserve existing POC tables and state; no destructive data migration is included.

### Frontend

- Remove Clerk and replace it with Google Identity Platform SDK-compatible auth state.
- Remove auth and API fallbacks that fabricate identity.
- Vouchers, Chat/WebSocket UI, Gantt UI, Reports, Analytics, Billing, Files, and
  non-GitHub integration surfaces are deferred or out of scope.

### Infrastructure

- Terraform must target only the supplied dev/prod projects in `asia-south1`.
- Configure the selected INR 150 monthly billing alert per project, with
  60%/80%/90%/100% thresholds. This does not enforce a project-wide hard cap.
- Cloud SQL is a single zonal instance with daily backups and 7-day PITR;
  no cross-region replica.
- Cloud Run API/worker only for launch; no realtime service until Chat returns.
- Cloud Run minimum instances: 0 in dev, 1 in prod.
- Memorystore Standard is prohibited; Basic or cheaper only if required.
- Add environment-scoped Terraform variables and Workload Identity.

### Integrations

- GitHub App remains workspace-owned.
- Google Workspace and Microsoft 365 integrations are deferred.
- OAuth tokens and service credentials belong in Secret Manager or GitHub Actions
  secrets, never source control or chat.

## Explicit open decisions

The owner supplied distinct dev and prod GCP project IDs and a billing account
ID; verify project existence, access, and billing linkage before apply. The
task-volume estimate is 10+ tasks per project, without an upper bound. Currency
(INR), monthly project alert budget (INR 150 each), alert thresholds (60%, 80%,
90%, 100%), per-workspace AI quota (200 credits/month), and zonal Cloud SQL
availability have been selected. Cloud SQL machine and disk sizing still need
capacity review.

The owner selected budget alerts plus a workspace AI quota, without a
project-wide hard spend cap. Google Cloud billing budgets generate alerts; they
do not enforce a hard spend cap. Do not apply Terraform until project IDs and
the billing account are resolved and a plan has been reviewed.

All feature decisions and deferrals are recorded in the PRD amendment above.

## Implementation status

- Existing backend is still only a partial implementation of the approved scope.
- OpenAPI, schema contract, Terraform, model configuration, and some auth/voucher/
  collaboration foundations exist; they are not equivalent to production services.
- Deployment is blocked pending session-table migrations and key rotation,
  PostgreSQL RLS, remaining runtime services, CI/CD, GCP configuration, and
  verification of project access/billing linkage and Cloud SQL sizing.
