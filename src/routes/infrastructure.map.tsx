import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";
import { AppShell } from "@/components/app/shell";
import { Card, PageHeader } from "@/components/app/primitives";
import { SourceBadge } from "@/components/app/source-badge";
import { getProviderBadgeLabel, useSourceMode } from "@/lib/source-mode";
import { topologyApi, TopologyEdge, TopologyNode } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";
import { Skeleton } from "@/components/ui/skeleton";
import {
  AlertCircle,
  Boxes,
  Cloud,
  Database,
  Link2,
  Network,
  RefreshCw,
  Server,
} from "lucide-react";

export const Route = createFileRoute("/infrastructure/map")({
  head: () => ({ meta: [{ title: "Infrastructure Map — CloudAxis" }] }),
  component: () => (
    <AppShell>
      <InfrastructureMap />
    </AppShell>
  ),
});

const TIERS: {
  type: TopologyNode["resourceType"];
  title: string;
  icon: React.ComponentType<{ className?: string }>;
  color: string;
}[] = [
  { type: "connection", title: "Configured Connections", icon: Cloud, color: "bg-accent/15 text-accent border-accent/30" },
  { type: "host", title: "Physical Hosts", icon: Server, color: "bg-info/15 text-info border-info/30" },
  { type: "vm", title: "Virtual Machines", icon: Boxes, color: "bg-primary/15 text-primary border-primary/30" },
  { type: "datastore", title: "Datastores", icon: Database, color: "bg-success/15 text-success border-success/30" },
  { type: "network", title: "Network Devices", icon: Network, color: "bg-secondary text-foreground border-border" },
];

function InfrastructureMap() {
  const { sourceMode, sourceBadge } = useSourceMode();
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["topology", sourceMode],
    queryFn: () => topologyApi.get(sourceMode),
    refetchInterval: 30000,
  });

  const nodes = data?.nodes || [];
  const edges = data?.edges || [];
  const nodeMap = new Map(nodes.map((n) => [n.id, n]));

  const selectedNode = (selectedId && nodeMap.get(selectedId)) || nodes[0] || null;
  const connectedIds = new Set<string>();
  const relatedEdges: TopologyEdge[] = [];

  if (selectedNode) {
    connectedIds.add(selectedNode.id);
    for (const e of edges) {
      if (e.source === selectedNode.id || e.target === selectedNode.id) {
        relatedEdges.push(e);
        connectedIds.add(e.source);
        connectedIds.add(e.target);
      }
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Infrastructure"
        title="Infrastructure Topology Map"
        subtitle="Persisted resource relationships: Connections → Hosts → Virtual Machines → Datastores → Network"
        actions={
          <div className="flex items-center gap-2">
            <SourceBadge label={data?.sourceBadge ?? sourceBadge} />
            <button
              type="button"
              onClick={() => refetch()}
              className="inline-flex items-center gap-1 rounded-lg border border-border bg-card px-2.5 py-1.5 text-xs text-muted-foreground hover:text-foreground"
            >
              <RefreshCw className="h-3 w-3" /> Refresh
            </button>
          </div>
        }
      />

      {isLoading ? (
        <Card className="p-6">
          <Skeleton className="mb-3 h-5 w-48" />
          <Skeleton className="h-64 w-full" />
        </Card>
      ) : isError ? (
        <div className="flex flex-col items-center justify-center rounded-2xl border border-destructive/20 bg-destructive/5 p-10 text-center">
          <AlertCircle className="h-10 w-10 text-destructive" />
          <h3 className="mt-4 text-base font-semibold">Failed to load topology</h3>
          <p className="mt-1 text-xs text-muted-foreground">{(error as any)?.message || "Network error occurred"}</p>
          <button
            onClick={() => refetch()}
            className="mt-4 inline-flex items-center gap-2 rounded-lg bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Retry
          </button>
        </div>
      ) : !data?.hasData || nodes.length === 0 ? (
        <Card className="p-10 text-center">
          <div className="text-base font-semibold">No topology resources for {data?.sourceBadge ?? sourceBadge}</div>
          <p className="mt-1 text-xs text-muted-foreground">
            Switch source mode or synchronize an infrastructure connection to map hosts, VMs, datastores, and networks.
          </p>
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
          <Card className="relative overflow-hidden">
            <div className="mb-4 flex flex-wrap gap-2 border-b border-border pb-3 text-xs text-muted-foreground">
              <span>{nodes.length} resources</span>
              <span>·</span>
              <span>{edges.length} persisted relationship edges</span>
              <span>·</span>
              <span>Click any node to highlight dependencies</span>
            </div>

            <div className="space-y-5">
              {TIERS.map((tier) => {
                const Icon = tier.icon;
                const tierNodes = nodes.filter((n) => n.resourceType === tier.type);
                return (
                  <div key={tier.type}>
                    <div className="mb-2 flex items-center gap-2">
                      <span className={`grid h-7 w-7 place-items-center rounded-lg border ${tier.color}`}>
                        <Icon className="h-3.5 w-3.5" />
                      </span>
                      <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                        {tier.title} ({tierNodes.length})
                      </span>
                    </div>

                    {tierNodes.length === 0 ? (
                      <div className="rounded-lg border border-dashed border-border/60 px-3 py-2 text-xs text-muted-foreground">
                        No {tier.title.toLowerCase()} in this source view.
                      </div>
                    ) : (
                      <div className="flex flex-wrap gap-2">
                        {tierNodes.map((n) => {
                          const isSelected = selectedNode?.id === n.id;
                          const isConnected = connectedIds.has(n.id);
                          const statusColor =
                            n.status === "healthy" || n.status === "connected"
                              ? "bg-success"
                              : n.status === "warning" || n.status === "configured"
                                ? "bg-accent"
                                : "bg-destructive";
                          return (
                            <button
                              type="button"
                              key={n.id}
                              onClick={() => setSelectedId(n.id)}
                              className={`rounded-xl border px-3 py-2 text-left text-xs transition-all ${
                                isSelected
                                  ? "border-primary bg-primary/10 ring-1 ring-primary"
                                  : isConnected
                                    ? "border-info/50 bg-card/90"
                                    : "border-border bg-card/60 opacity-65 hover:opacity-100"
                              }`}
                            >
                              <div className="flex items-center gap-1.5 font-medium">
                                <span className={`h-2 w-2 rounded-full ${statusColor}`} />
                                <span>{n.label}</span>
                              </div>
                              <div className="mt-0.5 text-[11px] text-muted-foreground">
                                {n.resourceId} · {getProviderBadgeLabel(n.provider)}
                              </div>
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </Card>

          <Card className="h-fit">
            {selectedNode ? (
              <div>
                <div className="flex items-center justify-between gap-2 border-b border-border pb-3">
                  <div>
                    <div className="text-xs uppercase tracking-wider text-muted-foreground">
                      {selectedNode.resourceType}
                    </div>
                    <div className="text-base font-semibold">{selectedNode.label}</div>
                    <div className="text-xs text-muted-foreground">{selectedNode.resourceId}</div>
                  </div>
                  <SourceBadge label={getProviderBadgeLabel(selectedNode.provider)} />
                </div>

                <div className="mt-4 space-y-2 text-xs">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Status</span>
                    <span className="font-medium capitalize">{selectedNode.status}</span>
                  </div>
                  {Object.entries(selectedNode.metrics || {}).map(([k, v]) => (
                    <div key={k} className="flex justify-between gap-2">
                      <span className="text-muted-foreground">{k}</span>
                      <span className="font-medium truncate max-w-[160px]">{String(v ?? "—")}</span>
                    </div>
                  ))}
                </div>

                <div className="mt-5 border-t border-border pt-3">
                  <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold">
                    <Link2 className="h-3.5 w-3.5 text-primary" /> Relationships ({relatedEdges.length})
                  </div>
                  {relatedEdges.length === 0 ? (
                    <div className="text-xs text-muted-foreground">No persisted relationships on this node.</div>
                  ) : (
                    <ul className="space-y-1.5 text-xs">
                      {relatedEdges.map((e) => {
                        const isOutbound = e.source === selectedNode.id;
                        const peer = nodeMap.get(isOutbound ? e.target : e.source);
                        return (
                          <li key={e.id}>
                            <button
                              type="button"
                              onClick={() => peer && setSelectedId(peer.id)}
                              className="w-full rounded-lg border border-border/60 bg-muted/20 px-2.5 py-1.5 text-left hover:border-primary/50"
                            >
                              <div className="text-[10px] uppercase tracking-wide text-muted-foreground">
                                {isOutbound ? `→ ${e.relationship}` : `← ${e.relationship}`}
                              </div>
                              <div className="font-medium">{peer?.label || (isOutbound ? e.target : e.source)}</div>
                            </button>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>
              </div>
            ) : null}
          </Card>
        </div>
      )}
    </>
  );
}
