/**
 * Telemetry freshness evaluation and formatting for CloudAxis monitoring.
 */
export type TelemetryStatus = "loading" | "error" | "empty" | "fresh" | "stale";

export interface TelemetrySampleLike {
  id?: number;
  source?: string;
  metric?: string;
  value?: number;
  unit?: string;
  recordedAt?: string;
}

export interface TelemetryFreshnessResult {
  status: TelemetryStatus;
  isLive: boolean;
  isStale: boolean;
  isEmpty: boolean;
  latestTimestamp: Date | null;
  formattedLastTime: string;
}

export const FRESHNESS_THRESHOLD_MS = 15 * 60 * 1000; // 15 minutes

export function formatTelemetryTime(date: Date, now: Date = new Date()): string {
  const isSameDay =
    date.getFullYear() === now.getFullYear() &&
    date.getMonth() === now.getMonth() &&
    date.getDate() === now.getDate();

  if (isSameDay) {
    return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  return date.toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/**
 * Evaluates whether telemetry data is fresh, stale, empty, loading, or errored.
 *
 * Rules:
 * - Fresh: latest valid sample within the last 15 minutes.
 * - Stale: latest valid sample older than 15 minutes.
 * - Empty: no samples, or no sample has a valid parseable timestamp.
 * - Error: API request failed.
 * - Loading: initial request in progress.
 */
export function evaluateTelemetryFreshness(
  samples: TelemetrySampleLike[] | undefined,
  isLoading: boolean,
  isError: boolean,
  now: number = Date.now(),
): TelemetryFreshnessResult {
  if (isLoading) {
    return {
      status: "loading",
      isLive: false,
      isStale: false,
      isEmpty: false,
      latestTimestamp: null,
      formattedLastTime: "",
    };
  }

  if (isError) {
    return {
      status: "error",
      isLive: false,
      isStale: false,
      isEmpty: false,
      latestTimestamp: null,
      formattedLastTime: "",
    };
  }

  if (!samples || samples.length === 0) {
    return {
      status: "empty",
      isLive: false,
      isStale: false,
      isEmpty: true,
      latestTimestamp: null,
      formattedLastTime: "",
    };
  }

  let latestTimestamp: Date | null = null;
  for (const s of samples) {
    if (s.recordedAt && typeof s.recordedAt === "string") {
      const d = new Date(s.recordedAt);
      const timeMs = d.getTime();
      if (!isNaN(timeMs)) {
        if (!latestTimestamp || timeMs > latestTimestamp.getTime()) {
          latestTimestamp = d;
        }
      }
    }
  }

  if (!latestTimestamp) {
    // Samples provided, but none contained a valid timestamp
    return {
      status: "empty",
      isLive: false,
      isStale: false,
      isEmpty: true,
      latestTimestamp: null,
      formattedLastTime: "",
    };
  }

  const ageMs = now - latestTimestamp.getTime();
  const formattedLastTime = formatTelemetryTime(latestTimestamp, new Date(now));

  // Allow up to 60s future clock skew; within 15 minutes is fresh
  if (ageMs >= -60_000 && ageMs <= FRESHNESS_THRESHOLD_MS) {
    return {
      status: "fresh",
      isLive: true,
      isStale: false,
      isEmpty: false,
      latestTimestamp,
      formattedLastTime,
    };
  }

  return {
    status: "stale",
    isLive: false,
    isStale: true,
    isEmpty: false,
    latestTimestamp,
    formattedLastTime,
  };
}

