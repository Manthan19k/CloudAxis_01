import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "@/components/app/shell";
import { Card, PageHeader } from "@/components/app/primitives";
import { SourceBadge } from "@/components/app/source-badge";
import { dashboardApi, monitoringApi, serversApi, Server } from "@/lib/api";
import { useSourceMode } from "@/lib/source-mode";
import { useQuery } from "@tanstack/react-query";
import { Skeleton } from "@/components/ui/skeleton";
import { AlertCircle, Activity, RefreshCw } from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export const Route = createFileRoute("/analytics")({
  head: () => ({ meta: [{ title: "Analytics — CloudAxis" }] }),
  component: () => (
    <AppShell>
      <Analytics />
    </AppShell>
  ),
});

function Analytics() {
  const { sourceMode, sourceBadge } = useSourceMode();
  const [hours, setHours] = useState<24 | 168>(24);

  const {
    data: forecastData,
    isLoading: isLoadingForecast,
    isError: isErrorForecast,
    error: errorForecast,
    refetch: refetchForecast,
  } = useQuery({
    queryKey: ["dashboard", "forecast", sourceMode],
    queryFn: () => dashboardApi.getForecast(sourceMode),
  });

  const {
    data: serversData,
    isLoading: isLoadingServers,
    isError: isErrorServers,
    error: errorServers,
    refetch: refetchServers,
  } = useQuery({
    queryKey: ["servers", sourceMode],
    queryFn: () => serversApi.list(0, 100, sourceMode),
  });

  const {
    data: timelineData,
    isLoading: isLoadingTimeline,
    refetch: refetchTimeline,
  } = useQuery({
    queryKey: ["monitoring", "timeline", hours, sourceMode],
    queryFn: () => monitoringApi.getTimeline(hours, sourceMode),
  });

  const { data: historyData } = useQuery({
    queryKey: ["monitoring", "history", hours, sourceMode],
    queryFn: () => monitoringApi.getHistory(hours, sourceMode),
  });

  const isLoading = isLoadingForecast || isLoadingServers || isLoadingTimeline;
  const isError = isErrorForecast || isErrorServers;
  const error = errorForecast || errorServers;

  const servers: Server[] = serversData?.items || [];
  const realTrend = timelineData?.points || [];
  const hasRealData = Boolean(timelineData?.hasData && realTrend.length > 0);
  const historyStats = Object.entries(historyData?.stats || {}).filter(
    ([, val]) => val && typeof val === "object",
  );

  // Directly map the live 12-month capacity forecast from backend
  const forecast = (forecastData?.forecast || []).map((pt) => ({
    m: pt.month,
    servers: pt.servers,
    vms: pt.vms,
    storage: pt.storage,
  }));
  const hasForecast = Boolean((forecastData?.hasData ?? forecast.length > 0) && forecast.length > 0);

  // Top 12 servers sorted by CPU descending
  const topServers = [...servers].sort((a, b) => (b.cpu ?? 0) - (a.cpu ?? 0)).slice(0, 12);

  return (
    <>
      <PageHeader
        eyebrow="Operations"
        title="Analytics & Forecasting"
        subtitle={
          isLoading
            ? "Loading analytics…"
            : `Infrastructure metrics, multi-day trends, and capacity forecasts (${sourceBadge}).`
        }
        actions={
          <div className="flex items-center gap-2">
            <SourceBadge label={sourceBadge} />
            <div className="inline-flex rounded-lg border border-border bg-card p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setHours(24)}
                className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                  hours === 24 ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground"
                }`}
              >
                24h
              </button>
              <button
                type="button"
                onClick={() => setHours(168)}
                className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                  hours === 168 ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground"
                }`}
              >
                7d
              </button>
            </div>
          </div>
        }
      />

      {isLoading ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card className="p-6">
            <Skeleton className="mb-2 h-4 w-40" />
            <Skeleton className="h-64 w-full rounded-lg" />
          </Card>
          <Card className="p-6">
            <Skeleton className="mb-2 h-4 w-40" />
            <Skeleton className="h-64 w-full rounded-lg" />
          </Card>
          <Card className="p-6 lg:col-span-2">
            <Skeleton className="mb-2 h-4 w-48" />
            <Skeleton className="h-72 w-full rounded-lg" />
          </Card>
        </div>
      ) : isError ? (
        <div className="flex flex-col items-center justify-center rounded-2xl border border-destructive/20 bg-destructive/5 p-10 text-center">
          <AlertCircle className="h-10 w-10 text-destructive" />
          <h3 className="mt-4 text-base font-semibold">Failed to load analytics</h3>
          <p className="mt-1 text-xs text-muted-foreground">
            {(error as any)?.message || "Network error occurred"}
          </p>
          <button
            onClick={() => {
              refetchForecast();
              refetchServers();
              refetchTimeline();
            }}
            className="mt-4 inline-flex items-center gap-2 rounded-lg bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Try again
          </button>
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {historyStats.length > 0 && (
            <Card className="lg:col-span-2">
              <div className="mb-3 flex items-center justify-between">
                <div className="text-sm font-semibold">
                  Historical Telemetry Summary ({hours === 24 ? "24h" : "7d"})
                </div>
                <span className="text-xs text-muted-foreground">
                  {historyData?.provenance || sourceBadge}
                </span>
              </div>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {historyStats.map(([metricName, stat]: [string, any]) => (
                  <div
                    key={metricName}
                    className="rounded-xl border border-border/60 bg-background/50 p-3 text-xs"
                  >
                    <div className="font-medium text-muted-foreground">
                      {metricName.replace(/_/g, " ")}
                    </div>
                    <div className="mt-1 text-lg font-semibold tabular-nums">
                      {typeof stat.avg === "number" ? stat.avg.toFixed(1) : stat.avg}
                    </div>
                    <div className="mt-0.5 text-[11px] text-muted-foreground">
                      Min {stat.min ?? "—"} · Max {stat.max ?? "—"} · {stat.count ?? 0} samples
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          )}

          {/* Historical Telemetry Trend Card */}
          <Card>
            <div className="mb-1 flex items-center justify-between">
              <div className="text-sm font-semibold">
                Infrastructure Telemetry Trend ({hours === 24 ? "24h" : "7d"})
              </div>
              {hasRealData ? (
                <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-medium text-emerald-500">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-500 animate-pulse" />
                  {timelineData?.sourceBadge || sourceBadge}
                </span>
              ) : (
                <span className="inline-flex items-center rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-amber-500">
                  NO HISTORICAL DATA
                </span>
              )}
            </div>
            <p className="mb-2 text-xs text-muted-foreground">
              {hasRealData
                ? `Aggregated measurements from persisted telemetry (${timelineData?.provenance || "Infrastructure Provider"}).`
                : `No historical metrics recorded for this ${hours === 24 ? "24-hour" : "7-day"} window.`}
            </p>
            <div className="h-64">
              {hasRealData ? (
                <ResponsiveContainer>
                  <LineChart data={realTrend}>
                    <CartesianGrid stroke="var(--color-border)" strokeDasharray="3 3" />
                    <XAxis dataKey="t" stroke="var(--color-muted-foreground)" fontSize={10} />
                    <YAxis stroke="var(--color-muted-foreground)" fontSize={10} unit="%" />
                    <Tooltip
                      contentStyle={{
                        background: "var(--color-popover)",
                        border: "1px solid var(--color-border)",
                        borderRadius: 12,
                      }}
                    />
                    <Legend />
                    <Line
                      dataKey="cpu"
                      name="CPU Util %"
                      stroke="var(--color-info)"
                      dot={false}
                      strokeWidth={2}
                    />
                    <Line
                      dataKey="memory"
                      name="Memory Util %"
                      stroke="var(--color-success)"
                      dot={false}
                      strokeWidth={2}
                    />
                    <Line
                      dataKey="storage"
                      name="Storage Util %"
                      stroke="var(--color-accent)"
                      dot={false}
                      strokeWidth={2}
                    />
                  </LineChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex h-full flex-col items-center justify-center rounded-xl border border-dashed border-border p-6 text-center">
                  <Activity className="h-8 w-8 text-muted-foreground/40" />
                  <p className="mt-2 text-xs font-medium text-muted-foreground">
                    Awaiting historical telemetry collection
                  </p>
                  <p className="mt-1 text-[11px] text-muted-foreground/70">
                    Connect an infrastructure provider (e.g. VMware vSphere) to stream live telemetry.
                  </p>
                </div>
              )}
            </div>
          </Card>

          {/* 12-Month Capacity Forecast Card */}
          <Card>
            <div className="mb-1 flex items-center justify-between">
              <div className="text-sm font-semibold">12-Month Capacity Forecast</div>
              <span className="inline-flex items-center rounded-full border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 text-[10px] font-medium text-blue-500">
                CAPACITY MODEL
              </span>
            </div>
            <p className="mb-2 text-xs text-muted-foreground">
              Run-rate capacity growth model projected from current resource allocation.
            </p>
            <div className="h-64">
              {hasForecast ? (
                <ResponsiveContainer>
                  <AreaChart data={forecast}>
                    <defs>
                      <linearGradient id="f-s" x1="0" x2="0" y1="0" y2="1">
                        <stop offset="0%" stopColor="var(--color-info)" stopOpacity={0.5} />
                        <stop offset="100%" stopColor="var(--color-info)" stopOpacity={0} />
                      </linearGradient>
                      <linearGradient id="f-v" x1="0" x2="0" y1="0" y2="1">
                        <stop offset="0%" stopColor="var(--color-accent)" stopOpacity={0.5} />
                        <stop offset="100%" stopColor="var(--color-accent)" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <XAxis dataKey="m" stroke="var(--color-muted-foreground)" fontSize={10} />
                    <YAxis stroke="var(--color-muted-foreground)" fontSize={10} />
                    <Tooltip
                      contentStyle={{
                        background: "var(--color-popover)",
                        border: "1px solid var(--color-border)",
                        borderRadius: 12,
                      }}
                    />
                    <Legend />
                    <Area
                      type="monotone"
                      dataKey="servers"
                      name="Physical Hosts"
                      stroke="var(--color-info)"
                      fill="url(#f-s)"
                      strokeWidth={2}
                    />
                    <Area
                      type="monotone"
                      dataKey="vms"
                      name="Virtual Machines"
                      stroke="var(--color-accent)"
                      fill="url(#f-v)"
                      strokeWidth={2}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex h-full flex-col items-center justify-center rounded-xl border border-dashed border-border p-6 text-center">
                  <Activity className="h-8 w-8 text-muted-foreground/40" />
                  <p className="mt-2 text-xs font-medium text-muted-foreground">
                    {forecastData?.message || "Insufficient historical data"}
                  </p>
                  <p className="mt-1 text-[11px] text-muted-foreground/70">
                    Sync infrastructure telemetry in {sourceBadge} to compute a growth forecast.
                  </p>
                </div>
              )}
            </div>
          </Card>

          {/* Performance Comparison Top 12 Servers */}
          <Card className="lg:col-span-2">
            <div className="mb-1 flex items-center justify-between">
              <div className="text-sm font-semibold">
                Host Performance Comparison — Top 12 Servers
              </div>
              <span className="inline-flex items-center rounded-full border border-success/30 bg-success/10 px-2 py-0.5 text-[10px] font-medium text-success">
                LIVE INVENTORY
              </span>
            </div>
            <p className="mb-2 text-xs text-muted-foreground">
              Real-time resource utilization by host server from database.
            </p>
            <div className="h-72">
              {topServers.length === 0 ? (
                <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
                  No servers found.
                </div>
              ) : (
                <ResponsiveContainer>
                  <BarChart data={topServers}>
                    <CartesianGrid stroke="var(--color-border)" strokeDasharray="3 3" />
                    <XAxis
                      dataKey="name"
                      stroke="var(--color-muted-foreground)"
                      fontSize={9}
                      angle={-30}
                      textAnchor="end"
                      height={80}
                    />
                    <YAxis stroke="var(--color-muted-foreground)" fontSize={10} unit="%" />
                    <Tooltip
                      contentStyle={{
                        background: "var(--color-popover)",
                        border: "1px solid var(--color-border)",
                        borderRadius: 12,
                      }}
                    />
                    <Legend />
                    <Bar
                      dataKey="cpu"
                      name="CPU %"
                      fill="var(--color-info)"
                      radius={[6, 6, 0, 0]}
                    />
                    <Bar
                      dataKey="memory"
                      name="Memory %"
                      fill="var(--color-accent)"
                      radius={[6, 6, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </div>
          </Card>
        </div>
      )}
    </>
  );
}
