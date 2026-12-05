# CloudAxis — Implementation Master Reference

**Platform:** CloudAxis — Enterprise Infrastructure Intelligence Platform  
**Repository:** `https://github.com/Manthan19k/CloudAxis_01`  
**Current Branch:** `main`  
**Latest Confirmed Commit:** `b4430b4` (`feat(phase-7): integrate infrastructure providers and telemetry intelligence`)  
**Latest Completed Phase:** Phase 7 (Infrastructure Integration Foundation)  
**Next Planned Phase:** Phase 8 — Reliable Simulation Mode & Live-Provider Readiness (`PLANNED / NOT STARTED`)  
**Last Verified Inspection:** 2026-12-05 (Read-Only Repository & Database Audit)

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
| **Backend API** | Python 3.13, FastAPI, Pydantic v2 / `pydantic-settings`, Uvicorn, `httpx`, `cryptography` (Fernet), `PyJWT` / `bcrypt` | Implemented and verified |
| **ORM & Migrations** | SQLAlchemy 2 Async (`aiosqlite` for local dev, `asyncpg` configured for PostgreSQL), Alembic | Implemented and verified (SQLite); PostgreSQL 15+ configured/documented (**Not verified against live PostgreSQL**) |
| **Testing** | Backend: `unittest` + `IsolatedAsyncioTestCase` + ASGI `AsyncClient` (`backend/run_tests.py`)<br>Frontend: Node native `--experimental-strip-types --test` (`tests/**/*.test.ts`), `tsc --noEmit`, `vite build` | Implemented and verified (historical test run at `b4430b4`; local `cloudaxis.db` schema drift affects live app startup) |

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
│   │       └── 001_initial_phase7_baseline.py
│   ├── run_tests.py                      # Isolated in-memory test runner + DB guard
│   ├── run_worker.py                     # CLI entrypoint for TelemetryWorker
│   ├── cloudaxis.db                      # Local SQLite dev DB (currently pre-Phase-7 schema!)
│   ├── app/
│   │   ├── main.py                       # FastAPI entrypoint, CORS, logging middleware, routers
│   │   ├── dependencies.py               # DI factories + RBAC dependencies
│   │   ├── core/                         # config.py, database.py, security.py, exceptions.py, logging.py
│   │   ├── models/                       # 11 SQLAlchemy ORM models
│   │   ├── schemas/                      # Pydantic v2 DTOs (camelCase aliases)
│   │   ├── repositories/                 # Async data access layer
│   │   ├── services/                     # Business logic + TelemetryIngestionService + SeedService
│   │   ├── api/                          # FastAPI v1 route handlers + /health probes
│   │   ├── integrations/                 # Provider abstraction, Registry + Fernet, Mock, VMware REST
│   │   └── workers/                      # telemetry_worker.py daemon
│   └── tests/                            # Backend unit & integration test suites
├── src/
│   ├── lib/
│   │   ├── api.ts                        # Typed HTTP client & domain API wrappers
│   │   ├── auth.tsx                      # Auth context, token storage, refresh/session restore
│   │   ├── permissions-core.ts / permissions.ts  # Role normalization & RBAC permission helpers
│   │   ├── telemetry.ts                  # 15-minute freshness evaluation logic
│   │   └── mock-data.ts                  # Legacy deterministic frontend mock data (still partially used!)
│   ├── components/app/
│   │   ├── shell.tsx                     # Sidebar, topbar, breadcrumbs, search, AI drawer
│   │   ├── data-table.tsx                # Sortable/filterable table component
│   │   └── primitives.tsx                # Card, Metric, PageHeader, StatusPill
│   ├── routeTree.gen.ts                  # Explicit TanStack Router route tree
│   └── routes/                           # Page routes (dashboard, infrastructure/*, monitoring, analytics, etc.)
└── tests/                                # Frontend unit tests
```

---

## 4. Database Architecture

### Target ORM Schema (11 Tables in `backend/app/models/` and `001_phase7_baseline`)
1. `roles` — RBAC role definitions (`admin`, `engineer`, `manager`, `viewer`)
2. `users` — User accounts (`role_id` FK -> `roles.id`, `is_active`, `is_verified`, bcrypt `hashed_password`)
3. `refresh_tokens` — Hashed refresh tokens (`user_id` FK -> `users.id`, `ondelete="CASCADE"`)
4. `physical_servers` — Hypervisor/bare-metal hosts (`server_id`, `provider_resource_id`, `last_sync_at`)
5. `virtual_machines` — Guest VMs (`vm_id`, `host_id` FK -> `physical_servers.id`, `provider_resource_id`, `last_sync_at`)
6. `datastores` — Storage pools (`ds_id`, `provider_resource_id`, `last_sync_at`)
7. `network_devices` — Switches, routers, firewalls (`dev_id`, throughput/latency/packet_loss)
8. `alerts` — Operational & telemetry alerts (`alert_id`, `dedup_key`, `metric_name`, `observed_value`, `threshold_value`, `resolved_at`)
9. `metric_samples` — Time-series samples (`source`, `metric`, `value`, `unit`, `recorded_at`, `provider`, `resource_id`, `resource_type`, `collected_at`, `metadata_json`) with composite indexes:
   - `ix_metric_samples_metric_recorded_at` (`metric`, `recorded_at`)
   - `ix_metric_samples_source_recorded_at` (`source`, `recorded_at`)
   - `ix_metric_samples_res_type_res_id` (`resource_type`, `resource_id`)
10. `inventory_items` — Tracked hardware/software assets (`inv_id`)
11. `infrastructure_connections` — External provider endpoints (`connection_id`, `provider_type`, `endpoint`, `port`, `username`, `password_encrypted`, `verify_ssl`, `enabled`, `status`, `last_sync_at`, `last_error`, `last_error_at`)

### Current Local `backend/cloudaxis.db` State (Verified 2026-12-05)
- **Schema Drift Detected:** The local file `backend/cloudaxis.db` (`385,024` bytes, **796 records**) still has the **pre-Phase-7 10-table schema**. It lacks `infrastructure_connections`, `alembic_version`, and all Phase 7 columns added to `physical_servers`, `virtual_machines`, `datastores`, `alerts`, and `metric_samples`.
- Because `backend/app/main.py` uses `Base.metadata.create_all` (when `SEED_ON_STARTUP=true`), starting the server against `backend/cloudaxis.db` without schema migration will cause `sqlite3.OperationalError: no such column` on Phase 7 queries.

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

### Provider Abstraction
- `BaseInfrastructureProvider` (`backend/app/integrations/base.py`) defines the async interface returning typed Pydantic schemas (`ConnectionTestResult`, `DiscoveredHost`, `DiscoveredVM`, `DiscoveredDatastore`, `NormalizedMetricSample`, `ResourceStatus`).
- `ProviderRegistry` (`backend/app/integrations/registry.py`) registers `"vmware"` (`VMwareProvider`) and `"mock"` (`MockInfrastructureProvider`).
- Credential encryption (`encrypt_secret` / `decrypt_secret`) uses AES-256 Fernet derived via SHA-256 of `settings.secret_key` (see Known Limitations regarding `CREDENTIALS_SECRET_KEY`).

### VMware vSphere Adapter (`backend/app/integrations/vmware/`)
- Uses `httpx.AsyncClient` against vSphere REST APIs:
  - `POST /api/session` & `DELETE /api/session` (`vmware-api-session-id` header)
  - `GET /api/vcenter/host`
  - `GET /api/vcenter/vm`
  - `GET /api/vcenter/datastore`
- **Read-Only Guarantee:** `_request()` explicitly raises `ValueError` for any HTTP method other than `GET` or `HEAD`. No VM power, snapshot, host, storage, or network mutation endpoints exist.
- **Live Compute Metric Gap:** `/api/vcenter/host` and `/api/vcenter/vm` return configuration/inventory summaries, not live CPU/memory utilization percentages. On a live vCenter Server, `VMwareProvider.collect_metrics()` can only compute real `storage_utilization` from datastore `capacity`/`free_space`; host/VM compute counters require vSphere Performance Manager (`PerfManager`/SOAP or vCenter stats APIs).
- **Hardware Verification:** **Blocked by unavailable hardware** — verified only against mocked `httpx` responses, never against a live vCenter appliance.

### Mock Provider (`backend/app/integrations/mock.py`)
- Returns deterministic hardcoded hosts (`host-101..103`), VMs (`vm-201..206`), datastores (`ds-301..302`), and static metrics (`cpu_utilization`, `memory_utilization`, `storage_utilization`), plus `fail_connection=True` error simulation. Does **not** vary values over time.

---

## 7. Telemetry Pipeline & Alert Intelligence

- **Ingestion (`TelemetryIngestionService`):**
  1. Decrypts connection password and instantiates provider via `ProviderRegistry`.
  2. Discovers hosts, VMs, and datastores; reconciles into `physical_servers`, `virtual_machines`, and `datastores` via `provider_resource_id` / fallback ID.
  3. Collects metrics, validates (`normalize_samples`: non-empty source/metric, finite floats, non-negative `%`, valid `recorded_at`), and bulk-inserts via `MonitoringRepository.create_batch()`.
  4. Evaluates threshold breaches (`DEFAULT_THRESHOLDS`: CPU `85%`, Memory `90%`, Storage `85%`; Critical at `+10%`) using `dedup_key = "{resource_type}:{resource_id}:{metric}"` and auto-resolves with **5% hysteresis** (`<= threshold - 5.0`).
- **Background Worker (`TelemetryWorker`):** Polls `ConnectionRepository.list_enabled()` every `interval` seconds (or `--once`) with `SIGINT`/`SIGTERM` shutdown handling. No distributed/PID concurrency lock is currently implemented.

---

## 8. Completed Phases & Project History

| Phase | Commit | Summary | Status |
|---|---|---|---|
| **Phase 1–3** | `24d5ad7`..`47e2406` | Initial dashboard UI, FastAPI backend setup, JWT auth & session restoration | Completed (Historical) |
| **Phase 4A / 4B** | `2442d4b`, `d6d1ebe`, `30d29c8` | API contract normalization (`camelCase`), live CRUD wiring for core & operational pages | Completed (Historical) |
| **Phase 5** | `39f199b` | Auth hardening, backend & frontend RBAC, Roles management page | Completed (Historical) |
| **Phase 6** | `e15690a` | Structured logging, `/health` & `/health/db` probes, monitoring 15m freshness, initial test harnesses | Completed (Historical) |
| **Phase 7** | `b4430b4` | Provider abstraction, VMware REST client, Mock provider, Fernet encryption, Connections CRUD/test/sync, Telemetry ingestion & worker, Alembic baseline, Connections UI, live `analytics.tsx` timeline | Implemented & verified against mock/in-memory suites (**Live vCenter unverified**) |
| **Phase 8** | — | Reliable Simulation Mode & Live-Provider Readiness | **`PLANNED / NOT STARTED`** |
| **Phase 9** | — | Live vSphere Performance Counters, Streaming & Multi-Cloud Adapters | **`PLANNED / NOT STARTED`** |
| **Phase 10** | — | Enterprise Scale, Predictive Intelligence & Alert Delivery | **`PLANNED / NOT STARTED`** |

---

## 9. Current Implementation Status Matrix

| Capability / Component | Classification | Notes |
|---|---|---|
| Auth, JWT refresh, RBAC guards, Roles & Users management | **Implemented and verified** | Covered by backend/frontend RBAC tests (historical run at `b4430b4`). |
| Health probes (`/health`, `/health/db`) & structured logging | **Implemented and verified** | Request-ID sanitization and secret redaction tested in in-memory suite. |
| Provider abstraction (`BaseInfrastructureProvider`, `ProviderRegistry`) | **Implemented and verified** | Works with `MockInfrastructureProvider` and mocked `VMwareProvider`. |
| Connection CRUD, `/test`, `/sync` APIs & Connections UI create/test/sync/delete | **Partially implemented** | Backend works in in-memory tests; local `cloudaxis.db` lacks table; UI lacks Edit/Enable toggle; `ConnectionUpdate` skips endpoint validation. |
| VMware vSphere inventory discovery (`host`, `vm`, `datastore`) & read-only guard | **Implemented but not verified** | Verified with mocked `httpx`; **Blocked by unavailable hardware** for live vCenter verification. |
| VMware vSphere live CPU/Memory performance telemetry | **Not implemented** | REST summary endpoints do not provide utilization counters; requires PerfManager integration. |
| Dynamic time-varying simulation mode | **Not implemented** | `MockInfrastructureProvider`, `SeedService.seed_monitoring()`, and `src/lib/mock-data.ts` produce static/one-time values. |
| Frontend Simulated vs. Live vs. All Sources switcher | **Not implemented** | No source-mode toggle or provider filter across UI/API. |
| Analytics timeline (`analytics.tsx`) & Monitoring freshness (`monitoring.tsx`) | **Partially implemented** | `analytics.tsx` renders live timeline; `monitoring.tsx` flattens network & storage charts to static current averages. |
| Dashboard (`dashboard.tsx`), Storage trend (`infrastructure.storage.tsx`), Map (`infrastructure.map.tsx`), Shell notifications/AI | **Partially implemented** | Still import hardcoded `mock-data.ts` (`seriesTimeline`, `activities`, `alerts`, `servers`, `vms`) and hardcoded `DashboardService.health_score=95` & mock forecast. |
| Operational Reports (`reports.tsx`) & Settings persistence (`settings.tsx`) | **Not implemented** | UI shells showing toast confirmations only (except dark/light/system theme). |
| Multi-cloud (AWS/Azure/GCP), WebSockets, Email/SMS alerts, Live PostgreSQL deployment | **Not implemented** | Planned in Phases 9–10; PostgreSQL 15+ dialect configured but **not verified** against a live PostgreSQL instance. |

---

## 10. Known Limitations & Verified Bugs

1. **Local `cloudaxis.db` schema drift:** Missing `infrastructure_connections`, `alembic_version`, and all Phase 7 columns on existing tables (`main.py`'s `create_all` cannot alter existing tables).
2. **Hardcoded mock data in production UI:** `dashboard.tsx`, `infrastructure.storage.tsx`, `infrastructure.map.tsx`, and `shell.tsx` still render `src/lib/mock-data.ts`.
3. **Mocked backend dashboard metrics:** `DashboardService` hardcodes `health_score=95` and returns a hardcoded 12-month forecast unrelated to DB inventory.
4. **Static `MockInfrastructureProvider`:** Repeated worker/sync runs insert identical telemetry values every cycle.
5. **Unwired config settings:** `settings.vmware_*`, `settings.alert_*_threshold`, and `settings.telemetry_retention_days` in `config.py` are not consumed by runtime services or worker.
6. **`evaluate_alerts()` consumes unvalidated `raw_metrics`:** `TelemetryIngestionService.ingest_from_provider()` filters invalid samples via `normalize_samples()` for DB persistence, but calls `evaluate_alerts(raw_metrics)` directly.
7. **Multi-connection resource collision & `vm_count` gap:** `sync_inventory()` matches `provider_resource_id` globally without connection scoping and never updates `PhysicalServer.vm_count`.
8. **Monitoring API & status limitations:** `get_telemetry_status()` checks only the last 1 hour (`lastIngestionAt` becomes `None` if older than 1h); `get_timeline()` collapses multi-day buckets into `%H:%M`; no `provider` query filter on monitoring endpoints.
9. **Security/ops hardening gaps:** Fernet key derives from JWT `secret_key` rather than a dedicated `CREDENTIALS_SECRET_KEY`; `ConnectionBase.validate_endpoint` does not block link-local metadata (`169.254.0.0/16`) and is absent on `ConnectionUpdate`; `TelemetryWorker` lacks a concurrency lock; `ConnectionService.list_connections()` sets `total=len(items)`.
10. **Unit naming inconsistency:** `SeedService.seed_monitoring()` writes `unit="percent"` while providers write `unit="%"`.
11. **Existing doc drift:** `docs/TELEMETRY_PIPELINE.md` references `conn:{id}:res:...` and `ix_metric_samples_lookup` whereas implemented code uses `{resource_type}:{resource_id}:{metric}` and `ix_metric_samples_metric_recorded_at`.

---

## 11. Future Roadmap

- **Phase 8 (`PHASE_08_PLAN.md` — `PLANNED / NOT STARTED`):** Safe local DB migration, dynamic simulation engine, Simulated/Live/All Sources mode & provider filtering, full removal of `mock-data.ts`, real dashboard/storage/monitoring calculations, multi-connection identity scoping, Connections edit UI, and security/worker hardening.
- **Phase 9 (`PHASE_09_PLAN.md` — `PLANNED / NOT STARTED`):** Live VMware Performance Manager compute metrics, WebSocket real-time streaming, real Infrastructure Map topology, AWS/Azure/GCP/Proxmox provider adapters, real Reports export & persisted Settings API.
- **Phase 10 (`PHASE_10_PLAN.md` — `PLANNED / NOT STARTED`):** PostgreSQL 15+ / TimescaleDB validation, automated retention pruning, Email/Slack/SMS alert delivery, grounded CloudAxis AI assistant & predictive forecasting, distributed worker locking, and cloud deployment verification.
