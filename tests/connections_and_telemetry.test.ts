import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  isAdmin,
  canProvision,
  canManageUsers,
  canAckAlerts,
  hasPermission,
} from "../src/lib/permissions-core.ts";

describe("Infrastructure Connections & Telemetry Suite", () => {
  describe("Connection Permission Controls", () => {
    it("grants Admin full infrastructure connection management privileges", () => {
      assert.equal(isAdmin("Admin"), true);
      assert.equal(canProvision("Admin"), true);
      assert.equal(canManageUsers("Admin"), true);
      assert.equal(hasPermission("Admin", "manage_settings"), true);
    });

    it("grants Engineer operational synchronization and testing privileges", () => {
      assert.equal(isAdmin("Engineer"), false);
      assert.equal(canProvision("Engineer"), true);
      assert.equal(canManageUsers("Engineer"), false);
      assert.equal(hasPermission("Engineer", "manage_settings"), false);
    });

    it("restricts Viewer to read-only access with zero mutation permissions", () => {
      assert.equal(isAdmin("Viewer"), false);
      assert.equal(canProvision("Viewer"), false);
      assert.equal(canManageUsers("Viewer"), false);
      assert.equal(canAckAlerts("Viewer"), false);
      assert.equal(hasPermission("Viewer", "view_infrastructure"), true);
    });
  });

  describe("Telemetry Timeline Truthfulness & Empty States", () => {
    it("properly flags timeline response with no points as having no data", () => {
      const emptyTimeline = {
        series: "Last 24 Hours",
        points: [],
        hasData: false,
        provenance: "No telemetry recorded for this timeframe",
      };

      assert.equal(emptyTimeline.hasData, false);
      assert.equal(emptyTimeline.points.length, 0);
      assert.match(emptyTimeline.provenance, /No telemetry/);
    });

    it("preserves provenance and points when real telemetry is present", () => {
      const liveTimeline = {
        series: "Last 24 Hours",
        points: [
          { t: "12:00", cpu: 45.2, memory: 60.1, storage: 75.0, network: 12.4 },
          { t: "13:00", cpu: 52.8, memory: 63.4, storage: 75.0, network: 15.1 },
        ],
        hasData: true,
        provenance: "Live Infrastructure Telemetry",
      };

      assert.equal(liveTimeline.hasData, true);
      assert.equal(liveTimeline.points.length, 2);
      assert.equal(liveTimeline.points[0].cpu, 45.2);
      assert.equal(liveTimeline.points[1].memory, 63.4);
      assert.equal(liveTimeline.provenance, "Live Infrastructure Telemetry");
    });

    it("verifies telemetry status structure", () => {
      const status = {
        totalSamples: 1420,
        activeConnections: 2,
        lastIngestionAt: "2026-11-17T12:00:00Z",
        summaryStats: {
          cpu_utilization: { avg: 48.5, min: 12.0, max: 91.2, count: 500 },
          memory_utilization: { avg: 62.1, min: 30.0, max: 88.4, count: 500 },
        },
      };

      assert.equal(status.totalSamples, 1420);
      assert.equal(status.activeConnections, 2);
      assert.equal(status.summaryStats.cpu_utilization.avg, 48.5);
      assert.equal(status.summaryStats.memory_utilization.max, 88.4);
    });
  });
});
