# CloudAxis — Production Deployment & Operations Guide

This guide describes how to configure, migrate, deploy, and operate CloudAxis in staging and production environments.

> **Current Implementation & Readiness Status**:
> - **Deployment State**: `LOCAL DEVELOPMENT ENVIRONMENT — PRODUCTION PACKAGING READY (LIVE HARDWARE/PG VALIDATION PENDING)`
> - **Database Dialect**: SQLite for local development (`backend/cloudaxis.db`); PostgreSQL 15+ via `asyncpg` (`postgresql://`, `postgres://`, and `postgresql+asyncpg://` normalized automatically in both runtime & `alembic/env.py`; **Not executed against live PostgreSQL instance**).
> - **Migration Engine**: Alembic configured with revisions `001_initial_phase7_baseline.py` -> `002_phase8_schema_updates.py` -> `003_phase9_features.py` (15 tables total including `workspace_settings`, `report_schedules`, `resource_links`, `worker_leases`).
> - **Telemetry & Real-Time Stream**: Read-only VMware vSphere REST + PerfManager `/sdk` adapter + dynamic Mock simulation provider, deduplicated alerts with hysteresis, and authenticated WebSocket `/api/v1/ws/telemetry` (single-use ticket via `POST /api/v1/auth/ws-ticket`) with HTTP polling fallback.

---

## 1. Architecture Overview

- **Frontend**: Single-Page Application (SPA) built with React 19, TypeScript, TanStack Router, TanStack Query, and Tailwind CSS. Built via Vite (`npm run build`) into static assets for distribution via CDN, Nginx, or Caddy.
- **Backend**: High-performance asynchronous API built with Python 3.13, FastAPI, and SQLAlchemy Async.
- **Database**:
  - Development / Testing: SQLite (`backend/cloudaxis.db` and in-memory StaticPool for automated test isolation).
  - Production (Planned): PostgreSQL 15+ via async driver `asyncpg` (`postgresql+asyncpg://...`). Codebase and health checks include PostgreSQL dialect support, but live production instance testing remains pending.
- **Authentication**: JWT Bearer tokens (access tokens with configurable expiry) + cryptographically hashed refresh tokens stored in database.

---

## 2. Environment Variables Checklist

Ensure the following variables are configured in production:

| Variable | Required | Production Recommendation | Description |
|---|---|---|---|
| `APP_ENV` | Yes | `production` | Enables strict production security validations |
| `APP_DEBUG` | Yes | `false` | Disables debug mode and verbose stack traces |
| `SECRET_KEY` | Yes | `openssl rand -hex 32` | Master secret for JWT signing (>= 32 chars, random) |
| `DATABASE_URL` | Yes | `postgresql+asyncpg://user:pass@host:5432/db` | Production PostgreSQL connection string |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No | `30` | Access token lifespan |
| `REFRESH_TOKEN_EXPIRE_DAYS` | No | `7` | Refresh token lifespan |
| `BACKEND_CORS_ORIGINS` | Yes | `["https://app.cloudaxis.com"]` | Authorized frontend origins |
| `RATE_LIMIT_ENABLED` | No | `true` | Request rate limiting |
| `RATE_LIMIT_REQUESTS` | No | `120` | Max requests per rate window |
| `SEED_ON_STARTUP` | Yes | `false` | Disable startup seeding in production |
| `CREDENTIALS_SECRET_KEY` | Yes | `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` | Master Fernet key for encrypting provider credentials at rest |
| `VMWARE_ENABLED` | No | `false` | Enable or disable default VMware vSphere provider integration |
| `VMWARE_HOST` | Conditional | `vcenter.internal.domain` | vCenter Server hostname or IP address |
| `VMWARE_PORT` | No | `443` | vCenter HTTPS port |
| `VMWARE_USER` | Conditional | `cloudaxis-ro@vsphere.local` | Read-only vCenter service account username |
| `VMWARE_PASSWORD` | Conditional | `ComplexSecurePassword!` | Read-only vCenter service account password |
| `VMWARE_VERIFY_SSL` | No | `true` | Verify SSL certificates (`false` only with internal self-signed CA) |
| `VMWARE_TIMEOUT` | No | `30.0` | Timeout in seconds for vSphere REST API requests |
| `TELEMETRY_INTERVAL_SECONDS` | No | `60` | Polling frequency for the background telemetry ingestion worker |

---

## 3. Database Migration Procedures

CloudAxis uses Alembic for declarative schema migrations.

> **Status Notice**: Alembic revisions (`001_initial_phase7_baseline.py`, `002_phase8_schema_updates.py`, `003_phase9_features.py`) manage all 15 application tables incrementally. Before upgrading production or existing `backend/cloudaxis.db` instances, take a database backup and run `alembic upgrade head`. On reverse proxies (Nginx/Caddy/ALB), enable HTTP `Upgrade` / `Connection: upgrade` headers for `/api/v1/ws/telemetry`.

### Running Migrations Online
```bash
cd backend
alembic upgrade head
```

### Stamping an Existing Development Database
```bash
cd backend
alembic stamp head
```

### Generating New Revision
```bash
cd backend
alembic revision --autogenerate -m "describe_changes"
```

### Offline Migration SQL Generation
To inspect or review SQL statements prior to applying to production:
```bash
cd backend
alembic upgrade head --sql > migration.sql
```

---

## 4. Health Checks & Monitoring Probes

CloudAxis provides two standard container probes:

1. **Liveness Probe**:
   - `GET /health` or `GET /api/v1/health`
   - Returns: HTTP 200 `{"status": "ok", "app": "...", "version": "1.0.0", "environment": "production"}`
   - Use for: Kubernetes `livenessProbe` / Docker healthcheck.

2. **Readiness Probe**:
   - `GET /health/db` or `GET /api/v1/health/db`
   - Executes live `SELECT 1` query to verify active pool connectivity.
   - Returns: HTTP 200 `{"status": "ok", "database": "connected", "latency_ms": 1.25, "dialect": "postgresql"}`
   - If database is unreachable: Returns HTTP 503 `Service Unavailable`.
   - Use for: Kubernetes `readinessProbe` / Load balancer target health.

---

## 5. Security & Production Checklist

1. **Strict Secret Validation**:
   - When `APP_ENV=production`, `Settings` automatically verifies that `SECRET_KEY` is not a known default and is at least 32 characters long. If invalid, the application refuses to start.
2. **Role-Based Access Control**:
   - Public registration assigns `viewer` role only.
   - User creation, deletion, and role updates require authenticated `admin` privileges.
   - Last active admin demotion/deletion is strictly prevented.
   - Inactive accounts cannot log in or refresh tokens.
3. **Structured Logging & Sanitization**:
   - Request and response logs record `X-Request-ID` and latency.
   - Sensitive fields (`password`, `token`, `secret`, `authorization`) are automatically masked with `[REDACTED]`.

---

## 6. Telemetry Collection Worker & Daemon Operations

Telemetry ingestion and inventory synchronization run asynchronously in a standalone background worker process (`backend/run_worker.py`).

### Starting the Background Worker

To run continuous polling (default interval 60 seconds):
```bash
python backend/run_worker.py --interval 60
```

To execute a single collection pass (useful for cron jobs or test validation):
```bash
python backend/run_worker.py --once
```

### Production Systemd Unit (`cloudaxis-worker.service`)

```ini
[Unit]
Description=CloudAxis Telemetry Ingestion Worker
After=network.target postgresql.service

[Service]
Type=simple
User=cloudaxis
WorkingDirectory=/opt/cloudaxis/backend
EnvironmentFile=/opt/cloudaxis/backend/.env
ExecStart=/opt/cloudaxis/backend/venv/bin/python run_worker.py --interval 60
Restart=always
RestartSec=10
KillSignal=SIGTERM
TimeoutStopSec=30

[Install]
WantedBy=multi-user.target
```

---

## 7. VMware vSphere Integration & Least-Privilege Setup

CloudAxis integrates with VMware vSphere 7.0+ and 8.0+ via the official vSphere REST API (`/api/vcenter/*`).

### Security Posture: Read-Only Guarantee

CloudAxis is strictly an **observability and monitoring tool**. The VMware adapter executes only HTTP `GET` requests against inventory endpoints and does not expose or implement any VM lifecycle, power state, reconfiguration, or deletion operations.

### Creating a Dedicated Read-Only Service Account in vCenter

1. Log in to vSphere Client with an administrative account.
2. Navigate to **Administration** > **Single Sign-On** > **Users and Groups**.
3. Select the `vsphere.local` domain and click **Add User**:
   - Username: `cloudaxis-ro`
   - Password: `<ComplexPassword>`
4. Navigate to **Administration** > **Access Control** > **Global Permissions**.
5. Click **Add** and assign the `cloudaxis-ro@vsphere.local` user the built-in **Read-Only** role.
   - Ensure **Propagate to children** is checked.
6. Required granular privileges:
   - `System.Anonymous`
   - `System.View`
   - `System.Read`
7. **Explicitly Prohibited Privileges**: CloudAxis does NOT need and MUST NOT be granted:
   - `VirtualMachine.Interact.PowerOff` / `PowerOn` / `Reset`
   - `VirtualMachine.Config.*`
   - `Datastore.Delete` / `Datastore.AllocateSpace`
   - `Host.Config.*`

### Testing vCenter Connectivity

Once configured, administrators can verify connectivity via the CloudAxis Web UI under **Infrastructure** > **Connections**, or using the API:
```bash
curl -X POST https://app.cloudaxis.com/api/v1/connections/1/test \
  -H "Authorization: Bearer <ADMIN_ACCESS_TOKEN>"
```

