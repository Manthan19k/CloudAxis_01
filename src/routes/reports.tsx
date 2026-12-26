import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";
import { AppShell } from "@/components/app/shell";
import { Card, PageHeader } from "@/components/app/primitives";
import { SourceBadge } from "@/components/app/source-badge";
import { useSourceMode } from "@/lib/source-mode";
import { usePermissions } from "@/lib/permissions";
import {
  reportsApi,
  ReportGenerateResponse,
  ReportSchedule,
  ReportTemplate,
} from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Skeleton } from "@/components/ui/skeleton";
import {
  AlertCircle,
  Calendar,
  Download,
  FileSpreadsheet,
  FileText,
  Loader2,
  Printer,
  RefreshCw,
  Shield,
  Trash2,
} from "lucide-react";
import { toast } from "sonner";

export const Route = createFileRoute("/reports")({
  head: () => ({ meta: [{ title: "Reports — CloudAxis" }] }),
  component: () => (
    <AppShell>
      <Reports />
    </AppShell>
  ),
});

function triggerDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

function Reports() {
  const queryClient = useQueryClient();
  const { sourceMode, sourceBadge } = useSourceMode();
  const { isAdmin, canProvision } = usePermissions();

  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [generatedReport, setGeneratedReport] = useState<ReportGenerateResponse | null>(null);
  const [scheduleTemplate, setScheduleTemplate] = useState<ReportTemplate | null>(null);
  const [scheduleCadence, setScheduleCadence] = useState<"daily" | "weekly" | "monthly">("weekly");
  const [scheduleFormat, setScheduleFormat] = useState<"csv" | "json">("csv");

  const templatesQuery = useQuery({
    queryKey: ["reports", "templates"],
    queryFn: () => reportsApi.templates(),
  });

  const schedulesQuery = useQuery({
    queryKey: ["reports", "schedules"],
    queryFn: () => reportsApi.listSchedules(),
  });

  const createScheduleMutation = useMutation({
    mutationFn: (body: { templateKey: string; title?: string; format: string; cadence: string }) =>
      reportsApi.createSchedule({ ...body, sourceMode }),
    onSuccess: () => {
      toast.success("Report schedule persisted.");
      setScheduleTemplate(null);
      queryClient.invalidateQueries({ queryKey: ["reports", "schedules"] });
    },
    onError: (err: any) => toast.error(err?.message || "Failed to save schedule."),
  });

  const deleteScheduleMutation = useMutation({
    mutationFn: (scheduleId: string) => reportsApi.deleteSchedule(scheduleId),
    onSuccess: () => {
      toast.success("Schedule removed.");
      queryClient.invalidateQueries({ queryKey: ["reports", "schedules"] });
    },
    onError: (err: any) => toast.error(err?.message || "Failed to delete schedule."),
  });

  const buildDateIso = (val: string, endOfDay = false) => {
    if (!val) return null;
    return endOfDay ? `${val}T23:59:59Z` : `${val}T00:00:00Z`;
  };

  const handleGenerate = async (template: ReportTemplate, format: "csv" | "json" | "printable") => {
    if (startDate && endDate && startDate > endDate) {
      toast.error("Start date must be on or before End date.");
      return;
    }
    const opKey = `${template.key}:${format}`;
    setBusyKey(opKey);
    try {
      const payload = {
        templateKey: template.key,
        sourceMode,
        startDate: buildDateIso(startDate, false),
        endDate: buildDateIso(endDate, true),
      };

      if (format === "csv") {
        const blob = await reportsApi.generateCsvBlob(payload);
        triggerDownload(blob, `cloudaxis-${template.key}-${sourceMode}.csv`);
        toast.success(`${template.name} downloaded as CSV.`);
      } else {
        const data = await reportsApi.generate({ ...payload, format });
        setGeneratedReport(data);
        if (format === "json") {
          const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
          triggerDownload(blob, `cloudaxis-${template.key}-${sourceMode}.json`);
          toast.success(`${template.name} exported as JSON.`);
        } else {
          toast.success(`${template.name} ready for print preview.`);
          setTimeout(() => window.print(), 150);
        }
      }
    } catch (err: any) {
      toast.error(err?.message || "Failed to generate report.");
    } finally {
      setBusyKey(null);
    }
  };

  const templates = templatesQuery.data || [];
  const schedules: ReportSchedule[] = schedulesQuery.data || [];

  return (
    <>
      <PageHeader
        eyebrow="Operations"
        title="Reports & Exports"
        subtitle="Generate, download, print, and schedule real backend infrastructure reports."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <SourceBadge label={sourceBadge} />
            <div className="flex items-center gap-1.5 rounded-lg border border-border bg-card px-2.5 py-1 text-xs">
              <span className="text-muted-foreground">From</span>
              <input
                type="date"
                aria-label="Report start date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="bg-transparent text-xs outline-none"
              />
              <span className="text-muted-foreground">To</span>
              <input
                type="date"
                aria-label="Report end date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="bg-transparent text-xs outline-none"
              />
            </div>
          </div>
        }
      />

      {templatesQuery.isLoading ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {[1, 2, 3].map((i) => (
            <Card key={i} className="p-6">
              <Skeleton className="mb-3 h-10 w-10 rounded-xl" />
              <Skeleton className="mb-2 h-5 w-44" />
              <Skeleton className="h-10 w-full" />
            </Card>
          ))}
        </div>
      ) : templatesQuery.isError ? (
        <div className="flex flex-col items-center justify-center rounded-2xl border border-destructive/20 bg-destructive/5 p-10 text-center">
          <AlertCircle className="h-10 w-10 text-destructive" />
          <h3 className="mt-4 text-base font-semibold">Failed to load report templates</h3>
          <p className="mt-1 text-xs text-muted-foreground">
            {(templatesQuery.error as any)?.message || "Network error occurred"}
          </p>
          <button
            onClick={() => templatesQuery.refetch()}
            className="mt-4 inline-flex items-center gap-2 rounded-lg bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Retry
          </button>
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {templates.map((t) => {
            const restricted = t.adminOnly && !isAdmin;
            return (
              <Card key={t.key} className={restricted ? "opacity-75" : undefined}>
                <div className="flex items-start justify-between">
                  <span className="grid h-10 w-10 place-items-center rounded-xl bg-primary/15 text-primary">
                    {t.adminOnly ? <Shield className="h-5 w-5" /> : <FileText className="h-5 w-5" />}
                  </span>
                  <div className="flex items-center gap-1.5">
                    {t.adminOnly && (
                      <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] text-amber-500">
                        Admin only
                      </span>
                    )}
                    <span className="rounded-full border border-border px-2 py-0.5 text-[10px] text-muted-foreground">
                      {t.defaultCadence}
                    </span>
                  </div>
                </div>
                <div className="mt-3 font-semibold">{t.name}</div>
                <div className="text-sm text-muted-foreground">{t.description}</div>
                <div className="mt-4 flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={restricted || busyKey !== null}
                    onClick={() => handleGenerate(t, "csv")}
                    className="inline-flex items-center gap-1 rounded-md border border-border px-2.5 py-1.5 text-xs hover:text-foreground disabled:opacity-40"
                  >
                    {busyKey === `${t.key}:csv` ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : (
                      <FileSpreadsheet className="h-3 w-3" />
                    )}{" "}
                    CSV
                  </button>
                  <button
                    type="button"
                    disabled={restricted || busyKey !== null}
                    onClick={() => handleGenerate(t, "json")}
                    className="inline-flex items-center gap-1 rounded-md border border-border px-2.5 py-1.5 text-xs hover:text-foreground disabled:opacity-40"
                  >
                    {busyKey === `${t.key}:json` ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : (
                      <Download className="h-3 w-3" />
                    )}{" "}
                    JSON
                  </button>
                  <button
                    type="button"
                    disabled={restricted || busyKey !== null}
                    onClick={() => handleGenerate(t, "printable")}
                    className="inline-flex items-center gap-1 rounded-md border border-border px-2.5 py-1.5 text-xs hover:text-foreground disabled:opacity-40"
                  >
                    <Printer className="h-3 w-3" /> Print
                  </button>
                  {canProvision && !restricted && (
                    <button
                      type="button"
                      onClick={() => {
                        setScheduleTemplate(t);
                        setScheduleCadence((t.defaultCadence.toLowerCase() as any) || "weekly");
                      }}
                      className="ml-auto inline-flex items-center gap-1 rounded-md bg-primary px-2.5 py-1.5 text-xs font-medium text-primary-foreground"
                    >
                      <Calendar className="h-3 w-3" /> Schedule
                    </button>
                  )}
                </div>
              </Card>
            );
          })}
        </div>
      )}

      {scheduleTemplate && (
        <Card className="mt-6 border-primary/30 bg-primary/5">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="text-sm font-semibold">Schedule: {scheduleTemplate.name}</div>
              <div className="text-xs text-muted-foreground">Source scope: {sourceBadge}</div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={scheduleCadence}
                onChange={(e) => setScheduleCadence(e.target.value as any)}
                className="rounded-md border border-border bg-input px-2.5 py-1.5 text-xs"
              >
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
              </select>
              <select
                value={scheduleFormat}
                onChange={(e) => setScheduleFormat(e.target.value as any)}
                className="rounded-md border border-border bg-input px-2.5 py-1.5 text-xs"
              >
                <option value="csv">CSV</option>
                <option value="json">JSON</option>
              </select>
              <button
                type="button"
                disabled={createScheduleMutation.isPending}
                onClick={() =>
                  createScheduleMutation.mutate({
                    templateKey: scheduleTemplate.key,
                    title: scheduleTemplate.name,
                    cadence: scheduleCadence,
                    format: scheduleFormat,
                  })
                }
                className="rounded-md bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground disabled:opacity-50"
              >
                {createScheduleMutation.isPending ? "Saving..." : "Confirm schedule"}
              </button>
              <button
                type="button"
                onClick={() => setScheduleTemplate(null)}
                className="rounded-md border border-border px-2.5 py-1.5 text-xs"
              >
                Cancel
              </button>
            </div>
          </div>
        </Card>
      )}

      {generatedReport && (
        <Card className="mt-6">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
            <div>
              <div className="text-base font-semibold">{generatedReport.title}</div>
              <div className="text-xs text-muted-foreground">
                {generatedReport.rowCount} record(s) · {generatedReport.sourceBadge} · Generated{" "}
                {new Date(generatedReport.generatedAt).toLocaleString()}
              </div>
            </div>
            <button
              type="button"
              onClick={() => window.print()}
              className="inline-flex items-center gap-1.5 rounded-md border border-border px-3 py-1.5 text-xs hover:text-foreground print:hidden"
            >
              <Printer className="h-3.5 w-3.5" /> Print view
            </button>
          </div>
          {Object.keys(generatedReport.summary || {}).length > 0 && (
            <div className="mt-3 flex flex-wrap gap-3">
              {Object.entries(generatedReport.summary).map(([k, v]) => (
                <div key={k} className="rounded-lg border border-border bg-muted/30 px-3 py-2 text-xs">
                  <span className="text-muted-foreground">{k}: </span>
                  <span className="font-semibold">{String(v)}</span>
                </div>
              ))}
            </div>
          )}
          <div className="mt-4 overflow-x-auto">
            {generatedReport.rows.length === 0 ? (
              <div className="py-8 text-center text-xs text-muted-foreground">
                No matching records for the selected filters and source mode.
              </div>
            ) : (
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border text-muted-foreground">
                  <tr>
                    {generatedReport.columns.map((c) => (
                      <th key={c} className="px-3 py-2 font-medium">
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/50">
                  {generatedReport.rows.slice(0, 50).map((r, idx) => (
                    <tr key={idx}>
                      {generatedReport.columns.map((c) => (
                        <td key={c} className="px-3 py-2">
                          {String(r[c] ?? "—")}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </Card>
      )}

      <Card className="mt-6 print:hidden">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <div className="text-sm font-semibold">Saved Report Schedules</div>
            <div className="text-xs text-muted-foreground">Persisted operational export schedules.</div>
          </div>
        </div>
        {schedulesQuery.isLoading ? (
          <Skeleton className="h-16 w-full" />
        ) : schedules.length === 0 ? (
          <div className="py-6 text-center text-xs text-muted-foreground">
            No report schedules saved yet. Select "Schedule" on any report card above.
          </div>
        ) : (
          <div className="divide-y divide-border/50">
            {schedules.map((s) => (
              <div key={s.scheduleId} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs">
                <div>
                  <span className="font-medium">{s.title}</span>
                  <span className="ml-2 text-muted-foreground">
                    ({s.cadence} · {s.format.toUpperCase()} · {s.sourceMode})
                  </span>
                </div>
                {canProvision && (
                  <button
                    type="button"
                    disabled={deleteScheduleMutation.isPending}
                    onClick={() => deleteScheduleMutation.mutate(s.scheduleId)}
                    className="inline-flex items-center gap-1 rounded-md border border-destructive/30 px-2 py-1 text-destructive hover:bg-destructive/10"
                  >
                    <Trash2 className="h-3 w-3" /> Delete
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </Card>
    </>
  );
}
