import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "@/components/app/shell";
import { Card, PageHeader } from "@/components/app/primitives";
import { usePermissions } from "@/lib/permissions";
import { useTheme } from "@/lib/theme";
import { settingsApi, WorkspaceSettingsUpdate } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Skeleton } from "@/components/ui/skeleton";
import { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, Loader2, RefreshCw, Shield } from "lucide-react";
import { toast } from "sonner";

export const Route = createFileRoute("/settings")({
  head: () => ({ meta: [{ title: "Settings — CloudAxis" }] }),
  component: () => (
    <AppShell>
      <Settings />
    </AppShell>
  ),
});

interface SettingsFormState {
  workspaceName: string;
  supportEmail: string;
  alertCpuThreshold: string;
  alertMemoryThreshold: string;
  alertStorageThreshold: string;
  alertTemperatureThreshold: string;
  collectionIntervalSeconds: string;
  telemetryRetentionDays: string;
  simulationEnabled: boolean;
  enforceSso: boolean;
  requireMfa: boolean;
  rotateApiKeysQuarterly: boolean;
  snapshotCadenceHours: string;
  smtpHost: string;
  smtpPort: string;
  smtpFromAddress: string;
  smtpPassword: string;
}

function Settings() {
  const queryClient = useQueryClient();
  const { isAdmin } = usePermissions();
  const { theme, setTheme } = useTheme();
  const [tab, setTab] = useState<"general" | "appearance" | "email" | "alerts" | "security" | "backup">("general");
  const [form, setForm] = useState<SettingsFormState>({
    workspaceName: "CloudAxis Enterprise",
    supportEmail: "",
    alertCpuThreshold: "85",
    alertMemoryThreshold: "90",
    alertStorageThreshold: "85",
    alertTemperatureThreshold: "72",
    collectionIntervalSeconds: "60",
    telemetryRetentionDays: "30",
    simulationEnabled: true,
    enforceSso: true,
    requireMfa: true,
    rotateApiKeysQuarterly: true,
    snapshotCadenceHours: "6",
    smtpHost: "smtp.cloudaxis.io",
    smtpPort: "587",
    smtpFromAddress: "alerts@cloudaxis.io",
    smtpPassword: "",
  });

  const settingsQuery = useQuery({
    queryKey: ["settings"],
    queryFn: () => settingsApi.get(),
    enabled: isAdmin,
  });

  useEffect(() => {
    const s = settingsQuery.data;
    if (!s) return;
    setForm({
      workspaceName: s.workspaceName || "CloudAxis Enterprise",
      supportEmail: s.supportEmail || "",
      alertCpuThreshold: String(s.alertCpuThreshold),
      alertMemoryThreshold: String(s.alertMemoryThreshold),
      alertStorageThreshold: String(s.alertStorageThreshold),
      alertTemperatureThreshold: String(s.alertTemperatureThreshold),
      collectionIntervalSeconds: String(s.collectionIntervalSeconds),
      telemetryRetentionDays: String(s.telemetryRetentionDays),
      simulationEnabled: Boolean(s.simulationEnabled),
      enforceSso: Boolean(s.enforceSso),
      requireMfa: Boolean(s.requireMfa),
      rotateApiKeysQuarterly: Boolean(s.rotateApiKeysQuarterly),
      snapshotCadenceHours: String(s.snapshotCadenceHours),
      smtpHost: s.smtpHost || "",
      smtpPort: String(s.smtpPort ?? 587),
      smtpFromAddress: s.smtpFromAddress || "",
      smtpPassword: "",
    });
  }, [settingsQuery.data]);

  const saveMutation = useMutation({
    mutationFn: (payload: WorkspaceSettingsUpdate) => settingsApi.update(payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(["settings"], updated);
      setForm((prev) => ({ ...prev, smtpPassword: "" }));
      toast.success("Workspace settings persisted.");
    },
    onError: (err: any) => {
      toast.error(err?.message || "Failed to save settings.");
    },
  });

  if (!isAdmin) {
    return (
      <div className="flex flex-col items-center justify-center rounded-2xl border border-destructive/20 bg-destructive/5 p-12 text-center">
        <Shield className="h-12 w-12 text-destructive" />
        <h3 className="mt-4 text-base font-semibold">Access Denied</h3>
        <p className="mt-1 max-w-sm text-xs text-muted-foreground">
          Administrator privileges are required to configure workspace settings.
        </p>
      </div>
    );
  }

  const submitUpdate = () => {
    const cpu = Number(form.alertCpuThreshold);
    const mem = Number(form.alertMemoryThreshold);
    const storage = Number(form.alertStorageThreshold);
    const temp = Number(form.alertTemperatureThreshold);
    const interval = Number(form.collectionIntervalSeconds);
    const retention = Number(form.telemetryRetentionDays);
    const smtpPort = Number(form.smtpPort);
    const snapshotHours = Number(form.snapshotCadenceHours);

    if (
      [cpu, mem, storage].some((v) => isNaN(v) || v < 1 || v > 100) ||
      isNaN(temp) ||
      temp < 20 ||
      temp > 120 ||
      isNaN(interval) ||
      interval < 5 ||
      isNaN(retention) ||
      retention < 1
    ) {
      toast.error("Please enter valid numeric ranges for thresholds, interval (>=5s), and retention (>=1d).");
      return;
    }

    const payload: WorkspaceSettingsUpdate = {
      workspaceName: form.workspaceName.trim(),
      supportEmail: form.supportEmail.trim() || null,
      alertCpuThreshold: cpu,
      alertMemoryThreshold: mem,
      alertStorageThreshold: storage,
      alertTemperatureThreshold: temp,
      collectionIntervalSeconds: Math.round(interval),
      telemetryRetentionDays: Math.round(retention),
      simulationEnabled: form.simulationEnabled,
      enforceSso: form.enforceSso,
      requireMfa: form.requireMfa,
      rotateApiKeysQuarterly: form.rotateApiKeysQuarterly,
      snapshotCadenceHours: Math.max(1, Math.round(snapshotHours || 6)),
      smtpHost: form.smtpHost.trim() || null,
      smtpPort: Math.min(65535, Math.max(1, Math.round(smtpPort || 587))),
      smtpFromAddress: form.smtpFromAddress.trim() || null,
      ...(form.smtpPassword ? { smtpPassword: form.smtpPassword } : {}),
    };
    saveMutation.mutate(payload);
  };

  return (
    <>
      <PageHeader
        eyebrow="Administration"
        title="Settings"
        subtitle="Persistent workspace configuration, monitoring thresholds, and runtime policies."
      />

      {settingsQuery.isLoading ? (
        <Card className="p-6">
          <Skeleton className="mb-3 h-6 w-48" />
          <Skeleton className="h-44 w-full" />
        </Card>
      ) : settingsQuery.isError ? (
        <div className="flex flex-col items-center justify-center rounded-2xl border border-destructive/20 bg-destructive/5 p-10 text-center">
          <AlertCircle className="h-10 w-10 text-destructive" />
          <h3 className="mt-4 text-base font-semibold">Failed to load workspace settings</h3>
          <p className="mt-1 text-xs text-muted-foreground">
            {(settingsQuery.error as any)?.message || "Network error occurred"}
          </p>
          <button
            onClick={() => settingsQuery.refetch()}
            className="mt-4 inline-flex items-center gap-2 rounded-lg bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Try again
          </button>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[220px_1fr]">
          <Card className="h-fit">
            <ul className="space-y-1 text-sm">
              {(["general", "appearance", "email", "alerts", "security", "backup"] as const).map((t) => (
                <li key={t}>
                  <button
                    onClick={() => setTab(t)}
                    className={`w-full rounded-lg px-3 py-2 text-left capitalize ${
                      tab === t ? "bg-muted text-foreground" : "text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    {t}
                  </button>
                </li>
              ))}
            </ul>
          </Card>

          <Card>
            {tab === "general" && (
              <Section title="General" desc="Workspace details and simulation toggle.">
                <TextField
                  label="Workspace name"
                  value={form.workspaceName}
                  onChange={(v) => setForm({ ...form, workspaceName: v })}
                />
                <TextField
                  label="Support email"
                  value={form.supportEmail}
                  onChange={(v) => setForm({ ...form, supportEmail: v })}
                />
                <Toggle
                  label="Enable simulation lab telemetry"
                  checked={form.simulationEnabled}
                  onChange={(v) => setForm({ ...form, simulationEnabled: v })}
                />
                <SaveButton saving={saveMutation.isPending} onClick={submitUpdate} />
              </Section>
            )}
            {tab === "appearance" && (
              <Section title="Appearance" desc="Console theme and density.">
                <div>
                  <div className="mb-2 text-xs font-medium text-muted-foreground">Theme</div>
                  <div className="inline-flex rounded-lg border border-border p-1">
                    {(["dark", "light", "system"] as const).map((t) => (
                      <button
                        key={t}
                        onClick={() => setTheme(t)}
                        className={`rounded-md px-3 py-1.5 text-xs capitalize ${
                          theme === t ? "bg-primary text-primary-foreground" : "text-muted-foreground"
                        }`}
                      >
                        {t}
                      </button>
                    ))}
                  </div>
                </div>
              </Section>
            )}
            {tab === "email" && (
              <Section title="Email & SMTP" desc="Encrypted SMTP credentials for alert & report delivery.">
                <TextField
                  label="SMTP host"
                  value={form.smtpHost}
                  onChange={(v) => setForm({ ...form, smtpHost: v })}
                />
                <TextField
                  label="SMTP port"
                  value={form.smtpPort}
                  onChange={(v) => setForm({ ...form, smtpPort: v })}
                />
                <TextField
                  label="From address"
                  value={form.smtpFromAddress}
                  onChange={(v) => setForm({ ...form, smtpFromAddress: v })}
                />
                <div>
                  <div className="mb-1.5 flex items-center gap-2">
                    <label className="text-xs font-medium text-muted-foreground">SMTP Password (write-only)</label>
                    {settingsQuery.data?.hasSmtpPassword && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-success/10 px-2 py-0.5 text-[10px] text-success">
                        <CheckCircle2 className="h-3 w-3" /> Encrypted key stored
                      </span>
                    )}
                  </div>
                  <input
                    type="password"
                    value={form.smtpPassword}
                    placeholder={
                      settingsQuery.data?.hasSmtpPassword
                        ? "Leave blank to keep stored encrypted password"
                        : "Enter SMTP password"
                    }
                    onChange={(e) => setForm({ ...form, smtpPassword: e.target.value })}
                    className="w-full max-w-md rounded-lg border border-border bg-input p-2 text-sm outline-none focus:border-ring"
                  />
                </div>
                <SaveButton saving={saveMutation.isPending} onClick={submitUpdate} />
              </Section>
            )}
            {tab === "alerts" && (
              <Section
                title="Monitoring & Alert Thresholds"
                desc="Applied dynamically on subsequent telemetry ingestion cycles."
              >
                <TextField
                  label="CPU threshold (%)"
                  value={form.alertCpuThreshold}
                  onChange={(v) => setForm({ ...form, alertCpuThreshold: v })}
                />
                <TextField
                  label="Memory threshold (%)"
                  value={form.alertMemoryThreshold}
                  onChange={(v) => setForm({ ...form, alertMemoryThreshold: v })}
                />
                <TextField
                  label="Datastore storage threshold (%)"
                  value={form.alertStorageThreshold}
                  onChange={(v) => setForm({ ...form, alertStorageThreshold: v })}
                />
                <TextField
                  label="Temperature threshold (°C)"
                  value={form.alertTemperatureThreshold}
                  onChange={(v) => setForm({ ...form, alertTemperatureThreshold: v })}
                />
                <TextField
                  label="Collection interval (seconds)"
                  value={form.collectionIntervalSeconds}
                  onChange={(v) => setForm({ ...form, collectionIntervalSeconds: v })}
                />
                <SaveButton saving={saveMutation.isPending} onClick={submitUpdate} />
              </Section>
            )}
            {tab === "security" && (
              <Section title="Security" desc="Session and access policies.">
                <Toggle
                  label="Enforce SSO"
                  checked={form.enforceSso}
                  onChange={(v) => setForm({ ...form, enforceSso: v })}
                />
                <Toggle
                  label="Require MFA"
                  checked={form.requireMfa}
                  onChange={(v) => setForm({ ...form, requireMfa: v })}
                />
                <Toggle
                  label="Rotate API keys quarterly"
                  checked={form.rotateApiKeysQuarterly}
                  onChange={(v) => setForm({ ...form, rotateApiKeysQuarterly: v })}
                />
                <SaveButton saving={saveMutation.isPending} onClick={submitUpdate} />
              </Section>
            )}
            {tab === "backup" && (
              <Section title="Backup & Retention" desc="Telemetry retention pruning and snapshot cadence.">
                <TextField
                  label="Snapshot cadence (hours)"
                  value={form.snapshotCadenceHours}
                  onChange={(v) => setForm({ ...form, snapshotCadenceHours: v })}
                />
                <TextField
                  label="Telemetry retention (days)"
                  value={form.telemetryRetentionDays}
                  onChange={(v) => setForm({ ...form, telemetryRetentionDays: v })}
                />
                <SaveButton saving={saveMutation.isPending} onClick={submitUpdate} />
              </Section>
            )}
          </Card>
        </div>
      )}
    </>
  );
}

function Section({ title, desc, children }: { title: string; desc: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="text-lg font-semibold">{title}</div>
      <div className="mb-4 text-sm text-muted-foreground">{desc}</div>
      <div className="space-y-4">{children}</div>
    </div>
  );
}

function TextField({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (val: string) => void;
}) {
  return (
    <div>
      <label className="mb-1.5 block text-xs font-medium text-muted-foreground">{label}</label>
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full max-w-md rounded-lg border border-border bg-input p-2 text-sm outline-none focus:border-ring"
      />
    </div>
  );
}

function Toggle({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (val: boolean) => void;
}) {
  return (
    <label className="flex cursor-pointer items-center justify-between rounded-lg border border-border p-3 text-sm">
      <span>{label}</span>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        onClick={() => onChange(!checked)}
        className={`relative h-5 w-9 rounded-full transition-colors ${checked ? "bg-primary" : "bg-secondary"}`}
      >
        <span
          className={`absolute top-0.5 h-4 w-4 rounded-full bg-white transition-all ${
            checked ? "left-4" : "left-0.5"
          }`}
        />
      </button>
    </label>
  );
}

function SaveButton({ saving, onClick }: { saving: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      disabled={saving}
      onClick={onClick}
      className="mt-2 inline-flex items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-50"
    >
      {saving && <Loader2 className="h-4 w-4 animate-spin" />}
      {saving ? "Saving..." : "Save changes"}
    </button>
  );
}
