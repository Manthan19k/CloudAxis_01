"""FastAPI router for operational reports generation, CSV/JSON export, and schedules."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, Response, status

from app.dependencies import (
    get_report_service,
    require_authenticated,
    require_engineer_or_admin,
)
from app.schemas.report import (
    ReportGenerateOut,
    ReportGenerateRequest,
    ReportScheduleCreate,
    ReportScheduleOut,
    ReportTemplateOut,
)
from app.schemas.user import UserOut
from app.services.report_service import ReportService, render_rows_to_csv

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/templates", response_model=List[ReportTemplateOut])
async def list_report_templates(
    report_service: ReportService = Depends(get_report_service),
    current_user: UserOut = Depends(require_authenticated),
):
    return report_service.list_templates()


@router.post("/generate")
async def generate_report(
    req: ReportGenerateRequest,
    report_service: ReportService = Depends(get_report_service),
    current_user: UserOut = Depends(require_authenticated),
):
    report: ReportGenerateOut = await report_service.generate_report(req, current_user=current_user)
    if report.format == "csv":
        csv_text = render_rows_to_csv(report.columns, report.rows)
        filename = f"cloudaxis-{report.template_key}-{report.source_mode}.csv"
        return Response(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    return report.model_dump(by_alias=True, mode="json")


@router.get("/schedules", response_model=List[ReportScheduleOut])
async def list_report_schedules(
    report_service: ReportService = Depends(get_report_service),
    current_user: UserOut = Depends(require_authenticated),
):
    return await report_service.list_schedules()


@router.post("/schedules", response_model=ReportScheduleOut, status_code=status.HTTP_201_CREATED)
async def create_report_schedule(
    req: ReportScheduleCreate,
    report_service: ReportService = Depends(get_report_service),
    current_user: UserOut = Depends(require_engineer_or_admin),
):
    return await report_service.create_schedule(req, user_id=current_user.id)


@router.delete("/schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_report_schedule(
    schedule_id: str,
    report_service: ReportService = Depends(get_report_service),
    current_user: UserOut = Depends(require_engineer_or_admin),
):
    await report_service.delete_schedule(schedule_id)
    return None
