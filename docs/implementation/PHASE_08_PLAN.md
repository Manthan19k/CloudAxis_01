# Phase 8 Implementation Plan — Reliable Simulation Mode & Live-Provider Readiness

**Status:** **`COMPLETED (UNCOMMITTED WORKING TREE — VERIFIED)`**  
**Target Branch:** `main` (from commit `7683090`, atop Phase 7 `b4430b4`)  
**Scope:** Remediate all Phase 7 audit/inspection findings, align local SQLite schema safely, implement dynamic backend simulation with Simulation/Live/All Sources mode switching, eliminate remaining hardcoded frontend mock data, and harden multi-connection telemetry and VMware readiness.

---

## 1. Objectives

1. Ensure the application starts and runs cleanly against the existing local SQLite database (`backend/cloudaxis.db`) without losing existing records.
2. Transform simulated telemetry from static repeats into a realistic, time-varying backend simulation engine.
3. Introduce clear, backend-enforced data provenance and frontend switching across **Simulation**, **Live Infrastructure**, and **All Sources** modes without ever presenting simulated data as live hardware data.
4. Remove all remaining imports of `src/lib/mock-data.ts` and hardcoded backend calculations from `dashboard.tsx`, `infrastructure.storage.tsx`, `infrastructure.map.tsx`, `shell.tsx`, and `DashboardService`.
5. Fix verified telemetry, alert-validation, multi-connection identity, security, and UI management gaps from Phase 7.

---

## 2. Detailed Workstreams

### Workstream 1 — Safe Database Schema Alignment
- **Problem:** `backend/cloudaxis.db` contains the 10 pre-Phase-7 tables (796 records) and lacks `infrastructure_connections`, `alembic_version`, and Phase 7 columns (`provider_resource_id`, `last_sync_at`, `dedup_key`, `metric_name`, `observed_value`, `threshold_value`, `resolved_at`, `provider`, `resource_id`, `resource_type`, `collected_at`, `metadata_json`). `Base.metadata.create_all()` in `main.py` does not alter existing tables.
- **Plan:**
  - Create a safe schema migration / incremental Alembic revision (or idempotent upgrade helper + Alembic stamp/upgrade path) that safely creates `infrastructure_connections` and adds all missing nullable columns + indexes to `backend/cloudaxis.db` while preserving 100% of existing 796 rows.
  - Back up `backend/cloudaxis.db` prior to executing migration during implementation; verify row counts before and after.
  - Add startup schema health check/warning if database revision lags behind ORM metadata.

### Workstream 2 — Dynamic Backend Simulation Engine
- **Problem:** `MockInfrastructureProvider` returns fixed constants on every poll; `SeedService.seed_monitoring()` only runs once at startup (and uses `unit="percent"` instead of `"%"`).
- **Plan:**
  - Upgrade `MockInfrastructureProvider` to support dynamic time-varying telemetry trajectories (time/phase-seeded diurnal curves + controlled jitter + optional workload spike/recovery cycles for testing alert triggers and 5% hysteresis clearance).
  - Keep a `deterministic=True` constructor flag (or test mode) so existing automated unit tests remain 100% deterministic.
  - Support dynamic network (`network_throughput`) metrics in addition to CPU, memory, and storage utilization.
  - Standardize `SeedService.seed_monitoring()` metric `unit` to `"%"` to match provider samples.

### Workstream 3 — Simulation Lifecycle, Telemetry Persistence & Config Wiring
- **Problem:** `settings.alert_*_threshold`, `settings.vmware_collection_interval`, and `settings.telemetry_retention_days` in `backend/app/core/config.py` are unused at runtime.
- **Plan:**
  - Wire `settings.alert_cpu_threshold`, `settings.alert_memory_threshold`, `settings.alert_storage_threshold` into `TelemetryIngestionService` (via `get_telemetry_service` and `TelemetryWorker`).
  - Wire `settings.vmware_collection_interval` as the default interval in `TelemetryWorker` and `run_worker.py`.
  - Implement retention pruning (`delete` samples older than `settings.telemetry_retention_days`) callable from `TelemetryWorker` or service maintenance pass.
  - Provide an admin-accessible or startup-configurable default Mock/Simulation connection provisioning flow (optional/explicit, never disguised as live VMware).

### Workstream 4 — Provider & Source Filtering APIs
- **Problem:** Monitoring endpoints (`/samples`, `/timeline`, `/history`, `/status`) cannot filter by `provider` (`mock`, `vmware`, `seed`), `get_telemetry_status()` checks only the last 1 hour, and `get_timeline()` folds multi-day buckets into `%H:%M`.
- **Plan:**
  - Add optional `provider` (or `source_mode`: `all | simulated | live`) filter to `MonitoringRepository` and `/api/v1/monitoring/{samples,timeline,history,status}`.
  - Update `get_telemetry_status()` to retrieve the true newest sample timestamp regardless of 1-hour age (`ORDER BY recorded_at DESC LIMIT 1`).
  - Fix `get_timeline()` bucket formatting to include date (`%m-%d %H:%M`) when `hours > 24`.
  - Tag `SeedService` historical samples with `provider="seed"` (or keep filterable) so `live` queries strictly exclude `mock` and `seed` telemetry.

### Workstream 5 — Frontend Simulation, Live & All Sources Switching
- **Problem:** Frontend has no source-mode switcher and mixes live and mock data silently.
- **Plan:**
  - Create a global data-source context/selector (`All Sources`, `Live Infrastructure`, `Simulation Mode`) in the AppShell header / filter bar with explicit visual provenance badges.
  - Pass selected source filter to `/monitoring/timeline`, `/monitoring/samples`, `/monitoring/status`, `/monitoring/history`, and dashboard summaries.
  - In `Live Infrastructure` mode, display truthful empty/awaiting states whenever no real provider (`vmware`) telemetry exists — never fall back to simulated data silently.

### Workstream 6 — Removal of Hardcoded Frontend Mock Data
- **Problem:** `src/lib/mock-data.ts` is still imported by `dashboard.tsx`, `infrastructure.storage.tsx`, `infrastructure.map.tsx`, and `shell.tsx`.
- **Plan:**
  - `dashboard.tsx`: Replace `seriesTimeline()` in Fleet Performance and Network Throughput charts with `monitoringApi.getTimeline()`; replace fake `activities` with real recent alerts/events or connection sync logs; remove hardcoded `"▲ 2 vs. last hour"` delta.
  - `infrastructure.storage.tsx`: Replace `seriesTimeline()` in "Aggregate capacity trend (24h)" with real storage telemetry from `monitoringApi.getTimeline()` / `/samples?metric=storage_utilization` + honest empty state.
  - `infrastructure.map.tsx`: Replace fake `mock-data.ts` servers/VMs and hardcoded fake departments/420 users with real live queries (`serversApi`, `vmsApi`, `storageApi`, `networkApi`, `connectionsApi`).
  - `shell.tsx`: Replace topbar bell unread alert count from `mock-data.ts` with `alertsApi.list()` (unacknowledged count); add `/infrastructure/connections` to `GlobalSearch`; update `AssistantDrawer` to either query live fetched summary/alerts/servers or clearly label itself as a local rule-based helper without citing fake mock hostnames (`axis-compute-042`).
  - `analytics.tsx`: Render or remove the unused `historyData` query; add source-mode compatibility.
  - Deprecate or remove unused exports in `src/lib/mock-data.ts`.

### Workstream 7 — Dashboard Calculation Corrections
- **Problem:** `DashboardService` hardcodes `health_score=95` and returns a hardcoded 12-month forecast (`servers=50 + i*5`).
- **Plan:**
  - Compute `health_score` dynamically from real fleet status (`physical_servers`, `virtual_machines`, unresolved `critical`/`warning` alerts, datastore saturation).
  - Compute `get_capacity_forecast()` from actual current server/VM/storage counts and observed historical utilization growth (falling back to conservative projection seeded from actual DB counts, clearly labeled as modeled).

### Workstream 8 — Telemetry & Alert Correctness
- **Problem:** `monitoring.tsx` flattens `network` and `storage` charts to static inventory averages; `evaluate_alerts()` runs on unvalidated `raw_metrics`.
- **Plan:**
  - Update `monitoring.tsx` chart grouping to extract actual `storage_utilization` and network metrics (`network_throughput` / `throughput_gbps`) when present in `rawSamples`, falling back cleanly only when absent or showing truthful series gaps.
  - Update `TelemetryIngestionService.ingest_from_provider()` so `evaluate_alerts()` only evaluates validated samples (rejecting `NaN`, `Inf`, negative `%`).
  - Fix `PhysicalServer.vm_count` synchronization during `sync_inventory()`.

### Workstream 9 — Multi-Connection Resource Identity
- **Problem:** `sync_inventory()` matches `provider_resource_id` globally without connection scoping, so two connections with overlapping IDs (`host-101`, `vm-1`) overwrite each other; `dedup_key` also omits connection scope; `server_id`/`vm_id`/`ds_id` generation (`SRV-{id}`) can collide or exceed `String(32)` for long IDs.
- **Plan:**
  - Add `connection_id` FK/column (nullable for manually created records) or deterministic connection-scoped `provider_resource_id` + bounded hash-safe `server_id`/`vm_id`/`ds_id` generation (`<= 32` chars).
  - Include connection identifier in alert `dedup_key` (`conn:{conn_id}:{resource_type}:{resource_id}:{metric}`) consistently matching `docs/TELEMETRY_PIPELINE.md`.
  - Add Alembic migration `002_phase8_schema_updates.py` (testing clean upgrade, downgrade, and re-upgrade).

### Workstream 10 — Connection Management UI Improvements
- **Problem:** `infrastructure.connections.tsx` lacks Edit and Enable/Disable actions; `ConnectionService.list_connections()` reports `total=len(items)` instead of true total DB count.
- **Plan:**
  - Add Edit Connection modal/inline editor and Enable/Disable toggle wired to `PUT /api/v1/connections/{id}`.
  - Fix `ConnectionRepository` / `ConnectionService.list_connections()` pagination `total` count.
  - Display connection-level provider badge, sync interval/status, and quick link to filtered telemetry.

### Workstream 11 — VMware Connection Readiness, Security & Worker Hardening
- **Plan:**
  - Decouple credential encryption key: add `credentials_secret_key` (`CREDENTIALS_SECRET_KEY`) to `Settings` in `backend/app/core/config.py` and use it in `get_cipher()` (with documented fallback/migration note for `secret_key`).
  - Apply endpoint validation (`validate_endpoint`) to `ConnectionUpdate` as well as `ConnectionCreate`, and block cloud metadata / link-local addresses (`169.254.0.0/16`, `fe80::/10`) while continuing to allow enterprise RFC 1918 private IPs.
  - Add concurrency protection to `TelemetryWorker` (file PID lock or DB lock table) to prevent duplicate ingestion from overlapping worker processes.
  - Clearly surface VMware REST summary limitation in Connection Diagnostics UI / docs (noting datastore storage telemetry works via REST while live host/VM CPU/memory counters await Phase 9 PerfManager integration).

---

## 3. Testing Requirements

- **Backend (`python backend/run_tests.py`):**
  - Migration tests covering `001` -> `002` upgrade, downgrade, re-upgrade, and existing-row preservation.
  - Dynamic simulation trajectory tests (verifying changing samples over cycles + deterministic test flag).
  - `evaluate_alerts()` validation-gate test (invalid `NaN`/negative samples must not create alerts).
  - Multi-connection inventory isolation test (two connections with identical `host-101` must not collide).
  - `provider` / source-mode filtering tests across `/monitoring/*` endpoints + >1h status lookup + multi-day timeline bucketing.
  - `DashboardService` non-mocked health score & forecast tests.
  - `ConnectionUpdate` SSRF link-local rejection & dedicated `CREDENTIALS_SECRET_KEY` encryption tests.
  - Worker lock / concurrency guard test.
- **Frontend (`npm test`, `npx tsc --noEmit`, `npm run build`):**
  - Mode switcher & provenance truthfulness tests (Simulation vs. Live vs. All Sources).
  - Regression checks for `dashboard.tsx`, `monitoring.tsx`, `analytics.tsx`, `infrastructure.connections.tsx`, `infrastructure.storage.tsx`.

---

## 4. Phase 8 Acceptance Criteria

- [x] `backend/cloudaxis.db` safely migrated to latest Alembic head (`002_phase8_updates`) with all 796 baseline rows preserved and verified.
- [x] Zero imports of `src/lib/mock-data.ts` remain in `dashboard.tsx`, `infrastructure.storage.tsx`, `infrastructure.map.tsx`, or `shell.tsx` (verified zero across all of `src/`).
- [x] `DashboardService.get_dashboard_summary()` and `get_capacity_forecast()` compute values from actual DB inventory/metrics (no hardcoded `95` or `50 + i*5`).
- [x] `MockInfrastructureProvider` supports realistic time-varying metrics while preserving deterministic mode for tests.
- [x] Monitoring endpoints support `provider` / `sourceMode` filtering, >1h `lastIngestionAt`, and multi-day date bucketing.
- [x] Frontend exposes explicit **Simulation / Live / All Sources** switching with truthful empty states in Live mode.
- [x] `monitoring.tsx` plots real `storage_utilization` and `network_throughput` series when available instead of flat inventory snapshots.
- [x] `TelemetryIngestionService` isolates resources per connection, updates `vm_count`, and only evaluates alerts on validated samples.
- [x] `infrastructure.connections.tsx` supports Edit and Enable/Disable actions via `PUT /api/v1/connections/{id}`.
- [x] `CREDENTIALS_SECRET_KEY`, link-local SSRF filtering, `ConnectionUpdate` validation, and `TelemetryWorker` concurrency lock + conditional heartbeat renewal are implemented and tested.
- [x] `SeedService.ensure_initial_simulation_sync()` safely initializes cold-start simulation idempotently when enabled, while `source_filter.py` consistently excludes `NULL`/unknown providers from `simulation` and `live`.
- [x] `dashboard.tsx` renders dedicated loading, error, empty, and stale states cleanly (`evaluateDashboardViewState`).
- [x] All backend tests (**60/60**), frontend tests (**42/42**), `npx tsc --noEmit`, and `npm run build` pass with exit code 0 after final edits.
- [x] `IMPLEMENTATION_MASTER.md`, `IMPLEMENTATION_LOG.md`, and `PHASE_08_PLAN.md` updated accordingly.
