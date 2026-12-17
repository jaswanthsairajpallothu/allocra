# Database migrations

Production uses a clean beta database. POC data is not copied or migrated; if
POC tables share the target database, they may be dropped after an optional
one-off `pg_dump`. No schema/search-path pinning is used.

Production schema changes use reviewed, forward-only Alembic migrations. The
core revision creates only the approved beta core; the auth revision adds
sessions; the next revision enables forced RLS and grants. None of the deferred
voucher or chat tables are created. The app maps Identity Platform `sub`
directly to `users.id`, so the clean database needs no identity-link table.

Run `migrations/bootstrap_roles.sql` once as the database administrator. Then
provision separate login principals via the approved Secret Manager/IAM path
and grant them membership in the `allocra_migrator` and `allocra_app` roles.
The migration connection must be a member of `allocra_migrator`; the API
connection must be a member of `allocra_app`. The API sets
`LOCAL ROLE allocra_app` at the start of each transaction; Alembic sets
`ROLE allocra_migrator`. Neither group role has
`BYPASSRLS`; the app role does not own tables.

Set `DATABASE_URL` for the migration login through the deployment secret
mechanism, then run from `allocra-backend`:

```powershell
python -m alembic upgrade head
python -m alembic current
```

Do not use `alembic downgrade` in production. Add new revisions for forward
changes and take/verify backups under the approved Cloud SQL policy before
applying them. The app enforces `app.user_id` and optional validated
`app.workspace_id` with transaction-local `set_config(..., true)` on every
transaction. Tenant tables use `NULLIF(current_setting(...), '')` policies;
`alembic_version` is the only named global RLS allowlist entry. `audit_logs`
grants the app role only `SELECT` and `INSERT`. Production startup refuses an
incorrect migration head, missing RLS policies, non-forced RLS, or a database
role other than `allocra_app` / with `BYPASSRLS`. It also fails startup if the
app role lacks audit `SELECT`/`INSERT` or gains `UPDATE`, `DELETE`, or
`TRUNCATE` access.
