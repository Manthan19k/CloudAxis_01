# CloudAxis — Implementation Log

Chronological engineering log of all development phases, inspections, bug fixes, schema updates, test executions, and repository milestones.

> **Maintenance Rule:** Every implementation, bug-fix, refactoring, or audit task MUST append a new entry below (newest at the bottom, or clearly dated) following the required template. Never mark unverified features as verified, and always label historical test results as **Historical**.

---

## Standard Entry Template

```markdown
## [YYYY-MM-DD] — <Phase or Task Name>
- **Objective:**
- **Prompt / Task Description:**
- **Files Created:**
- **Files Modified:**
- **Files Deleted:**
- **Backend Changes:**
- **Frontend Changes:**
- **Database / Migration Changes:**
- **API Changes:**
- **Security Changes:**
- **Tests Executed & Actual Results:**
- **Issues Discovered:**
- **Issues Resolved:**
- **Remaining Limitations:**
- **Git Commit Hash:**
- **Next Recommended Action:**
```

---

## [2026-10-26 to 2026-11-11] — Phases 1–4: Foundation, Auth Restoration, API Normalization & Initial Live Wiring
- **Objective:** Establish the React/Vite/TanStack frontend and FastAPI/SQLAlchemy async backend, normalize API contracts, and connect core/operational views to backend APIs.
- **Prompt / Task Description:** Baseline UI creation, backend scaffolding, session restoration, contract normalization (`camelCase` aliases), and Phase 4A/4B live API integration.
- **Files Created / Modified:** Historical baseline commits across `backend/app/` and `src/`.
- **Files Deleted:** None recorded in recent history.
- **Backend Changes:** Implemented FastAPI models, repositories, services, SeedService, and REST endpoints for auth, servers, VMs, storage, network, alerts, monitoring, inventory, users, and dashboard.
- **Frontend Changes:** Wired servers, VMs, storage cards, network devices, alerts, inventory, and users tables to live backend APIs via `src/lib/api.ts`.
- **Database / Migration Changes:** SQLite `backend/cloudaxis.db` initialized via `Base.metadata.create_all` and `SeedService.seed_all()` (10 tables, seeded demo records).
- **API Changes:** Standardized paginated list responses (`items`, `total`, `page`, `pageSize`, `pages`) and camelCase Pydantic field aliases.
- **Security Changes:** Initial JWT login/register/refresh flows implemented.
- **Tests Executed & Actual Results:** *Historical — prior to Phase 6 test harness creation.*
- **Issues Discovered:** Dashboard charts, storage trend, topology map, and analytics trend still relied on `src/lib/mock-data.ts`; RBAC and public registration hardening needed.
- **Issues Resolved:** Resolved initial API contract mismatches between FastAPI snake_case models and React camelCase types.
- **Remaining Limitations:** `mock-data.ts` remained active in `dashboard.tsx`, `analytics.tsx`, `infrastructure.storage.tsx`, `infrastructure.map.tsx`, and `shell.tsx`.
- **Git Commit Hash:** `24d5ad7`, `01961c8`, `b2af9e4`, `c49483e`, `47e2406`, `2442d4b`, `d6d1ebe`, `30d29c8`
- **Next Recommended Action:** Harden authentication and implement Role-Based Access Control (Phase 5).

---

## [2026-11-11] — Phase 5: Authentication Hardening, RBAC Enforcement & Roles Management
- **Objective:** Lock down public registration, enforce backend and frontend RBAC across all resources, and deliver live Roles management.
- **Prompt / Task Description:** Phase 5A auth hardening + 5B backend RBAC + 5C frontend authorization + 5D live Roles management UI.
- **Files Created:** `src/lib/permissions.ts`
- **Files Modified:** 18 backend files (`api/*.py`, `dependencies.py`, `core/config.py`, `core/security.py`, `core/exceptions.py`, `repositories/user.py`, `schemas/user.py`, `services/auth_service.py`, `services/user_service.py`) and 10 frontend files (`shell.tsx`, `api.ts`, `alerts.tsx`, `infrastructure.servers.tsx`, `infrastructure.vms.tsx`, `roles.tsx`, `settings.tsx`, `users.tsx`).
- **Files Deleted:** None.
- **Backend Changes:** Added `require_admin`, `require_engineer_or_admin`, `require_operational_write`, `require_authenticated`; pinned `/auth/register` to `viewer`; blocked inactive user login/refresh; prevented demotion/deletion of the last active admin.
- **Frontend Changes:** Added permission guards and disabled/hidden controls based on role; wired `/roles` page to live user role updates.
- **Database / Migration Changes:** None.
- **API Changes:** Enforced 401/403 responses across all protected endpoints.
- **Security Changes:** Eliminated admin privilege escalation via public registration; enforced active-account checks throughout token lifecycle.
- **Tests Executed & Actual Results:** *Historical (not re-executed in current session):* Reported 38/38 security tests passed, Python compile OK, TypeScript OK, production build OK prior to commit.
- **Issues Discovered:** Dedicated automated regression runner, structured logging, health probes, and monitoring freshness checks still needed.
- **Issues Resolved:** Fixed privilege boundaries across API and UI routes.
- **Remaining Limitations:** Frontend lacked dedicated test suite runner and monitoring freshness detection.
- **Git Commit Hash:** `39f199b` (`feat(security): implement comprehensive RBAC, authentication hardening, and live roles management`)
- **Next Recommended Action:** Build automated backend/frontend test suites, health probes, and monitoring reliability (Phase 6).

---

## [2026-11-17] — Phase 6: Integration Testing, Reliability & Production Readiness
- **Objective:** Add automated integration tests, structured logging, health probes, monitoring freshness verification, and production deployment documentation.
- **Prompt / Task Description:** Implement Phase 6 reliability hardening, test suites, audit fixes, and telemetry freshness indicator.
- **Files Created:** `DEPLOYMENT.md`, `backend/alembic/versions/.gitkeep`, `backend/app/core/logging.py`, `backend/run_tests.py`, `backend/tests/*` (8 files), `src/lib/permissions-core.ts`, `src/lib/telemetry.ts`, `tests/api_client.test.ts`, `tests/monitoring_freshness.test.ts`, `tests/permissions.test.ts`
- **Files Modified:** `.env.example`, `backend/.env.example`, `backend/app/api/health.py`, `backend/app/main.py`, `backend/app/models/user.py`, `backend/app/repositories/monitoring.py`, `backend/app/schemas/health.py`, `backend/app/services/alert_service.py`, `backend/app/services/dashboard_service.py`, `backend/app/services/seed_service.py`, `package.json`, `src/lib/api.ts`, `src/routes/analytics.tsx`, `src/routes/monitoring.tsx`
- **Files Deleted:** None.
- **Backend Changes:** Added `/health` and `/health/db` readiness probe, `StructuredLoggingMiddleware` with `X-Request-ID` sanitization and credential redaction, production `SECRET_KEY` validator, isolated in-memory test runner (`backend/run_tests.py`).
- **Frontend Changes:** Added loading/error skeletons, 15-minute `evaluateTelemetryFreshness()` indicator in `monitoring.tsx` (`Connecting`, `Disconnected`, `No Telemetry`, `Stale`, `Live`), `npm test` harness.
- **Database / Migration Changes:** Prepared `backend/alembic/versions/.gitkeep` directory; no migration script yet.
- **API Changes:** Standardized health probe schemas (`HealthResponse`, `DbHealthResponse`).
- **Security Changes:** Secret redaction in logs (`[REDACTED]`), CRLF-safe `X-Request-ID` validation, production startup rejection of weak `SECRET_KEY`.
- **Tests Executed & Actual Results:** *Historical (not re-executed in Phase 6 commit state today):* 30/31 backend tests and 30 frontend tests verified at Phase 6 close.
- **Issues Discovered:** Monitoring still relied on seeded metrics; no external infrastructure connector or Alembic baseline script existed yet.
- **Issues Resolved:** Prevented stale historical metrics in `monitoring.tsx` from being displayed as `Live`.
- **Remaining Limitations:** PostgreSQL 15+ dialect configured/documented only (not tested against live PostgreSQL); `dashboard.tsx` and `analytics.tsx` still lacked external telemetry provider integration.
- **Git Commit Hash:** `e15690a` (`feat(phase-6): harden reliability, monitoring, and production readiness`)
- **Next Recommended Action:** Implement provider abstraction, VMware REST client, telemetry ingestion worker, and Alembic baseline (Phase 7).

---

## [2026-11-19] — Phase 7: Real Infrastructure Integration & Telemetry Intelligence
- **Objective:** Introduce a provider-agnostic infrastructure integration architecture, read-only VMware vSphere REST client, deterministic mock provider, encrypted connection management, telemetry ingestion pipeline, background daemon worker, Alembic baseline, and truthful analytics timeline.
- **Prompt / Task Description:** Execute Phase 7A–7J, conduct read-only independent review, and create separate Phase 7 commit and push.
- **Files Created (28):** `backend/alembic/versions/001_initial_phase7_baseline.py`, `backend/app/api/connections.py`, `backend/app/integrations/{base,exceptions,mock,registry,schemas}.py`, `backend/app/integrations/vmware/{__init__,client,exceptions,mapper,provider,schemas}.py`, `backend/app/models/connection.py`, `backend/app/repositories/connection.py`, `backend/app/schemas/connection.py`, `backend/app/services/{connection_service,telemetry_service}.py`, `backend/app/workers/telemetry_worker.py`, `backend/run_worker.py`, `backend/tests/{test_connections_api,test_migration,test_provider_integration,test_telemetry_pipeline}.py`, `docs/{TELEMETRY_PIPELINE,VMWARE_INTEGRATION}.md`, `src/routes/infrastructure.connections.tsx`, `tests/connections_and_telemetry.test.ts`
- **Files Modified (26):** `.env.example`, `DEPLOYMENT.md`, `backend/.env.example`, `backend/alembic/env.py`, `backend/app/{api/monitoring,core/config,dependencies,integrations/__init__,main}.py`, `backend/app/models/{__init__,alert,monitoring,server,storage,vm}.py`, `backend/app/repositories/{alert,monitoring,server,storage,vm}.py`, `backend/app/schemas/monitoring.py`, `backend/app/services/monitoring_service.py`, `src/components/app/shell.tsx`, `src/lib/api.ts`, `src/routeTree.gen.ts`, `src/routes/analytics.tsx`
- **Files Deleted:** None.
- **Backend Changes:** Implemented `BaseInfrastructureProvider`, `ProviderRegistry`, AES-256 Fernet credential encryption, async read-only `VMwareClient`/`VMwareProvider`, `MockInfrastructureProvider`, `ConnectionService`, `TelemetryIngestionService` (validation, inventory sync, deduplicated alerts with 5% hysteresis), `TelemetryWorker`, and historical monitoring endpoints (`/samples`, `/timeline`, `/status`, `/history`).
- **Frontend Changes:** Added `/infrastructure/connections` management view (Admin create/delete, Engineer/Admin test & sync, Viewer read-only); updated `analytics.tsx` to fetch `/monitoring/timeline` and render truthful empty states instead of `seriesTimeline`.
- **Database / Migration Changes:** Added `InfrastructureConnection` model and extended `MetricSample`, `Alert`, `PhysicalServer`, `VirtualMachine`, and `Datastore`; authored `001_initial_phase7_baseline.py`; updated `alembic/env.py` to honor `sqlalchemy.url` overrides.
- **API Changes:** Added `/api/v1/connections/` CRUD + `/test` + `/sync`; added `/api/v1/monitoring/{samples,timeline,status,history}`.
- **Security Changes:** Enforced `GET`/`HEAD`-only requests in `VMwareClient`; masked connection passwords (`hasPassword`); enforced RBAC on `/connections/`; added endpoint scheme check (`file://`, `gopher://`).
- **Tests Executed & Actual Results:** *Historical — executed 2026-11-19 prior to commit `b4430b4`:*
  - `python -m compileall -q backend/app backend/tests`: exit 0
  - `python backend/run_tests.py`: **53/53 passed** (136.12s, `cloudaxis.db` untouched)
  - `npm test`: **36/36 passed** (232.79ms)
  - `npx tsc --noEmit`: 0 errors
  - `npm run build`: built successfully (exit 0)
- **Issues Discovered (Identified in Phase 7 Independent Review):**
  - High: vSphere REST summary endpoints (`/api/vcenter/host`, `/api/vcenter/vm`) do not return real-time CPU/memory utilization percentages.
  - Medium: Fernet encryption derives from JWT `secret_key` instead of dedicated `CREDENTIALS_SECRET_KEY`; `TelemetryWorker` lacks concurrency locking.
  - Low: Multi-day timeline buckets fold into `%H:%M`; link-local `169.254.0.0/16` SSRF filter missing.
- **Issues Resolved:** Fixed `alembic/env.py` URL override isolation so migration tests do not touch `backend/cloudaxis.db`; cleaned trailing whitespace in migration/client files before commit.
- **Remaining Limitations:** Live vCenter hardware integration **not verified** (tested via mocks only); PostgreSQL 15+ **not verified**; local `backend/cloudaxis.db` remained on pre-Phase-7 schema (not migrated during Phase 7 to preserve baseline records).
- **Git Commit Hash:** `b4430b4` (`feat(phase-7): integrate infrastructure providers and telemetry intelligence`)
- **Next Recommended Action:** Conduct read-only project state audit and plan Phase 8 remediation & simulation/live mode work.

---

## [2026-12-05] — Read-Only State Inspection
- **Objective:** Independently verify exact Git state, Phase 7 completion status, provider/telemetry implementations, dynamic simulation capability, frontend Simulation/Live switching, and existing bugs before Phase 8 planning.
- **Prompt / Task Description:** Read-only repository and SQLite inspection prior to resuming development.
- **Files Created / Modified / Deleted:** None (strictly read-only inspection).
- **Backend / Frontend / DB / API / Security Changes:** None.
- **Tests Executed & Actual Results:** Read-only Git checks (`git branch --show-current`, `git log -5 --oneline`, `git status -sb`), PowerShell `Select-String` mock/config scan across `src/` and `backend/app/`, read-only `sqlite3` (`mode=ro`) schema & row-count inspection of `backend/cloudaxis.db`, and Python inspection of `backend/.env` key presence.
- **Issues Discovered:**
  1. `backend/cloudaxis.db` still contains only the 10 pre-Phase-7 tables (796 rows) and lacks `infrastructure_connections`, `alembic_version`, and all Phase 7 columns, while `backend/.env` sets `SEED_ON_STARTUP=true` and `DATABASE_URL="sqlite+aiosqlite:///./cloudaxis.db"` (`create_all` will not alter existing tables).
  2. `MockInfrastructureProvider` and `SeedService.seed_monitoring()` generate static/one-time values with no dynamic evolution over time.
  3. Frontend has no Simulated vs. Live vs. All Sources switcher; `dashboard.tsx`, `infrastructure.storage.tsx`, `infrastructure.map.tsx`, and `shell.tsx` still import `src/lib/mock-data.ts`.
  4. `DashboardService` still hardcodes `health_score=95` and a hardcoded 12-month forecast.
  5. `monitoring.tsx` ignores persisted `storage_utilization`/`network` series and flattens both charts to static current inventory averages.
  6. `TelemetryIngestionService.ingest_from_provider()` passes unvalidated `raw_metrics` to `evaluate_alerts()`; `sync_inventory()` lacks connection scoping and does not update `PhysicalServer.vm_count`.
  7. `MonitoringService.get_telemetry_status()` only searches the last 1 hour (`lastIngestionAt` becomes `None` if older than 1h); monitoring APIs lack a `provider` query filter.
  8. `backend/app/core/config.py` Phase 7 settings (`vmware_*`, `alert_*_threshold`, `telemetry_retention_days`) are unused at runtime; `ConnectionUpdate` skips endpoint validation; `ConnectionService.list_connections()` returns `total=len(items)`; `infrastructure.connections.tsx` lacks Edit/Enable controls; `reports.tsx` and `settings.tsx` are toast-only placeholders.
- **Issues Resolved:** None (read-only audit).
- **Remaining Limitations:** Live vCenter hardware and live PostgreSQL remain unavailable in this environment.
- **Git Commit Hash:** `b4430b4` (clean tracked tree; untracked showcase media preserved).
- **Next Recommended Action:** Establish permanent implementation documentation under `docs/implementation/` and define `PHASE_08_PLAN.md`.

---

## [2026-12-05] — Permanent Implementation Documentation System Setup
- **Objective:** Establish a permanent, versioned implementation documentation system inside `docs/implementation/` incorporating verified project state, historical logs, Phase 8–10 roadmaps, and mandatory documentation update rules.
- **Prompt / Task Description:** Inspect existing docs/structure and create `docs/implementation/{README.md,IMPLEMENTATION_MASTER.md,IMPLEMENTATION_LOG.md,PHASE_08_PLAN.md,PHASE_09_PLAN.md,PHASE_10_PLAN.md}` without modifying code, database, or showcase assets, and without committing/pushing.
- **Files Created:**
  - `docs/implementation/README.md`
  - `docs/implementation/IMPLEMENTATION_MASTER.md`
  - `docs/implementation/IMPLEMENTATION_LOG.md`
  - `docs/implementation/PHASE_08_PLAN.md`
  - `docs/implementation/PHASE_09_PLAN.md`
  - `docs/implementation/PHASE_10_PLAN.md`
- **Files Modified:** None.
- **Files Deleted:** None.
- **Backend / Frontend / Database / API / Security Changes:** None (documentation-only task).
- **Tests Executed & Actual Results:** Documentation-only task; application test suites were not re-executed. Verified directory tree, existing `docs/` files (`VMWARE_INTEGRATION.md`, `TELEMETRY_PIPELINE.md`), `README.md`, `BACKEND_SETUP.md`, and consistency against verified inspection findings.
- **Issues Discovered:** Minor documentation drift exists in pre-existing `docs/TELEMETRY_PIPELINE.md` (describes `dedup_key` format `conn:{id}:res:...` and `ix_metric_samples_lookup`, whereas Phase 7 code implements `{resource_type}:{resource_id}:{metric}` and `ix_metric_samples_metric_recorded_at`); preserved existing file untouched per task safety rules and noted discrepancy in `IMPLEMENTATION_MASTER.md`.
- **Issues Resolved:** Created permanent engineering tracking, mandatory update workflow, and Phase 8–10 roadmaps.
- **Remaining Limitations:** Phase 8 implementation is `PLANNED / NOT STARTED`; no code changes or database schema alignment performed yet.
- **Git Commit Hash:** Uncommitted working tree changes on top of `b4430b4` (per instruction: do not commit or push).
- **Next Recommended Action:** Review and approve `PHASE_08_PLAN.md`, then execute Phase 8 implementation starting with safe SQLite schema alignment for `backend/cloudaxis.db`.

---

## [2026-12-05 to 2026-12-06] — Phase 8: Reliable Simulation & Infrastructure Intelligence (Incl. Audit Remediation)
- **Objective:** Align `backend/cloudaxis.db` safely to Phase 7+8 schema, upgrade `MockInfrastructureProvider` into a dynamic correlated simulator with safe cold-start initialization, enforce strict `Simulation`/`Live`/`All Sources` separation across APIs and frontend, remove all remaining `src/lib/mock-data.ts` imports from UI routes/shell, compute real DB health scores and capacity forecasts with proper loading/error/empty/stale dashboard states, harden ingestion/worker lease heartbeat/SSRF/secret separation, and expose connection Edit & Enable/Disable management.
- **Prompt / Task Description:** Execute complete CloudAxis Phase 8 milestone and remediate independent audit findings as one unified Phase 8 milestone without creating sub-phases or committing/pushing.
- **Files Created (9 Phase 8 source/migration files + scratch backup):**
  - Initial Phase 8 (`8` files): `backend/alembic/versions/002_phase8_schema_updates.py`, `backend/app/core/schema_migration.py`, `backend/app/core/source_filter.py`, `backend/app/models/worker_lease.py`, `backend/app/repositories/worker_lease.py`, `src/components/app/source-badge.tsx`, `src/lib/source-mode-core.ts`, `src/lib/source-mode.tsx`
  - Post-audit helper (`1` file): `src/lib/dashboard-state.ts`
- **Files Modified (76 non-documentation tracked files + 4 implementation documentation files = 80 tracked files in `git status --short`):**
  - Backend core/config/deps/main (`6`): `backend/.env.example`, `backend/app/core/{config,database}.py`, `backend/app/{dependencies,main}.py`
  - Backend models/migrations (`9`): `backend/app/models/{__init__,alert,connection,inventory,monitoring,network,server,storage,vm}.py`
  - Backend integrations/worker (`6`): `backend/app/integrations/{__init__,base,mock,registry,schemas}.py`, `backend/app/workers/telemetry_worker.py`
  - Backend repositories/schemas/services/APIs (`39`): `backend/app/repositories/{alert,connection,inventory,monitoring,network,server,storage,vm}.py`, `backend/app/schemas/{alert,connection,health,inventory,monitoring,network,server,storage,vm}.py`, `backend/app/services/{alert_service,connection_service,dashboard_service,inventory_service,monitoring_service,network_service,seed_service,server_service,storage_service,telemetry_service,vm_service}.py`, `backend/app/api/{alerts,dashboard,inventory,monitoring,network,servers,storage,vms}.py`
  - Backend tests (`5`): `backend/tests/{test_connections_api,test_migration,test_provider_integration,test_services,test_telemetry_pipeline}.py`
  - Frontend app & tests (`15`): `src/main.tsx`, `src/lib/api.ts`, `src/components/app/shell.tsx`, `src/routes/{dashboard,monitoring,analytics,alerts,inventory,infrastructure.connections,infrastructure.map,infrastructure.network,infrastructure.servers,infrastructure.storage,infrastructure.vms}.tsx`, `tests/connections_and_telemetry.test.ts`
  - Implementation docs (`4`): `docs/implementation/{IMPLEMENTATION_LOG,IMPLEMENTATION_MASTER,PHASE_08_PLAN,README}.md`
- **Files Deleted:** None (`src/lib/mock-data.ts` retained unused/unimported in workspace).
- **Backend Changes:** Upgraded `MockInfrastructureProvider` with deterministic/dynamic step modes, correlated VM->Host->Datastore->Network profiles, and `vm-204` spike/recovery wave; wired `WorkerLeaseRepository` (`try_acquire`, conditional owner/non-expired `renew`, `owner_id`-scoped `release`), async `_heartbeat_loop` renewal during `TelemetryWorker.run_single_iteration()`, and `MetricSample` retention pruning; scoped inventory identities, `vm_count` sync, and alert deduplication per `connection_id` in `TelemetryIngestionService`; moved alert evaluation strictly after sample validation; made `source_filter.py` consistent across `provider` and `sourceMode` (strictly excluding `NULL`/unknown providers from both `simulation` and `live`); replaced mocked `DashboardService` score and forecast with real DB aggregations + transparent breakdown and empty-state messaging; normalized `SeedService` units to `"%"` and added idempotent `ensure_initial_simulation_sync()` on startup when `SIMULATION_ENABLED=true`.
- **Frontend Changes:** Added global `SourceModeProvider` (`simulation` default, `live`, `all`) with header switcher and `SourceBadge` (`SIMULATED`, `LIVE`, `MIXED SOURCES`); removed all `mock-data.ts` imports across `src/`; updated `dashboard.tsx` with `Skeleton` loading, error/retry card, stale warning banner, and empty-mode state via `evaluateDashboardViewState()`; updated `monitoring.tsx` to plot all 4 metric streams chronologically; added `24h`/`7d` toggle, `historyData.stats`, and forecast empty state to `analytics.tsx`; added Edit form, Enable/Disable toggle, 6 connection states, explicit `Simulated` badge on `mock` connections, and VMware REST capability notice to `infrastructure.connections.tsx`.
- **Database / Migration Changes:** Backed up `backend/cloudaxis.db` first (`cloudaxis.db.bak_20261205_193658`, 385,024 bytes, 796 baseline rows intact); aligned legacy schema to Phase 7 and ran Alembic migration to `002_phase8_updates` (13 tables, 77 indexes); preserved all 796 original rows intact and executed single idempotent cold-start simulation sync on `CONN-SIM-001` (`7` physical_servers, `10` virtual_machines, `5` datastores, `5` network_devices, `6` alerts, `751` metric_samples, confirmed zero duplicates on second boot).
- **API Changes:** Added consistent `sourceMode` / `provider` query filtering across resource, dashboard, and monitoring endpoints (`/servers`, `/vms`, `/storage`, `/network`, `/alerts`, `/inventory`, `/dashboard/{summary,forecast}`, `/monitoring/{recent,samples,timeline,status,history,device}`); fixed `monitoring/status` `lastIngestionAt` lookup beyond 1h and multi-day `%m-%d %H:00` timeline bucketing; fixed `ConnectionService` paginated `total`.
- **Security Changes:** Decoupled credential encryption into `CREDENTIALS_SECRET_KEY` (with legacy `secret_key` fallback in `decrypt_secret`); enforced SSRF protection (blocking `169.254.0.0/16`, link-local, userinfo, non-HTTP schemes) on both `ConnectionCreate` and `ConnectionUpdate`.
- **Tests Executed & Actual Results (Re-run after all final audit-remediation code edits):**
  - `python -m compileall -q backend/app backend/tests`: **exit 0**
  - `python backend/run_tests.py`: **60/60 passed** in 156.50s (`0` failures, `0` errors; `cloudaxis.db` tamper guard **PASSED**)
  - `npm test`: **42/42 passed** across 18 suites (462.96ms)
  - `npx tsc --noEmit`: **exit 0** (0 errors)
  - `npm run build`: **exited 0** (`built in 1.24s`)
  - Cold-start idempotency & endpoint probe against `backend/cloudaxis.db`: Boot 1 synced `CONN-SIM-001` cleanly (`SIMULATED`, `dataStatus='ok'`; `live` returned `dataStatus='empty'`, `hasData=False`); Boot 2 confirmed identical row counts (`7` servers, `751` samples) and `/health/db` `200`.
- **Issues Resolved:** All Phase 7 inspection findings and all low-priority Phase 8 audit findings (worker lease heartbeat renewal, cold-start simulation idempotency, strict `source_filter.py` `NULL` handling, dashboard loading/error/empty/stale UI states, documentation parity & file count accuracy).
- **Remaining Limitations:** Live vCenter hardware integration (including Phase 9 PerfManager compute counters) and live PostgreSQL deployment remain unverified due to unavailable infrastructure; `reports.tsx` and `settings.tsx` backend persistence remain scheduled for Phase 9.
- **Git Commit Hash:** Uncommitted working tree changes on `main` (atop `7683090`; awaiting commit approval).
- **Next Recommended Action:** Stage explicitly listed Phase 8 files (excluding showcase media assets and `backend/cloudaxis.db`) and commit Phase 8, then begin Phase 9.
