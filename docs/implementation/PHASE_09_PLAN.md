# Phase 9 Implementation Plan — Live vSphere Performance Metrics, Real-Time Streaming & Multi-Cloud Adapters

**Status:** **`PLANNED / NOT STARTED`** *(Preliminary Roadmap)*  
**Prerequisite:** Completion and verification of Phase 8 (`PHASE_08_PLAN.md`).  
**Source:** Derived from CloudAxis project roadmap (`README.md`) and Phase 7 independent architecture review findings.

---

## 1. Objectives

Expand CloudAxis from REST inventory + simulated/datastore telemetry into full-spectrum real-time observability across VMware vSphere compute metrics, multi-cloud providers, live streaming updates, and operational reporting.

---

## 2. Preliminary Scope

### 2.1 Live VMware vSphere Compute & Runtime Metrics
- Address the Phase 7 High Finding: vSphere Automation REST summary endpoints (`/api/vcenter/host`, `/api/vcenter/vm`) do not emit live CPU/memory utilization percentages.
- Integrate VMware Performance Manager (`PerfManager` via SOAP/`pyVmomi` or vCenter `/api/stats/*` endpoints where supported by vSphere 8) behind `VMwareProvider.collect_metrics()` while strictly preserving read-only permissions (`System.Read`).
- Collect host & VM CPU utilization %, memory active/consumed %, disk IOPS/latency, and network Rx/Tx rates.
- *Verification Constraint:* Full live validation remains **blocked until live vCenter Server hardware is available**; unit and contract tests will cover SOAP/REST adapter behavior in the meantime.

### 2.2 Multi-Cloud Provider Adapters
- Implement additional `BaseInfrastructureProvider` adapters registered in `ProviderRegistry`:
  - **AWS CloudWatch / EC2 Adapter** (`aws`) — read-only IAM role/credentials discovering EC2 instances, EBS volumes, and CloudWatch utilization metrics.
  - **Azure Monitor Adapter** (`azure`) — read-only Service Principal discovering VMs, Managed Disks, and Azure Monitor metrics.
  - **Google Cloud Monitoring Adapter** (`gcp`) or **Proxmox VE Adapter** (`proxmox`).
- Extend `infrastructure.connections.tsx` provider forms with provider-specific fields and credential validation.

### 2.3 Real-Time Streaming Monitoring
- Add WebSocket or Server-Sent Events (SSE) telemetry broadcast endpoint in FastAPI fed by `TelemetryIngestionService` / `TelemetryWorker` completions.
- Update `monitoring.tsx` and `dashboard.tsx` to subscribe to real-time updates alongside TanStack Query cache invalidation.

### 2.4 Real Operational Reports & Persisted Settings
- Replace toast-only placeholders in `src/routes/reports.tsx` with backend report generation endpoints supporting downloadable CSV and JSON/PDF operational summaries from real database state.
- Replace toast-only placeholders in `src/routes/settings.tsx` with a persisted `workspace_settings` model and Admin-only `GET`/`PUT /api/v1/settings` APIs (backing alert thresholds, retention days, workspace name, etc.).

### 2.5 Deep Topology Map
- Evolve `infrastructure.map.tsx` into an interactive dependency graph linking **Connections -> Clusters/Locations -> Physical Hosts -> VMs -> Datastores & Networks** with live health status drill-down.

---

## 3. Target Verification Gates (To Be Defined in Detail Before Execution)

- [ ] Mocked unit/integration tests for any new provider adapters (`aws`, `azure`, `proxmox`, vSphere `PerfManager`).
- [ ] WebSocket/SSE stream tests with RBAC token authentication.
- [ ] Real file download/export validation for Reports endpoints.
- [ ] Persisted Settings RBAC & runtime reload tests.
- [ ] Full regression pass across backend, frontend, TypeScript, and Vite build.
