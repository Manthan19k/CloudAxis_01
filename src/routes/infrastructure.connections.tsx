import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "@/components/app/shell";
import { Card, PageHeader } from "@/components/app/primitives";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { connectionsApi, InfrastructureConnection, ConnectionTestResult, SyncResult } from "@/lib/api";
import { usePermissions } from "@/lib/permissions";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Cloud,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
  Plus,
  Play,
  Trash2,
  ShieldCheck,
  ShieldAlert,
  Server,
  Boxes,
  HardDrive,
  Activity,
} from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

export const Route = createFileRoute("/infrastructure/connections")({
  head: () => ({ meta: [{ title: "Infrastructure Connections — CloudAxis" }] }),
  component: () => (
    <AppShell>
      <ConnectionsView />
    </AppShell>
  ),
});

function ConnectionsView() {
  const queryClient = useQueryClient();
  const { isAdmin, canProvision, role } = usePermissions();
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [testingId, setTestingId] = useState<number | null>(null);
  const [syncingId, setSyncingId] = useState<number | null>(null);
  const [testResult, setTestResult] = useState<{ id: number; res: ConnectionTestResult } | null>(null);

  // Form State
  const [formData, setFormData] = useState({
    name: "",
    providerType: "vmware",
    endpoint: "https://vcenter.corp.example.com",
    port: 443,
    username: "read-only-cloudaxis@vsphere.local",
    password: "",
    verifySsl: true,
    enabled: true,
  });

  const {
    data: connectionsData,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["connections"],
    queryFn: () => connectionsApi.list(),
  });

  const createMutation = useMutation({
    mutationFn: (body: any) => connectionsApi.create(body),
    onSuccess: () => {
      toast.success("Infrastructure connection created successfully.");
      setIsCreateOpen(false);
      setFormData({
        name: "",
        providerType: "vmware",
        endpoint: "https://vcenter.corp.example.com",
        port: 443,
        username: "read-only-cloudaxis@vsphere.local",
        password: "",
        verifySsl: true,
        enabled: true,
      });
      queryClient.invalidateQueries({ queryKey: ["connections"] });
    },
    onError: (err: any) => {
      toast.error(err.message || "Failed to create connection.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => connectionsApi.delete(id),
    onSuccess: () => {
      toast.success("Connection deleted successfully.");
      queryClient.invalidateQueries({ queryKey: ["connections"] });
    },
    onError: (err: any) => {
      toast.error(err.message || "Failed to delete connection.");
    },
  });

  const handleTest = async (conn: InfrastructureConnection) => {
    setTestingId(conn.id);
    try {
      const res = await connectionsApi.test(conn.id);
      setTestResult({ id: conn.id, res });
      if (res.success) {
        toast.success(`Connected to ${conn.name} (${res.latencyMs}ms)`);
      } else {
        toast.error(`Connection failed: ${res.message}`);
      }
      queryClient.invalidateQueries({ queryKey: ["connections"] });
    } catch (err: any) {
      toast.error(err.message || "Connection test failed");
    } finally {
      setTestingId(null);
    }
  };

  const handleSync = async (conn: InfrastructureConnection) => {
    setSyncingId(conn.id);
    try {
      const res = await connectionsApi.sync(conn.id);
      if (res.success) {
        toast.success(
          `Sync completed: ${res.hostsSynced} hosts, ${res.vmsSynced} VMs, ${res.metricsPersisted} metrics in ${res.durationMs.toFixed(0)}ms`
        );
        queryClient.invalidateQueries({ queryKey: ["connections"] });
        queryClient.invalidateQueries({ queryKey: ["servers"] });
        queryClient.invalidateQueries({ queryKey: ["vms"] });
        queryClient.invalidateQueries({ queryKey: ["storage"] });
        queryClient.invalidateQueries({ queryKey: ["monitoring"] });
        queryClient.invalidateQueries({ queryKey: ["alerts"] });
      } else {
        toast.error(`Sync error: ${res.message}`);
      }
    } catch (err: any) {
      toast.error(err.message || "Synchronization failed");
    } finally {
      setSyncingId(null);
    }
  };

  const connections = connectionsData?.items || [];

  return (
    <>
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <PageHeader
          eyebrow="Infrastructure"
          title="Infrastructure Connections"
          subtitle="Configure, discover, and synchronize real infrastructure from VMware vSphere and hybrid clouds."
        />
        {isAdmin && (
          <button
            onClick={() => setIsCreateOpen(!isCreateOpen)}
            className="inline-flex items-center gap-2 rounded-xl bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-glow transition hover:opacity-95"
          >
            <Plus className="h-4 w-4" />
            Add Connection
          </button>
        )}
      </div>

      {/* Create Connection Modal / Inline Card */}
      {isCreateOpen && (
        <Card className="mb-6 border-primary/30 p-6 shadow-lg">
          <div className="flex items-center justify-between border-b border-border pb-3">
            <div className="flex items-center gap-2">
              <Cloud className="h-5 w-5 text-primary" />
              <h3 className="text-sm font-semibold">New Infrastructure Provider Connection</h3>
            </div>
            <button
              onClick={() => setIsCreateOpen(false)}
              className="text-xs text-muted-foreground hover:text-foreground"
            >
              Cancel
            </button>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              createMutation.mutate(formData);
            }}
            className="mt-4 grid gap-4 sm:grid-cols-2"
          >
            <div>
              <label className="text-xs font-medium text-muted-foreground">Connection Name</label>
              <input
                type="text"
                required
                value={formData.name}
                onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                placeholder="e.g. Production vCenter Cluster"
                className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>

            <div>
              <label className="text-xs font-medium text-muted-foreground">Provider Type</label>
              <select
                value={formData.providerType}
                onChange={(e) => setFormData({ ...formData, providerType: e.target.value })}
                className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
              >
                <option value="vmware">VMware vSphere / vCenter</option>
                <option value="mock">Deterministic Mock Provider (Offline / Testing)</option>
              </select>
            </div>

            <div>
              <label className="text-xs font-medium text-muted-foreground">Endpoint Host / URL</label>
              <input
                type="text"
                required
                value={formData.endpoint}
                onChange={(e) => setFormData({ ...formData, endpoint: e.target.value })}
                placeholder="https://vcenter.example.com"
                className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>

            <div>
              <label className="text-xs font-medium text-muted-foreground">Port</label>
              <input
                type="number"
                min={1}
                max={65535}
                value={formData.port}
                onChange={(e) => setFormData({ ...formData, port: parseInt(e.target.value) || 443 })}
                className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>

            <div>
              <label className="text-xs font-medium text-muted-foreground">Username (Read-Only Service Account)</label>
              <input
                type="text"
                value={formData.username}
                onChange={(e) => setFormData({ ...formData, username: e.target.value })}
                placeholder="svc-cloudaxis@vsphere.local"
                className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>

            <div>
              <label className="text-xs font-medium text-muted-foreground">Password (AES-256 Encrypted at Rest)</label>
              <input
                type="password"
                value={formData.password}
                onChange={(e) => setFormData({ ...formData, password: e.target.value })}
                placeholder="••••••••••••"
                className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>

            <div className="flex items-center gap-6 sm:col-span-2">
              <label className="flex items-center gap-2 text-xs font-medium text-foreground cursor-pointer">
                <input
                  type="checkbox"
                  checked={formData.verifySsl}
                  onChange={(e) => setFormData({ ...formData, verifySsl: e.target.checked })}
                  className="rounded border-border"
                />
                Verify TLS/SSL Certificate (Recommended)
              </label>

              <label className="flex items-center gap-2 text-xs font-medium text-foreground cursor-pointer">
                <input
                  type="checkbox"
                  checked={formData.enabled}
                  onChange={(e) => setFormData({ ...formData, enabled: e.target.checked })}
                  className="rounded border-border"
                />
                Enable Telemetry Collection
              </label>
            </div>

            <div className="flex justify-end gap-2 sm:col-span-2 pt-2 border-t border-border">
              <button
                type="button"
                onClick={() => setIsCreateOpen(false)}
                className="rounded-lg border border-border px-3 py-1.5 text-xs text-muted-foreground hover:bg-muted"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="rounded-lg bg-primary px-4 py-1.5 text-xs font-medium text-primary-foreground hover:opacity-90 disabled:opacity-50"
              >
                {createMutation.isPending ? "Configuring..." : "Save Connection"}
              </button>
            </div>
          </form>
        </Card>
      )}

      {/* Main List */}
      {isLoading ? (
        <div className="grid gap-4">
          <Card className="p-6">
            <Skeleton className="h-6 w-1/4 mb-4" />
            <Skeleton className="h-20 w-full" />
          </Card>
          <Card className="p-6">
            <Skeleton className="h-6 w-1/4 mb-4" />
            <Skeleton className="h-20 w-full" />
          </Card>
        </div>
      ) : isError ? (
        <Card className="p-8 text-center text-destructive">
          <AlertCircle className="mx-auto h-8 w-8 mb-2" />
          <h4 className="text-sm font-semibold">Error Loading Connections</h4>
          <p className="text-xs text-muted-foreground mt-1">{(error as any)?.message || "Network error"}</p>
          <button
            onClick={() => refetch()}
            className="mt-4 rounded-lg bg-primary px-3 py-1.5 text-xs text-primary-foreground"
          >
            Retry
          </button>
        </Card>
      ) : connections.length === 0 ? (
        <Card className="flex flex-col items-center justify-center p-12 text-center">
          <Cloud className="h-12 w-12 text-muted-foreground/40 mb-3" />
          <h3 className="text-sm font-semibold">No Infrastructure Connections Configured</h3>
          <p className="mt-1 text-xs text-muted-foreground max-w-md">
            Connect CloudAxis to a VMware vCenter endpoint or test with a deterministic mock provider to start streaming real telemetry and discovering resources.
          </p>
          {isAdmin ? (
            <button
              onClick={() => setIsCreateOpen(true)}
              className="mt-4 inline-flex items-center gap-2 rounded-xl bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground"
            >
              <Plus className="h-4 w-4" />
              Configure Connection
            </button>
          ) : (
            <p className="mt-4 text-[11px] text-amber-500 font-medium">
              Administrator privileges required to add new connections.
            </p>
          )}
        </Card>
      ) : (
        <div className="grid gap-4">
          {connections.map((conn) => {
            const isConnected = conn.status === "connected";
            const isErrorState = conn.status === "error";

            return (
              <Card key={conn.id} className="p-5 transition hover:border-primary/40">
                <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                  <div className="flex items-start gap-4">
                    <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-accent/10 border border-accent/20 text-accent">
                      <Cloud className="h-5 w-5" />
                    </div>
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold text-foreground">{conn.name}</span>
                        <span className="rounded-md bg-muted px-2 py-0.5 text-[10px] font-mono font-medium uppercase text-muted-foreground">
                          {conn.providerType}
                        </span>
                        {isConnected ? (
                          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-medium text-emerald-500">
                            <span className="h-1.5 w-1.5 rounded-full bg-emerald-500 animate-pulse" />
                            Connected
                          </span>
                        ) : isErrorState ? (
                          <span className="inline-flex items-center gap-1 rounded-full border border-destructive/30 bg-destructive/10 px-2 py-0.5 text-[10px] font-medium text-destructive">
                            <AlertCircle className="h-3 w-3" />
                            Error
                          </span>
                        ) : (
                          <span className="rounded-full border border-border bg-muted/40 px-2 py-0.5 text-[10px] font-medium text-muted-foreground">
                            {conn.status}
                          </span>
                        )}
                        {!conn.enabled && (
                          <span className="rounded-md border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] text-amber-500">
                            Disabled
                          </span>
                        )}
                      </div>

                      <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
                        <span>ID: <code className="font-mono text-[11px] text-foreground">{conn.connectionId}</code></span>
                        <span>Endpoint: <code className="font-mono text-[11px] text-foreground">{conn.endpoint}:{conn.port}</code></span>
                        {conn.username && <span>Account: <span className="text-foreground">{conn.username}</span></span>}
                        <span>
                          TLS: {conn.verifySsl ? (
                            <span className="inline-flex items-center text-emerald-500"><ShieldCheck className="h-3 w-3 mr-0.5" /> Verified</span>
                          ) : (
                            <span className="inline-flex items-center text-amber-500"><ShieldAlert className="h-3 w-3 mr-0.5" /> Insecure</span>
                          )}
                        </span>
                      </div>

                      {conn.lastSyncAt && (
                        <p className="mt-1 text-[11px] text-muted-foreground">
                          Last synchronized: <span className="text-foreground">{new Date(conn.lastSyncAt).toLocaleString()}</span>
                        </p>
                      )}

                      {conn.lastError && (
                        <p className="mt-1 rounded bg-destructive/10 px-2 py-1 text-[11px] font-mono text-destructive">
                          {conn.lastError}
                        </p>
                      )}
                    </div>
                  </div>

                  {/* Actions */}
                  <div className="flex flex-wrap items-center gap-2">
                    {canProvision ? (
                      <>
                        <button
                          onClick={() => handleTest(conn)}
                          disabled={testingId === conn.id}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-background px-3 py-1.5 text-xs font-medium text-foreground hover:bg-muted disabled:opacity-50"
                        >
                          <RefreshCw className={`h-3.5 w-3.5 ${testingId === conn.id ? "animate-spin" : ""}`} />
                          {testingId === conn.id ? "Testing..." : "Test Connection"}
                        </button>

                        <button
                          onClick={() => handleSync(conn)}
                          disabled={syncingId === conn.id}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-accent/20 border border-accent/40 px-3 py-1.5 text-xs font-medium text-accent-foreground hover:bg-accent/30 disabled:opacity-50"
                        >
                          <Play className={`h-3.5 w-3.5 ${syncingId === conn.id ? "animate-pulse" : ""}`} />
                          {syncingId === conn.id ? "Syncing..." : "Sync Now"}
                        </button>
                      </>
                    ) : (
                      <span className="text-[11px] text-muted-foreground italic">
                        Read-only access (Viewer)
                      </span>
                    )}

                    {isAdmin && (
                      <button
                        onClick={() => {
                          if (confirm(`Are you sure you want to delete connection '${conn.name}'?`)) {
                            deleteMutation.mutate(conn.id);
                          }
                        }}
                        className="rounded-lg border border-destructive/30 p-1.5 text-destructive hover:bg-destructive/10"
                        title="Delete connection"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    )}
                  </div>
                </div>

                {/* Inline Test Result Details Card */}
                {testResult && testResult.id === conn.id && (
                  <div className="mt-4 rounded-xl border border-border bg-muted/30 p-4 text-xs">
                    <div className="flex items-center justify-between border-b border-border pb-2 mb-2 font-semibold">
                      <span className="flex items-center gap-1.5 text-foreground">
                        {testResult.res.success ? (
                          <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                        ) : (
                          <AlertCircle className="h-4 w-4 text-destructive" />
                        )}
                        Connection Diagnostics ({testResult.res.latencyMs}ms latency)
                      </span>
                      <button
                        onClick={() => setTestResult(null)}
                        className="text-[11px] text-muted-foreground hover:text-foreground"
                      >
                        Dismiss
                      </button>
                    </div>

                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                      <div className="rounded-lg bg-background p-2 border border-border">
                        <div className="flex items-center gap-1 text-muted-foreground"><Server className="h-3.5 w-3.5" /> Hosts</div>
                        <div className="mt-1 text-base font-semibold text-foreground">{testResult.res.hostCount}</div>
                      </div>
                      <div className="rounded-lg bg-background p-2 border border-border">
                        <div className="flex items-center gap-1 text-muted-foreground"><Boxes className="h-3.5 w-3.5" /> VMs</div>
                        <div className="mt-1 text-base font-semibold text-foreground">{testResult.res.vmCount}</div>
                      </div>
                      <div className="rounded-lg bg-background p-2 border border-border">
                        <div className="flex items-center gap-1 text-muted-foreground"><HardDrive className="h-3.5 w-3.5" /> Datastores</div>
                        <div className="mt-1 text-base font-semibold text-foreground">{testResult.res.datastoreCount}</div>
                      </div>
                      <div className="rounded-lg bg-background p-2 border border-border">
                        <div className="flex items-center gap-1 text-muted-foreground"><Activity className="h-3.5 w-3.5" /> API Version</div>
                        <div className="mt-1 text-xs font-mono font-medium text-foreground truncate">{testResult.res.providerVersion || "vSphere REST"}</div>
                      </div>
                    </div>
                  </div>
                )}
              </Card>
            );
          })}
        </div>
      )}
    </>
  );
}

