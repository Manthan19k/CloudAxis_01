export type { User, Role } from "./auth";
import type { User } from "./auth";
import type { SourceMode } from "./source-mode-core";

const API_BASE_URL =
  (typeof import.meta !== "undefined" && import.meta.env?.VITE_API_BASE_URL) || "/api/v1";

function buildQuery(params: Record<string, string | number | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") {
      sp.set(k, String(v));
    }
  }
  const qs = sp.toString();
  return qs ? `?${qs}` : "";
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in?: number;
  user: User;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  pageSize: number;
  pages: number;
}

export interface Server {
  id: number | string;
  serverId?: string;
  name: string;
  ip: string;
  location: string;
  rack?: string;
  os?: string;
  cpu: number;
  memory: number;
  storage: number;
  temperature: number;
  status: "healthy" | "warning" | "critical" | "offline" | string;
  owner?: string;
  department?: string;
  vmCount: number;
  uptimeDays: number;
  connectionId?: number | null;
  provider?: string | null;
  providerResourceId?: string | null;
}

export interface VM {
  id: number | string;
  vmId?: string;
  name: string;
  host?: string;
  hostName?: string;
  hostId?: number;
  os?: string;
  vCPU: number;
  memoryGB: number;
  diskGB: number;
  cpu: number;
  memory: number;
  status: "healthy" | "warning" | "critical" | "offline" | string;
  ip?: string;
  owner?: string;
  department?: string;
  snapshots: number;
  connectionId?: number | null;
  provider?: string | null;
  providerResourceId?: string | null;
}

export interface Datastore {
  id: number | string;
  dsId?: string;
  name: string;
  type: "SSD" | "NVMe" | "HDD" | "Hybrid" | string;
  capacityTB: number;
  usedTB: number;
  freeTB?: number;
  utilizationPct?: number;
  status: "healthy" | "warning" | "critical" | "offline" | string;
  location?: string;
  connectionId?: number | null;
  provider?: string | null;
  providerResourceId?: string | null;
}

export interface NetworkDevice {
  id: number | string;
  devId?: string;
  name: string;
  type: "Switch" | "Router" | "Firewall" | "Load Balancer" | string;
  vendor?: string;
  ip?: string;
  throughputGbps: number;
  latencyMs: number;
  packetLoss: number;
  status: "healthy" | "warning" | "critical" | "offline" | string;
  connectionId?: number | null;
  provider?: string | null;
  providerResourceId?: string | null;
}

export interface Alert {
  id: number | string;
  alertId?: string;
  severity: "critical" | "warning" | "info" | string;
  title: string;
  source?: string;
  assignee?: string;
  time?: string;
  triggeredAt?: string;
  acknowledged: boolean;
  resolved: boolean;
  dedupKey?: string;
  metricName?: string;
  observedValue?: number;
  thresholdValue?: number;
  resolvedAt?: string;
  connectionId?: number | null;
  provider?: string | null;
}

export interface InfrastructureConnection {
  id: number;
  connectionId: string;
  providerType: string;
  name: string;
  endpoint: string;
  port: number;
  username?: string;
  hasPassword: boolean;
  verifySsl: boolean;
  enabled: boolean;
  status: "connected" | "testing" | "disconnected" | "disabled" | "degraded" | "error" | "configured" | string;
  lastSyncAt?: string;
  lastError?: string;
  lastErrorAt?: string;
  createdAt: string;
  updatedAt: string;
}

export interface ConnectionTestResult {
  success: boolean;
  status: string;
  message: string;
  latencyMs: number;
  providerVersion?: string;
  hostCount: number;
  vmCount: number;
  datastoreCount: number;
  testedAt: string;
}

export interface SyncResult {
  success: boolean;
  message: string;
  hostsSynced: number;
  vmsSynced: number;
  datastoresSynced: number;
  metricsCollected: number;
  metricsPersisted: number;
  alertsCreated: number;
  durationMs: number;
}

export interface TimelinePoint {
  t: string;
  cpu?: number | null;
  memory?: number | null;
  storage?: number | null;
  network?: number | null;
}

export interface TimelineResponse {
  series: string;
  points: TimelinePoint[];
  hasData: boolean;
  provenance: string;
  sourceMode?: string;
  sourceBadge?: string;
  providers?: string[];
}

export interface TelemetryStatus {
  totalSamples: number;
  activeConnections: number;
  lastIngestionAt?: string;
  isStale?: boolean;
  providers?: string[];
  summaryStats: Record<string, any>;
}

export interface HistoricalSummary {
  periodHours: number;
  stats: Record<string, any>;
  hasData: boolean;
  provenance: string;
  sourceMode?: string;
  sourceBadge?: string;
}

export interface InventoryItem {
  id: number | string;
  invId?: string;
  category: "Server" | "Switch" | "Router" | "Firewall" | "Storage" | "License" | "Software" | string;
  name: string;
  vendor?: string;
  serial?: string;
  purchased?: string;
  purchasedAt?: string;
  warranty?: string;
  warrantyUntil?: string;
  status: "Active" | "Retired" | "In Stock" | string;
  connectionId?: number | null;
  provider?: string | null;
}

export interface MetricSample {
  id: number;
  source: string;
  metric: string;
  value: number;
  unit?: string;
  recordedAt?: string;
  provider?: string | null;
  resourceId?: string | null;
  resourceType?: string | null;
}

export interface DashboardSummary {
  healthScore: number;
  healthBreakdown?: Record<string, number>;
  totalServers: number;
  healthyServers: number;
  totalVms: number;
  healthyVms: number;
  totalDatastores: number;
  totalStorageTb: number;
  usedStorageTb: number;
  storageUtilizationPct: number;
  totalNetworkDevices: number;
  totalAlerts: number;
  unresolvedAlerts: number;
  criticalAlerts: number;
  totalInventory: number;
  activeInventory: number;
  hasData?: boolean;
  sourceMode?: string;
  sourceBadge?: string;
  dataStatus?: string;
  latestTelemetryAt?: string | null;
}

export interface CapacityForecastPoint {
  month: string;
  servers: number;
  vms: number;
  storage: number;
}

export interface CapacityForecastResponse {
  forecast: CapacityForecastPoint[];
  hasData?: boolean;
  message?: string;
  sourceMode?: string;
  sourceBadge?: string;
}

export interface ReportTemplate {
  key: string;
  name: string;
  description: string;
  defaultCadence: string;
  adminOnly: boolean;
}

export interface ReportGeneratePayload {
  templateKey: string;
  format: "csv" | "json" | "printable";
  sourceMode?: SourceMode;
  startDate?: string | null;
  endDate?: string | null;
}

export interface ReportGenerateResponse {
  templateKey: string;
  title: string;
  format: string;
  sourceMode: string;
  sourceBadge: string;
  generatedAt: string;
  rowCount: number;
  summary: Record<string, any>;
  columns: string[];
  rows: Record<string, any>[];
}

export interface ReportSchedule {
  id: number;
  scheduleId: string;
  templateKey: string;
  title: string;
  format: string;
  cadence: string;
  sourceMode: string;
  enabled: boolean;
  lastRunAt?: string | null;
  createdAt: string;
}

export interface WorkspaceSettings {
  id?: number | null;
  workspaceName: string;
  supportEmail?: string | null;
  alertCpuThreshold: number;
  alertMemoryThreshold: number;
  alertStorageThreshold: number;
  alertTemperatureThreshold: number;
  collectionIntervalSeconds: number;
  telemetryRetentionDays: number;
  simulationEnabled: boolean;
  enforceSso: boolean;
  requireMfa: boolean;
  rotateApiKeysQuarterly: boolean;
  snapshotCadenceHours: number;
  smtpHost?: string | null;
  smtpPort: number;
  smtpFromAddress?: string | null;
  hasSmtpPassword: boolean;
  updatedAt?: string | null;
}

export interface WorkspaceSettingsUpdate extends Partial<Omit<WorkspaceSettings, "id" | "hasSmtpPassword" | "updatedAt">> {
  smtpPassword?: string;
  clearSmtpPassword?: boolean;
}

export interface TopologyNode {
  id: string;
  resourceId: string;
  resourceType: "connection" | "host" | "vm" | "datastore" | "network" | string;
  label: string;
  status: string;
  provider?: string | null;
  connectionId?: number | null;
  metrics: Record<string, any>;
}

export interface TopologyEdge {
  id: string;
  source: string;
  target: string;
  relationship: string;
  provider?: string | null;
}

export interface TopologyResponse {
  nodes: TopologyNode[];
  edges: TopologyEdge[];
  summary: Record<string, number>;
  sourceMode: string;
  sourceBadge: string;
  hasData: boolean;
}

class ApiClient {
  private getHeaders() {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
    };
    if (typeof localStorage !== "undefined") {
      const token = localStorage.getItem("cloudaxis-access-token");
      if (token) {
        headers["Authorization"] = `Bearer ${token}`;
      }
    }
    return headers;
  }

  private async request<T>(path: string, options: RequestInit = {}): Promise<T> {
    const url = `${API_BASE_URL}${path}`;
    const response = await fetch(url, {
      ...options,
      headers: {
        ...this.getHeaders(),
        ...options.headers,
      },
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: "An error occurred" }));
      const message = error.detail || error.message || "An error occurred";

      if (response.status === 401 && path !== "/auth/login" && typeof localStorage !== "undefined") {
        localStorage.removeItem("cloudaxis-access-token");
        localStorage.removeItem("cloudaxis-user");
        localStorage.removeItem("cloudaxis-refresh-token");
      }

      throw new Error(message);
    }

    if (response.status === 204) {
      return {} as T;
    }

    return response.json();
  }

  async get<T>(path: string): Promise<T> {
    return this.request<T>(path, { method: "GET" });
  }

  async post<T>(path: string, body?: any): Promise<T> {
    return this.request<T>(path, {
      method: "POST",
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  }

  async put<T>(path: string, body?: any): Promise<T> {
    return this.request<T>(path, {
      method: "PUT",
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  }

  async delete<T>(path: string): Promise<T> {
    return this.request<T>(path, { method: "DELETE" });
  }

  async postBlob(path: string, body?: any): Promise<Blob> {
    const url = `${API_BASE_URL}${path}`;
    const response = await fetch(url, {
      method: "POST",
      headers: this.getHeaders(),
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: "Export failed" }));
      if (response.status === 401 && typeof localStorage !== "undefined") {
        localStorage.removeItem("cloudaxis-access-token");
        localStorage.removeItem("cloudaxis-user");
        localStorage.removeItem("cloudaxis-refresh-token");
      }
      throw new Error(error.detail || error.message || "Export failed");
    }
    return response.blob();
  }
}

export const api = new ApiClient();

// Domain specific API calls
export const authApi = {
  login: (body: any) => api.post<TokenPair>("/auth/login", body),
  register: (body: any) => api.post<TokenPair>("/auth/register", body),
  me: () => api.get<User>("/auth/me"),
  logout: (body: any) => api.post<void>("/auth/logout", body),
  wsTicket: () => api.post<{ ticket: string; expiresIn: number }>("/auth/ws-ticket", {}),
};

export const dashboardApi = {
  getSummary: (sourceMode?: SourceMode) =>
    api.get<DashboardSummary>(`/dashboard/summary${buildQuery({ sourceMode })}`),
  getForecast: (sourceMode?: SourceMode) =>
    api.get<CapacityForecastResponse>(`/dashboard/forecast${buildQuery({ sourceMode })}`),
};

export const serversApi = {
  list: (skip = 0, limit = 100, sourceMode?: SourceMode) =>
    api.get<PaginatedResponse<Server>>(`/servers/${buildQuery({ skip, limit, sourceMode })}`),
  listItems: async (skip = 0, limit = 100, sourceMode?: SourceMode) => {
    const res = await api.get<PaginatedResponse<Server>>(`/servers/${buildQuery({ skip, limit, sourceMode })}`);
    return res.items;
  },
  get: (id: number | string) => api.get<Server>(`/servers/${id}`),
  create: (body: Partial<Server>) => api.post<Server>("/servers/", body),
  update: (id: number | string, body: Partial<Server>) => api.put<Server>(`/servers/${id}`, body),
  delete: (id: number | string) => api.delete<void>(`/servers/${id}`),
};

export const vmsApi = {
  list: (skip = 0, limit = 100, sourceMode?: SourceMode) =>
    api.get<PaginatedResponse<VM>>(`/vms/${buildQuery({ skip, limit, sourceMode })}`),
  listItems: async (skip = 0, limit = 100, sourceMode?: SourceMode) => {
    const res = await api.get<PaginatedResponse<VM>>(`/vms/${buildQuery({ skip, limit, sourceMode })}`);
    return res.items;
  },
  get: (id: number | string) => api.get<VM>(`/vms/${id}`),
  create: (body: Partial<VM>) => api.post<VM>("/vms/", body),
  update: (id: number | string, body: Partial<VM>) => api.put<VM>(`/vms/${id}`, body),
  delete: (id: number | string) => api.delete<void>(`/vms/${id}`),
  listByServer: (serverId: number | string, skip = 0, limit = 100) =>
    api.get<PaginatedResponse<VM>>(`/vms/server/${serverId}?skip=${skip}&limit=${limit}`),
};

export const storageApi = {
  list: (skip = 0, limit = 100, sourceMode?: SourceMode) =>
    api.get<PaginatedResponse<Datastore>>(`/storage/${buildQuery({ skip, limit, sourceMode })}`),
  listItems: async (skip = 0, limit = 100, sourceMode?: SourceMode) => {
    const res = await api.get<PaginatedResponse<Datastore>>(`/storage/${buildQuery({ skip, limit, sourceMode })}`);
    return res.items;
  },
  get: (id: number | string) => api.get<Datastore>(`/storage/${id}`),
  create: (body: Partial<Datastore>) => api.post<Datastore>("/storage/", body),
  update: (id: number | string, body: Partial<Datastore>) => api.put<Datastore>(`/storage/${id}`, body),
  delete: (id: number | string) => api.delete<void>(`/storage/${id}`),
};

export const networkApi = {
  list: (skip = 0, limit = 100, sourceMode?: SourceMode) =>
    api.get<PaginatedResponse<NetworkDevice>>(`/network/${buildQuery({ skip, limit, sourceMode })}`),
  listItems: async (skip = 0, limit = 100, sourceMode?: SourceMode) => {
    const res = await api.get<PaginatedResponse<NetworkDevice>>(`/network/${buildQuery({ skip, limit, sourceMode })}`);
    return res.items;
  },
  get: (id: number | string) => api.get<NetworkDevice>(`/network/${id}`),
  create: (body: Partial<NetworkDevice>) => api.post<NetworkDevice>("/network/", body),
  update: (id: number | string, body: Partial<NetworkDevice>) => api.put<NetworkDevice>(`/network/${id}`, body),
  delete: (id: number | string) => api.delete<void>(`/network/${id}`),
};

export const alertsApi = {
  list: (skip = 0, limit = 100, sourceMode?: SourceMode) =>
    api.get<PaginatedResponse<Alert>>(`/alerts/${buildQuery({ skip, limit, sourceMode })}`),
  listItems: async (skip = 0, limit = 100, sourceMode?: SourceMode) => {
    const res = await api.get<PaginatedResponse<Alert>>(`/alerts/${buildQuery({ skip, limit, sourceMode })}`);
    return res.items;
  },
  get: (id: number | string) => api.get<Alert>(`/alerts/${id}`),
  create: (body: Partial<Alert>) => api.post<Alert>("/alerts/", body),
  update: (id: number | string, body: Partial<Alert>) => api.put<Alert>(`/alerts/${id}`, body),
  delete: (id: number | string) => api.delete<void>(`/alerts/${id}`),
  listBySeverity: (severity: string, skip = 0, limit = 100, sourceMode?: SourceMode) =>
    api.get<PaginatedResponse<Alert>>(`/alerts/severity/${severity}${buildQuery({ skip, limit, sourceMode })}`),
};

export const inventoryApi = {
  list: (skip = 0, limit = 100, sourceMode?: SourceMode) =>
    api.get<PaginatedResponse<InventoryItem>>(`/inventory/${buildQuery({ skip, limit, sourceMode })}`),
  listItems: async (skip = 0, limit = 100, sourceMode?: SourceMode) => {
    const res = await api.get<PaginatedResponse<InventoryItem>>(`/inventory/${buildQuery({ skip, limit, sourceMode })}`);
    return res.items;
  },
  get: (id: number | string) => api.get<InventoryItem>(`/inventory/${id}`),
  create: (body: Partial<InventoryItem>) => api.post<InventoryItem>("/inventory/", body),
  update: (id: number | string, body: Partial<InventoryItem>) => api.put<InventoryItem>(`/inventory/${id}`, body),
  delete: (id: number | string) => api.delete<void>(`/inventory/${id}`),
  listByCategory: (category: string, skip = 0, limit = 100, sourceMode?: SourceMode) =>
    api.get<PaginatedResponse<InventoryItem>>(`/inventory/category/${category}${buildQuery({ skip, limit, sourceMode })}`),
};

export const usersApi = {
  list: (skip = 0, limit = 100) => api.get<User[]>(`/users/?skip=${skip}&limit=${limit}`),
  get: (id: number | string) => api.get<User>(`/users/${id}`),
  create: (body: any) => api.post<User>("/users/", body),
  update: (id: number | string, body: any) => api.put<User>(`/users/${id}`, body),
  delete: (id: number | string) => api.delete<void>(`/users/${id}`),
};

export const connectionsApi = {
  list: (skip = 0, limit = 100) =>
    api.get<{ items: InfrastructureConnection[]; total: number }>(`/connections/?skip=${skip}&limit=${limit}`),
  get: (id: number | string) => api.get<InfrastructureConnection>(`/connections/${id}`),
  create: (body: any) => api.post<InfrastructureConnection>("/connections/", body),
  update: (id: number | string, body: any) => api.put<InfrastructureConnection>(`/connections/${id}`, body),
  delete: (id: number | string) => api.delete<void>(`/connections/${id}`),
  test: (id: number | string) => api.post<ConnectionTestResult>(`/connections/${id}/test`, {}),
  sync: (id: number | string) => api.post<SyncResult>(`/connections/${id}/sync`, {}),
};

export const monitoringApi = {
  create: (body: any) => api.post<MetricSample>("/monitoring/", body),
  listByDevice: (deviceId: string, skip = 0, limit = 100, sourceMode?: SourceMode) =>
    api.get<MetricSample[]>(`/monitoring/device/${deviceId}${buildQuery({ skip, limit, sourceMode })}`),
  getRecent: (hours = 24, skip = 0, limit = 100, sourceMode?: SourceMode) =>
    api.get<MetricSample[]>(`/monitoring/recent${buildQuery({ hours, skip, limit, sourceMode })}`),
  querySamples: (params: Record<string, any> = {}) => {
    const qs = buildQuery(params);
    return api.get<MetricSample[]>(`/monitoring/samples${qs}`);
  },
  getTimeline: (hours = 24, sourceMode?: SourceMode) =>
    api.get<TimelineResponse>(`/monitoring/timeline${buildQuery({ hours, sourceMode })}`),
  getStatus: (sourceMode?: SourceMode) =>
    api.get<TelemetryStatus>(`/monitoring/status${buildQuery({ sourceMode })}`),
  getHistory: (hours = 24, sourceMode?: SourceMode) =>
    api.get<HistoricalSummary>(`/monitoring/history${buildQuery({ hours, sourceMode })}`),
};

export const reportsApi = {
  templates: () => api.get<ReportTemplate[]>("/reports/templates"),
  generate: (body: ReportGeneratePayload) => api.post<ReportGenerateResponse>("/reports/generate", body),
  generateCsvBlob: (body: Omit<ReportGeneratePayload, "format">) =>
    api.postBlob("/reports/generate", { ...body, format: "csv" }),
  listSchedules: () => api.get<ReportSchedule[]>("/reports/schedules"),
  createSchedule: (body: {
    templateKey: string;
    title?: string;
    format: string;
    cadence: string;
    sourceMode: SourceMode;
  }) => api.post<ReportSchedule>("/reports/schedules", body),
  deleteSchedule: (scheduleId: string) => api.delete<void>(`/reports/schedules/${scheduleId}`),
};

export const settingsApi = {
  get: () => api.get<WorkspaceSettings>("/settings/"),
  update: (body: WorkspaceSettingsUpdate) => api.put<WorkspaceSettings>("/settings/", body),
};

export const topologyApi = {
  get: (sourceMode?: SourceMode) =>
    api.get<TopologyResponse>(`/topology/${buildQuery({ sourceMode })}`),
};
