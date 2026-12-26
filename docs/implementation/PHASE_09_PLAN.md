# Phase 9 Implementation Plan — Live Infrastructure Integration & Advanced Monitoring

**Status:** **`IMPLEMENTED — Mock/SQLite Verified (Live vCenter & PostgreSQL 15+ Pending External Access)`**  
**Target Branch:** `main` (from synchronized commit `9d909f8`)  
**Prerequisite:** Completion and push of Phase 8 (`7069191`, merged at `9d909f8`).  
**Assessment & Implementation Date:** 2026-12-06  

---

## 1. Existing Architecture & Reusable Components

Based on direct codebase inspection at `9d909f8`, the following Phase 5–8 systems are mature and should be preserved and extended rather than rebuilt:

- **Provider Abstraction & Registry (`backend/app/integrations/`):**
  - `BaseInfrastructureProvider` (`base.py`) with async lifecycle (`__aenter__`/`__aexit__`), `test_connection()`, `discover_hosts()`, `discover_virtual_machines()`, `discover_datastores()`, `discover_network_devices()`, `collect_metrics()`, and `get_resource_status()`.
  - `ProviderRegistry` (`registry.py`) decoupling factory registration plus AES-256 Fernet credential encryption (`CREDENTIALS_SECRET_KEY` primary with legacy `SECRET_KEY` decryption fallback).
  - `MockInfrastructureProvider` (`mock.py`) supporting deterministic test mode and time/step-varying simulation trajectories.
- **Ingestion & Worker Pipeline (`backend/app/services/telemetry_service.py`, `backend/app/workers/telemetry_worker.py`):**
  - Connection-scoped identity isolation (`connection_id`, `_scoped_resource_code`), `PhysicalServer.vm_count` sync, strict pre-alert sample validation (`validate_metric_sample()`), hysteresis-protected `evaluate_alerts()` (`conn:{id}:...` `dedup_key`), atomic `WorkerLeaseRepository` mutual exclusion + async `_heartbeat_loop` renewal, and `MetricSample` retention pruning.
- **Source Isolation & Filtering (`backend/app/core/source_filter.py`, `src/lib/source-mode.tsx`):**
  - Consistent backend/frontend separation across `simulation` (`mock`, `seed`), `live` (`vmware`, `hyperv`, `proxmox`, `aws`, `azure`, `gcp`), and `all` modes, with `NULL`/unknown/`manual` excluded from both `simulation` and `live`.
- **Auth, RBAC, Reliability & Frontend Foundations:**
  - JWT + hashed refresh tokens, strict `require_admin`, `require_engineer_or_admin`, `require_operational_write`, and `require_authenticated` FastAPI dependencies, `validate_safe_endpoint()` SSRF rules, `/health` & `/health/db` probes, structured secret-redacting logging, `evaluateDashboardViewState()`, and `evaluateTelemetryFreshness()`.

---

## 2. Identified Technical Gaps

### 2.1 VMware vSphere Adapter (`backend/app/integrations/vmware/`)
1. **Missing Compute Metrics & Incomplete Host/VM Metadata:**
   - `/api/vcenter/host` (`VCenterHostSummary`) returns only `{host, name, connection_state, power_state}`. `mapper.py` falls back to static `16` CPU cores / `64 GiB` RAM and returns `cpu_utilization_pct=None`, `memory_utilization_pct=None`.
   - `/api/vcenter/vm` (`VCenterVMSummary`) returns only `{vm, name, power_state, cpu_count, memory_size_MiB}`, omitting `host_resource_id` placement, guest OS, IP, disk capacity, snapshots, and CPU/memory percentages.
   - No `PerfManager` integration exists (`pyVmomi` is not installed; no SOAP `/sdk` `QueryPerf` or vSphere 8 REST stats client exists). Live hardware testing remains **blocked by unavailable vCenter Server hardware**.
2. **Missing VMware Network Discovery:** `VMwareProvider` does not override `discover_network_devices()` (e.g., `/api/vcenter/network` or host/vSwitch telemetry).
3. **Host URL Port Edge Case:** `VMwareClient.__init__()` string check `if f":{port}" not in clean_host` should use `urllib.parse.urlparse` safely.

### 2.2 PostgreSQL Readiness & Portability
1. **Alembic Driver Normalization Gap (`backend/alembic/env.py`):** Unlike `backend/app/core/database.py` (which rewrites `postgresql://` and `postgres://` to `postgresql+asyncpg://`), `alembic/env.py` line 24 passes `DATABASE_URL` directly to `create_async_engine`, which fails on standard `postgresql://` connection strings.
2. **Transaction/Savepoint Risk in Worker Lease (`backend/app/repositories/worker_lease.py`):** `try_acquire()` calls `await self.session.rollback()` on insert `IntegrityError`; on PostgreSQL/asyncpg inside a shared transaction, a savepoint (`session.begin_nested()`) is required so catching a duplicate-key race does not discard outer transaction state.
3. **Naive Datetime Inputs in Seed Data (`backend/app/services/seed_service.py`):** Inventory timestamps `dt.datetime(2024, 1, 15)` / `dt.datetime(2027, 1, 15)` lack `tzinfo=dt.timezone.utc`, whereas PostgreSQL `TIMESTAMPTZ` columns (`DateTime(timezone=True)`) expect timezone-aware values.
4. **Incomplete `backend/requirements.txt`:** `httpx`, `cryptography`, and `pytest`/dev dependencies used in Phase 7–8 are currently installed in the environment but missing from `backend/requirements.txt` (new Phase 9 adapters like `pyVmomi` or `boto3` must be added cleanly or marked optional).
5. **Unverified Live PostgreSQL Execution:** No test run has yet executed Alembic migrations and async SQLAlchemy queries against a live PostgreSQL 15+ instance.

### 2.3 Real-Time Monitoring Architecture
- `monitoring.tsx` (`15s` refetch) and `dashboard.tsx` (`30s` refetch) currently rely on HTTP polling only.
- There is no event bus or push channel between `TelemetryIngestionService` / `TelemetryWorker` (separate OS process) and connected browsers.

### 2.4 Operational Reports & Persisted Settings
- `src/routes/reports.tsx` renders hardcoded `templates` cards and fires toast confirmations without any backend API, export generation, or schedule persistence.
- `src/routes/settings.tsx` renders uncontrolled `<input defaultValue=...>` tabs (General, Email, Alerts, Security, Backup) with toast-only `<SaveButton>` and zero database persistence; runtime thresholds (`settings.alert_thresholds`, `telemetry_retention_days`) come only from cached env settings (`@lru_cache` in `config.py`).

### 2.5 Infrastructure Topology Relationships
- `src/routes/infrastructure.map.tsx` renders disconnected horizontal strips (`Connections`, `Servers`, `VMs`, `Datastores & Network`, `Departments`). Only `VirtualMachine.host_id -> PhysicalServer.id` and `connection_id -> InfrastructureConnection.id` exist as relational links; host-to-datastore mounts, VM-to-datastore placements, and host-to-network-device links are not modeled or returned by a topology API.

---

## 3. Proposed Phase 9 Architecture

### 3.1 Real-Time Streaming Choice: Authenticated WebSocket + Cross-Process Event Bus
**Recommendation: WebSocket (`/api/v1/ws/telemetry`) with Short-Lived Single-Use Ticket Auth over SSE.**

| Criterion | WebSocket + WS Ticket | Server-Sent Events (SSE) |
|---|---|---|
| **Auth / RBAC Compatibility** | `POST /api/v1/auth/ws-ticket` uses standard `Authorization: Bearer` header, returns opaque 30s single-use ticket scoped to `(user_id, role)` -> avoids JWTs in URLs/logs (`EventSource` cannot send headers) | Native `EventSource` cannot send custom headers; requires cookies or `?token=` JWT exposure, or custom `fetch` streaming polyfill |
| **Multiplexing & Control** | Bidirectional client commands (`subscribe` `{ sourceMode }`, `ping`/`pong`) on one socket | Unidirectional; changing `sourceMode` requires tearing down & reopening HTTP connection |
| **Dependencies** | Already supported natively by `fastapi` + `uvicorn[standard]` (`websockets` installed) & browser `WebSocket` API | Needs `sse-starlette` / custom streaming parser for auth headers |
| **Scalability & Backpressure** | Bounded per-client `asyncio.Queue(maxsize=100)` drops oldest stale tick on slow consumers without memory growth | Same bounded queue model, slightly more HTTP connection churn |

**Cross-Process Delivery (`TelemetryWorker` -> API Workers):**
- **In-process event bus (`TelemetryEventBus`):** Directly pushes telemetry summaries, metric sample batches, alert updates, and connection status events when ingestion runs inside the API (`/connections/{id}/sync` or in-process tasks).
- **Cross-process bridge (`telemetry_events` / PostgreSQL `NOTIFY`):** Because `run_worker.py` executes in a separate process, Phase 9 adds a lightweight `system_events` / cursor broadcast (on SQLite: 1-second lightweight cursor poll over indexed `recorded_at`/`id` by a single API broadcaster task — **one** shared DB poll regardless of 1 or 500 WebSocket clients; on PostgreSQL: native `asyncpg` `LISTEN/NOTIFY` for sub-second zero-polling push).

### 3.2 Enhanced VMware Provider Architecture
- Maintain `VMwareProvider` behind `BaseInfrastructureProvider` with strict read-only guarantees (`GET`/`HEAD` on REST; read-only `PropertyCollector` & `PerformanceManager.QueryPerf` on `/sdk` if SOAP/`pyVmomi` is enabled).
- **Capabilities Layering:**
  1. Enrich inventory using vSphere REST detail endpoints (`GET /api/vcenter/vm/{vm}`, `/api/vcenter/network`) when available.
  2. Integrate `VMwarePerfCollector` (`pyVmomi` optional/bundled or lightweight async SOAP/vSphere 8 `/api/stats/*` adapter) behind feature-clean fallback: if PerfManager counters succeed, emit real `cpu_utilization`, `memory_utilization`, `disk_iops`, and `network_throughput`; if REST-only (or PerfManager denied/unavailable), emit `storage_utilization` truthfully and keep CPU/memory `None` without ever inventing values.
- *(Note: External Multi-Cloud adapters such as AWS/Azure/Proxmox may follow in parallel or Phase 9B once vSphere PerfManager, PostgreSQL, Streaming, Reports, Settings, and Topology core foundations are verified.)*

---

## 4. Required Backend Changes

1. **Dependencies (`backend/requirements.txt`):** Add missing runtime dependencies (`httpx`, `cryptography`, `websockets`) cleanly; evaluate `pyVmomi>=8.0` (with graceful optional-import guard if offline/excluded) and CSV/reporting stdlib (`csv`, `io`, `json` — zero heavy native PDF blockers required on Windows unless optional).
2. **PostgreSQL & Alembic Fixes (`backend/alembic/env.py`, `backend/app/repositories/worker_lease.py`, `backend/app/services/seed_service.py`):**
   - Normalize `postgresql://` -> `postgresql+asyncpg://` in `alembic/env.py`.
   - Use `async with self.session.begin_nested():` in `WorkerLeaseRepository.try_acquire()`.
   - Make all `SeedService` timestamps timezone-aware (`dt.timezone.utc`).
3. **VMware Enrichment & PerfManager (`backend/app/integrations/vmware/`):**
   - Enhance `client.py` with `urlparse`-safe port handling, `/api/vcenter/vm/{id}` detail fetch, and `/api/vcenter/network` discovery.
   - Add `perf.py` (`VMwarePerfCollector`) supporting host/VM `cpu.usage.average`, `mem.usage.average`, network Rx/Tx, and disk latency metrics with unit normalization and strict read-only boundary.
   - Override `discover_network_devices()` in `VMwareProvider`.
4. **Real-Time Telemetry Stream (`backend/app/core/events.py`, `backend/app/services/ws_ticket_service.py`, `backend/app/api/ws.py`):**
   - Short-lived single-use WS tickets (`POST /api/v1/auth/ws-ticket` via `WsTicketService`).
   - `TelemetryEventManager` with `sourceMode` subscription filtering, bounded queues (`maxsize=100`), `25s` keepalive heartbeat, clean disconnect handling, and cross-process worker event relay (`CrossProcessTelemetryRelay` cursor broadcaster).
5. **Reports Service & API (`backend/app/models/report.py`, `backend/app/repositories/report.py`, `backend/app/services/report_service.py`, `backend/app/api/reports.py`):**
   - Real DB aggregation queries filtered by `sourceMode` & date window, exporting CSV (`text/csv` with formula-injection sanitization), JSON (`application/json`), and print-ready payloads, plus persisted `report_schedules`.
6. **Settings Service & Runtime Wiring (`backend/app/models/setting.py`, `backend/app/services/setting_service.py`, `backend/app/api/settings.py`):**
   - Persisted `workspace_settings` (`SettingsRepository` + `SettingsService`) with Admin-only `GET`/`PUT`, encrypted SMTP password (`encrypt_secret` / `hasSmtpPassword` masking), and dynamic reload into `TelemetryIngestionService` & `TelemetryWorker` thresholds/retention/simulation state.
7. **Topology Graph Service (`backend/app/models/topology.py`, `backend/app/repositories/topology.py`, `backend/app/services/topology_service.py`, `backend/app/api/topology.py`):**
   - Model `resource_links` (`host_mounts_datastore`, `vm_uses_datastore`, `host_uplink_network`, `vm_runs_on_host`), populated during `sync_inventory()`, exposing typed graph nodes & edges (`GET /api/v1/topology/`).

---

## 5. Required Frontend Changes

1. **WebSocket Live Updates Hook (`src/lib/use-telemetry-stream.ts`):**
   - Negotiates single-use ticket (`POST /api/v1/auth/ws-ticket`), opens `/api/v1/ws/telemetry`, sends active `sourceMode`, handles exponential backoff reconnect, pauses when signed out, and updates TanStack Query caches in [monitoring.tsx](file:///c:/Study%20Mat/CloudAxisbackend/CloudAxis_01/src/routes/monitoring.tsx), [dashboard.tsx](file:///c:/Study%20Mat/CloudAxisbackend/CloudAxis_01/src/routes/dashboard.tsx), and [alerts.tsx](file:///c:/Study%20Mat/CloudAxisbackend/CloudAxis_01/src/routes/alerts.tsx) (showing explicit `Stream: Connected / Polling Fallback` indicator).
2. **Reports Module (`src/routes/reports.tsx`, `src/lib/api.ts`):**
   - Wire template export buttons to real `reportsApi.generate()` downloads (Blob download for CSV/JSON, print window for printable view), respect `useSourceMode()` + `<SourceBadge />`, and persist `ReportSchedule` creation/deletion with RBAC guards (`canProvision` / `isAdmin`).
3. **Settings Module (`src/routes/settings.tsx`, `src/lib/api.ts`):**
   - Convert uncontrolled inputs to controlled forms hydrated from `GET /api/v1/settings`, saving cleanly via `PUT /api/v1/settings` with Zod/Pydantic validation feedback, masked `smtpPassword` input (`hasSmtpPassword` status), and clear error/loading states.
4. **Advanced Infrastructure Topology (`src/routes/infrastructure.map.tsx`, `src/lib/api.ts`):**
   - Consume `GET /api/v1/topology?sourceMode=...`, render actual hierarchical & edge relationships (`Connection -> Host -> VM`, `Host/VM -> Datastore`, `Host -> NetworkDevice`) with interactive node selection inspector (CPU, RAM, alerts, provider badge) and empty-mode state.
5. **Typed API Client (`src/lib/api.ts`):** Add `reportsApi`, `settingsApi`, `topologyApi`, and `wsTicket` client methods.

---

## 6. Database Changes & Migrations

Author Alembic migration **`003_phase9_features.py`** (revising `002_phase8_updates`) supporting both **SQLite** and **PostgreSQL 15+**:

1. **`workspace_settings`:**
   - `id` (PK), `workspace_name` (`String(120)`), `support_email` (`String(255)`), `alert_cpu_threshold` (`Float`), `alert_memory_threshold` (`Float`), `alert_storage_threshold` (`Float`), `alert_temperature_threshold` (`Float`), `telemetry_retention_days` (`Integer`), `simulation_enabled` (`Boolean`), `enforce_sso` (`Boolean`), `require_mfa` (`Boolean`), `rotate_api_keys_quarterly` (`Boolean`), `smtp_host` (`String(255)`), `smtp_port` (`Integer`), `smtp_from_address` (`String(255)`), `smtp_password_encrypted` (`String(512)`), `snapshot_cadence_hours` (`Integer`), `updated_by_user_id` (`Integer`, FK `users.id`, `ondelete="SET NULL"`), `updated_at` (`DateTime(timezone=True)`).
2. **`report_schedules`:**
   - `id` (PK), `schedule_id` (`String(32)` unique), `template_key` (`String(64)`), `title` (`String(120)`), `format` (`String(16)`), `cadence` (`String(16)`), `source_mode` (`String(16)`), `enabled` (`Boolean`), `created_by_user_id` (`Integer`, FK `users.id`, `ondelete="SET NULL"`), `last_run_at` (`DateTime(timezone=True)`), `created_at` (`DateTime(timezone=True)`).
3. **`resource_links`:**
   - `id` (PK), `connection_id` (`Integer`, FK `infrastructure_connections.id`, `ondelete="SET NULL"`, indexed), `provider` (`String(32)`, indexed), `source_type` (`String(32)`), `source_resource_id` (`String(120)`), `relationship` (`String(48)`), `target_type` (`String(32)`), `target_resource_id` (`String(120)`), `last_sync_at` (`DateTime(timezone=True)`), unique constraint on `(connection_id, source_type, source_resource_id, relationship, target_type, target_resource_id)`.

- **SQLite Safety:** Existing `backend/cloudaxis.db` rows remain 100% preserved via incremental Alembic upgrade (`002_phase8_updates` -> `003_phase9_features`) after taking a backup.

---

## 7. New API Endpoints

| Endpoint | Method | Auth / RBAC | Purpose |
|---|---|---|---|
| `/api/v1/auth/ws-ticket` | `POST` | Authenticated (any role) | Issue 30s single-use WebSocket ticket |
| `/api/v1/ws/telemetry` | `WS` | Valid WS ticket + active user | Real-time scoped telemetry/alert stream |
| `/api/v1/reports/templates` | `GET` | Authenticated | List available report definitions |
| `/api/v1/reports/generate` | `POST` | Authenticated (`security_audit` Admin-only) | Stream CSV/JSON/printable report from DB |
| `/api/v1/reports/schedules` | `GET`/`POST`/`DELETE` | `GET`: Authenticated; `POST`/`DELETE`: Engineer/Admin | Manage scheduled reports |
| `/api/v1/settings` | `GET`/`PUT` | Admin only (`require_admin`) | Read & persist workspace settings |
| `/api/v1/topology` | `GET` | Authenticated | Hierarchical node/edge graph filtered by `sourceMode` |

---

## 8. Security & RBAC Considerations

1. **Zero JWT Leakage in Stream URLs:** WebSockets authenticate using short-lived, single-use opaque tickets issued via `POST /api/v1/auth/ws-ticket` over HTTPS `Authorization: Bearer`, revoked immediately upon consumption and bound to user active status.
2. **Settings RBAC & Secret Masking:** `/api/v1/settings` enforces `require_admin`; `smtp_password_encrypted` uses `encrypt_secret()` (`CREDENTIALS_SECRET_KEY`) and returns only `hasSmtpPassword: bool` (never plaintext or ciphertext).
3. **Report Authorization & CSV Injection Safety:** CSV exports sanitize formula-leading cells (`=`, `+`, `-`, `@`, `\t`, `\r`) to prevent Excel CSV injection; sensitive user/RBAC audit reports restrict email details to Admin callers.
4. **VMware Read-Only Integrity:** PerfManager/SOAP collectors use strictly read-only queries (`System.Read`) without invoking any vSphere write/power/config methods.
5. **Source Provenance Enforcement:** WebSocket events, Reports, and Topology endpoints propagate `sourceMode` (`simulation` vs `live` vs `all`) identically to REST APIs.

---

## 9. Testing Strategy

- **VMware PerfManager & Inventory Tests (`backend/tests/test_vmware_perf.py`):** Mocked REST detail + SOAP/PerfManager responses verifying CPU/memory % counter scaling, missing-counter `None` fallback, read-only enforcement, and zero fabricated fallbacks.
- **PostgreSQL Portability Tests (`backend/tests/test_postgres_compatibility.py` + Docker/PostgreSQL CI script):** Verify `alembic/env.py` `postgresql+asyncpg` URL normalization, timezone-aware queries, nested savepoint lease handling, and (when a PostgreSQL 15+ instance is configured via `TEST_POSTGRES_URL`) full `001`->`002`->`003`->downgrade->upgrade execution.
- **WebSocket Streaming Tests (`backend/tests/test_websocket_telemetry.py`):** Ticket issuance, rejected reuse/expired/unauthenticated connections, `sourceMode` event filtering, and bounded queue backpressure.
- **Reports, Settings & Topology API Tests (`backend/tests/test_reports_settings_topology.py`):** RBAC (`401`/`403` boundaries), CSV formula sanitization, encrypted SMTP password masking, dynamic threshold persistence, and topology edge derivation.
- **Frontend Regression Tests (`tests/*.test.ts`, `npx tsc --noEmit`, `npm run build`):** WS reconnect/source-mode state unit tests, reports/settings contract validation, full Vitest/Node test pass.

---

## 10. External Infrastructure Requirements & Hardware Blockers

1. **VMware vCenter Server 7.0+ / 8.0+ Appliance (Required for live hardware sign-off):**
   - Network reachability over HTTPS `443` + valid CA cert (or lab trust config) + dedicated Read-Only service account (`System.Anonymous`, `System.View`, `System.Read`).
   - **Blocker:** Unavailable in local development environment; live hardware validation stays explicitly marked `Blocked by unavailable hardware` until run against a real vCenter endpoint.
2. **PostgreSQL 15+ Instance (Required for live DB sign-off):**
   - Reachable PostgreSQL 15+ server (Docker container or managed instance) with `DATABASE_URL=postgresql+asyncpg://...` to validate migrations, indexes, `TIMESTAMPTZ`, and `asyncpg` pooling end-to-end.

---

## 11. Risks & Dependencies

| Risk | Mitigation |
|---|---|
| `pyVmomi` dependency complexity or SOAP XML maintenance overhead | Abstract `VMwarePerfCollector` cleanly behind an interface; test both vSphere 8 `/api/stats/*` REST and SOAP `QueryPerf` with full mock fixtures and optional dependency handling |
| Cross-process `TelemetryWorker` -> Uvicorn WebSocket latency | Shared lightweight DB event cursor poll (`1s`, shared singleton broadcaster) on SQLite + native `asyncpg` `LISTEN/NOTIFY` on PostgreSQL |
| Dynamic Settings vs `config.py` `@lru_cache` drift | Treat `workspace_settings` DB row as runtime override above `.env` defaults and fetch fresh thresholds per ingestion cycle |
| Scope creep with AWS/Azure/GCP adapters delaying live vCenter & core ops | Prioritize core live VMware PerfManager + PostgreSQL + WebSocket + Reports + Settings + Topology first; sequence extra cloud adapters behind `BaseInfrastructureProvider` modularly |

---

## 12. Measurable Phase 9 Acceptance Criteria

- [x] `VMwareProvider` supports detailed host/VM/network discovery and real PerfManager counter collection (`cpu_utilization`, `memory_utilization`, `network_throughput`, `disk_activity`) in mocked integration tests (`test_vmware_perf.py`) without fabricating missing counters (**Live vCenter hardware validation remains blocked by unavailable hardware**).
- [x] `backend/alembic/env.py`, `WorkerLeaseRepository`, `SeedService`, and `backend/requirements.txt` pass PostgreSQL compatibility checks (`postgresql+asyncpg` URL normalization, timezone-aware timestamps, savepoint lease conflict handling in `test_postgres_compatibility.py`); **full live PostgreSQL 15+ execution awaits `TEST_POSTGRES_URL`**.
- [x] `POST /api/v1/auth/ws-ticket` + `WS /api/v1/ws/telemetry` stream scoped live/simulated telemetry to `dashboard.tsx` and `monitoring.tsx` (`useTelemetryStream`) with RBAC enforcement, bounded queues, keepalive heartbeat, and HTTP polling fallback.
- [x] `reports.tsx` generates downloadable CSV (formula-injection sanitized), JSON, and printable reports from real DB data filtered by `sourceMode` and date range, with persisted `report_schedules`.
- [x] `settings.tsx` persists Admin settings to `workspace_settings` (masking SMTP secrets via `CREDENTIALS_SECRET_KEY`) and updates runtime alert thresholds/retention days without server restart.
- [x] `infrastructure.map.tsx` renders relational dependency edges (`Connection -> Host -> VM`, `Host/VM -> Datastore`, `Host -> Network`) backed by `GET /api/v1/topology?sourceMode=...` and persisted `resource_links`.
- [x] Backend tests (`77 passed, 1 skipped [TEST_POSTGRES_URL unconfigured], 0 failures across 78 tests in backend/run_tests.py`), frontend tests (`48/48 passed`), `npx tsc --noEmit` (`0` errors), `npm run build` (`vite build` exit 0), and `python -m compileall -q app tests alembic` (`exit 0`) all pass cleanly without disturbing `backend/cloudaxis.db` or showcase assets.
- [x] Documentation (`IMPLEMENTATION_MASTER.md`, `IMPLEMENTATION_LOG.md`, `PHASE_09_PLAN.md`, `README.md`, `DEPLOYMENT.md`) accurately separates mocked verification from live vCenter / PostgreSQL hardware verification.
