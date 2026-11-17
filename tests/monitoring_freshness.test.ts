import test, { describe, it } from "node:test";
import assert from "node:assert/strict";

import {
  evaluateTelemetryFreshness,
  formatTelemetryTime,
  FRESHNESS_THRESHOLD_MS,
  type TelemetrySampleLike,
} from "../src/lib/telemetry.ts";

describe("Telemetry Freshness & Monitoring Integrity Suite", () => {
  const BASE_TIME = new Date("2026-11-17T12:00:00Z").getTime();

  describe("Fresh Telemetry (< 15 Minutes)", () => {
    it("identifies telemetry recorded 2 minutes ago as fresh and live", () => {
      const samples: TelemetrySampleLike[] = [
        {
          id: 1,
          metric: "cpu_utilization",
          value: 45.2,
          recordedAt: new Date(BASE_TIME - 2 * 60 * 1000).toISOString(),
        },
      ];

      const result = evaluateTelemetryFreshness(samples, false, false, BASE_TIME);
      assert.equal(result.status, "fresh");
      assert.equal(result.isLive, true);
      assert.equal(result.isStale, false);
      assert.equal(result.isEmpty, false);
      assert.notEqual(result.latestTimestamp, null);
    });

    it("identifies telemetry recorded 14 minutes ago as fresh", () => {
      const samples: TelemetrySampleLike[] = [
        {
          id: 2,
          metric: "memory_utilization",
          value: 78.5,
          recordedAt: new Date(BASE_TIME - 14 * 60 * 1000).toISOString(),
        },
      ];

      const result = evaluateTelemetryFreshness(samples, false, false, BASE_TIME);
      assert.equal(result.status, "fresh");
      assert.equal(result.isLive, true);
      assert.equal(result.isStale, false);
    });

    it("allows minor forward clock skew (within 60s) as fresh", () => {
      const samples: TelemetrySampleLike[] = [
        {
          id: 3,
          metric: "cpu_utilization",
          value: 12.0,
          recordedAt: new Date(BASE_TIME + 15 * 1000).toISOString(), // 15s in the future
        },
      ];

      const result = evaluateTelemetryFreshness(samples, false, false, BASE_TIME);
      assert.equal(result.status, "fresh");
      assert.equal(result.isLive, true);
    });
  });

  describe("Stale Telemetry (> 15 Minutes)", () => {
    it("identifies telemetry recorded 16 minutes ago as stale and NOT live", () => {
      const samples: TelemetrySampleLike[] = [
        {
          id: 4,
          metric: "cpu_utilization",
          value: 55.0,
          recordedAt: new Date(BASE_TIME - 16 * 60 * 1000).toISOString(),
        },
      ];

      const result = evaluateTelemetryFreshness(samples, false, false, BASE_TIME);
      assert.equal(result.status, "stale");
      assert.equal(result.isLive, false);
      assert.equal(result.isStale, true);
      assert.equal(result.isEmpty, false);
      assert.notEqual(result.formattedLastTime, "");
    });

    it("identifies telemetry recorded 2 hours ago as stale", () => {
      const samples: TelemetrySampleLike[] = [
        {
          id: 5,
          metric: "cpu_utilization",
          value: 30.0,
          recordedAt: new Date(BASE_TIME - 2 * 60 * 60 * 1000).toISOString(),
        },
      ];

      const result = evaluateTelemetryFreshness(samples, false, false, BASE_TIME);
      assert.equal(result.status, "stale");
      assert.equal(result.isLive, false);
      assert.equal(result.isStale, true);
    });

    it("identifies multi-day historical telemetry as stale and formats date appropriately", () => {
      const threeDaysAgo = new Date(BASE_TIME - 3 * 24 * 60 * 60 * 1000);
      const samples: TelemetrySampleLike[] = [
        {
          id: 6,
          metric: "cpu_utilization",
          value: 62.1,
          recordedAt: threeDaysAgo.toISOString(),
        },
      ];

      const result = evaluateTelemetryFreshness(samples, false, false, BASE_TIME);
      assert.equal(result.status, "stale");
      assert.equal(result.isLive, false);
      assert.equal(result.isStale, true);
      assert.match(result.formattedLastTime, /Nov/i);
    });
  });

  describe("Missing, Empty, and Error States", () => {
    it("returns empty status when sample array is empty", () => {
      const result = evaluateTelemetryFreshness([], false, false, BASE_TIME);
      assert.equal(result.status, "empty");
      assert.equal(result.isLive, false);
      assert.equal(result.isStale, false);
      assert.equal(result.isEmpty, true);
      assert.equal(result.latestTimestamp, null);
    });

    it("returns empty status when samples is undefined", () => {
      const result = evaluateTelemetryFreshness(undefined, false, false, BASE_TIME);
      assert.equal(result.status, "empty");
      assert.equal(result.isLive, false);
      assert.equal(result.isEmpty, true);
    });

    it("returns error status when API request fails", () => {
      const result = evaluateTelemetryFreshness([], false, true, BASE_TIME);
      assert.equal(result.status, "error");
      assert.equal(result.isLive, false);
      assert.equal(result.isStale, false);
    });

    it("returns loading status during initial request", () => {
      const result = evaluateTelemetryFreshness(undefined, true, false, BASE_TIME);
      assert.equal(result.status, "loading");
      assert.equal(result.isLive, false);
    });
  });

  describe("Timestamp Validation & Boundary Safeguards", () => {
    it("never produces Live when timestamps are invalid or unparseable", () => {
      const samples: TelemetrySampleLike[] = [
        { id: 7, metric: "cpu", value: 50, recordedAt: "not-a-valid-date" },
        { id: 8, metric: "cpu", value: 50, recordedAt: "" },
        { id: 9, metric: "cpu", value: 50, recordedAt: undefined },
      ];

      const result = evaluateTelemetryFreshness(samples, false, false, BASE_TIME);
      assert.equal(result.status, "empty");
      assert.equal(result.isLive, false);
      assert.equal(result.isStale, false);
      assert.equal(result.latestTimestamp, null);
    });

    it("picks the newest valid timestamp among multiple samples", () => {
      const samples: TelemetrySampleLike[] = [
        {
          id: 10,
          metric: "cpu",
          value: 40,
          recordedAt: new Date(BASE_TIME - 45 * 60 * 1000).toISOString(), // 45m ago
        },
        {
          id: 11,
          metric: "cpu",
          value: 65,
          recordedAt: new Date(BASE_TIME - 5 * 60 * 1000).toISOString(), // 5m ago
        },
        {
          id: 12,
          metric: "cpu",
          value: 50,
          recordedAt: new Date(BASE_TIME - 120 * 60 * 1000).toISOString(), // 2h ago
        },
      ];

      const result = evaluateTelemetryFreshness(samples, false, false, BASE_TIME);
      assert.equal(result.status, "fresh");
      assert.equal(result.isLive, true);
      assert.equal(
        result.latestTimestamp?.getTime(),
        new Date(BASE_TIME - 5 * 60 * 1000).getTime(),
      );
    });

    it("preserves genuine 0% measurements as valid readings", () => {
      const samples: TelemetrySampleLike[] = [
        {
          id: 13,
          metric: "cpu_utilization",
          value: 0,
          recordedAt: new Date(BASE_TIME - 3 * 60 * 1000).toISOString(),
        },
      ];

      const result = evaluateTelemetryFreshness(samples, false, false, BASE_TIME);
      assert.equal(result.status, "fresh");
      assert.equal(result.isLive, true);
    });
  });
});
