# Allocra v5.0 Change Map

## Source of truth

The pasted `ALLOCRA - Product Requirements Document v5.0` governs conflicts.
Existing POC records and manually created POC tables are not migrated or modified
unless a separate, explicitly approved migration requirement is supplied.

## Platform decisions applied

| Area | v4 / prior state | v5 target |
|---|---|---|
| Cloud | Azure / demo / SQLite | Google Cloud, Cloud Run `asia-south1`, DR `asia-south2` |
| Data | PostgreSQL + SQLite compatibility subset | Cloud SQL PostgreSQL, Redis, Cloud Storage |
| Event bus | In-process outbox relay | Postgres outbox to Google Pub/Sub |
| Auth | Clerk / demo header | Google Identity Platform, Allocra JWT + refresh sessions |
| AI | mock executors / provider names | Vertex AI logical model configuration |
| Language | mixed docs | Python 3.12+ FastAPI; frontend remains React/TypeScript |
| Files | Blob / missing object layer | Cloud Storage signed URLs |

## Repository surfaces

### Backend

- Replace demo identity dependencies with identity-verification and test-only fixtures.
- Add Identity Platform token verification and Allocra access/refresh session minting.
- Expand SQLAlchemy models for vouchers, chat, Gantt, knowledge, audit, integrations,
  notifications, subscriptions, and report jobs.
- Add PostgreSQL RLS startup validation and per-request tenant context.
- Add Redis adapters for cache, idempotency, locks, rate limits, and WebSocket fan-out.
- Add Pub/Sub relay/consumer adapters behind existing outbox event contracts.
- Add Cloud Storage signed URL and lifecycle adapters.
- Add Alembic migrations and a forward-only migration policy.
- Preserve existing POC tables and state; no destructive data migration is included.

### Frontend

- Remove Clerk and replace it with Google Identity Platform SDK-compatible auth state.
- Remove auth and API fallbacks that fabricate identity.
- Add voucher redemption/admin surfaces.
- Add WebSocket reconnect/replay and revocation handling.
- Add Gantt dependencies and CPM read surfaces.
- Add chat entities, offline queue, reaction, read-state, and message revision surfaces.
- Add report and notification state surfaces.

### Infrastructure

- Terraform baseline for Cloud SQL HA, Memorystore, Cloud Storage, Pub/Sub,
  Cloud Run API/realtime/worker services, Secret Manager, and Scheduler.
- Separate API, realtime and worker entry points from one backend image.
- Add environment-scoped Terraform variables and Workload Identity.

### Integrations

- Google Workspace OAuth and Microsoft 365 OAuth remain separate user integrations.
- GitHub App remains workspace-owned.
- Webhook verification uses HMAC-SHA256.
- OAuth tokens live in Secret Manager.
- Google Cloud native services replace Azure/Clerk/Catalyst references.

## Explicit open decisions

The following remain external decisions and are not invented into code:

- Launch domain scope
- Monitoring default and retroactivity
- Data retention periods
- Report layouts and filenames
- Analytics formulas
- ML models
- BYOK and visual knowledge ingestion
- Real voucher Finance/interaction defaults beyond the PRD core
- Final Vertex region and cross-vendor fallback
- DR cost sign-off

## Implementation status

- Existing four-subsystem backend subset remains the behavioral baseline.
- Engineering artifacts are being added for v5: OpenAPI, DB schema contract,
  Terraform, model configuration, vouchers, chat/Gantt foundations, and auth migration.
