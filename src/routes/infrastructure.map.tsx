import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "@/components/app/shell";
import { Card, PageHeader } from "@/components/app/primitives";
import { SourceBadge } from "@/components/app/source-badge";
import { motion } from "framer-motion";
import { Boxes, Building2, Cloud, Database, Server } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import {
  connectionsApi,
  networkApi,
  serversApi,
  storageApi,
  vmsApi,
} from "@/lib/api";
import { useSourceMode } from "@/lib/source-mode";

export const Route = createFileRoute("/infrastructure/map")({
  head: () => ({ meta: [{ title: "Infrastructure Map — CloudAxis" }] }),
  component: () => (
    <AppShell>
      <InfrastructureMap />
    </AppShell>
  ),
});

function InfrastructureMap() {
  const { sourceMode, sourceBadge } = useSourceMode();

  const { data: connectionsData } = useQuery({
    queryKey: ["connections"],
    queryFn: () => connectionsApi.list(),
  });
  const { data: serversData } = useQuery({
    queryKey: ["servers", sourceMode],
    queryFn: () => serversApi.list(0, 100, sourceMode),
  });
  const { data: vmsData } = useQuery({
    queryKey: ["vms", sourceMode],
    queryFn: () => vmsApi.list(0, 100, sourceMode),
  });
  const { data: storageData } = useQuery({
    queryKey: ["storage", sourceMode],
    queryFn: () => storageApi.list(0, 100, sourceMode),
  });
  const { data: networkData } = useQuery({
    queryKey: ["network", sourceMode],
    queryFn: () => networkApi.list(0, 100, sourceMode),
  });

  const allConnections = connectionsData?.items || [];
  const connections = allConnections.filter((conn) => {
    if (sourceMode === "simulation") return conn.providerType === "mock" || conn.providerType === "seed";
    if (sourceMode === "live") return conn.providerType !== "mock" && conn.providerType !== "seed";
    return true;
  });
  const servers = serversData?.items || [];
  const vms = vmsData?.items || [];
  const datastores = storageData?.items || [];
  const networkDevices = networkData?.items || [];

  const departments = Array.from(
    new Set(
      [...servers, ...vms]
        .map((item) => item.department)
        .filter((d): d is string => Boolean(d && d.trim())),
    ),
  );

  return (
    <>
      <PageHeader
        eyebrow="Infrastructure"
        title="Infrastructure Topology Map"
        subtitle="Providers → Physical Servers → Virtual Machines → Datastores → Network → Departments"
        actions={<SourceBadge label={sourceBadge} />}
      />
      <Card className="relative overflow-hidden">
        <div className="absolute inset-0 grid-bg opacity-30" />
        <div className="relative">
          <Row title="Configured providers" icon={Cloud} count={connections.length} color="accent">
            {connections.length > 0 ? (
              connections.map((c) => (
                <Node
                  key={c.id}
                  label={c.name}
                  sub={c.providerType}
                  status={c.status === "connected" ? "healthy" : c.status === "error" ? "critical" : "warning"}
                />
              ))
            ) : (
              <EmptyHint text="No providers registered for this source mode." />
            )}
          </Row>
          <Connectors />
          <Row title="Physical servers" icon={Server} count={servers.length} color="info">
            {servers.length > 0 ? (
              servers.slice(0, 10).map((s) => (
                <Node key={s.id} label={s.name} sub={s.location || s.ip || "Host"} status={s.status} />
              ))
            ) : (
              <EmptyHint text="No physical servers discovered." />
            )}
          </Row>
          <Connectors />
          <Row title="Virtual machines" icon={Boxes} count={vms.length} color="primary">
            {vms.length > 0 ? (
              vms.slice(0, 12).map((v) => (
                <Node key={v.id} label={v.name} sub={v.host || v.os || "VM"} status={v.status} />
              ))
            ) : (
              <EmptyHint text="No virtual machines discovered." />
            )}
          </Row>
          <Connectors />
          <Row title="Datastores & Network" icon={Database} count={datastores.length + networkDevices.length} color="success">
            {datastores.map((d) => (
              <Node key={`ds-${d.id}`} label={d.name} sub={`${d.type} · ${d.capacityTB} TB`} status={d.status} />
            ))}
            {networkDevices.map((n) => (
              <Node key={`net-${n.id}`} label={n.name} sub={`${n.type || "network"} · ${n.latencyMs}ms`} status={n.status} />
            ))}
            {datastores.length === 0 && networkDevices.length === 0 && (
              <EmptyHint text="No storage or network entities discovered." />
            )}
          </Row>
          <Connectors />
          <Row title="Departments & Owners" icon={Building2} count={departments.length} color="destructive">
            {departments.length > 0 ? (
              departments.map((dept) => <Node key={dept} label={dept} sub="Assigned" status="healthy" />)
            ) : (
              <EmptyHint text="No department metadata assigned." />
            )}
          </Row>
        </div>
      </Card>
    </>
  );
}

function EmptyHint({ text }: { text: string }) {
  return <div className="text-xs text-muted-foreground">{text}</div>;
}

const colors: Record<string, string> = {
  info: "bg-info/15 text-info border-info/30",
  primary: "bg-primary/15 text-primary border-primary/30",
  accent: "bg-accent/15 text-accent border-accent/30",
  success: "bg-success/15 text-success border-success/30",
  destructive: "bg-destructive/15 text-destructive border-destructive/30",
};

function Row({
  title,
  icon: Icon,
  count,
  color,
  children,
}: {
  title: string;
  icon: React.ComponentType<{ className?: string }>;
  count: number;
  color: string;
  children: React.ReactNode;
}) {
  return (
    <div className="my-4">
      <div className="mb-3 flex items-center gap-2">
        <span className={`grid h-7 w-7 place-items-center rounded-lg border ${colors[color]}`}>
          <Icon className="h-3.5 w-3.5" />
        </span>
        <span className="text-sm font-semibold">{title}</span>
        <span className="text-xs text-muted-foreground">· {count}</span>
      </div>
      <div className="flex flex-wrap gap-2">{children}</div>
    </div>
  );
}

function Node({ label, sub, status }: { label: string; sub: string; status: string }) {
  const dot = status === "healthy" ? "bg-success" : status === "warning" ? "bg-accent" : status === "critical" ? "bg-destructive" : "bg-muted-foreground";
  return (
    <motion.div
      whileHover={{ y: -2 }}
      className="flex min-w-32 items-center gap-2 rounded-lg border border-border bg-card px-3 py-2"
    >
      <span className={`h-1.5 w-1.5 rounded-full ${dot} pulse-dot`} />
      <div>
        <div className="text-xs font-medium leading-none">{label}</div>
        {sub ? <div className="mt-0.5 text-[10px] text-muted-foreground">{sub}</div> : null}
      </div>
    </motion.div>
  );
}

function Connectors() {
  return (
    <div className="my-2 flex justify-center">
      <div className="h-8 w-px bg-gradient-to-b from-border via-accent/50 to-border" />
    </div>
  );
}
