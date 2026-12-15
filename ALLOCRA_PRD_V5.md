# ALLOCRA — Product Requirements Document v5.0

### Intelligent Team Execution Platform · Engineering Edition

**Classification:** Internal · Engineering

**Supersedes:** v4.4

**Date:** 9 December 2026

**Audience:** Engineering team

**Scope of this edition:** Allocation engine · AI agents and tools · Collaboration · Platform and business

> This edition rebuilds v4.4 with changed decisions in four places: **cloud/stack/database/language**, **performance targets**, **pricing (platform-issued vouchers)**, and the **corrections** listed in §0.2. Everything not listed in §0.1 is carried forward from v4.4 unchanged, including every formula, state machine and permission rule.
> Markers: ✅ decided · 🟡 proposed default, needs one-line sign-off · 🔴 open, owned by Product/Legal/Finance · 🆕 new in v5.0 · 🔁 changed from v4.4.

## Approved Closed-Beta Scope Amendment — 15 December 2026

This amendment records the owner's approved launch scope and overrides conflicting
v5.0 sections below for the closed beta. The beta is **free, India-only, and
deployed only in `asia-south1`**. Keep the existing POC data and tables untouched.
Do not provision any resource in `asia-south2`.

### Beta domain scope

| Classification | Domains and behavior |
|---|---|
| MUST | Auth, Users, Workspaces, Members, Projects, Tasks, Allocation, and Audit |
| MUST | AI Q&A with permission-filtered knowledge retrieval; `run_allocation`; read-only `analyze_gantt` |
| MUST | Append-only Postgres audit storage; application role has `INSERT` and `SELECT` only. No WORM export or hash chain |
| MUST, but deferred from this beta | Vouchers; vouchers ship only when Billing returns to scope |
| SHOULD | Knowledge with text ingestion only; GitHub App integration only; in-app notifications only |
| DEFERRED | Gantt UI (retain task-dependency data model), Chat, Reports, Analytics, Billing, Files, and integrations other than GitHub |
| OUT | Support access, ML models, BYOK, visual knowledge ingestion |

The explicit voucher deferral with Billing takes precedence over its initial MUST
classification for this beta. The beta is free and does not process payments.
AI uses a free-tier cap of 200 credits per workspace per month. Configure
monthly GCP billing-budget alerts of INR 150 per project, with notifications at
60%, 80%, 90%, and 100% of budget. The owner selected alerts plus the workspace
AI cap, with no project-wide hard spend cap; budget alerts are notifications and
do not stop spending. AI credit pricing and voucher cost limits are deferred.

### Beta policy and operations

- Monitoring is moot while Chat is deferred. If Chat returns, default to
  `UNMONITORED`; policy changes are not retroactive.
- Data-retention periods remain deferred. The beta is not launched in
  jurisdictions requiring strict erasure guarantees.
- India residency is not required for AI processing during beta. Provider
  fallback remains Google-only.
- Reject the proposed cross-region DR targets for beta: use the `asia-south1`
  region only, one Cloud SQL instance, no cross-region replica, seven-day PITR,
  daily backups, and single-region Cloud Storage. Revisit after real users.
- Use two Google Cloud projects, one each for `dev` and `prod`. Cloud Run
  minimum instances are 0 for dev and 1 for prod. Do not build or deploy a
  realtime service until Chat is back in scope.
- Do not use Memorystore Standard tier. If Redis is needed, use Basic tier or a
  cheaper alternative until scale justifies an upgrade.
- The selected budget policy is a monthly INR 150 GCP billing-budget alert per
  project, with alert thresholds at 60%, 80%, 90%, and 100%, plus a 200-credit
  monthly AI quota per workspace. The owner did not select a project-wide hard
  spend cap. Budget alerts notify but do not stop spending. Secret material
  belongs only in Secret Manager or GitHub Actions secrets; never commit or send
  credentials in chat.
- Beta capacity planning currently targets 20 workspaces, 200+ users in the
  first month, and 20 concurrent users. The current task-volume estimate is
  10+ tasks per project; this is a lower bound, not a maximum. Cloud SQL
  availability is zonal; machine and disk sizing still need a capacity review.
- AI latency targets are internal goals, not customer-facing promises. Audit
  hash chaining, Reports, Analytics, report expiry, Billing, Coupons,
  Chargebacks, BYOK, and visual ingestion are deferred.

---

## 0 · What Changed From v4.4

### 0.1 Decisions changed

ID | Area | v4.4 | v5.0 | Reason (short)

C-01 | Cloud | Azure | **Google Cloud**, primary `asia-south1` (Mumbai), DR `asia-south2` (Delhi) | See §0.4. Gemini is already the primary model family; Azure AD B2C is closed to new tenants; Catalyst fails the realtime requirement.

C-02 | Compute | Not specified | **Cloud Run** (API, Realtime, Worker as separate services) | Native WebSocket support, scale to demand, no cluster to run.

C-03 | Data stores | Postgres + Cosmos DB + Cognitive Search + Redis + Blob (5 stores) | **Cloud SQL for PostgreSQL** (relational, vectors, full-text, events, audit) + **Memorystore Redis** + **Cloud Storage** (3 stores) | One consistency domain, one tenant-isolation mechanism, simpler restore. See §2.2.

C-04 | Event bus | Outbox → unnamed relay | Outbox → **Google Pub/Sub** with ordering keys and a dead-letter topic | Same guarantees as ED-039, managed.

C-05 | Auth | Azure AD B2C + custom JWT | **Google Identity Platform** for credentials/federation + **Allocra-minted JWT/refresh tokens** | B2C unavailable to new customers. Token contract unchanged.

C-06 | AI providers | Gemini 2.0 Flash / 1.5 Pro, Azure OpenAI fallback, OpenAI embeddings | **Vertex AI**, logical model names mapped in config; `gemini-embedding-001`; fallback inside Google Cloud, optional cross-vendor | v4.4 model IDs are retired. Azure OpenAI no longer exists in the stack.

C-07 | Language | Python (implied) | **Python only**, stated explicitly. Java rejected for v5.0 with a measurable reopen trigger | §2.6

C-08 | Performance | v4.4 SLO table | **Tightened across the board**, with named design levers | §8

C-09 | Disaster recovery | Postgres RPO 15 min / RTO 4 h | **Regional HA + cross-region replica**: zone failure RPO 0 / RTO ≤5 min; region loss RPO ≤1 min / RTO ≤1 h | §8.4

C-10 | Pricing | Coupons only | 🆕 **Platform-issued free-tier Vouchers** | §3.7

C-11 | Revocation | WebSocket drop ≤30 s | **≤10 s**, push-based | §6.4

C-12 | Restore saga | Postgres → Blob → Search reindex | Postgres → Cloud Storage. Search state is part of the Postgres row | §3.5

### 0.2 Corrections found while rebuilding

1. **Azure AD B2C cannot be purchased by new customers as of 1 May 2025** and receives no new features. ADR-020 was not implementable on a new tenant.
2. **The v4.4 model table points at retired models.** Vertex AI lists Gemini 1.5 Pro as retired (Sept 2025) and `gemini-2.0-flash-001` with a 1 June 2026 retirement. v5.0 uses logical names, not hard-coded model IDs (§4.1).
3. **The v4.4 header cites "Bring Your Own API Key" and "Visual Knowledge Ingestion", but no section of the v4.4 body specifies either.** They are not specified here either. §4.6 records the extension points so the architecture does not block them. 🔴 Product must supply the actual requirements.
4. **v4.4 §17 says 22 tracked items in some places and 32 in the header.** v5.0 uses the single list in §11.2.

### 0.3 v4.4 decisions superseded by this edition

v4.4 item | Status in v5.0

ADR-013 (Gemini + Azure OpenAI) | Replaced by §4.1

ADR-020 (Azure AD B2C) | Replaced by §2.7

ED-030 (five-store tenant isolation) | Replaced by §2.5

ED-033 (WS revocation ≤30 s) | Replaced by §6.4

ED-039 / ED-040 (Cosmos event log) | Outbox retained; storage and bus replaced by §2.4. ED-040's synchronous support-audit write is retained

ED-041 (restore saga) | Reduced to two stores, §3.5

ED-045 / ED-046 / ED-047 | Targets replaced, taxonomy retained, §8

§14.5 DR targets | Replaced by §8.4

Clerk, Azure Speech-to-Text, Azure Blob/Cognitive Search references anywhere | Replaced by their Google Cloud equivalents in §2

The supporting documents (`ENGINEERING_CONTRACTS`, `CONTRACT_PACK`, `DECISION_REGISTER_v2`, `READINESS_REPORT`, `GAP_CLOSURE_AUDIT`) still contain these superseded items and need a patch pass. This PRD governs on any conflict.

### 0.4 Why Google Cloud, not Zoho Catalyst

Requirement | Zoho Catalyst | Google Cloud

Realtime chat, Gantt and risk alerts over WebSocket (core, §6) | Catalyst's own knowledge base says WebSockets are not supported in Catalyst Functions. A community report shows the AppSail gateway rejecting WebSocket upgrades. **Not officially confirmed for AppSail, but a launch risk we cannot accept untested** | Supported on Cloud Run. Needs request timeout up to 60 min, client reconnect, and Redis Pub/Sub across instances, all of which §6 already requires

Relational DB with row-level security, pgvector, full-text, partitioning | Catalyst Data Store is its own relational service, not PostgreSQL. No RLS, pgvector or partitioning guarantees found | Cloud SQL for PostgreSQL with extensions

Native Gemini access | Not native | Vertex AI, same project, same IAM

Python runtime | Managed Python in AppSail | Cloud Run, any container

Platform stability | Event Listeners, File Store and Cron were deprecated, with end of life on 30 April 2026 | Mature, stable primitives

India hosting | Yes | Yes (Mumbai, Delhi)

Ops simplicity | Highest at small scale | Good with Cloud Run and managed data services

**Where Catalyst would win:** a Zoho-centric product that needs no realtime and no vector search. That is not this product. **Not verified here:** Catalyst pricing, GCP pricing, and AppSail WebSocket behavior beyond the sources above. A one-day spike on AppSail would settle the last point if you want to reopen the decision.

---

## 1 · Vision & Principles

Allocra replaces guesswork, manual reporting and fragmented communication with one AI-native platform. *Not a task manager, not a chatbot, not a dashboard: an intelligence layer for how teams decide and execute.*

- **Intelligence-first.** Every feature generates or consumes data that makes allocation and risk better.
- **Performance by class, not one number.** Interactive actions feel instant. Streaming, background and scheduled work are honest about their own budgets (§8).
- **Apple standard.** Minimal, spacious, functional.
- **Native, not wrapped.** Google Cloud and Gemini are the foundation, not integrations. 🔁
- **Contextual.** The system knows the project, the last action and the next step.
- **Team-aware.** The AI knows each team's skills, load history and risk profile.

---

## 2 · Architecture & Stack 🔁

### 2.1 Topology

Layer | Choice | Notes

Edge | Global External Application Load Balancer + Cloud CDN + Cloud Armor | WAF and coarse IP rate limiting at the edge. Static assets and signed downloads via CDN

API | Cloud Run service `api` (FastAPI) | REST, SSE for AI streaming. `min-instances` ≥2 in prod, startup CPU boost

Realtime | Cloud Run service `realtime` | WebSocket only, CPU always allocated, `concurrency` tuned (start 250), request timeout 60 min, session affinity on, **client reconnect mandatory**

Workers | Cloud Run service `worker` | Pub/Sub push subscriptions and Cloud Tasks for allocation (>5,000 pairs), reports, GitHub sync, risk engine, billing worker, voucher expiry

Scheduling | Cloud Scheduler → Pub/Sub | Risk engine every 30 min, GitHub nightly reconcile, weekly digest, billing and voucher expiry sweeps

Relational + vector + search + events | Cloud SQL for PostgreSQL, regional HA | §2.2. Read replica for analytics

Cache, locks, idempotency, rate limits, WS fan-out | Memorystore for Redis, Standard tier (HA) | Every key prefixed `ws:{workspace_id}:`

Objects | Cloud Storage, regional `asia-south1` | Paths `{workspace_id}/{project_id}/{object_id}`, signed URLs scoped to one object

Events | Pub/Sub | Ordering key = aggregate id, dead-letter topic after 5 delivery attempts

Secrets, keys | Secret Manager, Cloud KMS | Workload Identity everywhere, no long-lived service keys

AI | Vertex AI | §4.1

IaC | Terraform, single source of truth | Environments: dev, staging, perf (sized like staging), prod

Observability | OpenTelemetry → Cloud Logging, Monitoring, Trace | RED metrics unchanged (§8.5). Alerts → PagerDuty and Slack

**Why `realtime` is separate from `api`:** WebSocket instances hold CPU and memory for the life of every connection, while API instances scale on request rate. Mixing them makes both harder to size and makes a deploy drop every socket.

### 2.2 Data stores: five become three 🔁

**Decision (answers "check whether I took the best database decision"):** the original relational choice, PostgreSQL, was right. The surrounding four-store design was heavier than the product needs. Cosmos DB and Cognitive Search are replaced by Postgres features. Redis and object storage stay.

Was (v4.4) | Now (v5.0) | Why it is safe at this scale

Postgres (state) | **Cloud SQL for PostgreSQL**, regional HA, PITR on, RLS on every table | Unchanged role

Cosmos DB (events + permanent audit) | **Partitioned, append-only Postgres tables** in a separate `audit` schema, plus WORM export to Cloud Storage | Event volume at the stated scale (500 concurrent connections, 50-member workspaces) is a few million rows a month. Partitioning handles it. See §2.3 for audit immutability

Azure Cognitive Search (hybrid RAG + chat search) | **pgvector + Postgres full-text (`tsvector`, GIN)**, fused with Reciprocal Rank Fusion in SQL | ≤10k chunks/workspace typical, ≤100k ceiling (§8.7). Search is now in the same transaction and same RLS as the data

Redis | **Memorystore Redis** | Unchanged role

Blob | **Cloud Storage** | Unchanged role

**Gains**

- One consistency domain for state, events, search and audit. The outbox is atomic with everything, not just with state.
- One tenant-isolation mechanism for retrieval (RLS) instead of server-injected filters in a separate service.
- Soft-delete removes a record from search instantly because search is the row (§3.5).
- Fewer moving parts to page for.

**Costs, stated plainly**

- Postgres becomes more critical. Mitigated by HA, PITR, a read replica and the cross-region DR in §8.4.
- Vector recall under tenant filtering needs care (§2.3).
- Cosmos multi-region writes are gone. Nothing in this PRD needed them.

**Reopen triggers (any one, measured in production):** a single tenant above 500k chunks; total chunks above 50M; vector P95 above its SLO after tuning; event table writes above 2,000/s sustained. Escalation path is Vertex AI Vector Search for vectors and AlloyDB for the relational tier. The schema and the abstraction in §2.3 are written so that swap does not touch product code.

### 2.3 Postgres design rules

**Vector and hybrid retrieval**

- Table `knowledge_chunk(id, workspace_id, project_id, revision_id, content, tsv, embedding vector(768), acl_hash, …)`.
- **Embedding model:** `gemini-embedding-001`, output dimensionality 768 as the storage-efficient default. 🟡 Confirm dimension on the retrieval eval set (§9.2); 1536 is the fallback.
- Retrieval = `top-K vector` ∪ `top-K full-text`, fused with RRF, then the permission filter and confidence threshold from §4.4. K and the threshold are platform constants.
- **Filtered-search recall is a known pgvector risk.** Rules: below 10k chunks in a workspace, use exact scan on the `(workspace_id)` index (fast and 100% recall); above that, HNSW with `hnsw.iterative_scan` enabled, and the table is **hash-partitioned by `workspace_id`** so each index stays small. Acceptance: recall@10 ≥ 0.95 versus exact search on the golden set.
- All retrieval goes through one `RetrievalRepository` interface. Nothing outside it issues vector SQL.

**Events and audit**

- `audit.event_log` and `audit.audit_log`: range-partitioned by month, `workspace_id` in every index.
- The application role has `INSERT` and `SELECT` only. **No `UPDATE` or `DELETE` grant exists**, and a trigger rejects both as defense in depth.
- A nightly job exports closed partitions to a Cloud Storage bucket with **Bucket Lock (WORM retention)**. This is stronger immutability than v4.4 offered, and it is the audit system of record for "permanent".
- Optional hash chain per workspace (`prev_hash`) for tamper evidence. 🟡 Recommended, not required.
- Reconnect replay (§6.1) reads the last 24 h by `sequence_number` from the `message` table, not from a separate event store.

**Operational**

- Connection pooling: Cloud SQL managed pooling or PgBouncer, transaction mode. API and worker pool sizes are set per instance so `instances × pool ≤ 80%` of `max_connections`.
- Migrations: Alembic, forward-only in prod, every migration reviewed for lock behavior. `CREATE INDEX CONCURRENTLY` only.
- Read replica serves analytics dashboards and report metrics. Staleness budget: ≤5 s.

### 2.4 Event durability (ED-039 retained, storage changed)

Every domain write and its outbox row commit in the **same Postgres transaction**. A relay publishes unpublished rows to Pub/Sub with `ordering_key = aggregate_id`. Consumers dedupe on `event_id`. After 5 failed deliveries a message moves to the dead-letter topic, which stalls only that aggregate's ordered stream. **Guarantee:** a committed change is never left with no durable record of its pending event.

Exception retained: **support-access read audit is written synchronously** (the request blocks on write confirmation), because "every support read is audited" is unconditional (ED-040).

Event catalogue and envelope are unchanged:
`user.signed_up`, `workspace.created`, `workspace.member.invited/removed`, `task.created/updated/assigned`, `allocation.run.started/completed/failed`, `risk.alert.raised`, `gantt.task.rescheduled/critical_path.changed`, `message.created/deleted`, `ai.action.proposed/approved/executed`, `knowledge.revision.created`, `report.generated`, `integration.webhook.received`, `deletion.requested/purged`, and 🆕 `voucher.issued/redeemed/revoked/expired`.
Envelope: `{event_id, event_name, version, tenant_id, correlation_id, actor_id, occurred_at, payload}`. Additive fields are non-breaking; anything else is a new event name.

### 2.5 Cross-layer tenant isolation 🔁

Layer | Mechanism

Postgres, including vectors, full-text, events, audit | **Row-Level Security on every table**, `workspace_id` policy driven by a per-request `SET LOCAL app.workspace_id`. The application role has no `BYPASSRLS`. A startup test fails the deploy if any table lacks a policy

Redis | Every key prefixed `ws:{workspace_id}:`. No unprefixed `SCAN`/`KEYS` in application code (lint rule)

Cloud Storage | Paths `{workspace_id}/{project_id}/{object_id}`. Signed URLs scope to one object, never a prefix

Pub/Sub | `tenant_id` in the envelope and as a message attribute. Consumers set the RLS context from it before touching data

Retrieval can no longer bypass isolation because there is no separate search service with its own filter to forget.

### 2.6 Language and service layout 🆕 (Python vs Java + Python)

**Decision: Python only.** One language, one toolchain, one set of models and contracts.

Factor | Assessment

AI integration | Vertex AI, embeddings, evals and prompt tooling are Python-first. A Java service would call a Python AI service anyway

Compute profile | Allocation is 50 candidates × 100 tasks typical, a few thousand scoring operations. Risk engine is the same order. Not CPU-bound

Concurrency profile | 500 concurrent WebSocket connections at launch. Async Python handles this comfortably across a few instances

Operational cost of two languages | Duplicated DTOs and validation, two CI pipelines, two dependency-scanning setups, JVM cold starts on Cloud Run, a second hiring profile

What Java would give | Better raw CPU throughput and mature threading. No requirement here needs it

**Stack:** Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2.x async with `asyncpg`, Alembic, `uvicorn` + `uvloop`, `orjson`, `httpx`, `numpy` where scoring is vectorized, OpenTelemetry. Static typing enforced with `mypy --strict` on core packages and `ruff` in CI. Frontend stack is out of scope of this document.

**Layout:** one repository, one modular codebase, three deployables (`api`, `realtime`, `worker`) built from the same image with different entry points. Domain modules: `iam`, `workspace`, `project`, `task`, `allocation`, `gantt`, `chat`, `knowledge`, `ai`, `report`, `integration`, `billing`, `notification`, `audit`.

**Reopen trigger for a second language:** a hot path misses its §8 SLO in the perf tier after profiling, vectorization and async fixes. Even then, extract only that path.

### 2.7 Authentication 🔁 (replaces ADR-020)

- **Google Identity Platform** handles credentials, email verification, social and enterprise federation. It is a managed CIAM service and is not subject to the Azure AD B2C sales restriction.
- The Allocra API verifies the Identity Platform ID token once at sign-in, then **mints its own access JWT (60 min) and rotating refresh token (7 days)** in HttpOnly, Secure cookies. This keeps v4.4's token contract unchanged. The rest of the PRD is unaffected.
- WebSocket auth: token in the handshake, never in a query string.
- OTP for destructive and sensitive actions remains the app-level `OTPVerification` entity, independent of the identity provider.
- Key rotation via Cloud KMS. JWKS published for internal verification.

### 2.8 IDs, concurrency, idempotency (unchanged)

`Allocra_ID` globally unique `^[A-Za-z][A-Za-z0-9_@]*$` max 32. `Workspace_ID` = `PREFIX(4)+MONTH(2)+YEAR(4)+SERIAL(5)`, immutable on rename. `Member_ID` = `<EmployeeCategory><4-digit serial>`, unique per workspace, **never recycled** (ED-024).
Optimistic locking via `version` on Task and Gantt edits. Redis advisory lock `gantt:project:{id}`, 5 s max hold, for bulk operations. `Idempotency-Key` header, Redis-backed, 24 h TTL, on state-mutating endpoints.
`Invitation.use_count` and 🆕 `Voucher.redemption_count` use a single atomic conditional `UPDATE … WHERE use_count < max_uses RETURNING *` (ED-043).

---

## 3 · Platform & Business

### 3.1 Hierarchy and roles (unchanged)

`User → Workspace → Project`. No Organization entity. One `user_id` per `workspace_id`.

**Platform roles:** `SUPER_ADMIN | SUPPORT_ADMIN | USER`. Platform roles never get automatic access to customer operational data.

**Workspace roles:** Owner (exactly one), Admin.

- Owner-only: ownership transfer, permanent workspace deletion, plan changes and cancellation, assigning or removing another Admin, workspace-wide monitoring policy, full export, raw AuditLog access, granting `ai.execute_destructive`.
- Admin: Owner's operational privileges minus the list above. Admins count against the member limit. Admin bundle is fixed and non-customizable (ED-002, ED-003).
- Owner departure (ADR-019): cannot leave or be deleted without transferring ownership. If suspended by SUPER_ADMIN, the workspace enters `OWNERLESS_HOLD` and Admins have 30 days to nominate a new Owner. 🟡 Self-nomination only when exactly one Admin exists, otherwise a second Admin concurs (FGR-019).
- Ownership transfer during an active Support session does not revoke the grant (ED-001).

**Project roles:** `PROJECT_MANAGER` (0 or 1), `PROJECT_LEAD` (0..N), `MEMBER`. One role per user per project. Manager and Lead are mutually exclusive. Assignment defaults to Owner/Admin and is delegable via `project.roles.manage`.

### 3.2 Capability evaluation (ADR-010, four principals)

Capability is a dotted string. Evaluation is three layers, **first DENY wins**:

1. **Platform:** `SUPER_ADMIN` and `SUPPORT_ADMIN` are DENIED unless the capability is in the **platform-scope set** (§3.2.1).
2. **Role:** `base_grant(role, capability)`.
3. **Policy:** a Project policy may revoke a role-layer ALLOW. It never grants beyond the role ceiling.

Object-level authorization runs after the role check, never instead of it. A stale `version` returns `409`. An archived Project is read-only for every role.

Principal | Governed by | Audit identity

Human | Three layers | `actor_id`

AI-delegated | Granting human's ceiling **and** the tool contract (§4.2), whichever is narrower | granting human's `actor_id` + `agent_identity`

System/autonomous | Fixed service identity scoped to exactly its tools | `system:{worker-name}`

Support | Time-boxed, scope-limited grant (§3.3) | Support Admin `actor_id` + `support_access_request_id`

#### 3.2.1 Platform-scope set 🆕

The set of capabilities a platform role may exercise now includes `billing.voucher.manage`, held by **`SUPER_ADMIN` only**. `SUPPORT_ADMIN` does not hold it. 🟡 Confirm that Support staff should not issue vouchers.

The permission table grows from 41 to **43** permissions: `billing.voucher.manage` (platform scope) and `billing.voucher.redeem` (any authenticated user). Full table lives in Contract Pack Part A and must be patched.

### 3.3 Bench and support access (unchanged)

**Bench:** independent of Project membership. `bench.flag.others` is Owner/Admin only. `bench.flag.self` is open to any Member (ED-004). No scheduled Bench status in v5 (ED-005). Flagging to Bench never auto-unassigns tasks (ED-006).

**Support access:** Support Admin requests → Owner/Admin approves → temporary, scoped, logged, auto-expiring. Scopes: `read_workspace`, `read_project`, `read_messages`, `read_logs`, `read_billing`. **No write scope exists.** Soft-deleted and pending-purge records are excluded, no scope permits export (ED-007). A denied read returns `403` and the denial is still audited. Support audit writes are synchronous (ED-040).

### 3.4 Security, privacy and data classification

**Threat model (working baseline, pending formal Security review, non-blocking):**

Threat | Prevention | Detection | Response

IDOR | RLS and ownership checks on every table | Anomalous 403/404 rate | Alert, rate-limit

Tenant escape | RLS on every table, startup policy check, prefixed Redis keys, scoped signed URLs | RLS violation logs (expect zero) | Sev-1 page

Privilege escalation | Policy layer can only revoke | Audit diff on role change | Revert, notify Owner

Session theft | HttpOnly/Secure cookies, 60-min JWT | Impossible-travel | Force revoke

OAuth compromise | State-param CSRF, tokens in Secret Manager | Refresh-volume anomaly | Revoke, force reconnect

Webhook forgery | HMAC-SHA256 | Signature-mismatch spikes | Drop, alert

Replay | Idempotency keys, TTL window | Duplicate `event_id` | No-op

Malicious uploads | Virus scan before availability, MIME allowlist | Scan failure rate | Quarantine

SSRF | Allowlisted egress, no user-controlled fetch URLs | Non-allowlisted egress | Block at egress proxy

Prompt injection | Input sanitization, refusal defenses | Suspicious tool-call patterns | Refuse, log

AI data exfiltration | Permission-filtered retrieval before search | Cross-tenant retrieval attempt | Block, page

Support abuse | Time-boxed, Owner-approved, every read audited | Out-of-scope access | Immediate revoke

🆕 Voucher abuse | Platform-admin-only issuance, step-up OTP, hashed codes, redemption rate limits, issuance alerts (§3.7) | Issuance spike, repeated invalid redemptions | Revoke, review admin activity

API abuse | Per-tier rate limits (§10.2) and Cloud Armor | Rate-limit trigger rate | Throttle, block key

Open redirect | No user-controlled redirect targets | — | Reject

Supply chain | CI dependency scanning, pinned versions | New CVE on pinned dep | Patch, redeploy

Secret leakage | Secret Manager, pre-commit secret scanning | Repo scan alerts | Rotate immediately

**Logging:** JSON with `timestamp, level, service, request_id, correlation_id, tenant_id, actor_id, event, message`. Never logged: passwords, raw JWTs/OAuth tokens, OTP codes, 🆕 raw voucher codes, full chat bodies, full AI prompt/response text, payment card data. W3C tracing: `correlation_id = request_id` (sync) or `event_id` (async).

**Data classification:**

Tier | Examples | Retention

Public | Marketing, invite metadata | N/A

Internal | Non-monitored chat, Task/Gantt, Activity Log | 🔴 FGR-012

Confidential | Billing, integration tokens, AuditLog, 🆕 voucher records | 🔴 FGR-012

Sensitive | Employee ID/category, monitored 1:1 content | 🔴 FGR-012

Highly Sensitive | AI prompts/responses containing any of the above | 🔴 FGR-012

**AI-derived data takes the maximum tier of every source consulted**, propagated automatically and never manually downgraded.

### 3.5 Deletion and restoration 🔁

Three states:

- **NOT VISIBLE** (soft-deleted): `deleted_at` set. Because search is now the Postgres row, **search visibility ends in the same transaction**. Cloud Storage stops issuing signed URLs. Redis entries are invalidated. Event and audit rows are untouched, permanently.
- **NOT RETRIEVABLE** (`PENDING_PURGE`, past 72 h): gone from every serving path.
- **PHYSICALLY DELETED:** Postgres row hard-deleted or anonymized per entity type, Cloud Storage object removed. Audit history is exempt by design.

**Restoration is a two-store saga** (was three): `RESTORE_REQUESTED → RESTORING_POSTGRES → RESTORING_STORAGE → RESTORE_COMPLETE | RESTORE_FAILED_PARTIAL`. Search reappears with the Postgres row. **Invariant:** a Project is never shown as Restored while any dependent store reports non-restored. A partial failure stays visibly `RESTORE_FAILED_PARTIAL` and retries.

Deleted users' authored content stays attached via immutable FK. The `User` row becomes an anonymized tombstone after its restore window, rendered as "Deleted User" (ED-021). 🔴 Whether this satisfies formal erasure rights per jurisdiction is a Legal question (FGR-018).

### 3.6 Billing and entitlements

 | FREE | PRO | TEAM | ENTERPRISE

Price | ₹0 | ₹299/mo | ₹699/mo | Custom

Workspaces/User | 1 | 5 | Unlimited | Unlimited

Projects/Workspace | 2 | 10 | 50 | Unlimited

Members/Workspace | 5 | 25 | 100 | Custom

Storage | 1.5 GB | 10 GB | 50 GB | Custom

AI Credits/mo | 200 | 2,000 | 10,000 | Custom

AI Autonomous Actions | None | Scheduled risk only | Full† | Full†

Reports/mo | 3 | 25 | Unlimited | Unlimited

Integrations | 1 | 3 | Unlimited | Unlimited

Support | Community | Email, 48 h | Priority, 24 h | Dedicated

Analytics / ML | 🔴 unclassified (FGR-008/009) |  |  |

† "Full" means the §5.3 plan-gate (plan ≥ PRO) is satisfied. It creates no new risk tier and grants nothing `DESTRUCTIVE_ACTION`-class (ED-037).

**States:** `FREE → TRIAL → ACTIVE → PAST_DUE → GRACE_PERIOD (3 d) → SUSPENDED (30 d read-only) → EXPIRED (30 d purge window)`.

**Downgrade (ADR-017):** over-limit data is never deleted. Excess entities become `ARCHIVED_READ_ONLY`. Projects rank `created_at ASC`, ties by `id`: **oldest stay ACTIVE** (ED-042).
Every Subscription transition writes an AuditLog entry, including automated ones (`system:billing-worker`, never a null actor). Webhooks are idempotent on `provider_event_id`. Invoice states: `DRAFT → OPEN → PAID | UNCOLLECTIBLE | VOID`. Refund: 7 days on first payment (ADR-018).
🔴 Coupon numerics (FGR-015) and chargeback policy (FGR-016) remain Finance decisions. Proposed guardrails: max 50% discount, 90-day expiry ceiling, 1,000 platform-wide redemptions.

### 3.7 Vouchers: free subscriptions issued by the platform 🆕

A **Voucher** grants a user a full subscription tier at no charge for a fixed duration. It is a separate concept from a **Coupon** (a discount on a paid plan) and does not use the coupon guardrails.

**Who:** only `SUPER_ADMIN` issues or revokes vouchers (✅ your decision). Any authenticated user may redeem a valid code.

**Entities**

`Voucher`

Field | Type / rule

`id` | UUID

`code_hash` | SHA-256 of the code. **The raw code is shown once at issue and never stored or logged**

`code_prefix` | First 4 characters, for admin lookup only

`tier` | `PRO | TEAM | ENTERPRISE`

`entitlement_overrides` | JSONB, required when `tier = ENTERPRISE` (its limits are "Custom"), otherwise null

`duration_days` | int, `CHECK (duration_days BETWEEN 1 AND 730)`. ✅ duration is a voucher control. 🟡 730 is a proposed ceiling

`redeem_by` | timestamp. 🟡 default issue + 30 days. A code cannot stay redeemable forever

`max_redemptions` | int, default **1**. 🟡 Not in your selections. A shareable code that grants a paid tier is an abuse risk, so the default is single-use, overridable per voucher

`redemption_count` | int, atomic increment (§2.8)

`status` | `ISSUED | EXHAUSTED | REVOKED | EXPIRED`

`reason` | text, required, ≤500 chars

`issued_by`, `issued_at` | `actor_id` of the SUPER_ADMIN

`revoked_by`, `revoked_at`, `revoke_reason` | nullable

`VoucherRedemption`: `id, voucher_id, user_id, subscription_id, redeemed_at`, `UNIQUE(voucher_id, user_id)`.
`Subscription` gains `source ∈ {PAID, VOUCHER}` and nullable `voucher_id`. A voucher subscription has `current_period_end = redeemed_at + duration_days`, **no payment method, no Invoice rows, and no refund window** (ADR-018 does not apply).

**Redemption** (`POST /billing/vouchers/redeem`, body `{code}`):

```
UPDATE voucher
   SET redemption_count = redemption_count + 1
 WHERE code_hash = :h AND status = 'ISSUED'
   AND redemption_count < max_redemptions AND redeem_by > now()
RETURNING *;
```

One transaction creates the redemption row, the Subscription and the outbox events. Last redemption flips status to `EXHAUSTED`. Failure of any kind (unknown, expired, revoked, exhausted) returns one generic `422 VOUCHER_INVALID`, so a caller cannot tell which. Rate limits: 5/min/user and 10/min/IP on redeem, with an alert on repeated failures.

**Interaction rules** 🟡 (proposed, confirm)

Situation | Behavior

User has an active **paid** subscription | Redeem rejected, `409 CONFLICT` (`VOUCHER_NOT_APPLICABLE`)

User has an active voucher subscription of the same or higher tier | Rejected, `409`

User has an active voucher subscription of a lower tier | Higher tier replaces it, remaining time discarded

User starts a paid plan while on a voucher | Voucher subscription ends when the paid plan becomes `ACTIVE`, no credit carried

**Expiry:** the billing worker (`system:billing-worker`) moves the subscription to `FREE` at `current_period_end` and applies **ADR-017 archival**: nothing is deleted, excess entities become `ARCHIVED_READ_ONLY`. The user is notified 7 days before and at expiry (in-app + email, bypassing preferences like other billing-state changes).

**Revocation** (`POST /admin/vouchers/{id}/revoke`, body `{reason, terminate_active: bool}`): blocks all further redemption. With `terminate_active = true`, active voucher subscriptions end immediately through the same ADR-017 path. Default is `false`.

**Admin API** (all `SUPER_ADMIN`, platform scope): `POST /admin/vouchers` (single or batch up to 100, `Idempotency-Key` required), `GET /admin/vouchers`, `GET /admin/vouchers/{id}` (includes redemptions), `POST /admin/vouchers/{id}/revoke`. **Issue and revoke require step-up OTP** (`428 OTP_REQUIRED`), consistent with every other sensitive action.

**Audit (permanent):** `VOUCHER_ISSUED`, `VOUCHER_REDEEMED`, `VOUCHER_REDEMPTION_REJECTED` (no raw code), `VOUCHER_REVOKED`, `VOUCHER_SUBSCRIPTION_EXPIRED`. Issuance above a configurable daily threshold per admin (default 50) alerts Slack.

**Reporting:** voucher subscriptions are excluded from revenue metrics (MRR, ARPU) and reported separately.
🔴 **Finance:** vouchers consume real AI model cost with no revenue. Until the AI credit-cost table exists (FGR-014), no cost ceiling can be enforced per voucher. Recommended: a platform-level monthly voucher cost budget with an alert.

---

## 4 · Allocra Intelligence & AI Agents

In product these are always "Allocra Intelligence" or "Allocra Teammate" (autonomous). Never "Gemini" or "AI" in user-facing text.

### 4.1 AI provider abstraction 🔁 (replaces ADR-013)

Code never names a model ID. It names a **logical model**, and `ai_models.yaml` (versioned, config-reviewed) maps each to a concrete Vertex AI model.

Logical model | Used for | Primary | Secondary (fallback) | Dev

`chat-fast` | Realtime chat, Q&A | Gemini Flash-class on Vertex, regional endpoint `asia-south1` | Next Gemini tier down (Flash-Lite-class), or the global endpoint | canned responses

`analysis-deep` | Schedule analysis, report narrative | Gemini Pro-class | `chat-fast` primary | mock

`embed` | Embeddings | `gemini-embedding-001` | none in v5 | deterministic fake vectors

`speech` | Voice transcription | Gemini native audio | Cloud Speech-to-Text | mock

**Rules**

- **Retirement guard:** a weekly CI job reads Vertex model lifecycle data and fails the build if any configured model retires within 90 days. This is the direct fix for v4.4 pointing at retired models.
- **Fallback trigger** 🔁: no first token within **2 s**, or a 5xx twice consecutively → secondary for that request only. (v4.4 waited 5 s for a full timeout, which is far outside the new latency budget in §8.) Both fail → `AI_UNAVAILABLE` (503).
- Every `AIActionLog` stores `model_version` and `prompt_version`.
- **Latency levers:** query-embedding cache in Redis (normalized-query hash, 1 h TTL); prompt-prefix caching where Vertex supports it; warm HTTP/2 connections to Vertex; stream from the first token; retrieval budget capped at 120 ms.
- **Region caveat** 🔴: as of this edition Vertex lists a Flash-class model for Mumbai, but a Pro-class model's Mumbai availability was not confirmed. If `analysis-deep` must use a global endpoint, processing may leave India. Legal/Product must say whether in-India processing is required for deep analysis.
- **Single-vendor risk:** primary and fallback are both Google. Vertex Model Garden also hosts partner models, and the abstraction accepts any provider adapter. 🟡 Decide whether a cross-vendor fallback ships in v5. The abstraction supports it without changes elsewhere.

### 4.2 Canonical tool contracts (11 tools, complete catalogue)

Tool | Risk class | Permission | Approval | Timeout | Idempotency | Audit event

`run_allocation` | HIGH_IMPACT_WRITE | `allocation.run` | per §5.3 | 5 s | `run_id` | `ALLOCATION_RUN_INITIATED`

`send_message` | LOW_RISK_WRITE | implicit membership | none | 2 s | `client_message_id` | `AI_MESSAGE_SENT`

`move_gantt_task` | HIGH_IMPACT_WRITE | `gantt.reschedule` | explicit confirm | 5 s | `task_id` + `version` | `AI_GANTT_RESCHEDULE_PROPOSED`

`search_knowledgebase` | READ_ONLY | implicit membership | none | 3 s | n/a | none

`create_workspace` | LOW_RISK_WRITE | none (bootstrap) | conversational, OnboardingSession-scoped only | 3 s | `client_action_id` | `WORKSPACE_CREATED`

`create_project` | LOW_RISK_WRITE | `project.create` | conversational (onboarding) / none | 3 s | `client_action_id` | `PROJECT_CREATED`

`create_task` | LOW_RISK_WRITE | `task.create` | conversational (onboarding) / none | 2 s | `client_action_id` | `TASK_CREATED`

`analyze_gantt` | READ_ONLY | implicit membership | none | 5 s | n/a | none

`query_github_signals` | READ_ONLY | implicit membership | none | 3 s | n/a | none

`generate_report` | LOW_RISK_WRITE (enqueues job) | `report.request` | none | 3 s to enqueue | `Idempotency-Key` | `REPORT_GENERATION_REQUESTED`

`compute_report_metrics` | READ_ONLY | internal, not model-callable | none | n/a | n/a | none. **Deterministic aggregation only, never model-generated numbers** (ED-035)

JSON schemas for all 11 live in Contract Pack Part C (single authoritative copy).

**Rules carried forward**

- **`ai.execute_destructive`** is a reserved risk-class ceiling with **no exercising tool in v5**. Deletion of any kind stays strictly human-initiated with OTP (ED-027).
- **Bootstrap scoping (ED-036):** `create_workspace/project/task` in conversational mode are valid only while the user has an `OnboardingSession.status = IN_PROGRESS`. After `COMPLETED` or `ABANDONED` they revert to ordinary RBAC. 🟡 `OnboardingSession` has only 4 fields sketched (`user_id, status ∈ {IN_PROGRESS, COMPLETED, ABANDONED}, started_at, completed_at`); types, defaults and indexes are open (FGR-003).
- **Uniform error model:** malformed input → `TOOL_INPUT_INVALID`, never coerced. Permission denied fails exactly like the REST call (`403`, generic), and the AI says "I don't have permission to do that", never success and never an invented excuse. Timeout → retry once, then `TOOL_TIMEOUT` surfaced, never a claimed success.
- Canonical names only: no capability below references an informal tool.

### 4.3 Allocra Teammate: capability contracts

1. **Allocation Execution.** Trigger `POST /projects/{id}/allocate` or schedule. Tool `run_allocation`. Permission `allocation.run`. Output `AllocationRun` + chat summary. Per-task `NO_ELIGIBLE_CANDIDATES`; the run still completes `PARTIAL`.
2. **Risk Monitoring.** Trigger 30-min scheduler. Tools `search_knowledgebase`, `send_message`. **System principal** (platform duty, not exercised on a human's behalf). Risk state persists even if the alert message fails; delivery retries once, then is logged, never silently dropped.
3. **Report Generation.** Trigger `POST /projects/{id}/reports`, on demand only. Tools `search_knowledgebase`, `compute_report_metrics`. Permission `report.request`. Output PDF. A job past its budget is force-transitioned to `FAILED` by a watchdog. 🔴 Whether scheduled/recurring reports are in scope is undecided (GAP-000).
4. **Knowledgebase Q&A.** Trigger `POST /ai/chat`. Tool `search_knowledgebase` only, READ_ONLY end to end. Context filtered by `KnowledgeAccessPolicy` before retrieval. Streamed answer with citations, and every citation re-runs the same permission check. Below the confidence threshold: "I don't have data on that", never a guess.
5. **Schedule Analysis.** Trigger `POST /ai/analyze-gantt`. Tools `analyze_gantt`, `search_knowledgebase`. Implicit membership (view-level). Any proposed reschedule goes through `move_gantt_task`'s approval gate.
6. **Onboarding Guidance.** Trigger first login with no Workspace, opens an `OnboardingSession`. Tools `create_workspace/project/task`. Turn-by-turn conversational confirmation. The user can drop to a manual form at any time. Each creation gets the same audit event a human creation would, with `agent_identity` set. The actor is the user.
7. **GitHub Synthesis.** Trigger manual or weekly. Tools `query_github_signals`, `send_message`. If GitHub data is stale (§7.1), the summary says so.

### 4.4 Knowledge access and retrieval authorization 🔁

**Permission filtering happens before retrieval, never after,** on every path: direct search, AI Q&A, citation click-through, report generation, analytics-derived AI context, support access and exports. An export never contains more than the requesting user's own visibility, even when the job runs under a system identity (ED-031).

**Implementation in v5:** the filter is part of the same SQL statement as the vector and full-text query. RLS enforces `workspace_id`, and an `acl` predicate (project membership plus `KnowledgeAccessPolicy`) is applied inside the query before ranking. There is no separate search service whose filter could be forgotten.

`KnowledgeAccessPolicy` (`ai_can_access_revision_history`, `ai_can_access_deleted_knowledge`) defaults to **false** on both flags (ED-017). Confidence threshold is a fixed platform constant, not workspace-configurable. Citations are on by default (ED-015, ED-016).

### 4.5 AI data handling

AI-derived data takes the maximum classification of its sources (§3.4). Full prompts and responses are never written to application logs. `AIActionLog` stores model and prompt versions and hashes, with content retained only per the Highly Sensitive tier once retention is decided (FGR-012).

### 4.6 Extension points (not specified in v4.4, not specified here) 🔴

The v4.4 header names two CTO inputs with no body content. The architecture leaves room for them. Product must supply the requirements.

- **Bring Your Own API Key:** the provider adapter (§4.1) takes credentials per workspace. Keys would live in Secret Manager under `ws/{workspace_id}/…`, never in Postgres. Open: which providers, who pays for credits, what happens to `AI Credits` metering, and whether the 2 s fallback rule applies to a customer's own key.
- **Visual Knowledge Ingestion:** the ingestion pipeline gets one more stage before chunking, extracting text and structure from images and scanned documents using a multimodal model. Open: supported file types, size limits, whether extracted text inherits the file's classification tier (it must, per §3.4), and cost per page.

---

## 5 · Allocation Engine (deterministic spec, unchanged)

### 5.1 Two-phase execution (ADR-012)

**Phase 1, eligibility.** Excluded outright: archived, removed, `status = ON_LEAVE`, `available_hours IS NULL`. **Not excluded:** Bench members, overloaded members (scored 0 on workload, flagged, not hidden), members on multiple projects. Skill filter: `required_level ≥ 2` with no skill entry → excluded. `required_level = 1` → missing skill defaults to level 1.
A Task with `estimated_hours IS NULL` is excluded from the candidate pool with `failure_reason = TASK_NOT_ESTIMATED` (ED-009). `Task.required_level` is `NOT NULL DEFAULT 1 CHECK (BETWEEN 1 AND 5)` (ED-008).

**GitHub staleness (ED-010, ED-026):** data is stale if `last_synced_at` is older than 26 h. Stale forces `github_modifier = 0` and sets `IntegrationConnection.status = ERROR`. A sync in progress never blocks scoring: the engine uses the last completed sync.

**Phase 2, score and rank** the remaining candidates, then apply tie-breaks.

### 5.2 Scoring formula (ADR-011)

```
skill_pts = 40 * min(member_skill_level / required_level, 1.0)

remaining_pct = (avail_hours_per_week - committed_hours_this_week) / avail_hours_per_week
if remaining_pct > 0.40:                    workload_pts = 25
elif 0.20 <= remaining_pct <= 0.40:         workload_pts = 15
elif 0 <= remaining_pct < 0.20:             workload_pts = 5
else:                                       workload_pts = 0   # overloaded: scored, flagged

availability_pts = 20 * min(avail_hours_remaining_this_week / task.estimated_hours, 1.0)

github_modifier = -5 per open blocking PR (cap 2 PRs => floor -10)
                  +5 if >=1 merged PR in 7 days AND zero blocking PRs
                  0  if GitHub disconnected OR stale (ED-010)

ml_adjustment = bounded [-10, +10], additive, advisory only (0 if unavailable or <90d history)

base        = skill_pts + workload_pts + availability_pts + github_modifier + ml_adjustment
final_score = min(base * (1.1 if task.priority == HIGH else 1.0), 100)
```

**Tie-break, in order:** lower projected workload → higher skill match → higher availability → lower active-task count → deterministic `member_id` order.

### 5.3 Conflict resolution and approvals

- Concurrent runs on one project: Redis lock, the second run queues.
- Manual assignment always wins over an AI proposal (marked `SUPERSEDED`).
- A run completes against a **frozen snapshot** taken at start. Implementation: the snapshot is read inside one `REPEATABLE READ, READ ONLY` Postgres transaction. Mid-run changes apply to the next run only.
- **Self-approval is allowed** (ED-012). The approval event visibly records `approved_by == requested_by`.
- **AI auto-allocation without human approval** only when plan ≥ PRO, trigger ∈ `{SCHEDULED, AI_REBALANCE}`, all resulting risk levels ≤ MEDIUM, and no HIGH-priority task is reassigned away from its current holder.
- Approvals expire in 24 h. Unactioned proposals are discarded, never auto-executed.

### 5.4 Risk engine

`risk_score = skill_risk(0–40) + overload_risk(0–30, load > 85%) + availability_risk(0–30) + github_risk_bonus(0–10) − skill_recency_bonus(0–10)`, clamped to `[0, 100]`. Levels: LOW < 30, MEDIUM 30–60, HIGH > 60. Recalculated every 30 min. One alert per breach, suppressed 4 h after dismissal.

### 5.5 Reproducibility (ED-025)

Every `AllocationRun` stores `algorithm_version`, `config_version`, `ml_model_version`. Every `Allocation` stores `score_breakdown` for the top 3 candidates per task **and** `candidate_snapshot JSONB` (member, task, availability and GitHub-signal state for every scored candidate). **The record is reconstructable from the `Allocation` + `AllocationRun` set for a `run_id`.** Retention is permanent, exempt from the 2-year raw-event purge.

### 5.6 Execution notes for performance 🆕

- Scoring is vectorized with `numpy` across the candidate × task matrix. The tie-break order is applied with a stable lexicographic sort, so results stay deterministic and identical to the scalar reference implementation. The scalar version is kept as the golden-test oracle.
- Up to **5,000 candidate × task pairs** runs synchronously. Above that, the API returns `202` with `run_id` and a worker runs it.
- All reads for a run are batched into at most 6 queries. No per-candidate queries.

---

## 6 · Omnichannel Communication & Collaboration

### 6.1 Chat / WebSocket protocol (ADR-015)

Entities: `Channel`, `ChannelMember`, `Thread` (single-level, root message only), `Message`, `MessageReaction`, `MessageAttachment`, `MessageReadState`, `MessageDelivery`, `MessageRevision`.

- **Ordering:** server-assigned monotonic `sequence_number` per channel, allocated in the message-insert transaction by incrementing `channel.last_seq`. The row lock serializes writes per channel, which is fine at ≤100 members.
- **Editing:** 15-minute window, `MessageRevision` stored, visible to the sender and to Owner/Admin under monitoring policy only. **Deletion:** soft only, tombstoned. Threads: no nesting in v5.
- 🔴 **Six of these entities have no column-level schema anywhere** (`Channel`, `ChannelMember`, `Thread`, `MessageReadState`, `MessageDelivery`, `MessageRevision`). Only `Message` has one. This blocks Chat migrations only (FGR-002).

**Connection lifecycle:** `Connect` (token in handshake, never a query string) → `Subscribe` (per channel, membership re-checked on every subscribe) → event stream → heartbeat → `Disconnect`.

**Running on Cloud Run** 🔁

- Request timeout set to 60 minutes. The client **must** reconnect on any close, with exponential backoff and jitter.
- Session affinity is on but only best-effort, so correctness never depends on landing on the same instance.
- **Cross-instance fan-out through Memorystore Redis Pub/Sub:** the instance that receives a message commits it to Postgres, then publishes to channel `ws:{workspace_id}:ch:{channel_id}`. Every `realtime` instance with a subscriber for that channel pushes to its sockets.
- Do not enable HTTP/2 end-to-end between the load balancer and `realtime`.
- Heartbeat: ping every 15 s, drop after 2 missed (≤30 s worst-case for a dead peer). This is separate from revocation latency in §6.4.

**Reconnect:** client sends `last_received_sequence_number`. The server replays from the `message` table, capped at 24 h. Beyond that the client does a full REST refetch. Consumers dedupe on `event_id`.

### 6.2 Monitoring and transparency

Owner/Admin get read-only visibility into 1:1s per `WorkspaceMonitoringPolicy`. The UI must show `MONITORED` or `UNMONITORED`. Every read is logged. **`Workspace.monitoring_mode` has no default**: `POST /workspaces` without it returns `422 VALIDATION_ERROR` (ED-011). 🔴 The pre-selected value in the signup wizard and whether a policy change is retroactive remain Product/Legal decisions (FGR-011).

### 6.3 Offline sync (ED-032)

Cached: last 50 messages per channel plus the current dashboard snapshot, retained 24 h locally. Queued messages carry a client `local_id`, mapped to `server_id` on sync. **Chat messages are the only offline write in v5.** Gantt and Task edits are disabled offline. Queued messages deliver strictly in order. The only failure is `CHANNEL_NOT_FOUND`, returned visibly. Authorization is re-validated at sync time.

### 6.4 Realtime authorization and revocation 🔁

- REST: every request re-checks current state, so revocation is immediate.
- **WebSocket: revocation is now push-based.** When a membership, role or support grant is revoked, the API publishes a `revoke` message on a Redis channel keyed by user or channel. Every `realtime` instance closes the matching subscriptions on receipt. **Target ≤10 s (typically <1 s).** The heartbeat acts as the fallback if the Redis message is lost. v4.4 allowed up to 30 s.
- Subscribe-time membership re-check is unchanged.

### 6.5 Interactive Gantt

Dependency types `FS/SS/FF/SF`. Circular dependencies rejected at validation. Negative lag allowed for `FS` only, capped at −50% of predecessor duration. Auto-propagation by BFS, depth-capped at 500, suspendable per dependency (`auto_propagate = false`). Manual override past a dependency is a **soft constraint**: allowed, flagged, logged as `CONSTRAINT_OVERRIDDEN`. Critical path: standard CPM, recomputed server-side on every `gantt.updated`. **Timezone (ADR-016):** one canonical `Workspace.timezone`, never per viewer. Holiday calendar: Workspace default with Project override. Concurrency: optimistic `version` for single edits, Redis advisory lock for bulk reschedule (5 s max hold).
**Performance note:** CPM recompute runs on the in-memory graph for the project (≤500 tasks) loaded once per request, not per edge.

### 6.6 Automated reporting engine

Templates: Team Health, Sprint Allocation, Project Performance. Provenance retained on every report: `source_range_start/end`, `knowledge_revision_cutoff`, `algorithm_version`, `ai_model_version`, `prompt_version`. Generation: background job on `worker`, output PDF to Cloud Storage with a signed URL. A watchdog force-transitions a job to `FAILED` at 8 s rather than leaving it `GENERATING`. Report metrics are computed from the read replica (staleness ≤5 s).
🔴 **Report contents, layout and filename convention are a Product/Design decision** (FGR-007). Engineering should not invent them. 🟡 `Report.expires_at = 90 days` was a lifecycle convenience set before the retention framework existed and needs reconciliation (FGR-013); implement it as a Cloud Storage lifecycle rule so changing it is a config change.

---

## 7 · Integrations, Machine Learning & Analytics

### 7.1 Integrations ownership and scoping (ADR-014, unchanged)

 | GitHub | Google Workspace | Microsoft 365

Ownership | **Workspace** (GitHub App install) | **User** (OAuth) | **User** (OAuth)

Connect / disconnect | Workspace Owner/Admin only | Connecting user, or Admin force-disconnect | same

Scope | Explicit repo selection, never full-org | User-selected files via picker | Synced signals

Storage | PR/issue metadata and commit stats only, never full diffs or comment bodies | Extracted signal only | same

Sync | Webhook real-time + nightly reconciliation | Calendar 15 min, Gmail 30 min | same

Membership change | n/a | Auto-revoked on workspace removal | same

Moving off Azure does **not** affect the Microsoft 365 integration. That is a customer-facing integration, independent of where Allocra is hosted. OAuth tokens are stored in Secret Manager.
**Deleted-upstream repo:** cached history is retained, `status → ERROR`, Admin notified, data marked stale and read-only (ED-018). Unmapped GitHub events (no `#task-id` match) are kept 30 days then discarded (ED-019). Webhooks are verified with HMAC-SHA256.

### 7.2 Machine learning 🔴

Candidate models: Delivery Predictor, Burnout Predictor, Skill Decay. **Which, if any, ship is unresolved** (FGR-009, a sub-question of scope FGR-010). The allocation engine already treats `ml_adjustment` as bounded and advisory, so it ships correctly with zero ML.

### 7.3 Analytics 🔴

Metric semantics are not defined. "Allocation Quality Index" and the rest are labels without formulas, and two engineers would build two different dashboards (FGR-008). Scaffolding is ready: pre-aggregated reads from the replica, refresh cadence per metric, Redis cache with event-driven invalidation, null-handling pattern. 🆕 Voucher subscriptions are excluded from revenue metrics (§3.7).

---

## 8 · Performance, Reliability & Operations 🔁

### 8.1 Performance taxonomy (ED-047, retained)

**Interactive Synchronous** (blocks the UI, must meet its SLO) · **Streaming** (first visible output has a budget, completion runs longer) · **Background** (fast ack, real execution has its own budget) · **Scheduled** (no interactive promise).

**"First token" means** the first chunk of real model- or template-generated, user-meaningful text rendered in the chat UI. Not a heartbeat, typing indicator, "searching…" marker or tool-in-progress event. **Retrieval cannot run in parallel with generation:** a grounded answer needs the retrieved context before the model call starts. That is why grounded and ungrounded turns have separate targets.

### 8.2 SLO table

Server-side stages are measured at the load balancer. Client-visible stages are measured by synthetic probes from Indian metros on a ≤40 ms RTT profile. **All v5.0 numbers are design targets until the perf tier confirms them.** The two AI first-token rows depend on Vertex time-to-first-token, which Allocra does not control, so they are not contractual until spike S-1 (§11.4) has measured them.

Requirement | Class | Start → stop | v4.4 | **v5.0** | Main levers

Page navigation | Interactive | route change → first meaningful paint | P95 <150 ms | **P95 <100 ms** | Route prefetch, stale-while-revalidate, CDN for assets

API, uncached | Interactive | request accepted → response sent | P95 <500 ms | **P95 <250 ms** | §8.3 items 1–6

API, read-through cached 🆕 | Interactive | same | n/a | **P95 <80 ms** | Redis read-through, event-driven invalidation

AI first token, no retrieval | Streaming | `POST /ai/chat` accepted → first visible chunk | P50 300 / P95 550 ms | **P50 300 / P95 500 ms** | Minimal reasoning budget on `chat-fast`, warm Vertex connection, prompt-prefix caching

AI first token, retrieval-grounded | Streaming | same | P50 400 / P95 700 ms | **P50 400 / P95 650 ms** | Query-embedding cache, in-database hybrid retrieval ≤120 ms, no cross-service hop

AI full completion | Streaming | first token → stream closes | P95 <6 s | **P95 <5 s** (answers ≤400 tokens) | Same

Allocation, ≤5,000 pairs | Interactive | accepted → `AllocationRun` persisted | P95 <800 ms | **P95 <400 ms** | Vectorized scoring, ≤6 batched queries (§5.6)

Allocation, >5,000 pairs | Background | accepted → `202` + `run_id` | P95 <200 ms | **P95 <120 ms** | Ack only

Chat: sender → server ack | Interactive (WS) | frame sent → ACK | P95 <150 ms | **P95 <100 ms** | In-region instances, single-row sequence update

Chat: server → remote render | Streaming-like | server receives → recipient renders | P95 <400 ms | **P95 <300 ms** | Redis Pub/Sub fan-out

Reaction propagation | Streaming-like | received → remote renders | P95 <300 ms | **P95 <250 ms** | Same

Read-state propagation | Streaming-like | event → remote renders | P95 <500 ms (flush ≤2 s) | **P95 <400 ms (flush ≤1 s)** | Coalescing

Gantt: action → ack | Interactive | PATCH accepted → ack | P95 <200 ms | **P95 <150 ms** | Optimistic lock, in-memory graph

Gantt: action → remote render | Streaming-like | processed → remote renders | P95 <600 ms | **P95 <400 ms** | Pub/Sub fan-out

Risk alert: detected → persisted | Interactive (internal) | scheduler fires → fields written | P95 <200 ms | **P95 <150 ms** | Batched reads

Risk alert: persisted → visible | Background | persisted → notification renders | P95 <2 s | **P95 <1 s** | Push over WS

AI approval: proposed → visible | Streaming-like | event → card renders | P95 <500 ms | **P95 <300 ms** | Same

Knowledgebase search | Interactive | accepted → results | P95 <400 ms | **P95 <250 ms** | Hybrid SQL §2.3

Chat / global search | Interactive | accepted → results | P95 <500 ms | **P95 <300 ms** | GIN indexes

Analytics dashboard read | Interactive | accepted → cached result | P95 <300 ms | **P95 <150 ms** | Pre-aggregated, replica

Authorization revocation | Security | committed → effective | REST immediate, WS ≤30 s | **REST immediate, WS ≤10 s** | Push revocation §6.4

Report generation | Background | accepted → PDF stored | hard <8 s | **P95 <5 s, watchdog 8 s** | Replica metrics, async render

Workloads and cache states are unchanged from v4.4: warm connection pool and cold query cache for "uncached" rows, ≤100-member workspace, ≤500-task Gantt, ≤10k chunks per project for grounded AI.

### 8.3 Design levers (what makes the targets reachable)

1. Cloud Run `min-instances` ≥2 in prod and startup CPU boost: no cold starts on the request path.
2. Connection pooling sized per instance (§2.3). Pool wait is a monitored metric.
3. Indexes lead with `workspace_id`. Covering indexes on hot reads. Keyset pagination only, no `OFFSET`.
4. **Query-count budgets per endpoint enforced in CI** (fails the build on N+1).
5. Redis read-through cache, invalidated by outbox events so cache and truth cannot drift for long.
6. `orjson`, Brotli/gzip, HTTP/2 to the edge.
7. Read replica for analytics and reports.
8. WebSocket message coalescing and batched read receipts.
9. Query-embedding cache and prompt-prefix caching (§4.1).
10. Pre-computed analytics aggregates on the cadence defined in §7.3.

### 8.4 Disaster recovery 🔁 (proposed, needs sign-off 🟡 FGR-017)

Store | Failure | RPO | RTO | Mechanism

Cloud SQL (Postgres) | Zone | **0** | **≤5 min** | Regional HA, automatic failover

 | Region | **≤1 min** | **≤1 h** | Cross-region replica in `asia-south2`, promoted by runbook

 | Data corruption / mistake | to the chosen second | hours | PITR. 🟡 window ≥7 days

Memorystore Redis | Zone | rebuildable | ≤10 min | Standard tier HA. Nothing in Redis is a system of record

Cloud Storage | Region | **≤15 min** | ≤1 h | Dual-region with turbo replication across the two India regions. **Verify this pairing is available before committing**. Object versioning on

Pub/Sub | Any | **0** | ≤15 min | The outbox in Postgres is the source. Unpublished rows are republished

Cloud Run | Region | n/a | ≤1 h | Stateless. Redeploy from Terraform in the DR region

Restore drills every quarter. **Cost note:** HA plus a cross-region replica roughly doubles database spend. That is the price of the tighter RPO/RTO and needs a deliberate Product/Engineering sign-off.

### 8.5 Observability and alerting

RED metrics: `allocation_run_duration_ms`, `ai_first_token_latency_ms`, `websocket_active_connections`, `entitlement_denials_count`. 🆕 Added: `pg_pool_wait_ms`, `ws_reconnect_rate`, `redis_pubsub_lag_ms`, `outbox_lag_seconds`, `dlq_depth`, `vector_recall_probe`, `voucher_redemption_failures`.

Alert | Threshold | Route

Error rate | >2% / 5 min | PagerDuty

API P99 | >1.0 s / 5 min 🔁 (was 1.5 s) | PagerDuty

Outbox lag 🆕 | >30 s | PagerDuty

DLQ depth 🆕 | >0 for 10 min | Slack

AI fallback | >10 / hour | Slack

Voucher issuance 🆕 | >50 / admin / day (configurable) | Slack

### 8.6 CI performance gate 🔁

Gates on **P95**. P99 is tracked and alerted, not merge-blocking. Minimum 200 requests per endpoint per run. Dedicated perf tier sized like staging. 3-minute warm-up before measurement. **Fails if new P95 exceeds last-known-good `main` by more than 10%** (was 15%), **or** exceeds the absolute budget by more than 10% on two consecutive runs. Per-endpoint query-count budgets (§8.3) are part of the same gate.

### 8.7 Scale assumptions for performance testing 🟡 (provisional, not a forecast)

50 members/workspace · 10 active projects/workspace · 200 tasks/project · 500 concurrent WebSocket connections at launch · 50-candidate allocation runs typical · 10k indexed chunks/workspace typical, 100k ceiling. If real launch scale differs meaningfully, that is an infrastructure-sizing conversation, not an assumption to inherit.

---

## 9 · Testing, QA & Acceptance

### 9.1 Acceptance tests

19 canonical flows from v4.4 (Signup through Support Access), each Given/When/Then, plus 🆕 flow 20: **Voucher**. Corrections from v4.4 stand:

- **Allocation:** reconstructable from the `Allocation` + `AllocationRun` set for that `run_id`.
- **Billing downgrade:** over-limit Projects ordered `created_at ASC`, ties by `id`, oldest stay active.
- **Restoration:** never shown as `RESTORED` until Postgres and Cloud Storage both report restored. 🔁 Two stores, not three.
- **Invitation:** concurrent joins near `max_uses` resolve through the atomic conditional update.
- **Messaging:** "delivered" is bound to the SLOs in §8.2.

**Flow 20, Voucher**

- *Given* a SUPER_ADMIN with a valid step-up OTP, *when* they issue a PRO voucher for 30 days, *then* the raw code is returned once, only its hash is stored, and `VOUCHER_ISSUED` is audited.
- *Given* a FREE user, *when* they redeem the code, *then* a `source = VOUCHER` PRO subscription starts with `current_period_end = redeemed_at + 30 d`, no invoice exists, and PRO entitlements apply.
- *Given* two users redeeming a `max_redemptions = 1` code at the same instant, *then* exactly one succeeds and the other gets `422 VOUCHER_INVALID`.
- *Given* a user with an active paid subscription, *when* they redeem, *then* `409 VOUCHER_NOT_APPLICABLE`.
- *Given* an expiry date reached, *then* the subscription becomes FREE, ADR-017 archival applies, nothing is deleted, and the actor is `system:billing-worker`.
- *Given* a revoke with `terminate_active = true`, *then* active voucher subscriptions end immediately by the same path.
- *Given* a SUPPORT_ADMIN or an ordinary user, *when* they call any `/admin/vouchers` endpoint, *then* `403`.
- *Given* any log line anywhere, *then* it never contains a raw voucher code.

### 9.2 Coverage bar

- ≥80% line coverage on Core API, Allocation and AI Service business logic. Type check (`mypy --strict`) on core packages.
- Every RBAC × role combination in the access matrix has an explicit authorization test.
- All 20 acceptance flows run as the E2E suite on every merge to `main`.
- Allocation golden dataset ≥50 fixed scenarios covering every scoring branch and tie-break, **plus a parity test: vectorized and scalar implementations produce identical results** on all of them.
- AI eval set ≥100 prompts, 90% groundedness, **zero tolerance** for the AI claiming an action succeeded when RBAC blocked it.
- 🆕 **Retrieval eval set:** ≥200 labeled queries. Recall@10 ≥0.95 against exact search at 10k and 100k chunks, with RLS and partitioning on.
- 🆕 **Isolation tests:** a startup check fails deploy if any table lacks an RLS policy. A cross-tenant retrieval attempt returns zero rows.
- 🆕 **Failure injection:** crash between outbox commit and publish (no lost event); kill a `realtime` instance (clients reconnect and replay); revoke membership (socket closes ≤10 s); fail the Cloud Storage step of a restore (state stays `RESTORE_FAILED_PARTIAL`).

---

## 10 · APIs & Backend Contracts

### 10.1 Error → HTTP mapping

`AUTH_REQUIRED→401 · FORBIDDEN→403 (never reveals why) · NOT_FOUND→404 (used instead of 403 for cross-tenant probes) · VALIDATION_ERROR→422 · CONFLICT→409 · RATE_LIMITED→429 · AI_UNAVAILABLE→503 · ALLOCATION_FAILED→422 · STORAGE_QUOTA_EXCEEDED→413 · INTEGRATION_EXPIRED→409 · PAYMENT_FAILED→402 · OTP_REQUIRED→428 · OTP_INVALID→401 · DELETION_WINDOW_EXPIRED→410`
🆕 `VOUCHER_INVALID→422` (single generic message for every invalid-code reason) · `VOUCHER_NOT_APPLICABLE→409`

### 10.2 Rate limits

Every limit (IP, user, workspace, endpoint category) is evaluated independently. **Most restrictive wins.** Algorithm: sliding window, `Retry-After` = seconds until the oldest request in the breached window ages out. Implemented in Redis. Cloud Armor applies coarse IP limits at the edge before traffic reaches Cloud Run.
Tiers: `standard=300/min/user · auth=10/min/IP · ai=30/min/user · allocation=10/min/workspace · reports=5/min/workspace · file_upload=20/min/user · webhooks=1000/min/source` · 🆕 `voucher_redeem=5/min/user and 10/min/IP · admin_vouchers=30/min/admin`.

### 10.3 Notification routing (proposed defaults, overridable)

Event class | Default channels | Bypasses preference?

Security (OTP, new-device login) | in-app + email | yes

Payment failure / billing state change | in-app + email | yes

🆕 Voucher activated / expiring / expired / revoked | in-app + email | yes

Risk alert | in-app | no

Allocation completed | in-app | no

AI action proposed | in-app + email | no

Mention in chat | in-app + push | no

Support access approved/expired | in-app + email | yes

### 10.4 API contract source of truth

`openapi.yaml` is the authoritative contract and **is not yet produced** (🔴 FGR-001). It covers 19 domains: Auth, Users, Workspaces, Members, Projects, Tasks, Allocation, Gantt, Chat, Knowledge, AI, Reports, Files, Integrations, Notifications, Billing (now including vouchers), Support, Audit, Analytics. Backend work can start from this PRD's behavior directly. The file formalizes the contract for frontend/backend independence. Representative endpoints: `POST /auth/signup`, `POST /workspaces` (requires `monitoring_mode`), `DELETE /workspaces/{id}`, `POST /projects/{id}/tasks`, `POST /projects/{id}/allocate`, `PATCH /tasks/{id}/gantt`, `POST /ai/chat`, `POST /integrations/webhooks/github`, `GET /workspaces/{id}/audit-log`, 🆕 `POST /billing/vouchers/redeem`, `POST|GET /admin/vouchers`, `POST /admin/vouchers/{id}/revoke`.

---

## 11 · Decisions, Open Items & Handoff

### 11.1 Decision register (ADRs)

ID | Decision | Status

ADR-010 | Permission model: role default + project policy override + AI overlay | ✅

ADR-011 | Bounded, deterministic allocation scoring | ✅

ADR-012 | Eligibility filter before scoring | ✅

ADR-013 | ~~Gemini + Azure OpenAI~~ | ⛔ superseded by §4.1

ADR-014 | GitHub integration owned at Workspace level via GitHub App | ✅

ADR-015 | Single-level chat threads | ✅

ADR-016 | One canonical workspace timezone for Gantt | ✅

ADR-017 | Downgrade breach = archive read-only, never delete | ✅

ADR-018 | 7-day full refund on first payment | ✅

ADR-019 | Owner cannot leave without transferring ownership | ✅

ADR-020 | ~~Azure AD B2C + custom JWT~~ | ⛔ superseded by ADR-024

ADR-021 🆕 | Google Cloud, Cloud Run, `asia-south1` primary / `asia-south2` DR | ✅

ADR-022 🆕 | Three-store data architecture: Postgres (state, vectors, search, events, audit), Redis, Cloud Storage | ✅

ADR-023 🆕 | Python only, with a measured reopen trigger | ✅

ADR-024 🆕 | Identity Platform for credentials, Allocra-minted tokens for sessions | ✅

ADR-025 🆕 | Platform-issued vouchers, SUPER_ADMIN only, with 🟡 defaults in §3.7 | ✅ core, 🟡 defaults

ADR-026 🆕 | Push-based WebSocket revocation, heartbeat as fallback | ✅

The 47 subsidiary decisions ED-001–047 stand except where §0.3 supersedes them.

### 11.2 Open items

**Business and legal, not engineering's to answer**

ID | Item | Owner | Blocks

FGR-010 | V4/V5 launch scope per domain (MUST / SHOULD / DEFERRED / OUT) | Product | The only cross-cutting blocker

FGR-011 | Default `monitoring_mode`, retroactivity of policy change | Product/Legal | Workspace-creation UX, legal sign-off

FGR-012 | Retention periods per data tier | Product/Legal | Production launch and compliance

FGR-013 | Report 90-day expiry versus retention framework | Product + Eng | Not blocking

FGR-014 | AI credit cost per action. 🆕 Also needed to cap voucher cost | Finance | Billing enforcement at launch

FGR-015 | Coupon numerics | Finance | Coupon feature

FGR-016 | Chargeback policy | Finance | Not blocking

FGR-017 | DR targets in §8.4 and their cost | Product + Eng | Production infra sizing

FGR-018 | Right-to-erasure sufficiency of the tombstone mechanism | Legal | Launch in strict-erasure jurisdictions

FGR-019 | `OWNERLESS_HOLD` self-nomination | Product | Not blocking

FGR-020 | AI first-token targets in §8.2 | Product | Promise accuracy only

FGR-007 | Report contents and layout | Product/Design | Reports only

FGR-008 | Analytics metric formulas | Product + Eng | Analytics only

FGR-009 | Which ML models ship | Product | ML only

V5-01 🆕 | Voucher defaults: 730-day cap, 30-day redeem-by, single-use default, interaction rules, Support excluded | Product + Finance | Voucher launch

V5-02 🆕 | In-India processing requirement for `analysis-deep` | Legal/Product | Model region choice

V5-03 🆕 | Cross-vendor AI fallback in v5? | Product + Eng | Not blocking

V5-04 🆕 | BYOK and Visual Knowledge Ingestion requirements | Product | Those features only

**Technical work still to do**

ID | Item | Blocks

FGR-001 | `openapi.yaml` | Frontend/backend independence only

FGR-002 | Column-level schemas for 6 Chat entities | Chat migrations only

FGR-003 | `OnboardingSession` full schema | Onboarding only

FGR-004/005 | Consolidate Billing and Notification schemas | Not blocking

FGR-006 | UI engineering spec for 15 screens × 11 states | Frontend only

V5-05 🆕 | Schemas for `Voucher`, `VoucherRedemption`, `knowledge_chunk`, `audit.*` | Those modules

V5-06 🆕 | Patch supporting documents for §0.3 (replaces FGR-021/022 as the doc-hygiene item) | Nothing, PRD governs

### 11.3 Decisions we need from you (direct questions)

1. For each domain, MUST / SHOULD / DEFERRED / OUT for launch? (FGR-010)
2. Default `monitoring_mode`, and is a policy change ever retroactive? (FGR-011)
3. Retention in days for Internal / Confidential / Sensitive / Highly Sensitive? (FGR-012)
4. Does the §3.7 voucher default set work: single-use, 30-day redeem-by, 730-day cap, paid-plan conflict rule, Support excluded? (V5-01)
5. What does one AI action cost in credits, and what monthly budget should vouchers be allowed to consume? (FGR-014)
6. Do you accept the §8.4 DR targets and their roughly doubled database cost? (FGR-017)
7. Must deep-analysis AI processing stay in India? (V5-02)
8. Which ML models, if any, ship? (FGR-009)
9. What do reports contain, and what do the analytics metrics measure? (FGR-007/008)
10. What are the BYOK and visual-ingestion requirements? (V5-04)

### 11.4 De-risking spikes (each about one to three days)

- **S-1 Vertex time-to-first-token** for `chat-fast` from `asia-south1`, with and without retrieval. Settles the AI rows in §8.2 and whether Pro-class is reachable regionally.
- **S-2 pgvector recall** at 10k and 100k chunks with RLS and hash partitioning. Settles §2.3 and the reopen triggers in §2.2.
- **S-3 Cloud Run WebSocket load** at 500 connections with Redis Pub/Sub fan-out and forced instance restarts. Settles `concurrency` and §6.1.
- **S-4 Audit WORM export** with Bucket Lock. Settles the "permanent audit" claim in §2.3.

### 11.5 Artifacts engineering must produce

Artifact | Owner | Depends on

`openapi.yaml` | Engineering | nothing, start now

`db-schema-contract.md` (all entities incl. 6 Chat, voucher, chunk, audit) | Engineering | FGR-002/003/004/005, V5-05

`ai_models.yaml` | Engineering | S-1

Terraform baseline (§2.1) | Engineering | ADR-021

`ui-engineering-spec.md` | Design + Eng | existing design files

`report-specification.md` | Product/Design | nothing

`analytics-metric-contract.md` | Product → Eng | FGR-008

### 11.6 Definition of Ready and current handoff

A feature may start when requirement, design, API/DB contract, authorization, error states, analytics events, acceptance criteria and test strategy are complete. Done requires implementation, review, the full §9.2 suite, accessibility, telemetry, docs, migration, rollback and failure behavior verified.

**✅ Engineering can start now:** RBAC and four-principal model · allocation engine · risk engine · Gantt · chat protocol on Cloud Run · offline sync · AI abstraction, tool catalogue and capability contracts · integrations · billing mechanics and vouchers (core) · security and tenant isolation · data classification scheme · observability · event durability · deletion/restore · test bar · CI gate · all acceptance flows · infrastructure baseline.

**🟡 Needs a one-line sign-off:** voucher defaults, DR targets and cost, AI first-token targets, `OWNERLESS_HOLD`, monitoring retroactivity default, chargeback, coupon numerics, report expiry, hash chain on audit, cross-vendor fallback.

**🔴 Yours, not engineering's:** scope, monitoring default, retention, report content, analytics semantics, AI credit costs, ML scope, in-India AI processing, erasure sufficiency, BYOK and visual-ingestion requirements.

**🔵 Technical work remaining:** OpenAPI enumeration, six Chat entity schemas, UI engineering spec, the four spikes in §11.4.
