from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings

settings = get_settings()
from app.core.events import telemetry_relay
from app.core.exceptions import register_exception_handlers
from app.core.logging import StructuredLoggingMiddleware
from app.api import (
    auth, health, dashboard, servers, vms, storage, network, alerts,
    monitoring, inventory, users, connections, reports, settings as settings_api,
    topology, ws,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    print(f"Starting {settings.PROJECT_NAME} v{settings.VERSION}")
    
    # Initialize database and seed if requested
    if settings.seed_on_startup:
        from app.models import Base
        from app.core.database import engine
        from app.dependencies import (
            get_user_repo, get_server_repo, get_vm_repo, get_storage_repo,
            get_network_repo, get_alert_repo, get_monitoring_repo, get_inventory_repo,
            get_connection_repo, async_session_maker
        )
        from app.services.seed_service import SeedService
        from app.services.telemetry_service import TelemetryIngestionService
        
        print("Initializing database...")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            
        print("Seeding database...")
        async with async_session_maker() as session:
            srv_repo = get_server_repo(session)
            vm_repo = get_vm_repo(session)
            strg_repo = get_storage_repo(session)
            net_repo = get_network_repo(session)
            alt_repo = get_alert_repo(session)
            mon_repo = get_monitoring_repo(session)
            conn_repo = get_connection_repo(session)
            seed_service = SeedService(
                user_repo=get_user_repo(session),
                server_repo=srv_repo,
                vm_repo=vm_repo,
                storage_repo=strg_repo,
                network_repo=net_repo,
                alert_repo=alt_repo,
                monitoring_repo=mon_repo,
                inventory_repo=get_inventory_repo(session),
                connection_repo=conn_repo,
            )
            await seed_service.seed_all()
            telemetry_svc = TelemetryIngestionService(
                connection_repo=conn_repo,
                monitoring_repo=mon_repo,
                server_repo=srv_repo,
                vm_repo=vm_repo,
                storage_repo=strg_repo,
                alert_repo=alt_repo,
                network_repo=net_repo,
                thresholds=settings.alert_thresholds,
            )
            await seed_service.ensure_initial_simulation_sync(telemetry_svc)
            await session.commit()

    telemetry_relay.start()
    yield
    # Shutdown
    await telemetry_relay.stop()
    print("Shutting down...")


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url=f"{settings.API_V1_STR}/docs",
    redoc_url=f"{settings.API_V1_STR}/redoc",
    lifespan=lifespan,
)

# Set up CORS and structured logging
app.add_middleware(StructuredLoggingMiddleware)

if settings.BACKEND_CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[str(origin) for origin in settings.BACKEND_CORS_ORIGINS],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# Register exception handlers
register_exception_handlers(app)

# Include root health checks (probes)
app.include_router(health.router)

# Include API v1 routers
app.include_router(auth.router, prefix=settings.API_V1_STR)
app.include_router(health.router, prefix=settings.API_V1_STR)
app.include_router(dashboard.router, prefix=settings.API_V1_STR)
app.include_router(servers.router, prefix=settings.API_V1_STR)
app.include_router(vms.router, prefix=settings.API_V1_STR)
app.include_router(storage.router, prefix=settings.API_V1_STR)
app.include_router(network.router, prefix=settings.API_V1_STR)
app.include_router(alerts.router, prefix=settings.API_V1_STR)
app.include_router(monitoring.router, prefix=settings.API_V1_STR)
app.include_router(inventory.router, prefix=settings.API_V1_STR)
app.include_router(users.router, prefix=settings.API_V1_STR)
app.include_router(connections.router, prefix=settings.API_V1_STR)
app.include_router(reports.router, prefix=settings.API_V1_STR)
app.include_router(settings_api.router, prefix=settings.API_V1_STR)
app.include_router(topology.router, prefix=settings.API_V1_STR)
app.include_router(ws.router, prefix=settings.API_V1_STR)


@app.get("/")
async def root():
    return {"message": f"Welcome to {settings.PROJECT_NAME}"}
