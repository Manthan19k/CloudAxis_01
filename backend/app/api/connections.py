"""FastAPI router for infrastructure connections."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.exceptions import NotFoundError
from app.dependencies import (
    get_connection_service,
    require_admin,
    require_authenticated,
    require_engineer_or_admin,
)
from app.schemas.connection import (
    ConnectionCreate,
    ConnectionListResponse,
    ConnectionOut,
    ConnectionTestResponse,
    ConnectionUpdate,
    SyncResponse,
)
from app.schemas.user import UserOut
from app.services.connection_service import ConnectionService

router = APIRouter(prefix="/connections", tags=["connections"])


@router.get("/", response_model=ConnectionListResponse)
async def list_connections(
    skip: int = 0,
    limit: int = 100,
    connection_service: ConnectionService = Depends(get_connection_service),
    current_user: UserOut = Depends(require_authenticated),
):
    return await connection_service.list_connections(skip=skip, limit=min(limit, 500))


@router.post("/", response_model=ConnectionOut, status_code=status.HTTP_201_CREATED)
async def create_connection(
    data: ConnectionCreate,
    connection_service: ConnectionService = Depends(get_connection_service),
    current_user: UserOut = Depends(require_admin),
):
    return await connection_service.create_connection(data)


@router.get("/{conn_id}", response_model=ConnectionOut)
async def get_connection(
    conn_id: int,
    connection_service: ConnectionService = Depends(get_connection_service),
    current_user: UserOut = Depends(require_authenticated),
):
    conn = await connection_service.get_connection(conn_id)
    if not conn:
        raise NotFoundError(f"Connection #{conn_id} not found")
    return conn


@router.put("/{conn_id}", response_model=ConnectionOut)
async def update_connection(
    conn_id: int,
    data: ConnectionUpdate,
    connection_service: ConnectionService = Depends(get_connection_service),
    current_user: UserOut = Depends(require_admin),
):
    updated = await connection_service.update_connection(conn_id, data)
    if not updated:
        raise NotFoundError(f"Connection #{conn_id} not found")
    return updated


@router.delete("/{conn_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_connection(
    conn_id: int,
    connection_service: ConnectionService = Depends(get_connection_service),
    current_user: UserOut = Depends(require_admin),
):
    deleted = await connection_service.delete_connection(conn_id)
    if not deleted:
        raise NotFoundError(f"Connection #{conn_id} not found")


@router.post("/{conn_id}/test", response_model=ConnectionTestResponse)
async def test_connection(
    conn_id: int,
    connection_service: ConnectionService = Depends(get_connection_service),
    current_user: UserOut = Depends(require_engineer_or_admin),
):
    return await connection_service.test_connection(conn_id)


@router.post("/{conn_id}/sync", response_model=SyncResponse)
async def sync_connection(
    conn_id: int,
    connection_service: ConnectionService = Depends(get_connection_service),
    current_user: UserOut = Depends(require_engineer_or_admin),
):
    return await connection_service.sync_connection(conn_id)

