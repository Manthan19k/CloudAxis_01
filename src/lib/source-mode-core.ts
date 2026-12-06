/**
 * Pure source-mode helpers (framework-agnostic for unit testing).
 */
export type SourceMode = "simulation" | "live" | "all";
export type SourceBadgeLabel = "SIMULATED" | "LIVE" | "MIXED SOURCES";

export const DEFAULT_SOURCE_MODE: SourceMode = "simulation";
export const SOURCE_MODE_STORAGE_KEY = "cloudaxis-source-mode";

export function normalizeSourceMode(value: unknown): SourceMode {
  if (typeof value !== "string") return DEFAULT_SOURCE_MODE;
  const clean = value.trim().toLowerCase();
  if (clean === "live" || clean === "vmware") return "live";
  if (clean === "all" || clean === "mixed") return "all";
  if (clean === "simulation" || clean === "simulated" || clean === "mock") return "simulation";
  return DEFAULT_SOURCE_MODE;
}

export function getSourceBadgeLabel(mode: SourceMode): SourceBadgeLabel {
  if (mode === "live") return "LIVE";
  if (mode === "all") return "MIXED SOURCES";
  return "SIMULATED";
}

export function getProviderBadgeLabel(provider?: string | null): SourceBadgeLabel {
  if (!provider) return "SIMULATED";
  const p = provider.trim().toLowerCase();
  if (p === "vmware" || p === "hyperv" || p === "proxmox" || p === "aws" || p === "azure" || p === "gcp") {
    return "LIVE";
  }
  return "SIMULATED";
}
