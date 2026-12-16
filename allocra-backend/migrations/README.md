# Database migrations

Production schema changes use reviewed, forward-only Alembic migrations.
Existing POC tables and records are not created, altered, renamed, or dropped by
the initial migration. The auth/session migration adds only `identity_links`,
`auth_sessions`, and `refresh_tokens`, with foreign keys to the existing
`users.id` table. It therefore requires the compatible existing `users` table.

Set `DATABASE_URL` through the deployment secret mechanism, then run from
`allocra-backend`:

```powershell
python -m alembic upgrade head
python -m alembic current
```

Do not use `alembic downgrade` in production. Add new revisions for forward
changes and take/verify backups under the approved Cloud SQL policy before
applying them. The application refuses production startup when the migration
head is missing or stale.
