/**
 * Pure WebSocket URL and backoff helpers for CloudAxis live telemetry streaming.
 */
import type { SourceMode } from "./source-mode-core";

export type StreamConnectionState = "connecting" | "live_ws" | "polling_fallback" | "disconnected";

export function buildTelemetryWsUrl(
  ticket: string,
  sourceMode: SourceMode,
  options?: { protocol?: string; host?: string; apiBaseUrl?: string },
): string {
  const apiBase = options?.apiBaseUrl || "/api/v1";
  const params = new URLSearchParams({
    ticket,
    sourceMode,
  });

  if (apiBase.startsWith("http://") || apiBase.startsWith("https://")) {
    const wsBase = apiBase.replace(/^http/i, "ws").replace(/\/+$/, "");
    return `${wsBase}/ws/telemetry?${params.toString()}`;
  }

  const proto = options?.protocol === "https:" ? "wss:" : "ws:";
  const host = options?.host || "localhost:8000";
  const prefix = apiBase.startsWith("/") ? apiBase.replace(/\/+$/, "") : `/${apiBase.replace(/\/+$/, "")}`;
  return `${proto}//${host}${prefix}/ws/telemetry?${params.toString()}`;
}

export function getReconnectDelayMs(attempt: number): number {
  const safeAttempt = Math.max(0, Math.min(attempt, 5));
  return Math.min(30000, 2000 * Math.pow(2, safeAttempt));
}
