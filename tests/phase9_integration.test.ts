import assert from "node:assert/strict";
import { afterEach, describe, it } from "node:test";
import {
  buildTelemetryWsUrl,
  getReconnectDelayMs,
} from "../src/lib/telemetry-stream-core.ts";
import { reportsApi, settingsApi, topologyApi } from "../src/lib/api.ts";

const originalFetch = globalThis.fetch;

afterEach(() => {
  globalThis.fetch = originalFetch;
});

describe("Phase 9 WebSocket & Operational APIs Suite", () => {
  it("constructs authenticated WebSocket URLs safely across relative and absolute API bases", () => {
    const wsRel = buildTelemetryWsUrl("tkt-abc", "simulation", {
      protocol: "http:",
      host: "localhost:3000",
      apiBaseUrl: "/api/v1",
    });
    assert.equal(wsRel, "ws://localhost:3000/api/v1/ws/telemetry?ticket=tkt-abc&sourceMode=simulation");

    const wsAbs = buildTelemetryWsUrl("tkt-xyz", "live", {
      apiBaseUrl: "https://api.cloudaxis.io/api/v1/",
    });
    assert.equal(wsAbs, "wss://api.cloudaxis.io/api/v1/ws/telemetry?ticket=tkt-xyz&sourceMode=live");
  });

  it("caps WebSocket exponential reconnect backoff at 30 seconds", () => {
    assert.equal(getReconnectDelayMs(0), 2000);
    assert.equal(getReconnectDelayMs(1), 4000);
    assert.equal(getReconnectDelayMs(3), 16000);
    assert.equal(getReconnectDelayMs(10), 30000);
  });

  it("fetches topology filtered by sourceMode", async () => {
    let calledUrl = "";
    globalThis.fetch = (async (input: RequestInfo | URL) => {
      calledUrl = String(input);
      return new Response(
        JSON.stringify({
          nodes: [],
          edges: [],
          summary: { hosts: 0 },
          sourceMode: "live",
          sourceBadge: "LIVE INFRASTRUCTURE",
          hasData: false,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    const topo = await topologyApi.get("live");
    assert.equal(calledUrl, "/api/v1/topology/?sourceMode=live");
    assert.equal(topo.hasData, false);
    assert.equal(topo.sourceMode, "live");
  });

  it("reads and updates persistent workspace settings", async () => {
    let method = "";
    globalThis.fetch = (async (_input: RequestInfo | URL, init?: RequestInit) => {
      method = init?.method || "GET";
      return new Response(
        JSON.stringify({
          workspaceName: "CloudAxis Prod",
          alertCpuThreshold: 80,
          alertMemoryThreshold: 90,
          alertStorageThreshold: 85,
          alertTemperatureThreshold: 72,
          collectionIntervalSeconds: 60,
          telemetryRetentionDays: 30,
          simulationEnabled: true,
          enforceSso: true,
          requireMfa: true,
          rotateApiKeysQuarterly: true,
          snapshotCadenceHours: 6,
          smtpPort: 587,
          hasSmtpPassword: true,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    const res = await settingsApi.update({ workspaceName: "CloudAxis Prod", alertCpuThreshold: 80 });
    assert.equal(method, "PUT");
    assert.equal(res.hasSmtpPassword, true);
    assert.equal(res.alertCpuThreshold, 80);
  });

  it("generates reports and CSV exports against backend endpoint", async () => {
    const calls: string[] = [];
    globalThis.fetch = (async (input: RequestInfo | URL) => {
      calls.push(String(input));
      if (calls.length === 1) {
        return new Response("dsId,name\nDS-1,vsan", { status: 200 });
      }
      return new Response(
        JSON.stringify({
          templateKey: "daily_health",
          title: "Daily infrastructure health",
          format: "json",
          sourceMode: "simulation",
          sourceBadge: "SIMULATED DATA",
          generatedAt: "2026-12-06T12:00:00Z",
          rowCount: 1,
          summary: {},
          columns: ["name"],
          rows: [{ name: "esxi-01" }],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    const blob = await reportsApi.generateCsvBlob({ templateKey: "datastore_utilization", sourceMode: "simulation" });
    assert.equal(await blob.text(), "dsId,name\nDS-1,vsan");

    const jsonRes = await reportsApi.generate({
      templateKey: "daily_health",
      format: "json",
      sourceMode: "simulation",
    });
    assert.equal(jsonRes.rowCount, 1);
  });

  it("clears stored credentials if CSV export receives HTTP 401", async () => {
    const store: Record<string, string> = {
      "cloudaxis-access-token": "expired-token",
      "cloudaxis-refresh-token": "refresh",
      "cloudaxis-user": "{\"email\":\"admin@cloudaxis.com\"}",
    };
    const originalStorage = (globalThis as any).localStorage;
    (globalThis as any).localStorage = {
      getItem: (k: string) => store[k] ?? null,
      setItem: (k: string, v: string) => {
        store[k] = v;
      },
      removeItem: (k: string) => {
        delete store[k];
      },
    };
    try {
      globalThis.fetch = (async () =>
        new Response(JSON.stringify({ detail: "Token expired" }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        })) as typeof fetch;

      await assert.rejects(
        () => reportsApi.generateCsvBlob({ templateKey: "daily_health", sourceMode: "simulation" }),
        /Token expired/,
      );
      assert.equal(store["cloudaxis-access-token"], undefined);
      assert.equal(store["cloudaxis-user"], undefined);
      assert.equal(store["cloudaxis-refresh-token"], undefined);
    } finally {
      (globalThis as any).localStorage = originalStorage;
    }
  });
});
