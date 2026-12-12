# Allocra v5.0 Database Schema Contract

## Rules

- `workspace_id` is present on tenant-owned tables.
- RLS is mandatory on every tenant-owned table.
- Application role is denied `BYPASSRLS`, `UPDATE`, and `DELETE` on audit tables.
- Alembic migrations are forward-only in production.
- POC tables already present in the environment remain untouched.
- Historical-data migration is out of scope until a separate approved migration
  mapping defines source entities and cutover behavior.

## Existing core tables

`users`, `workspaces`, `workspace_memberships`, `projects`,
`project_memberships`, `project_policy_revocations`, `members`, `tasks`,
`allocation_runs`, `allocations`, `outbox_events`, `audit_logs`,
`onboarding_sessions`.

## Voucher tables

### Voucher

- `id UUID`
- `code_hash CHAR(64) UNIQUE`
- `code_prefix CHAR(4)`
- `tier ENUM(PRO,TEAM,ENTERPRISE)`
- `entitlement_overrides JSONB NULL`
- `duration_days INT CHECK 1..730`
- `redeem_by TIMESTAMPTZ`
- `max_redemptions INT`
- `redemption_count INT`
- `status ENUM(ISSUED,EXHAUSTED,REVOKED,EXPIRED)`
- `reason VARCHAR(500)`
- `issued_by`, `issued_at`
- `revoked_by`, `revoked_at`, `revoked_reason`

### VoucherRedemption

- `id UUID`
- `voucher_id`
- `user_id`
- `subscription_id`
- `redeemed_at`
- unique `(voucher_id,user_id)`

## Chat tables

`channels`, `channel_members`, `threads`, `messages`, `message_reactions`,
`message_attachments`, `message_read_states`, `message_deliveries`,
`message_revisions`.

## Gantt tables

`gantt_tasks`, `gantt_dependencies`, `gantt_reschedule_overrides`,
with optimistic `version` and workspace/project scoping.

## Knowledge tables

`knowledge_revisions`, `knowledge_chunks`, `knowledge_access_policies`.
Chunks use `vector(768)` by default with GIN full-text and RRF retrieval.

## Audit tables

Append-only `audit.event_log` and `audit.audit_log`, range partitioned monthly.
Support access writes synchronously. Closed partitions export to WORM Cloud
Storage and remain separate from application serving tables.
