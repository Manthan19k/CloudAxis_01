import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "@/components/app/shell";
import { Card, Metric, PageHeader, StatusPill } from "@/components/app/primitives";
import {
  Activity, AlertCircle, AlertTriangle, ArrowRight, Boxes, Clock, Cpu, Database,
  Network, RefreshCw, Server, Sparkles,
} from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import { evaluateDashboardViewState } from "@/lib/dashboard-state";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Line, LineChart,
  Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import {
  connectionsApi,
  dashboardApi,
  monitoringApi,
  serversApi,
  vmsApi,
  storageApi,
  networkApi,
  alertsApi,
  InfrastructureConnection,
  Server as ServerType,
  VM,
  Datastore,
  NetworkDevice,
  Alert as AlertType,
  TimelinePoint,
} from "@/lib/api";
import { useSourceMode } from "@/lib/source-mode";
import { SourceBadge } from "@/components/app/source-badge";
import { useTelemetryStream } from "@/lib/use-telemetry-stream";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

export const Route = createFileRoute("/dashboard")({
  head: () => ({ meta: [{ title: "Dashboard — CloudAxis" }] }),
  component: () => (
    <AppShell>
      <Dashboard />
    </AppShell>
  ),
});

const chartColors = ["var(--color-info)", "var(--color-success)", "var(--color-accent)", "var(--color-destructive)", "var(--color-chart-5)"];

function Dashboard() {
  const { sourceMode, sourceBadge } = useSourceMode();
  const { streamState } = useTelemetryStream(sourceMode);

  const summaryQuery = useQuery({
    queryKey: ["dashboard", "summary", sourceMode],
    queryFn: () => dashboardApi.getSummary(sourceMode),
    refetchInterval: 30000,
  });

  const timelineQuery = useQuery({
    queryKey: ["monitoring", "timeline", 24, sourceMode],
    queryFn: () => monitoringApi.getTimeline(24, sourceMode),
    refetchInterval: 30000,
  });

  const serversQuery = useQuery({
    queryKey: ["servers", sourceMode],
    queryFn: () => serversApi.list(0, 100, sourceMode),
  });

  const vmsQuery = useQuery({
    queryKey: ["vms", sourceMode],
    queryFn: () => vmsApi.list(0, 100, sourceMode),
  });

  const storageQuery = useQuery({
    queryKey: ["storage", sourceMode],
    queryFn: () => storageApi.list(0, 100, sourceMode),
  });

  const networkQuery = useQuery({
    queryKey: ["network", sourceMode],
    queryFn: () => networkApi.list(0, 100, sourceMode),
  });

  const alertsQuery = useQuery({
    queryKey: ["alerts", sourceMode],
    queryFn: () => alertsApi.list(0, 100, sourceMode),
  });

  const connectionsQuery = useQuery({
    queryKey: ["connections"],
    queryFn: () => connectionsApi.list(),
  });

  const summary = summaryQuery.data;
  const timelinePoints: TimelinePoint[] = timelineQuery.data?.points || [];
  const hasTimeline = Boolean(timelineQuery.data?.hasData && timelinePoints.length > 0);
  const servers: ServerType[] = serversQuery.data?.items || [];
  const vms: VM[] = vmsQuery.data?.items || [];
  const datastores: Datastore[] = storageQuery.data?.items || [];
  const networkDevices: NetworkDevice[] = networkQuery.data?.items || [];
  const alerts: AlertType[] = alertsQuery.data?.items || [];
  const connections: InfrastructureConnection[] = connectionsQuery.data?.items || [];

  const health = summary?.healthScore ?? 0;
  const critical = summary?.criticalAlerts ?? alerts.filter((a) => a.severity === "critical" && !a.resolved).length;
  const totalCap = summary?.totalStorageTb ?? datastores.reduce((s, d) => s + (d.capacityTB || 0), 0);
  const usedCap = summary?.usedStorageTb ?? datastores.reduce((s, d) => s + (d.usedTB || 0), 0);
  const usedCapPct = totalCap > 0 ? Math.round((usedCap / totalCap) * 100) : 0;

  const healthyServers = summary?.healthyServers ?? servers.filter((s) => s.status === "healthy").length;
  const totalServers = summary?.totalServers ?? servers.length;
  const healthyVms = summary?.healthyVms ?? vms.filter((v) => v.status === "healthy").length;
  const totalVms = summary?.totalVms ?? vms.length;
  const vmsNeedAttention = totalVms - healthyVms;
  const activeAlertsCount = summary?.unresolvedAlerts ?? alerts.filter((a) => !a.resolved).length;

  const distribution = [
    { name: "Healthy", value: servers.filter((s) => s.status === "healthy").length + vms.filter((v) => v.status === "healthy").length },
    { name: "Warning", value: servers.filter((s) => s.status === "warning").length + vms.filter((v) => v.status === "warning").length },
    { name: "Critical", value: servers.filter((s) => s.status === "critical").length + vms.filter((v) => v.status === "critical").length },
    { name: "Offline", value: servers.filter((s) => s.status === "offline").length + vms.filter((v) => v.status === "offline").length },
  ];
  const distributionTotal = distribution.reduce((sum, item) => sum + item.value, 0);

  const avgLatency =
    networkDevices.length > 0
      ? (networkDevices.reduce((s, d) => s + (d.latencyMs || 0), 0) / networkDevices.length).toFixed(1)
      : "0.0";
  const avgLoss =
    networkDevices.length > 0
      ? (networkDevices.reduce((s, d) => s + (d.packetLoss || 0), 0) / networkDevices.length).toFixed(2)
      : "0.00";

  const filteredConnections = connections.filter((conn) => {
    if (sourceMode === "simulation") return conn.providerType === "mock" || conn.providerType === "seed";
    if (sourceMode === "live") return conn.providerType !== "mock" && conn.providerType !== "seed";
    return true;
  });

  const recentActivity = [
    ...filteredConnections
      .filter((c) => c.lastSyncAt || c.updatedAt)
      .map((c) => {
        const ts = c.lastSyncAt || c.updatedAt || "";
        return {
          id: `conn-${c.id}`,
          actor: c.providerType.toUpperCase(),
          initials: c.providerType.slice(0, 2).toUpperCase(),
          action: c.lastSyncAt ? "synced inventory from" : "updated connection",
          target: c.name,
          ts,
        };
      }),
    ...alerts.map((a) => ({
      id: `alert-${a.id}`,
      actor: a.severity.toUpperCase(),
      initials: a.severity.slice(0, 2).toUpperCase(),
      action: a.resolved ? "resolved alert on" : "triggered alert on",
      target: a.source || "infrastructure",
      ts: a.triggeredAt || a.time || "",
    })),
  ]
    .sort((a, b) => new Date(b.ts || 0).getTime() - new Date(a.ts || 0).getTime())
    .slice(0, 6);

  const isInitialLoading = summaryQuery.isLoading && !summary;
  const isDashboardError = summaryQuery.isError && !summary;
  const viewState = evaluateDashboardViewState({
    isLoading: isInitialLoading,
    isError: isDashboardError,
    hasData: summary?.hasData,
    dataStatus: summary?.dataStatus,
  });

  const retryAll = () => {
    summaryQuery.refetch();
    timelineQuery.refetch();
    serversQuery.refetch();
    vmsQuery.refetch();
    storageQuery.refetch();
    networkQuery.refetch();
    alertsQuery.refetch();
    connectionsQuery.refetch();
  };

  const formattedLatestAt = summary?.latestTelemetryAt
    ? new Date(summary.latestTelemetryAt).toLocaleString([], {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : null;

  return (
    <>
      <PageHeader
        eyebrow="Overview"
        title="Infrastructure Command Center"
        subtitle="Health, capacity, and telemetry across infrastructure sources."
        actions={
          <>
            <SourceBadge label={summary?.sourceBadge ?? sourceBadge} />
            <span
              className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-2.5 py-1.5 text-[11px] text-muted-foreground"
              title="Real-time WebSocket stream with automatic HTTP polling fallback"
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  streamState === "live_ws"
                    ? "bg-success pulse-dot"
                    : streamState === "connecting"
                      ? "bg-amber-500"
                      : "bg-info"
                }`}
              />
              {streamState === "live_ws"
                ? "WS Live"
                : streamState === "connecting"
                  ? "WS Connecting"
                  : "Polling Fallback"}
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3 py-1.5 text-xs text-muted-foreground">
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  viewState === "loading"
                    ? "bg-muted-foreground"
                    : viewState === "error"
                      ? "bg-destructive"
                      : viewState === "active"
                        ? "bg-success pulse-dot"
                        : "bg-amber-500"
                }`}
              />
              {viewState === "loading"
                ? "Connecting…"
                : viewState === "error"
                  ? "Disconnected"
                  : viewState === "stale"
                    ? "Stale telemetry"
                    : viewState === "empty"
                      ? "No source data"
                      : "Active telemetry"}
            </span>
            <button
              type="button"
              onClick={retryAll}
              className="inline-flex items-center gap-1 rounded-md border border-border bg-card px-2.5 py-2 text-xs text-muted-foreground hover:text-foreground"
            >
              <RefreshCw className="h-3 w-3" /> Refresh
            </button>
            <Link
              to="/reports"
              className="inline-flex items-center gap-1.5 rounded-md bg-primary px-3 py-2 text-xs font-medium text-primary-foreground"
            >
              Generate report <ArrowRight className="h-3 w-3" />
            </Link>
          </>
        }
      />

      {viewState === "loading" ? (
        <div className="space-y-6">
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            {[1, 2, 3, 4].map((i) => (
              <Card key={i} className="p-5">
                <Skeleton className="mb-3 h-3 w-24" />
                <Skeleton className="mb-2 h-8 w-20" />
                <Skeleton className="h-3 w-32" />
              </Card>
            ))}
          </div>
          <div className="grid gap-4 lg:grid-cols-3">
            <Card className="lg:col-span-2 p-6">
              <Skeleton className="mb-4 h-5 w-48" />
              <Skeleton className="h-72 w-full rounded-xl" />
            </Card>
            <Card className="p-6">
              <Skeleton className="mb-4 h-5 w-36" />
              <Skeleton className="h-56 w-full rounded-xl" />
            </Card>
          </div>
        </div>
      ) : viewState === "error" ? (
        <Card className="flex flex-col items-center justify-center border-destructive/20 bg-destructive/5 p-10 text-center">
          <AlertCircle className="h-10 w-10 text-destructive" />
          <h3 className="mt-4 text-base font-semibold">Failed to load dashboard telemetry</h3>
          <p className="mt-1 text-xs text-muted-foreground">
            {(summaryQuery.error as any)?.message || "Unable to reach CloudAxis telemetry service."}
          </p>
          <button
            type="button"
            onClick={retryAll}
            className="mt-4 inline-flex items-center gap-2 rounded-lg bg-primary px-3.5 py-2 text-xs font-medium text-primary-foreground"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Try again
          </button>
        </Card>
      ) : viewState === "empty" ? (
        <Card className="flex flex-col items-center justify-center p-12 text-center">
          <Server className="h-10 w-10 text-muted-foreground/40" />
          <h3 className="mt-4 text-base font-semibold">
            No infrastructure data in {summary?.sourceBadge || sourceBadge} mode
          </h3>
          <p className="mt-1.5 max-w-md text-xs text-muted-foreground">
            Switch to Simulation or All Sources in the top bar, or configure and synchronize a provider connection to stream telemetry.
          </p>
          <Link
            to="/infrastructure/connections"
            className="mt-5 inline-flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-xs font-medium text-primary-foreground"
          >
            Manage connections <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </Card>
      ) : (
        <>
          {viewState === "stale" && (
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-500/20 bg-amber-500/5 px-4 py-2.5 text-xs text-amber-500">
              <div className="flex items-center gap-2">
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>
                  Telemetry in {summary?.sourceBadge || sourceBadge} view is stale
                  {formattedLatestAt ? ` (last sample recorded ${formattedLatestAt})` : ""}. Run a provider sync to refresh live measurements.
                </span>
              </div>
              <button
                type="button"
                onClick={retryAll}
                className="inline-flex items-center gap-1 rounded border border-amber-500/30 px-2.5 py-1 text-[11px] font-medium hover:bg-amber-500/10"
              >
                <RefreshCw className="h-3 w-3" /> Check updates
              </button>
            </div>
          )}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <Metric
          label="Health score"
          value={summary?.hasData ? `${health}/100` : "—"}
          delta={
            summary?.hasData
              ? `${summary?.dataStatus || "live"} · ${summary?.sourceBadge || sourceBadge}`
              : "No telemetry in mode"
          }
          icon={Activity}
          color={health >= 80 ? "success" : health >= 50 ? "warning" : "destructive"}
        />
        <Metric
          label="Physical servers"
          value={String(totalServers)}
          delta={`${healthyServers} healthy`}
          icon={Server}
          color="info"
        />
        <Metric
          label="Virtual machines"
          value={String(totalVms)}
          delta={`${vmsNeedAttention} need attention`}
          icon={Boxes}
          color="primary"
        />
        <Metric
          label="Active alerts"
          value={String(activeAlertsCount)}
          delta={`${critical} critical`}
          icon={AlertTriangle}
          color={critical > 0 ? "destructive" : "warning"}
        />
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <div className="text-xs uppercase tracking-widest text-muted-foreground">Resource utilization</div>
              <div className="text-lg font-semibold">Fleet performance (24h)</div>
            </div>
            <div className="flex gap-3 text-xs text-muted-foreground">
              {["CPU", "Memory", "Network", "Storage"].map((k, i) => (
                <span key={k} className="flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full" style={{ background: chartColors[i] }} />
                  {k}
                </span>
              ))}
            </div>
          </div>
          <div className="h-72">
            {hasTimeline ? (
              <ResponsiveContainer>
                <AreaChart data={timelinePoints}>
                  <defs>
                    {["cpu", "memory", "network", "storage"].map((k, i) => (
                      <linearGradient key={k} id={`g-${k}`} x1="0" x2="0" y1="0" y2="1">
                        <stop offset="0%" stopColor={chartColors[i]} stopOpacity={0.4} />
                        <stop offset="100%" stopColor={chartColors[i]} stopOpacity={0} />
                      </linearGradient>
                    ))}
                  </defs>
                  <CartesianGrid stroke="var(--color-border)" strokeDasharray="3 3" />
                  <XAxis dataKey="t" stroke="var(--color-muted-foreground)" fontSize={11} />
                  <YAxis stroke="var(--color-muted-foreground)" fontSize={11} />
                  <Tooltip contentStyle={{ background: "var(--color-popover)", border: "1px solid var(--color-border)", borderRadius: 12 }} />
                  {["cpu", "memory", "network", "storage"].map((k, i) => (
                    <Area key={k} type="monotone" dataKey={k} stroke={chartColors[i]} fill={`url(#g-${k})`} strokeWidth={2} connectNulls />
                  ))}
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <div className="grid h-full place-items-center rounded-xl border border-dashed border-border text-xs text-muted-foreground">
                No telemetry timeline samples recorded for {sourceBadge}.
              </div>
            )}
          </div>
        </Card>
        <Card>
          <div className="text-xs uppercase tracking-widest text-muted-foreground">Fleet distribution</div>
          <div className="text-lg font-semibold">Status breakdown</div>
          <div className="mt-2 h-56">
            {distributionTotal > 0 ? (
              <ResponsiveContainer>
                <PieChart>
                  <Pie data={distribution} innerRadius={54} outerRadius={80} dataKey="value" paddingAngle={4}>
                    {distribution.map((_, i) => (
                      <Cell key={i} fill={chartColors[i]} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={{ background: "var(--color-popover)", border: "1px solid var(--color-border)", borderRadius: 12 }} />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <div className="grid h-full place-items-center rounded-xl border border-dashed border-border text-xs text-muted-foreground">
                No servers or VMs in {sourceBadge}.
              </div>
            )}
          </div>
          <div className="mt-1 grid grid-cols-2 gap-2 text-xs">
            {distribution.map((d, i) => (
              <div key={d.name} className="flex items-center gap-2">
                <span className="h-2 w-2 rounded-full" style={{ background: chartColors[i] }} />
                <span className="text-muted-foreground">{d.name}</span>
                <span className="ml-auto font-semibold">{d.value}</span>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-3">
        <Card>
          <div className="mb-3 flex items-center justify-between">
            <div className="text-sm font-semibold">Storage capacity</div>
            <Database className="h-4 w-4 text-muted-foreground" />
          </div>
          <div className="text-3xl font-bold">{usedCapPct}%</div>
          <div className="text-xs text-muted-foreground">
            {usedCap.toFixed(1)} TB used of {totalCap.toFixed(1)} TB
          </div>
          <div className="mt-4 space-y-2">
            {datastores.length === 0 ? (
              <div className="rounded-lg border border-dashed border-border p-3 text-center text-xs text-muted-foreground">
                No datastores in {sourceBadge}.
              </div>
            ) : (
              datastores.slice(0, 4).map((d) => {
                const cap = d.capacityTB || 1;
                const used = d.usedTB || 0;
                const pct = Math.min(100, Math.round((used / cap) * 100));
                return (
                  <div key={d.id}>
                    <div className="flex justify-between text-xs">
                      <span className="text-muted-foreground">{d.name}</span>
                      <span>{pct}%</span>
                    </div>
                    <div className="mt-1 h-1.5 rounded-full bg-secondary">
                      <div
                        className="h-1.5 rounded-full bg-gradient-to-r from-info via-primary to-accent"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </Card>
        <Card>
          <div className="mb-3 flex items-center justify-between">
            <div className="text-sm font-semibold">Top servers by CPU</div>
            <Cpu className="h-4 w-4 text-muted-foreground" />
          </div>
          <div className="h-52">
            {servers.length > 0 ? (
              <ResponsiveContainer>
                <BarChart
                  data={[...servers].sort((a, b) => (b.cpu ?? 0) - (a.cpu ?? 0)).slice(0, 6)}
                  layout="vertical"
                  margin={{ left: 10 }}
                >
                  <CartesianGrid stroke="var(--color-border)" strokeDasharray="3 3" horizontal={false} />
                  <XAxis type="number" domain={[0, 100]} stroke="var(--color-muted-foreground)" fontSize={10} />
                  <YAxis type="category" dataKey="name" stroke="var(--color-muted-foreground)" fontSize={10} width={100} />
                  <Tooltip contentStyle={{ background: "var(--color-popover)", border: "1px solid var(--color-border)", borderRadius: 12 }} />
                  <Bar dataKey="cpu" fill="var(--color-accent)" radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="grid h-full place-items-center rounded-xl border border-dashed border-border text-xs text-muted-foreground">
                No server telemetry in {sourceBadge}.
              </div>
            )}
          </div>
        </Card>
        <Card>
          <div className="mb-3 flex items-center justify-between">
            <div className="text-sm font-semibold">Network throughput</div>
            <Network className="h-4 w-4 text-muted-foreground" />
          </div>
          <div className="h-52">
            {hasTimeline ? (
              <ResponsiveContainer>
                <LineChart data={timelinePoints}>
                  <CartesianGrid stroke="var(--color-border)" strokeDasharray="3 3" />
                  <XAxis dataKey="t" stroke="var(--color-muted-foreground)" fontSize={10} />
                  <YAxis stroke="var(--color-muted-foreground)" fontSize={10} />
                  <Tooltip contentStyle={{ background: "var(--color-popover)", border: "1px solid var(--color-border)", borderRadius: 12 }} />
                  <Line type="monotone" dataKey="network" stroke="var(--color-info)" strokeWidth={2} dot={false} connectNulls />
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <div className="grid h-full place-items-center rounded-xl border border-dashed border-border text-xs text-muted-foreground">
                No network telemetry recorded.
              </div>
            )}
          </div>
          <div className="mt-2 grid grid-cols-3 gap-2 text-center text-xs">
            <div>
              <div className="text-muted-foreground">Devices</div>
              <div className="mt-0.5 text-sm font-semibold">{summary?.totalNetworkDevices ?? networkDevices.length}</div>
            </div>
            <div>
              <div className="text-muted-foreground">Avg latency</div>
              <div className="mt-0.5 text-sm font-semibold">{avgLatency} ms</div>
            </div>
            <div>
              <div className="text-muted-foreground">Loss</div>
              <div className="mt-0.5 text-sm font-semibold">{avgLoss}%</div>
            </div>
          </div>
        </Card>
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <div className="text-sm font-semibold">Recent alerts</div>
            <Link to="/alerts" className="text-xs text-accent hover:underline">
              View all
            </Link>
          </div>
          <ul className="space-y-2">
            {alerts.length === 0 ? (
              <li className="rounded-lg border border-dashed border-border/60 p-4 text-center text-xs text-muted-foreground">
                No alerts recorded in {sourceBadge}.
              </li>
            ) : (
              alerts.slice(0, 6).map((a) => {
                const alertTime = a.triggeredAt || a.time;
                const formattedTime = alertTime
                  ? new Date(alertTime).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
                  : "Just now";
                return (
                  <li key={a.id} className="flex items-center gap-3 rounded-lg border border-border/60 bg-background/50 p-3">
                    <span
                      className={`grid h-8 w-8 place-items-center rounded-lg ${a.severity === "critical"
                          ? "bg-destructive/15 text-destructive"
                          : a.severity === "warning"
                            ? "bg-accent/15 text-accent"
                            : "bg-info/15 text-info"
                        }`}
                    >
                      <AlertTriangle className="h-4 w-4" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-sm font-medium">{a.title}</div>
                      <div className="text-xs text-muted-foreground">
                        {a.source} · {formattedTime}
                      </div>
                    </div>
                    <StatusPill status={a.severity} />
                  </li>
                );
              })
            )}
          </ul>
        </Card>
        <Card>
          <div className="mb-3 flex items-center justify-between">
            <div className="text-sm font-semibold">Recent activity</div>
            <Clock className="h-4 w-4 text-muted-foreground" />
          </div>
          <ul className="space-y-3 text-sm">
            {recentActivity.length === 0 ? (
              <li className="rounded-lg border border-dashed border-border/60 p-4 text-center text-xs text-muted-foreground">
                No recent sync or alert events for {sourceBadge}.
              </li>
            ) : (
              recentActivity.map((a) => (
                <li key={a.id} className="flex gap-3">
                  <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-gradient-to-br from-info to-primary text-[10px] font-semibold text-primary-foreground">
                    {a.initials}
                  </span>
                  <div className="text-xs text-muted-foreground">
                    <span className="font-medium text-foreground">{a.actor}</span> {a.action}{" "}
                    <span className="font-medium text-foreground">{a.target}</span>
                    <div className="mt-0.5">
                      {a.ts ? new Date(a.ts).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "Recent"}
                    </div>
                  </div>
                </li>
              ))
            )}
          </ul>
        </Card>
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-4">
        <QuickAction icon={Server} label="Add server" to="/infrastructure/servers" />
        <QuickAction icon={Boxes} label="Create VM" to="/infrastructure/vms" />
        <QuickAction icon={AlertTriangle} label="View alerts" to="/alerts" />
        <QuickAction icon={Sparkles} label="Ask CloudAxis AI" />
      </div>
        </>
      )}
    </>
  );
}

function QuickAction({
  icon: Icon,
  label,
  to,
}: {
  icon: React.ComponentType<{ className?: string }>;
  label: string;
  to?: string;
}) {
  const inner = (
    <div className="group flex items-center justify-between rounded-2xl border border-border bg-card p-5 shadow-card transition-colors hover:border-accent/60">
      <div className="flex items-center gap-3">
        <span className="grid h-10 w-10 place-items-center rounded-xl bg-primary/15 text-primary transition-colors group-hover:bg-primary group-hover:text-primary-foreground">
          <Icon className="h-5 w-5" />
        </span>
        <div className="text-sm font-medium">{label}</div>
      </div>
      <ArrowRight className="h-4 w-4 text-muted-foreground" />
    </div>
  );
  return to ? <Link to={to}>{inner}</Link> : <button className="text-left">{inner}</button>;
}
