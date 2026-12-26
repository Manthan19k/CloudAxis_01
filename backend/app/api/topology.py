"""Infrastructure topology API router."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.dependencies import get_topology_service, require_authenticated
from app.schemas.topology import TopologyResponse
from app.schemas.user import UserOut
from app.services.topology_service import TopologyService

router = APIRouter(prefix="/topology", tags=["topology"])


@router.get("/", response_model=TopologyResponse)
async def get_infrastructure_topology(
    source_mode: Optional[str] = Query(default=None, alias="sourceMode"),
    topology_service: TopologyService = Depends(get_topology_service),
    current_user: UserOut = Depends(require_authenticated),
):
    return await topology_service.get_topology(source_mode=source_mode)
