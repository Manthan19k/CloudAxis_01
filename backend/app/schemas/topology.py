"""Pydantic schemas for infrastructure topology graph."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class TopologyNode(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    resource_id: str = Field(..., alias="resourceId")
    resource_type: str = Field(..., alias="resourceType")  # connection | host | vm | datastore | network
    label: str
    status: str = "healthy"
    provider: Optional[str] = None
    connection_id: Optional[int] = Field(default=None, alias="connectionId")
    metrics: Dict[str, Any] = Field(default_factory=dict)


class TopologyEdge(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    source: str
    target: str
    relationship: str
    provider: Optional[str] = None


class TopologyResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    nodes: List[TopologyNode] = Field(default_factory=list)
    edges: List[TopologyEdge] = Field(default_factory=list)
    summary: Dict[str, int] = Field(default_factory=dict)
    source_mode: str = Field(..., alias="sourceMode")
    source_badge: str = Field(..., alias="sourceBadge")
    has_data: bool = Field(default=False, alias="hasData")
