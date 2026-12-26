"""Admin-only workspace settings API router."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.dependencies import get_settings_service, require_admin
from app.schemas.setting import WorkspaceSettingsOut, WorkspaceSettingsUpdate
from app.schemas.user import UserOut
from app.services.setting_service import SettingsService

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/", response_model=WorkspaceSettingsOut)
async def get_workspace_settings(
    settings_service: SettingsService = Depends(get_settings_service),
    current_user: UserOut = Depends(require_admin),
):
    return await settings_service.get_settings()


@router.put("/", response_model=WorkspaceSettingsOut)
async def update_workspace_settings(
    data: WorkspaceSettingsUpdate,
    settings_service: SettingsService = Depends(get_settings_service),
    current_user: UserOut = Depends(require_admin),
):
    return await settings_service.update_settings(data, updated_by_user_id=current_user.id)
