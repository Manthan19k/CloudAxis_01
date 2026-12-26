# CloudAxis — Implementation Master Reference

**Platform:** CloudAxis — Enterprise Infrastructure Intelligence Platform  
**Repository:** `https://github.com/Manthan19k/CloudAxis_01`  
**Current Branch:** `main`  
**Latest Confirmed Commit:** `9d909f8` (`Merge remote-tracking branch 'origin/main'`, incorporating `7069191` Phase 8 & `7508ba2` README update)  
**Latest Completed Phase:** Phase 9 — Live Infrastructure Integration & Advanced Monitoring (`IMPLEMENTED — Mock/SQLite Verified; Uncommitted Working Tree atop 9d909f8`)  
**Current Active Phase:** Phase 9 — Implementation Complete (Awaiting User Commit/Push Approval & Optional External vCenter/PostgreSQL Validation)  
**Last Verified Update:** 2026-12-06 (Phase 9 Full-Stack Implementation)

---

## 1. Project Overview & Objectives

CloudAxis is a full-stack enterprise infrastructure monitoring, inventory, and telemetry intelligence platform modeled after VMware vCenter, Datadog, and cloud management consoles. Its objectives are:

- Centralize visibility across physical hypervisor hosts, virtual machines, storage datastores, network devices, asset inventory, and operational alerts.
- Enforce enterprise authentication and Role-Based Access Control (RBAC).
- Connect to external infrastructure providers through a unified, read-only provider abstraction (starting with VMware vSphere REST and a deterministic Mock provider).
- Ingest, validate, store, and analyze time-series telemetry with deduplicated, hysteresis-protected alerting and truthful UI presentation.

---

## 2. Technology Stack

| Layer | Technologies | Verification Status |
|---|---|---|
| **Frontend** | React 19, TypeScript 5.8, Vite 8, Tailwind CSS 4, TanStack Router, TanStack Query, Radix UI, Recharts, Lucide React, Sonner | Implemented and verified |
| **Backend API** | Python 3.13, FastAPI, Pydantic v2 / `pydantic-settings`, Uvicorn, `httpx`, `websockets`, `cryptography` (Fernet), `PyJWT` / `bcrypt` | Implemented and verified |
| **ORM & Migrations** | SQLAlchemy 2 Async (`aiosqlite` for local dev, `asyncpg` normalized in `database.py` & `alembic/env.py` for PostgreSQL), Alembic (`001`–`003`) | Implemented and verified (SQLite); PostgreSQL 15+ portability fixes verified locally (**Live PostgreSQL 15+ execution pending `TEST_POSTGRES_URL`**) |
| **Testing** | Backend: `unittest` + `IsolatedAsyncioTestCase` + ASGI `AsyncClient` (`backend/run_tests.py`)<br>Frontend: Node native `--experimental-strip-types --test` (`tests/**/*.test.ts`), `tsc --noEmit`, `vite build` | Implemented and verified at Phase 9 completion (**77 passed, 1 skipped [unconfigured live PostgreSQL], 0 failures** across 78 backend tests; **48/48** frontend tests; `0` TS errors; `vite build` exit 0; historical Phase 8 baseline was 60/60 backend & 42/42 frontend) |

---

## 3. Overall Architecture & Directory Structure

```text
CloudAxis_01/
├── .env.example                          # Root / frontend env template
├── DEPLOYMENT.md                         # Production deployment & ops guide
├── docs/
│   ├── VMWARE_INTEGRATION.md             # vSphere REST adapter spec
│   ├── TELEMETRY_PIPELINE.md             # Telemetry pipeline design notes
│   └── implementation/                   # Permanent implementation tracking (this folder)
├── backend/
│   ├── alembic.ini                       # Alembic configuration
│   ├── alembic/
│   │   ├── env.py                        # Async Alembic runner (honors sqlalchemy.url override)
│   │   └── versions/
│   │       ├── 001_initial_phase7_baseline.py
│   │       ├── 002_phase8_schema_updates.py
│   │       └── 003_phase9_features.py
│   ├── run_tests.py                      # Isolated in-memory test runner + DB guard
│   ├── run_worker.py                     # CLI entrypoint for TelemetryWorker
│   ├── cloudaxis.db                      # Local SQLite dev DB (untouched at 002_phase8_updates during Phase 9; 003 verified via isolated migration suite)
│   ├── app/
│   │   ├── main.py                       # FastAPI entrypoint, CORS, logging middleware, telemetry_relay, cold-start sync, routers
│   │   ├── dependencies.py               # DI factories + RBAC dependencies
│   │   ├── core/                         # config.py, database.py, events.py, schema_migration.py, source_filter.py, security.py, exceptions.py, logging.py
│   │   ├── models/                       # 15 SQLAlchemy ORM models (+ workspace_settings, report_schedules, resource_links)
│   │   ├── schemas/                      # Pydantic v2 DTOs (camelCase aliases)
│   │   ├── repositories/                 # Async data access layer (+ SettingsRepository, ReportScheduleRepository, TopologyRepository)
│   │   ├── services/                     # Business logic + TelemetryIngestionService + SeedService + ReportService + SettingsService + TopologyService + WsTicketService
│   │   ├── api/                          # FastAPI v1 route handlers (+ ws, reports, settings, topology, /auth/ws-ticket)
│   │   ├── integrations/                 # Provider abstraction, Registry + Fernet, dynamic Mock, VMware REST + PerfManager
│   │   └── workers/                      # telemetry_worker.py daemon (lease lock, heartbeat renewal, dynamic settings, pruning)
│   └── tests/                            # Backend unit & integration test suites
├── src/
│   ├── lib/
│   │   ├── api.ts                        # Typed HTTP client & domain API wrappers
│   │   ├── auth.tsx                      # Auth context, token storage, refresh/session restore
│   │   ├── dashboard-state.ts            # Dashboard view state evaluator (loading/error/empty/stale/active)
│   │   ├── source-mode-core.ts / source-mode.tsx  # Simulation/Live/All source context & persistence
│   │   ├── permissions-core.ts / permissions.ts  # Role normalization & RBAC permission helpers
│   │   ├── telemetry.ts                  # 15-minute freshness evaluation logic
│   │   └── mock-data.ts                  # Legacy file (zero active UI imports remaining)
│   ├── components/app/
│   │   ├── shell.tsx                     # Sidebar, topbar source switcher, breadcrumbs, search, live AI drawer
│   │   ├── source-badge.tsx              # SIMULATED / LIVE / MIXED SOURCES badge
│   │   ├── data-table.tsx                # Sortable/filterable table component
│   │   └── primitives.tsx                # Card, Metric, PageHeader, StatusPill
│   ├── routeTree.gen.ts                  # Explicit TanStack Router route tree
│   └── routes/                           # Page routes (live & source-mode wired)
└── tests/                                # Frontend unit tests
```

---

## 4. Database Architecture

### Target ORM Schema (15 App Tables + `alembic_version` in `003_phase9_features`)
1. `roles` — RBAC role definitions (`admin`, `engineer`, `manager`, `viewer`)
2. `users` — User accounts (`role_id` FK -> `roles.id`, `is_active`, `is_verified`, bcrypt `hashed_password`)
3. `refresh_tokens` — Hashed refresh tokens (`user_id` FK -> `users.id`, `ondelete="CASCADE"`)
4. `physical_servers` — Hypervisor/bare-metal hosts (`server_id`, `connection_id`, `provider`, `provider_resource_id`, `last_sync_at`, `vm_count`)
5. `virtual_machines` — Guest VMs (`vm_id`, `host_id` FK -> `physical_servers.id`, `connection_id`, `provider`, `provider_resource_id`, `last_sync_at`)
6. `datastores` — Storage pools (`ds_id`, `connection_id`, `provider`, `provider_resource_id`, `last_sync_at`)
7. `network_devices` — Switches, routers, firewalls (`dev_id`, `connection_id`, `provider`, `provider_resource_id`, `last_sync_at`, throughput/latency/packet_loss)
8. `alerts` — Operational & telemetry alerts (`alert_id`, `connection_id`, `provider`, `dedup_key`, `metric_name`, `observed_value`, `threshold_value`, `resolved_at`)
9. `metric_samples` — Time-series samples (`source`, `metric`, `value`, `unit`, `recorded_at`, `connection_id`, `provider`, `resource_id`, `resource_type`, `collected_at`, `metadata_json`) with composite indexes (`ix_metric_samples_metric_recorded_at`, `ix_metric_samples_source_recorded_at`, `ix_metric_samples_res_type_res_id`, `ix_metric_samples_provider_recorded_at`)
10. `inventory_items` — Tracked hardware/software assets (`inv_id`, `connection_id`, `provider`)
11. `infrastructure_connections` — External provider endpoints (`connection_id`, `provider_type`, `endpoint`, `port`, `username`, `password_encrypted`, `verify_ssl`, `enabled`, `status` [`configured`/`testing`/`connected`/`disconnected`/`disabled`/`degraded`/`error`], `last_sync_at`, `last_error`, `last_error_at`)
12. `worker_leases` — Atomic worker lease table (`worker_name`, `owner_id`, `pid`, `acquired_at`, `expires_at`)
13. `workspace_settings` — Admin-managed workspace config, runtime alert thresholds, collection cadence, retention days, security toggles, and encrypted SMTP credentials
14. `report_schedules` — Persisted operational report generation schedules (`schedule_id`, `template_key`, `format`, `cadence`, `source_mode`)
15. `resource_links` — Persisted relational topology edges (`host_mounts_datastore`, `vm_uses_datastore`, `host_uplink_network`, `vm_runs_on_host`)

> **Database Note:** Local `backend/cloudaxis.db` was preserved completely untouched during Phase 9 (`724,992` bytes at `002_phase8_updates`). Run `alembic upgrade head` inside `backend/` after backing up `cloudaxis.db` to apply `003_phase9_features` cleanly before launching interactive Settings/Reports/Topology queries against that SQLite file.

### Current Local `backend/cloudaxis.db` State (Verified 2026-12-06 Post-Audit Remediation)
- **Schema Synchronized (`002_phase8_updates`):** `backend/app/core/schema_migration.py` safely aligned the legacy 10-table SQLite file to Phase 7 and ran Alembic upgrade to `002_phase8_updates` (13 tables total including `alembic_version`, 77 indexes).
- **Data Integrity & Idempotent Cold-Start Verified:** All **796 original baseline records** (`alerts`: 3, `datastores`: 3, `inventory_items`: 4, `metric_samples`: 720, `network_devices`: 3, `physical_servers`: 4, `refresh_tokens`: 37, `roles`: 4, `users`: 14, `virtual_machines`: 4) were preserved with zero data loss. `SeedService.ensure_initial_simulation_sync()` safely performed a single idempotent initial sync of `CONN-SIM-001` (`mock`) on startup (`+3` hosts, `+6` VMs, `+2` datastores, `+2` network devices, `+3` alerts, `+31` fresh metrics, leaving `last_sync_at` set and repeat boots unchanged).
- **Verified Startup:** FastAPI lifespan startup against `backend/cloudaxis.db` succeeded cleanly (`/health` 200, `/health/db` 200, `/api/v1/dashboard/summary?sourceMode=simulation` 200 `dataStatus='ok'`, `/api/v1/dashboard/summary?sourceMode=live` 200 `dataStatus='empty'`).

---

## 5. Authentication & RBAC Architecture

- **JWT + Refresh Tokens:** Implemented in `backend/app/core/security.py` and `backend/app/services/auth_service.py`. Access tokens carry user subject & expiry; refresh tokens are stored hashed in `refresh_tokens`.
- **Account Safeguards:** Public `/api/v1/auth/register` always pins `viewer` role; inactive users are blocked at login, token refresh, and `get_current_user`; last active `admin` cannot be deactivated, demoted, or deleted.
- **Role Matrix:**
  - `admin`: Full access (users, roles, connection CRUD, infrastructure CRUD, settings UI, alerts).
  - `engineer`: Infrastructure CRUD, connection `/test` and `/sync`, telemetry submission, alert acknowledge/resolve.
  - `manager`: Read access + alert acknowledge/resolve.
  - `viewer`: Strict read-only access across views and `/connections/` listing.
- **Production Guard:** `Settings.validate_production_security()` rejects known insecure or `<32`-char `SECRET_KEY` values when `APP_ENV` is `production`, `prod`, or `staging`.

---

## 6. Infrastructure Provider & VMware Architecture

### Provider Abstraction & Encryption
- `BaseInfrastructureProvider` (`backend/app/integrations/base.py`) defines the async interface returning typed Pydantic schemas (`ConnectionTestResult`, `DiscoveredHost`, `DiscoveredVM`, `DiscoveredDatastore`, `DiscoveredNetworkDevice`, `NormalizedMetricSample`, `ResourceStatus`).
- `ProviderRegistry` (`backend/app/integrations/registry.py`) registers `"vmware"` (`VMwareProvider`) and `"mock"` (`MockInfrastructureProvider`).
- Credential encryption (`encrypt_secret` / `decrypt_secret`) uses AES-256 Fernet derived primarily from dedicated `CREDENTIALS_SECRET_KEY` (`settings.credentials_secret_key`), falling back safely in `decrypt_secret()` to legacy `SECRET_KEY` (historical Phase 7 behavior) or legacy plaintext only during decryption migration.
- Endpoint URL validation (`validate_safe_endpoint`) applies identically on both `ConnectionCreate` and `ConnectionUpdate`, blocking link-local / metadata ranges (`169.254.0.0/16`, `fe80::/10`, cloud metadata hosts), embedded `@` userinfo, and non-HTTP/HTTPS schemes while permitting internal RFC 1918 enterprise vCenter hosts.

### VMware vSphere Adapter (`backend/app/integrations/vmware/`)
- Uses `httpx.AsyncClient` against vSphere REST APIs (`client.py`):
  - `POST /api/session` & `DELETE /api/session` (`vmware-api-session-id` header, `urlparse`-safe URL normalization)
  - `GET /api/vcenter/host`, `GET /api/vcenter/vm`, `GET /api/vcenter/vm/{vm}`, `GET /api/vcenter/vm/{vm}/guest/identity`, `GET /api/vcenter/datastore`, `GET /api/vcenter/datastore/{ds}`, `GET /api/vcenter/network`
- Integrates read-only `VMwarePerfCollector` (`perf.py`) against `/sdk` (`PropertyCollector` & `PerformanceManager.QueryPerf`) strictly allowlisting read-only SOAP methods (`RetrieveServiceContent`, `Login`, `Logout`, `RetrievePropertiesEx`, `QueryPerfCounterByLevel`, `QueryPerf`) with XXE/DOCTYPE rejection.
- **Read-Only Guarantee:** `VMwareClient._request()` enforces `GET`/`HEAD` only; `VMwarePerfCollector._soap_call()` rejects all non-allowlisted / write / power SOAP operations.
- **Truthful Telemetry Policy:** Collects real `cpu_utilization`, `memory_utilization`, `network_throughput`, `disk_activity`, and `storage_utilization` counters; omits or returns `None` when counters report `-1` / unsupported or `/sdk` is unavailable without ever fabricating missing metrics.
- **Hardware Verification:** **Blocked by unavailable hardware** — verified via mocked REST & SOAP/PerfManager test suites (`test_vmware_perf.py`), pending live vCenter Server testing.

### Mock Provider & Simulation Cold-Start (`backend/app/integrations/mock.py`, `seed_service.py`)
- Dynamically generates time/step-varying correlated profiles for hosts (`host-101..103`), VMs (`vm-201..206`), datastores (`ds-301..302`), and network devices (`net-401..402`), emitting bounded `cpu_utilization`, `memory_utilization`, `storage_utilization` (`%`), and `network_throughput` (`Gbps`) with periodic spike/recovery cycles (`vm-204` at `step % 12`). Supports `deterministic=True` and explicit `simulation_step` overrides for repeatable unit tests (historical Phase 7 behavior was static constants).
- `SeedService.seed_connections()` initializes `CONN-SIM-001` (`provider_type="mock"`, `"Simulation Lab (Mock vCenter)"`) when enabled; `SeedService.ensure_initial_simulation_sync()` runs one idempotent initial ingestion only when `SIMULATION_ENABLED=true`, `CONN-SIM-001` is enabled, and `last_sync_at is None` (disabled simulation never auto-starts).

---

## 7. Telemetry Pipeline, Source Isolation & Alert Intelligence

- **Source Classification (`backend/app/core/source_filter.py`):** Explicitly separates `SIMULATED_PROVIDERS = ("mock", "seed")` and `LIVE_PROVIDERS = ("vmware", "hyperv", "proxmox", "aws", "azure", "gcp")`. Unknown, `"manual"`, or `NULL` providers are excluded from both `simulation` and `live` filters and appear only under `sourceMode="all"` or explicit `provider=<name>`.
- **Ingestion & Scoping (`TelemetryIngestionService`):**
  1. Decrypts connection password and instantiates provider via `ProviderRegistry`.
  2. Discovers hosts, VMs, datastores, and network devices; scopes identity by `(connection_id, provider_resource_id)` and `_scoped_resource_code` so multi-connection resource IDs (`host-101`, `vm-201`) never collide; synchronizes `PhysicalServer.vm_count`.
  3. Validates samples via `validate_metric_sample()` / `normalize_samples()` (non-empty source/metric, finite floats, non-negative values, `<= 100%` percentage bounds, valid `recorded_at`), persisting valid normalized entities with `unit="%"` or `"Gbps"`.
  4. Evaluates threshold breaches (`settings.alert_thresholds`: CPU `85%`, Memory `90%`, Storage `85%`; Critical at `+10%`) **strictly on validated samples** using connection-scoped `dedup_key = "conn:{conn_id}:{resource_type}:{resource_id}:{metric}"` when `connection_id` is present (falling back to `{resource_type}:{resource_id}:{metric}` for legacy/unscoped calls) and auto-resolves with **5% hysteresis** (`<= threshold - 5.0`).
- **Background Worker (`TelemetryWorker` & `WorkerLeaseRepository`):**
  - Acquires an exclusive `worker_leases` lease (`try_acquire`), runs an async independent-session heartbeat loop (`_heartbeat_loop` calling conditional owner-verified `renew()`), aborts remaining connections if `lease_lost` occurs, releases only its own `owner_id` lease in `finally:` on shutdown/`--once`, and prunes old `metric_samples` (`prune_older_than(TELEMETRY_RETENTION_DAYS)`) without touching inventory, alerts, or users. (Historical Phase 7 implementation lacked worker lease concurrency locks.)

---

## 8. Completed Phases & Project History

| Phase | Commit | Summary | Status |
|---|---|---|---|
| **Phase 1–3** | `24d5ad7`..`47e2406` | Initial dashboard UI, FastAPI backend setup, JWT auth & session restoration | Completed (Historical) |
| **Phase 4A / 4B** | `2442d4b`, `d6d1ebe`, `30d29c8` | API contract normalization (`camelCase`), live CRUD wiring for core & operational pages | Completed (Historical) |
| **Phase 5** | `39f199b` | Auth hardening, backend & frontend RBAC, Roles management page | Completed (Historical) |
| **Phase 6** | `e15690a` | Structured logging, `/health` & `/health/db` probes, monitoring 15m freshness, initial test harnesses | Completed (Historical) |
| **Phase 7** | `b4430b4` | Provider abstraction, VMware REST client, Mock provider, Fernet encryption, Connections CRUD/test/sync, Telemetry ingestion & worker, Alembic baseline, Connections UI, live `analytics.tsx` timeline | Completed (**Live vCenter unverified**) |
| **Phase 8** | `7069191` (merged `9d909f8`) | Safe SQLite migration (`002_phase8_updates`), dynamic correlated `MockInfrastructureProvider`, idempotent cold-start sync, `sourceMode` filtering (`simulation`/`live`/`all`), worker lease heartbeat + retention + validated alert gate, multi-connection identity isolation, real `DashboardService` health & forecast, full UI `mock-data.ts` removal, Connections Edit/Toggle UI, link-local SSRF & `CREDENTIALS_SECRET_KEY` | Completed, verified & pushed (**Live vCenter & live PostgreSQL unverified**) |
| **Phase 9** | Uncommitted | Live vSphere REST detail/network + `PerfManager` counters, PostgreSQL URL/savepoint/`TIMESTAMPTZ` fixes (`alembic/env.py`, `WorkerLeaseRepository`, `SeedService`), Alembic `003_phase9_features`, authenticated WebSocket telemetry (`/ws/telemetry` + `/auth/ws-ticket` + `useTelemetryStream`), persisted Reports (`CSV`/`JSON`/printable + schedules), Admin Settings (`workspace_settings` + encrypted SMTP password + dynamic worker reload), and relational Infrastructure Map topology (`resource_links` + `/topology`) | Implemented & locally verified (**Live vCenter & live PostgreSQL unverified**) |
| **Phase 10** | — | Enterprise Scale, Predictive Intelligence & Alert Delivery | **`PLANNED / NOT STARTED`** |

---

## 9. Current Implementation Status Matrix

| Capability / Component | Classification | Notes |
|---|---|---|
| Auth, JWT refresh, WS single-use tickets, RBAC guards, Roles & Users | **Implemented and verified** | `/api/v1/auth/ws-ticket` issues 30s single-use opaque tickets; strict role matrix enforced across all routes. |
| Health probes (`/health`, `/health/db`) & structured logging | **Implemented and verified** | Verified against in-memory tests and SQLite; PostgreSQL dialect normalized cleanly. |
| Provider abstraction (`BaseInfrastructureProvider`, `ProviderRegistry`) | **Implemented and verified** | Dynamic `MockInfrastructureProvider`, `NetworkDevice` discovery, `CREDENTIALS_SECRET_KEY` with legacy fallback. |
| Real-time WebSocket Telemetry (`WS /api/v1/ws/telemetry` + HTTP fallback) | **Implemented and verified** | Bounded `asyncio.Queue(100)`, `sourceMode` filtering, `25s` keepalive, cross-process worker cursor relay, automatic HTTP polling fallback. |
| Operational Reports (`reports.tsx`, `/api/v1/reports/*`) | **Implemented and verified** | Real DB reports scoped by `sourceMode` & date filters, CSV formula-injection neutralization, JSON export, print view, persisted `report_schedules`, Admin-only `security_audit`. |
| Admin Workspace Settings (`settings.tsx`, `/api/v1/settings/`) | **Implemented and verified** | Admin-only persistence in `workspace_settings`, Fernet-encrypted SMTP secret (`hasSmtpPassword` masking), live dynamic reload of thresholds/retention/simulation state. |
| Infrastructure Topology (`infrastructure.map.tsx`, `/api/v1/topology/`) | **Implemented and verified** | Persisted `resource_links` edges (`vm_runs_on_host`, `vm_uses_datastore`, `host_mounts_datastore`, `host_uplink_network`), interactive dependency inspector. |
| VMware vSphere REST Enrichment + PerfManager + Network Discovery | **Implemented (Mock-verified; live hardware blocked)** | Verified with mocked REST + SOAP XML fixtures (`test_vmware_perf.py`); live vCenter 7/8 hardware validation **Blocked by unavailable hardware**. |
| PostgreSQL 15+ Portability & `asyncpg` Migration Compatibility | **Implemented (SQLite/Static verified; live PG blocked)** | Normalized `alembic/env.py`, savepoint `WorkerLeaseRepository`, UTC `SeedService` dates, `003_phase9_features` upgrade/downgrade tested; live PostgreSQL validation awaits `TEST_POSTGRES_URL`. |
| Multi-cloud (AWS/Azure/GCP), Email/Slack/SMS delivery, TimescaleDB | **Not implemented** | Scheduled for Phase 10. |

---

## 10. Known Remaining Limitations

1. **Live VMware vCenter hardware unverified:** `VMwareClient`, `VMwarePerfCollector`, and `VMwareProvider` are thoroughly verified against mocked HTTP & SOAP XML responses (`test_vmware_perf.py`); live execution against physical/virtual vCenter 7.0+/8.0+ hardware remains **Blocked by unavailable hardware**.
2. **Live PostgreSQL unverified:** `postgresql+asyncpg://` normalization, savepoint lease handling, timezone-aware timestamps, and `001`–`003` migrations are implemented and tested locally, while live PostgreSQL 15+ validation awaits `TEST_POSTGRES_URL`.
3. **Local `backend/cloudaxis.db` Migration Pending Operator Execution:** `backend/cloudaxis.db` was preserved untouched during Phase 9 (`002_phase8_updates`). Run `cd backend && alembic upgrade head` after backup before using Phase 9 Settings/Reports/Topology tables interactively against that file.

---

## 11. Future Roadmap

- **Phase 8 (`PHASE_08_PLAN.md` — `COMPLETED / MERGED AT 9d909f8`):** Safe local DB migration (`002_phase8_updates`), dynamic correlated simulation engine + idempotent cold-start sync, Simulation/Live/All Sources mode & consistent `source_filter.py` provider filtering, full removal of active `mock-data.ts` imports, real dashboard/storage/monitoring calculations + loading/error/empty/stale UI states, multi-connection identity scoping, Connections edit/enable UI, `CREDENTIALS_SECRET_KEY`, link-local SSRF blocking on create & update, and worker lease heartbeat renewal + pruning.
- **Phase 9 (`PHASE_09_PLAN.md` — `IMPLEMENTED / MOCK & SQLITE VERIFIED`):** Live VMware Performance Manager compute metrics (`cpu.usage.average`, `mem.usage.average`, `net.usage.average`, `disk.usage.average`), REST detail/guest/network enrichment, PostgreSQL driver/savepoint/TIMESTAMPTZ hardening, Alembic `003_phase9_features`, authenticated WebSocket telemetry streaming (`/ws/telemetry` + `/auth/ws-ticket` + `useTelemetryStream`), persisted Reports (`CSV`/`JSON`/printable + schedules), Admin Settings (`workspace_settings` + encrypted SMTP password + dynamic worker reload), and relational Infrastructure Map topology (`resource_links` + `/topology`). Live vCenter hardware & live PostgreSQL 15+ validation remain externally pending.
- **Phase 10 (`PHASE_10_PLAN.md` — `PLANNED / NOT STARTED`):** PostgreSQL 15+ / TimescaleDB validation, Email/Slack/SMS alert delivery, LLM-backed AI assistant & advanced predictive forecasting, multi-node cluster scheduling verification, and cloud deployment validation.
