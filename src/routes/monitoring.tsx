import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "@/components/app/shell";
import { Card, PageHeader } from "@/components/app/primitives";
import { useQuery } from "@tanstack/react-query";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { monitoringApi, serversApi, networkApi, storageApi, MetricSample } from "@/lib/api";
import { useSourceMode } from "@/lib/source-mode";
import { SourceBadge } from "@/components/app/source-badge";
import { useTelemetryStream } from "@/lib/use-telemetry-stream";
import { evaluateTelemetryFreshness } from "@/lib/telemetry";
import { Skeleton } from "@/components/ui/skeleton";
import { AlertCircle, Cpu, HardDrive, MemoryStick, Network, RefreshCw } from "lucide-react";

export const Route = createFileRoute("/monitoring")({
  head: () => ({ meta: [{ title: "Monitoring — CloudAxis" }] }),
  component: () => (
    <AppShell>
      <Monitoring />
    </AppShell>
  ),
});

interface TimelinePoint {
  t: string;
  cpu: number | null;
  memory: number | null;
  network: number | null;
  storage: number | null;
}

function Monitoring() {
  const { sourceMode, sourceBadge } = useSourceMode();
  const { streamState } = useTelemetryStream(sourceMode);

  const {
    data: samples,
    isLoading: isLoadingSamples,
    isError: isErrorSamples,
    error,
    refetch,
  } = useQuery<MetricSample[]>({
    queryKey: ["monitoring", "recent", sourceMode],
    queryFn: async () => {
      const recent = await monitoringApi.getRecent(24, 0, 200, sourceMode);
      if (!recent || recent.length === 0) {
        return monitoringApi.getRecent(168, 0, 200, sourceMode);
      }
      return recent;
    },
    refetchInterval: 15000,
  });

  const { data: serversData, isLoading: isLoadingServers } = useQuery({
    queryKey: ["servers", sourceMode],
    queryFn: () => serversApi.list(0, 100, sourceMode),
  });

  const { data: networkData, isLoading: isLoadingNetwork } = useQuery({
    queryKey: ["network", sourceMode],
    queryFn: () => networkApi.list(0, 100, sourceMode),
  });

  const { data: storageData, isLoading: isLoadingStorage } = useQuery({
    queryKey: ["storage", sourceMode],
    queryFn: () => storageApi.list(0, 100, sourceMode),
  });

  const isLoading = isLoadingSamples || isLoadingServers || isLoadingNetwork || isLoadingStorage;

  const servers = serversData?.items || [];
  const networkDevices = networkData?.items || [];
  const datastores = storageData?.items || [];

  // Transform backend metric samples into chronological timeline points across all 4 metric streams
  const rawSamples = samples || [];
  const grouped = new Map<
    number,
    {
      label: string;
      cpuList: number[];
      memList: number[];
      netList: number[];
      storageList: number[];
    }
  >();

  for (const s of rawSamples) {
    const d = new Date(s.recordedAt || "");
    if (isNaN(d.getTime())) continue;
    const bucketKey = Math.floor(d.getTime() / 60000);
    const label = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

    if (!grouped.has(bucketKey)) {
      grouped.set(bucketKey, {
        label,
        cpuList: [],
        memList: [],
        netList: [],
        storageList: [],
      });
    }
    const entry = grouped.get(bucketKey)!;
    if (s.metric === "cpu_utilization" || s.metric === "cpu") {
      entry.cpuList.push(s.value);
    } else if (s.metric === "memory_utilization" || s.metric === "memory") {
      entry.memList.push(s.value);
    } else if (s.metric === "network_throughput" || s.metric === "network") {
      entry.netList.push(s.value);
    } else if (s.metric === "storage_utilization" || s.metric === "storage") {
      entry.storageList.push(s.value);
    }
  }

  const avgOrNull = (vals: number[], clampPct = true): number | null => {
    if (vals.length === 0) return null;
    const avg = vals.reduce((a, b) => a + b, 0) / vals.length;
    const rounded = clampPct ? Math.round(avg) : Math.round(avg * 100) / 100;
    return clampPct ? Math.min(100, Math.max(0, rounded)) : Math.max(0, rounded);
  };

  const chartData: TimelinePoint[] = Array.from(grouped.entries())
    .sort((a, b) => a[0] - b[0])
    .map(([, bucket]) => ({
      t: bucket.label,
      cpu: avgOrNull(bucket.cpuList, true),
      memory: avgOrNull(bucket.memList, true),
      network: avgOrNull(bucket.netList, false),
      storage: avgOrNull(bucket.storageList, true),
    }));

  const getLatestForMetric = (key: "cpu" | "memory" | "network" | "storage"): number | null => {
    for (let i = chartData.length - 1; i >= 0; i--) {
      const val = chartData[i][key];
      if (val !== null && val !== undefined) return val;
    }
    return null;
  };
  const freshness = evaluateTelemetryFreshness(rawSamples, isLoading, isErrorSamples);

  return (
    <>
      <PageHeader
        eyebrow="Operations"
        title="Real-time Monitoring"
        subtitle={
          freshness.status === "loading"
            ? "Loading telemetry…"
            : freshness.status === "error"
            ? "Telemetry stream disconnected — failed to reach metric service"
            : freshness.status === "empty"
            ? `Telemetry collector in standby (${sourceBadge}) — ${servers.length} servers, ${networkDevices.length} net, ${datastores.length} datastores`
            : freshness.status === "stale"
            ? `Historical telemetry stream — last sample received at ${freshness.formattedLastTime}`
            : `Telemetry stream (${sourceBadge}) — synchronized with backend metrics`
        }
        actions={
          <div className="flex items-center gap-2">
            <SourceBadge label={sourceBadge} />
            <span
              className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-2.5 py-1.5 text-[11px] text-muted-foreground"
              title="WebSocket live telemetry stream with automatic HTTP polling fallback"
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
            {freshness.status === "loading" ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3 py-1.5 text-xs text-muted-foreground">
                <span className="h-1.5 w-1.5 rounded-full bg-muted-foreground" /> Connecting
              </span>
            ) : freshness.status === "error" ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-destructive/30 bg-destructive/10 px-3 py-1.5 text-xs text-destructive">
                <span className="h-1.5 w-1.5 rounded-full bg-destructive" /> Disconnected
              </span>
            ) : freshness.status === "empty" ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3 py-1.5 text-xs text-muted-foreground">
                <span className="h-1.5 w-1.5 rounded-full bg-amber-500" /> No Telemetry
              </span>
            ) : freshness.status === "stale" ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-xs text-amber-500">
                <span className="h-1.5 w-1.5 rounded-full bg-amber-500" /> Stale (last: {freshness.formattedLastTime})
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3 py-1.5 text-xs">
                <span className="h-1.5 w-1.5 rounded-full bg-success pulse-dot" /> Live ({chartData.length} pts)
              </span>
            )}
            <button
              onClick={() => refetch()}
              className="inline-flex items-center gap-1 rounded-lg border border-border bg-card px-2.5 py-1.5 text-xs text-muted-foreground hover:text-foreground"
            >
              <RefreshCw className="h-3 w-3" /> Refresh
            </button>
          </div>
        }
      />

      {isLoading ? (
        <div className="grid gap-4 md:grid-cols-2">
          {[1, 2, 3, 4].map((i) => (
            <Card key={i} className="p-6">
              <div className="mb-4 flex items-center gap-3">
                <Skeleton className="h-8 w-8 rounded-lg" />
                <div className="space-y-1.5">
                  <Skeleton className="h-3 w-28" />
                  <Skeleton className="h-5 w-16" />
                </div>
              </div>
              <Skeleton className="h-48 w-full rounded-lg" />
            </Card>
          ))}
        </div>
      ) : isErrorSamples ? (
        <div className="flex flex-col items-center justify-center rounded-2xl border border-destructive/20 bg-destructive/5 p-10 text-center">
          <AlertCircle className="h-10 w-10 text-destructive" />
          <h3 className="mt-4 text-base font-semibold">Failed to load monitoring telemetry</h3>
          <p className="mt-1 text-xs text-muted-foreground">
            {(error as any)?.message || "Network error occurred"}
          </p>
          <button
            onClick={() => refetch()}
            className="mt-4 inline-flex items-center gap-2 rounded-lg bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Try again
          </button>
        </div>
      ) : chartData.length === 0 ? (
        <Card className="flex flex-col items-center justify-center p-12 text-center">
          <div className="mb-4 grid h-12 w-12 place-items-center rounded-full bg-secondary text-muted-foreground">
            <Cpu className="h-6 w-6" />
          </div>
          <h3 className="text-base font-semibold">No telemetry samples available</h3>
          <p className="mt-1.5 max-w-md text-xs text-muted-foreground">
            No metric samples have been ingested within the observation window. Infrastructure devices may be offline, metric collection daemon may be uninitialized, or telemetry has not yet been submitted.
          </p>
          <button
            onClick={() => refetch()}
            className="mt-5 inline-flex items-center gap-2 rounded-lg bg-primary px-3.5 py-1.5 text-xs font-medium text-primary-foreground hover:bg-primary/90 transition-colors"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh stream
          </button>
        </Card>
      ) : (
        <>
          {freshness.status === "stale" && (
            <div className="mb-4 flex items-center justify-between rounded-xl border border-amber-500/20 bg-amber-500/5 px-4 py-2.5 text-xs text-amber-500">
              <div className="flex items-center gap-2">
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>
                  Telemetry stream is stale. Showing historical measurements up to {freshness.formattedLastTime}. Metrics have not updated in over 15 minutes.
                </span>
              </div>
              <button
                onClick={() => refetch()}
                className="inline-flex items-center gap-1 rounded border border-amber-500/30 px-2 py-1 text-[11px] font-medium hover:bg-amber-500/10"
              >
                <RefreshCw className="h-3 w-3" /> Check for updates
              </button>
            </div>
          )}
          <div className="grid gap-4 md:grid-cols-2">
          {[
            { key: "cpu" as const, label: "CPU utilization", icon: Cpu, color: "var(--color-info)" },
            {
              key: "memory" as const,
              label: "Memory pressure",
              icon: MemoryStick,
              color: "var(--color-success)",
            },
            {
              key: "network" as const,
              label: "Network throughput",
              icon: Network,
              color: "var(--color-accent)",
            },
            {
              key: "storage" as const,
              label: "Storage utilization",
              icon: HardDrive,
              color: "var(--color-destructive)",
            },
          ].map((m) => {
            const cur = getLatestForMetric(m.key);
            const hasSeries = chartData.some((pt) => pt[m.key] !== null && pt[m.key] !== undefined);
            return (
              <Card key={m.key}>
                <div className="mb-2 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="grid h-8 w-8 place-items-center rounded-lg bg-secondary text-foreground">
                      <m.icon className="h-4 w-4" />
                    </span>
                    <div>
                      <div className="text-xs uppercase tracking-widest text-muted-foreground">
                        {m.label}
                      </div>
                      <div className="text-lg font-semibold tabular-nums">
                        {cur !== null ? (
                          <>
                            {cur}
                            {m.key === "network" ? " Gbps" : "%"}
                          </>
                        ) : (
                          "—"
                        )}
                      </div>
                    </div>
                  </div>
                </div>
                <div className="h-48">
                  {hasSeries ? (
                    <ResponsiveContainer>
                      <AreaChart data={chartData}>
                        <defs>
                          <linearGradient id={`g-${m.key}`} x1="0" x2="0" y1="0" y2="1">
                            <stop offset="0%" stopColor={m.color} stopOpacity={0.5} />
                            <stop offset="100%" stopColor={m.color} stopOpacity={0} />
                          </linearGradient>
                        </defs>
                        <CartesianGrid stroke="var(--color-border)" strokeDasharray="3 3" />
                        <XAxis dataKey="t" stroke="var(--color-muted-foreground)" fontSize={10} />
                        <YAxis
                          stroke="var(--color-muted-foreground)"
                          fontSize={10}
                          domain={m.key === "network" ? [0, "auto"] : [0, 100]}
                        />
                        <Tooltip
                          contentStyle={{
                            background: "var(--color-popover)",
                            border: "1px solid var(--color-border)",
                            borderRadius: 12,
                          }}
                        />
                        <Area
                          type="monotone"
                          dataKey={m.key}
                          stroke={m.color}
                          fill={`url(#g-${m.key})`}
                          strokeWidth={2}
                          connectNulls
                          isAnimationActive={false}
                        />
                      </AreaChart>
                    </ResponsiveContainer>
                  ) : (
                    <div className="grid h-full place-items-center rounded-xl border border-dashed border-border text-xs text-muted-foreground">
                      No {m.label.toLowerCase()} samples recorded in {sourceBadge}.
                    </div>
                  )}
                </div>
              </Card>
            );
          })}
        </div>
        </>
      )}
    </>
  );
}
