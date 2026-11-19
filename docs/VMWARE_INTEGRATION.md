# CloudAxis — VMware vSphere Integration Guide

## 1. Overview & Architecture

CloudAxis provides enterprise-grade, asynchronous observability for VMware vSphere environments. The integration connects to VMware vCenter Server via its official REST API (`/api/vcenter/*`), auto-discovering compute clusters, hypervisor hosts, virtual machines, and datastores while periodically ingesting normalized telemetry.

```
+-------------------------------------------------------------+
|                     CloudAxis Platform                      |
|                                                             |
|  +-----------------------+     +-------------------------+  |
|  |  FastAPI Backend API  |     | Telemetry Daemon Worker |  |
|  +-----------+-----------+     +------------+------------+  |
|              |                              |               |
|              +--------------+---------------+               |
|                             |                               |
|              +--------------v---------------+               |
|              |      Provider Registry       |               |
|              +--------------+---------------+               |
|                             |                               |
|              +--------------v---------------+               |
|              |   VMwareProvider (Async)     |               |
|              +--------------+---------------+               |
+-----------------------------|-------------------------------+
                              | HTTPS (TLS 1.2 / 1.3)
                              | Header: vmware-api-session-id
                              v
       +-----------------------------------------------+
       |             VMware vCenter Server             |
       |                   (7.0 / 8.0)                 |
       |                                               |
       |   +----------------+     +----------------+   |
       |   | /api/session   |     | /api/vcenter/  |   |
       |   | (Auth/Session) |     |  host, vm, ds  |   |
       |   +----------------+     +----------------+   |
       +-----------------------------------------------+
```

---

## 2. Supported Platforms & Requirements

- **Supported vSphere Versions**: VMware vSphere 7.0, 7.0 Update 1/2/3, 8.0, 8.0 Update 1/2/3.
- **Protocol**: HTTPS (Port 443 default).
- **Client Implementation**: Non-blocking asynchronous `httpx.AsyncClient` with connection pooling, configurable timeouts, and SSL context verification.
- **Live Verification Status**: **NOT VERIFIED ON LIVE VCENTER HARDWARE**. Tested thoroughly via complete mock HTTP servers, JSON contracts, and unit suites.

---

## 3. Official REST Endpoints Utilized

CloudAxis communicates strictly with the following documented vSphere REST API paths:

| Endpoint | HTTP Method | Purpose |
|---|---|---|
| `/api/session` | `POST` | Exchanges service credentials (HTTP Basic) for a short-lived `vmware-api-session-id` token. |
| `/api/session` | `DELETE` | Gracefully invalidates the session token upon completion. |
| `/api/vcenter/host` | `GET` | Discovers ESXi physical hosts, connection state, and power state. |
| `/api/vcenter/vm` | `GET` | Discovers virtual machines, vCPU count, memory (MB), and power state. |
| `/api/vcenter/datastore` | `GET` | Discovers datastores (VMFS/NFS/vSAN), type, total capacity, and free space. |

---

## 4. Security & Read-Only Guarantees

### 4.1 Strict Observability Mandate
CloudAxis operates solely as an **observability and intelligence platform**. Under no circumstances does the VMware connector execute mutating or destructive lifecycle operations.
- **Prohibited actions**: Powering off VMs, powering on VMs, rebooting hosts, editing VM hardware configurations, deleting datastores, modifying network portgroups, or taking/reverting snapshots.
- Every API interaction with inventory is strictly an HTTP `GET` request.

### 4.2 Minimum Required vCenter Permissions
To adhere to the principle of least privilege, create a dedicated service account in vCenter with the built-in **Read-Only** role propagated across the inventory:

1. **Required Granular Privileges**:
   - `System.Anonymous`
   - `System.View`
   - `System.Read`
2. **Prohibited Privileges**:
   - `VirtualMachine.Interact.*`
   - `VirtualMachine.Config.*`
   - `Datastore.Delete` / `Datastore.AllocateSpace`
   - `Host.Config.*`

### 4.3 Credential Protection at Rest and in Transit
- **At Rest**: Service account passwords stored in the `infrastructure_connections` database table are symmetrically encrypted with **AES-256 Fernet** using the application master `CREDENTIALS_SECRET_KEY`.
- **In Transit**: All traffic is routed over TLS. SSL certificate verification is enabled by default (`verify_ssl=true`).
- **In Logs & API**: Passwords and session tokens are strictly masked in all responses (`********`) and filtered by the structured logging redaction engine.

---

## 5. Configuration Options

Connection parameters can be configured through the Web UI or environment variables:

```bash
# Optional default environment connection
VMWARE_ENABLED=true
VMWARE_HOST=vcenter.corp.example.com
VMWARE_PORT=443
VMWARE_USER=cloudaxis-ro@vsphere.local
VMWARE_PASSWORD=SuperSecretReadOnlyPassword123!
VMWARE_VERIFY_SSL=true
VMWARE_TIMEOUT=30.0
```

---

## 6. Data Mapping Specification

| vSphere Field | CloudAxis Normalized Field | Transformation / Unit |
|---|---|---|
| `host` (e.g. `host-12`) | `provider_resource_id` | String ID |
| `name` (e.g. `esxi-01.corp`) | `hostname` | FQDN / identifier |
| `connection_state` (`CONNECTED`) | `status` | Normalized to `online` / `offline` |
| `vm` (e.g. `vm-45`) | `provider_resource_id` | String ID |
| `cpu_count` | `cpu_cores` | Integer cores |
| `memory_size_MiB` | `ram_gb` | Converted to GB (`MiB / 1024.0`) |
| `power_state` (`POWERED_ON`) | `status` | Normalized to `running` / `stopped` |
| `datastore` (e.g. `datastore-8`) | `provider_resource_id` | String ID |
| `capacity` (Bytes) | `capacity_tb` | Converted to TB (`Bytes / 10^12`) |
| `free_space` (Bytes) | `used_tb` | Calculated as `(capacity - free_space) / 10^12` |

