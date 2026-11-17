import test, { describe, it, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";

import { api } from "../src/lib/api.ts";

describe("Frontend API Client Suite", () => {
  const originalFetch = globalThis.fetch;
  let mockStorage: Record<string, string> = {};

  beforeEach(() => {
    mockStorage = {};
    // Polyfill minimal localStorage for test runner
    (globalThis as any).localStorage = {
      getItem: (key: string) => mockStorage[key] ?? null,
      setItem: (key: string, val: string) => {
        mockStorage[key] = val;
      },
      removeItem: (key: string) => {
        delete mockStorage[key];
      },
      clear: () => {
        mockStorage = {};
      },
    };
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
    delete (globalThis as any).localStorage;
  });

  it("attaches Authorization header when token exists", async () => {
    (globalThis as any).localStorage.setItem("cloudaxis-access-token", "test-bearer-token-123");

    let capturedHeaders: Record<string, string> = {};
    globalThis.fetch = (async (url: string | URL | Request, init?: RequestInit) => {
      capturedHeaders = init?.headers as Record<string, string>;
      return new Response(JSON.stringify({ status: "ok" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }) as any;

    const res = await api.get<{ status: string }>("/test");
    assert.equal(res.status, "ok");
    assert.equal(capturedHeaders["Authorization"], "Bearer test-bearer-token-123");
    assert.equal(capturedHeaders["Content-Type"], "application/json");
  });

  it("omits Authorization header when no token is stored", async () => {
    let capturedHeaders: Record<string, string> = {};
    globalThis.fetch = (async (url: string | URL | Request, init?: RequestInit) => {
      capturedHeaders = init?.headers as Record<string, string>;
      return new Response(JSON.stringify({ data: [1, 2, 3] }), { status: 200 });
    }) as any;

    await api.get("/test-no-auth");
    assert.equal(capturedHeaders["Authorization"], undefined);
  });

  it("handles 204 No Content by returning empty object without JSON parse error", async () => {
    globalThis.fetch = (async () => {
      return new Response(null, { status: 204 });
    }) as any;

    const res = await api.delete("/test/123");
    assert.deepEqual(res, {});
  });

  it("extracts error detail from failed API response", async () => {
    globalThis.fetch = (async () => {
      return new Response(JSON.stringify({ detail: "Custom error detail message" }), {
        status: 400,
        headers: { "Content-Type": "application/json" },
      });
    }) as any;

    await assert.rejects(
      async () => {
        await api.get("/bad-request");
      },
      {
        message: "Custom error detail message",
      }
    );
  });

  it("clears stored auth credentials on 401 response from protected endpoints", async () => {
    (globalThis as any).localStorage.setItem("cloudaxis-access-token", "expired-token");
    (globalThis as any).localStorage.setItem("cloudaxis-user", JSON.stringify({ name: "Test" }));

    globalThis.fetch = (async () => {
      return new Response(JSON.stringify({ detail: "Token expired" }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      });
    }) as any;

    await assert.rejects(async () => {
      await api.get("/servers/");
    });

    assert.equal((globalThis as any).localStorage.getItem("cloudaxis-access-token"), null);
    assert.equal((globalThis as any).localStorage.getItem("cloudaxis-user"), null);
  });
});

