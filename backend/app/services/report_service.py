"""Service for generating operational reports (CSV, JSON, printable) and schedules."""
from __future__ import annotations

import csv
import datetime as dt
import io
import uuid
from typing import Any, Dict, List, Optional, Tuple

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.core.source_filter import get_source_badge_label, normalize_source_mode
from app.models.report import ReportSchedule
from app.repositories.alert import AlertRepository
from app.repositories.connection import ConnectionRepository
from app.repositories.monitoring import MonitoringRepository
from app.repositories.network import NetworkRepository
from app.repositories.report import ReportScheduleRepository
from app.repositories.server import ServerRepository
from app.repositories.storage import StorageRepository
from app.repositories.user import UserRepository
from app.repositories.vm import VMRepository
from app.schemas.report import (
    ReportGenerateOut,
    ReportGenerateRequest,
    ReportScheduleCreate,
    ReportScheduleOut,
    ReportTemplateOut,
)
from app.schemas.user import UserOut
from app.services.dashboard_service import DashboardService

REPORT_TEMPLATES: List[ReportTemplateOut] = [
    ReportTemplateOut(
        key="daily_health",
        name="Daily infrastructure health",
        description="Server/VM status distribution, active alerts, and host resource load.",
        default_cadence="Daily",
        admin_only=False,
    ),
    ReportTemplateOut(
        key="weekly_capacity",
        name="Weekly capacity forecast",
        description="Resource utilization summary and 12-month server, VM, and storage forecast.",
        default_cadence="Weekly",
        admin_only=False,
    ),
    ReportTemplateOut(
        key="monthly_executive",
        name="Monthly executive summary",
        description="Fleet-wide KPIs, health score breakdown, and active incident counts.",
        default_cadence="Monthly",
        admin_only=False,
    ),
    ReportTemplateOut(
        key="security_audit",
        name="Security & compliance audit",
        description="User accounts, assigned roles, active status, and infrastructure connection audit.",
        default_cadence="Monthly",
        admin_only=True,
    ),
    ReportTemplateOut(
        key="datastore_utilization",
        name="Datastore utilization",
        description="Per-datastore capacity, used TB, free TB, and utilization percentages.",
        default_cadence="Weekly",
        admin_only=False,
    ),
    ReportTemplateOut(
        key="alert_summary",
        name="Alert response summary",
        description="Alerts filtered by window and source mode with severity and resolution state.",
        default_cadence="Weekly",
        admin_only=False,
    ),
]

TEMPLATE_MAP: Dict[str, ReportTemplateOut] = {t.key: t for t in REPORT_TEMPLATES}
VALID_FORMATS = {"csv", "json", "printable"}
VALID_CADENCES = {"daily", "weekly", "monthly"}
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: Any) -> str:
    """Prevent CSV formula injection when opening exports in Excel/LibreOffice."""
    if value is None:
        return ""
    text = str(value)
    if not text:
        return ""
    if text[0] in FORMULA_PREFIXES:
        return f"'{text}"
    return text


def render_rows_to_csv(columns: List[str], rows: List[Dict[str, Any]]) -> str:
    """Render report rows into UTF-8 CSV with formula-injection neutralization."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow([sanitize_csv_cell(c) for c in columns])
    for row in rows:
        writer.writerow([sanitize_csv_cell(row.get(col, "")) for col in columns])
    return buf.getvalue()


class ReportService:
    def __init__(
        self,
        *,
        schedule_repo: ReportScheduleRepository,
        server_repo: ServerRepository,
        vm_repo: VMRepository,
        storage_repo: StorageRepository,
        network_repo: NetworkRepository,
        alert_repo: AlertRepository,
        monitoring_repo: MonitoringRepository,
        connection_repo: ConnectionRepository,
        user_repo: UserRepository,
        dashboard_service: DashboardService,
    ):
        self.schedule_repo = schedule_repo
        self.server_repo = server_repo
        self.vm_repo = vm_repo
        self.storage_repo = storage_repo
        self.network_repo = network_repo
        self.alert_repo = alert_repo
        self.monitoring_repo = monitoring_repo
        self.connection_repo = connection_repo
        self.user_repo = user_repo
        self.dashboard_service = dashboard_service

    def list_templates(self) -> List[ReportTemplateOut]:
        return REPORT_TEMPLATES

    async def generate_report(
        self,
        req: ReportGenerateRequest,
        *,
        current_user: UserOut,
    ) -> ReportGenerateOut:
        template = TEMPLATE_MAP.get(req.template_key)
        if not template:
            raise ValidationError(f"Unsupported report template '{req.template_key}'.")

        fmt = (req.format or "json").strip().lower()
        if fmt not in VALID_FORMATS:
            raise ValidationError(f"Unsupported export format '{req.format}'. Expected one of csv, json, printable.")

        if req.start_date and req.end_date and req.start_date > req.end_date:
            raise ValidationError("startDate must be earlier than or equal to endDate.")

        if template.admin_only and (current_user.role or "").strip().lower() != "admin":
            raise ForbiddenError("Administrator privileges are required to generate the Security & compliance audit report.")

        mode = normalize_source_mode(req.source_mode)
        badge = get_source_badge_label(mode)
        now = dt.datetime.now(dt.timezone.utc)

        columns, rows, summary = await self._build_dataset(
            req.template_key,
            mode=mode,
            start_date=req.start_date,
            end_date=req.end_date,
        )

        return ReportGenerateOut(
            template_key=req.template_key,
            title=template.name,
            format=fmt,
            source_mode=mode,
            source_badge=badge,
            generated_at=now,
            row_count=len(rows),
            summary=summary,
            columns=columns,
            rows=rows,
        )

    async def _build_dataset(
        self,
        template_key: str,
        *,
        mode: str,
        start_date: Optional[dt.datetime],
        end_date: Optional[dt.datetime],
    ) -> Tuple[List[str], List[Dict[str, Any]], Dict[str, Any]]:
        if template_key == "daily_health":
            servers = await self.server_repo.list_servers(limit=500, source_mode=mode)
            vms = await self.vm_repo.list_vms(limit=500, source_mode=mode)
            summary_obj = await self.dashboard_service.get_dashboard_summary(source_mode=mode)
            cols = ["resourceId", "resourceType", "name", "status", "cpuPct", "memoryPct", "provider"]
            rows: List[Dict[str, Any]] = [
                {
                    "resourceId": s.server_id,
                    "resourceType": "PhysicalServer",
                    "name": s.name,
                    "status": s.status,
                    "cpuPct": round(s.cpu, 2),
                    "memoryPct": round(s.memory, 2),
                    "provider": s.provider or "unknown",
                }
                for s in servers
            ]
            rows.extend(
                {
                    "resourceId": v.vm_id,
                    "resourceType": "VirtualMachine",
                    "name": v.name,
                    "status": v.status,
                    "cpuPct": round(v.cpu, 2),
                    "memoryPct": round(v.memory, 2),
                    "provider": v.provider or "unknown",
                }
                for v in vms
            )
            return cols, rows, {
                "healthScore": summary_obj.health_score,
                "totalServers": summary_obj.total_servers,
                "totalVms": summary_obj.total_vms,
                "unresolvedAlerts": summary_obj.unresolved_alerts,
            }

        if template_key == "weekly_capacity":
            forecast = await self.dashboard_service.get_capacity_forecast(source_mode=mode)
            cols = ["month", "projectedServers", "projectedVms", "projectedStorageTb"]
            rows = [
                {
                    "month": pt.month,
                    "projectedServers": pt.servers,
                    "projectedVms": pt.vms,
                    "projectedStorageTb": pt.storage,
                }
                for pt in forecast.points
            ]
            return cols, rows, {"hasData": forecast.has_data, "horizonMonths": len(rows)}

        if template_key == "monthly_executive":
            summary_obj = await self.dashboard_service.get_dashboard_summary(source_mode=mode)
            cols = ["metric", "value"]
            rows = [
                {"metric": "Health Score", "value": summary_obj.health_score},
                {"metric": "Total Servers", "value": summary_obj.total_servers},
                {"metric": "Healthy Servers", "value": summary_obj.healthy_servers},
                {"metric": "Total VMs", "value": summary_obj.total_vms},
                {"metric": "Healthy VMs", "value": summary_obj.healthy_vms},
                {"metric": "Datastores", "value": summary_obj.total_datastores},
                {"metric": "Storage Used (TB)", "value": summary_obj.used_storage_tb},
                {"metric": "Storage Capacity (TB)", "value": summary_obj.total_storage_tb},
                {"metric": "Storage Utilization (%)", "value": summary_obj.storage_utilization_pct},
                {"metric": "Network Devices", "value": summary_obj.total_network_devices},
                {"metric": "Unresolved Alerts", "value": summary_obj.unresolved_alerts},
                {"metric": "Critical Alerts", "value": summary_obj.critical_alerts},
            ]
            return cols, rows, {"healthScore": summary_obj.health_score, "dataStatus": summary_obj.data_status}

        if template_key == "security_audit":
            users = await self.user_repo.list_users(limit=500)
            conns = await self.connection_repo.list_connections(limit=200)
            cols = ["recordType", "identifier", "name", "roleOrProvider", "status", "details"]
            rows = [
                {
                    "recordType": "User",
                    "identifier": u.id,
                    "name": u.name,
                    "roleOrProvider": u.role.name if u.role else "viewer",
                    "status": "active" if u.is_active else "inactive",
                    "details": u.email,
                }
                for u in users
            ]
            rows.extend(
                {
                    "recordType": "Connection",
                    "identifier": c.connection_id,
                    "name": c.name,
                    "roleOrProvider": c.provider_type,
                    "status": c.status,
                    "details": f"verifySsl={c.verify_ssl}, enabled={c.enabled}",
                }
                for c in conns
            )
            return cols, rows, {"userCount": len(users), "connectionCount": len(conns)}

        if template_key == "datastore_utilization":
            datastores = await self.storage_repo.list_datastores(limit=500, source_mode=mode)
            cols = ["dsId", "name", "type", "capacityTb", "usedTb", "freeTb", "utilizationPct", "status", "provider"]
            rows = []
            for d in datastores:
                cap = float(d.capacity_tb or 0.0)
                used = float(d.used_tb or 0.0)
                free = round(max(0.0, cap - used), 2)
                pct = round((used / cap) * 100.0, 2) if cap > 0 else 0.0
                rows.append(
                    {
                        "dsId": d.ds_id,
                        "name": d.name,
                        "type": d.type,
                        "capacityTb": round(cap, 2),
                        "usedTb": round(used, 2),
                        "freeTb": free,
                        "utilizationPct": pct,
                        "status": d.status,
                        "provider": d.provider or "unknown",
                    }
                )
            total_cap = round(sum(r["capacityTb"] for r in rows), 2)
            total_used = round(sum(r["usedTb"] for r in rows), 2)
            return cols, rows, {"totalDatastores": len(rows), "totalCapacityTb": total_cap, "totalUsedTb": total_used}

        # alert_summary
        alerts = await self.alert_repo.list_alerts(limit=500, source_mode=mode)
        filtered = []
        for a in alerts:
            ts = a.triggered_at
            if ts and ts.tzinfo is None:
                ts = ts.replace(tzinfo=dt.timezone.utc)
            if start_date:
                sd = start_date if start_date.tzinfo else start_date.replace(tzinfo=dt.timezone.utc)
                if ts and ts < sd:
                    continue
            if end_date:
                ed = end_date if end_date.tzinfo else end_date.replace(tzinfo=dt.timezone.utc)
                if ts and ts > ed:
                    continue
            filtered.append(a)

        cols = ["alertId", "severity", "title", "source", "acknowledged", "resolved", "triggeredAt", "provider"]
        rows = [
            {
                "alertId": a.alert_id,
                "severity": a.severity,
                "title": a.title,
                "source": a.source,
                "acknowledged": a.acknowledged,
                "resolved": a.resolved,
                "triggeredAt": a.triggered_at.isoformat() if a.triggered_at else "",
                "provider": a.provider or "unknown",
            }
            for a in filtered
        ]
        return cols, rows, {
            "totalAlerts": len(rows),
            "unresolved": sum(1 for r in rows if not r["resolved"]),
            "critical": sum(1 for r in rows if r["severity"] == "critical" and not r["resolved"]),
        }

    async def list_schedules(self) -> List[ReportScheduleOut]:
        items = await self.schedule_repo.list_schedules()
        return [ReportScheduleOut.model_validate(item) for item in items]

    async def create_schedule(
        self,
        data: ReportScheduleCreate,
        *,
        user_id: Optional[int] = None,
    ) -> ReportScheduleOut:
        template = TEMPLATE_MAP.get(data.template_key)
        if not template:
            raise ValidationError(f"Unsupported report template '{data.template_key}'.")

        fmt = (data.format or "csv").strip().lower()
        if fmt not in VALID_FORMATS:
            raise ValidationError(f"Unsupported format '{data.format}'.")
        cadence = (data.cadence or "weekly").strip().lower()
        if cadence not in VALID_CADENCES:
            raise ValidationError(f"Unsupported cadence '{data.cadence}'.")

        mode = normalize_source_mode(data.source_mode)
        sched = ReportSchedule(
            schedule_id=f"RPT-{uuid.uuid4().hex[:8].upper()}",
            template_key=data.template_key,
            title=data.title.strip() if data.title else template.name,
            format=fmt,
            cadence=cadence,
            source_mode=mode,
            enabled=True,
            created_by_user_id=user_id,
            created_at=dt.datetime.now(dt.timezone.utc),
        )
        created = await self.schedule_repo.create(sched)
        return ReportScheduleOut.model_validate(created)

    async def delete_schedule(self, schedule_id: str) -> None:
        existing = await self.schedule_repo.get_by_schedule_id(schedule_id)
        if not existing and schedule_id.isdigit():
            existing = await self.schedule_repo.get(int(schedule_id))
        if not existing:
            raise NotFoundError(f"Report schedule '{schedule_id}' not found.")
        await self.schedule_repo.delete(existing)
