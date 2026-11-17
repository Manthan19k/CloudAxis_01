# CloudAxis — Production Deployment & Operations Guide

This guide describes how to configure, migrate, deploy, and operate CloudAxis in staging and production environments.

> **Current Implementation & Readiness Status**:
> - **Deployment State**: `LOCAL DEVELOPMENT ENVIRONMENT — NOT YET DEPLOYED TO CLOUD`
> - **Database Dialect**: SQLite for local development (`backend/cloudaxis.db`); PostgreSQL 15+ configured via `asyncpg` (`CONFIGURED & DOCUMENTED — NOT TESTED AGAINST LIVE POSTGRESQL INSTANCE`).
> - **Migration Engine**: Alembic configured (`CONFIGURED — INITIAL BASELINE MIGRATION SCRIPT NOT YET GENERATED`).
> - **Telemetry State**: Real-time operational monitoring synchronized with backend database; long-term time-series store integration pending.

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

---

## 3. Database Migration Procedures

CloudAxis uses Alembic for declarative schema migrations.

> **Status Notice**: Alembic configuration (`backend/alembic.ini`, `backend/alembic/env.py`) and migration directory structure (`backend/alembic/versions/`) are in place. In the current development environment, schemas are automatically synchronized via SQLAlchemy `Base.metadata.create_all()`. The initial baseline revision script (`backend/alembic/versions/xxxx_initial_schema.py`) is not yet generated and should be generated when targeting the production PostgreSQL database.

### Running Migrations Online
```bash
cd backend
alembic upgrade head
```

### Generating Initial / New Revision
```bash
cd backend
alembic revision --autogenerate -m "initial_schema"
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

