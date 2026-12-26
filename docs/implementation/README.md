# CloudAxis Implementation Documentation

This directory (`docs/implementation/`) is the permanent engineering record and architectural source of truth for **CloudAxis — Enterprise Infrastructure Intelligence Platform**.

---

## Directory Contents

| File | Purpose |
|---|---|
| [`IMPLEMENTATION_MASTER.md`](./IMPLEMENTATION_MASTER.md) | Living architecture reference, system inventory, security model, completed phases, verified status matrix, known limitations, and roadmap. |
| [`IMPLEMENTATION_LOG.md`](./IMPLEMENTATION_LOG.md) | Chronological log of all phases, inspections, bug fixes, schema changes, test executions, and Git commits. |
| [`PHASE_08_PLAN.md`](./PHASE_08_PLAN.md) | Detailed implementation plan and verified acceptance checklist for **Phase 8: Reliable Simulation Mode & Live-Provider Readiness** (**`COMPLETED — Merged & Pushed (9d909f8)`**). |
| [`PHASE_09_PLAN.md`](./PHASE_09_PLAN.md) | Architectural plan and acceptance checklist for **Phase 9: Live Infrastructure Integration & Advanced Monitoring** (**`IMPLEMENTED — Mock/SQLite Verified (Live vCenter & PostgreSQL 15+ Pending)`**). |
| [`PHASE_10_PLAN.md`](./PHASE_10_PLAN.md) | Preliminary roadmap for **Phase 10: Enterprise Scale, Predictive Intelligence & Notification Delivery** (`PLANNED / NOT STARTED`). |

### Related Existing Operational Documentation
- Root overview & setup: [`../../README.md`](../../README.md), [`../../BACKEND_SETUP.md`](../../BACKEND_SETUP.md)
- Production deployment & operations: [`../../DEPLOYMENT.md`](../../DEPLOYMENT.md)
- VMware vSphere integration specification: [`../VMWARE_INTEGRATION.md`](../VMWARE_INTEGRATION.md)
- Telemetry ingestion & alerting pipeline: [`../TELEMETRY_PIPELINE.md`](../TELEMETRY_PIPELINE.md)

---

## Mandatory Documentation Maintenance Rule

Documentation maintenance is an obligatory part of **every** CloudAxis implementation task (new phase, feature, bug fix, or refactoring). Every development cycle MUST follow this workflow:

1. **Read** `docs/implementation/IMPLEMENTATION_MASTER.md`, `IMPLEMENTATION_LOG.md`, and the active `PHASE_XX_PLAN.md` before modifying code.
2. **Understand** the current project state, constraints, and prior architectural decisions.
3. **Implement** only the requested scope without breaking existing functionality or unrelated assets.
4. **Run** relevant automated tests and build/type checks and record exact observed outputs.
5. **Update** `IMPLEMENTATION_LOG.md` with a complete chronological entry covering files changed, backend/frontend/DB/API/security impacts, tests executed, issues found/resolved, and commit hash (only if committed).
6. **Update** `IMPLEMENTATION_MASTER.md` whenever architecture, features, APIs, database schema, security controls, known issues, or project status change.
7. **Update** the active `PHASE_XX_PLAN.md` with implementation progress and acceptance checklist statuses (`[x]` only when verified).
8. **Record** any incomplete work, partial implementations, or external/hardware blockers honestly.
9. **Label historical evidence accurately** — never present historical test runs as current runs, and never claim an integration works against live hardware unless tested against real hardware.

---

## Verification Status Taxonomy

All documentation in this folder distinguishes capabilities using five explicit states:

- **Implemented and verified**: Code exists and behavior was directly verified via tests or inspection against running/test environments.
- **Implemented but not verified**: Code exists in the repository, but end-to-end execution against the target runtime or external service has not been tested.
- **Partially implemented**: Core scaffolding or some paths exist, while required behaviors, UI wiring, or edge cases remain incomplete.
- **Not implemented**: Feature is planned or documented in roadmaps/configs only and does not exist in runtime code.
- **Blocked by unavailable hardware or external access**: Verification or completion requires physical infrastructure (e.g., live VMware vCenter Server, live PostgreSQL 15+ instance) not available in this environment.
