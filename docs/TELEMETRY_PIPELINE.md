# CloudAxis — Telemetry Ingestion Pipeline & Analytics Architecture

## 1. Pipeline Architecture Overview

The CloudAxis telemetry pipeline handles high-throughput asynchronous collection, normalization, validation, persistent time-series storage, inventory synchronization, and alert evaluation.

```
+-----------------------------------------------------------------------------------------+
|                                Telemetry Polling Cycle                                  |
|                                                                                         |
|  +--------------------+     +------------------------+     +-------------------------+  |
|  |  VMwareProvider    |     |  MockInfrastructure    |     | Future Cloud Providers  |  |
|  |   (vSphere REST)   |     |       Provider         |     |  (AWS, Proxmox, Azure)  |  |
|  +---------+----------+     +-----------+------------+     +------------+------------+  |
|            |                            |                               |               |
|            +----------------------------+-------------------------------+               |
|                                         |                                               |
|                                         v                                               |
|                    +-----------------------------------------+                          |
|                    | Raw Provider Output: Hosts, VMs, Metrics|                          |
|                    +--------------------+--------------------+                          |
|                                         |                                               |
|                                         v                                               |
|                    +-----------------------------------------+                          |
|                    |     Data Normalization Layer            |                          |
|                    |   (NormalizedMetricSample Dataclasses)  |                          |
|                    +--------------------+--------------------+                          |
|                                         |                                               |
|                                         v                                               |
|                    +-----------------------------------------+                          |
|                    |    TelemetryIngestionService            |                          |
|                    |   - Bounds Validation (0.0 to 100.0%)   |                          |
|                    |   - Timestamp Freshness Checks          |                          |
|                    |   - Composite Index Metric Ingestion    |                          |
|                    |   - Inventory Auto-Sync (Hosts/VMs/DS)  |                          |
|                    |   - Deduplicated Threshold Alerts       |                          |
|                    +--------------------+--------------------+                          |
|                                         |                                               |
|                                         v                                               |
|                    +-----------------------------------------+                          |
|                    | Relational & Time-Series Storage        |                          |
|                    | (metric_samples, alerts, servers, vms)  |                          |
|                    +-----------------------------------------+                          |
+-----------------------------------------------------------------------------------------+
```

---

## 2. Ingestion & Validation Engine

All metric samples pass through the `TelemetryIngestionService` before persistence.

### 2.1 Sample Validation
Every sample must satisfy strict criteria:
- **Identifier Check**: Valid non-empty `metric_name` and `resource_id`.
- **Value Bounds**: Metric values must be non-null, finite numbers (not NaN or Infinity). Percentage-based metrics (`cpu_usage_pct`, `memory_usage_pct`, `disk_usage_pct`) are bounded between `0.0` and `100.0`.
- **Timestamp Validation**: Must be a valid timezone-aware or UTC timestamp. Samples older than 24 hours or in the future are flagged.

### 2.2 Storage & Indexing Strategy
Samples are persisted in the `metric_samples` table. Two strategic compound indexes ensure high query performance across historical aggregations:
- `ix_metric_samples_lookup`: `(provider, metric_name, collected_at)` — optimized for dashboard timelines.
- `ix_metric_samples_resource`: `(resource_type, resource_id, collected_at)` — optimized for individual server/VM resource drill-down views.

---

## 3. Inventory Synchronization

During each collection run, discovered inventory items are reconciled against existing database entities:
1. **Host Discovery**: Matched on `provider_resource_id` (e.g., `host-12`). If absent, a new `PhysicalServer` record is provisioned with CPU, RAM, and status. If present, hardware capacity and `last_sync_at` are refreshed.
2. **Virtual Machine Discovery**: Matched on `provider_resource_id` (e.g., `vm-45`). Automatically registers or updates `VirtualMachine` records.
3. **Datastore Discovery**: Matched on `provider_resource_id`. Automatically reconciles storage pool volume entries.

---

## 4. Intelligent Alerting & Hysteresis

The ingestion pipeline evaluates metric thresholds in real time to prevent notification fatigue and flapping.

### 4.1 Evaluation Rules
| Metric | Warning Threshold | Critical Threshold | Severity |
|---|---|---|---|
| `cpu_usage_pct` | > 80.0% | > 90.0% | Warning / Critical |
| `memory_usage_pct` | > 85.0% | > 95.0% | Warning / Critical |
| `disk_usage_pct` | > 85.0% | > 90.0% | Warning / Critical |

### 4.2 Deduplication Keys (`dedup_key`)
Alerts generate a deterministic deduplication key:
```
conn:{connection_id}:res:{resource_id}:metric:{metric_name}
```
If an active alert already exists with this key:
- It is updated with the latest observed value and timestamp.
- No duplicate alert record is created.

### 4.3 Flapping Prevention via 5% Hysteresis
To prevent rapid triggering and resolving when a metric fluctuates near a threshold (e.g., 80.1% -> 79.9% -> 80.2%):
- **Trigger**: Value exceeds threshold (e.g., `80.0%`).
- **Resolution**: Alert auto-resolves **only when the metric drops 5.0% below the threshold** (e.g., below `75.0%`).
- When cleared, the alert status is transitioned to `resolved` with a timestamp in `resolved_at`.

---

## 5. Background Telemetry Daemon

The telemetry worker runs independently from the HTTP API server:

```bash
# Run daemon polling every 60 seconds
python backend/run_worker.py --interval 60

# Run a single pass and exit (exit code 0 on success)
python backend/run_worker.py --once
```

### Signal Handling & Graceful Termination
The worker captures `SIGINT` and `SIGTERM` signals, completing any in-flight batch transaction and updating connection state to `disconnected` before terminating cleanly.

---

## 6. Truthful Telemetry Presentation

CloudAxis enforces strict data truthfulness:
- **No Simulated Data Disguise**: When no provider telemetry has been ingested, charts do NOT display fake sine waves or placeholder curves.
- **Explicit Provenance**: The `/api/v1/monitoring/timeline` endpoint explicitly communicates `provenance: "live_provider" | "empty"` and returns an empty series with a truthful UI empty state when no metrics exist.
- **Freshness Classification**:
  - `Live`: Telemetry received within the last 15 minutes.
  - `Stale`: Telemetry exists but is older than 15 minutes.
  - `Empty`: No telemetry collected.

