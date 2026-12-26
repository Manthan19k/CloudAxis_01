import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { authApi } from "./api";
import { useAuth } from "./auth";
import type { SourceMode } from "./source-mode";
import {
  buildTelemetryWsUrl,
  getReconnectDelayMs,
  type StreamConnectionState,
} from "./telemetry-stream-core";

export type { StreamConnectionState };

export function useTelemetryStream(sourceMode: SourceMode, enabled = true) {
  const { isAuthenticated } = useAuth();
  const queryClient = useQueryClient();
  const [streamState, setStreamState] = useState<StreamConnectionState>("connecting");
  const [lastEventAt, setLastEventAt] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const attemptRef = useRef(0);
  const sourceModeRef = useRef<SourceMode>(sourceMode);
  sourceModeRef.current = sourceMode;

  useEffect(() => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "subscribe", sourceMode }));
    }
  }, [sourceMode]);

  useEffect(() => {
    if (!enabled || !isAuthenticated || typeof window === "undefined" || typeof WebSocket === "undefined") {
      setStreamState("polling_fallback");
      return;
    }

    let cancelled = false;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

    const connect = async () => {
      if (cancelled) return;
      setStreamState((prev) => (prev === "live_ws" ? "live_ws" : "connecting"));
      try {
        const { ticket } = await authApi.wsTicket();
        if (cancelled) return;

        const apiBase =
          (typeof import.meta !== "undefined" && import.meta.env?.VITE_API_BASE_URL) || "/api/v1";
        const url = buildTelemetryWsUrl(ticket, sourceModeRef.current, {
          protocol: window.location.protocol,
          host: window.location.host,
          apiBaseUrl: apiBase,
        });

        const socket = new WebSocket(url);
        wsRef.current = socket;

        socket.onopen = () => {
          if (cancelled) {
            socket.close();
            return;
          }
          attemptRef.current = 0;
          setStreamState("live_ws");
        };

        socket.onmessage = (evt) => {
          try {
            const msg = JSON.parse(evt.data);
            if (msg?.type === "telemetry.updated") {
              setLastEventAt(msg.timestamp || new Date().toISOString());
              queryClient.invalidateQueries({ queryKey: ["dashboard"] });
              queryClient.invalidateQueries({ queryKey: ["monitoring"] });
              queryClient.invalidateQueries({ queryKey: ["alerts"] });
              queryClient.invalidateQueries({ queryKey: ["servers"] });
              queryClient.invalidateQueries({ queryKey: ["vms"] });
              queryClient.invalidateQueries({ queryKey: ["storage"] });
              queryClient.invalidateQueries({ queryKey: ["network"] });
              queryClient.invalidateQueries({ queryKey: ["topology"] });
            }
          } catch {
            // Ignore malformed non-JSON frame
          }
        };

        socket.onerror = () => {
          if (!cancelled) {
            setStreamState("polling_fallback");
          }
        };

        socket.onclose = () => {
          if (wsRef.current === socket) {
            wsRef.current = null;
          }
          if (cancelled) return;
          setStreamState("polling_fallback");
          const delay = getReconnectDelayMs(attemptRef.current);
          attemptRef.current += 1;
          reconnectTimer = setTimeout(connect, delay);
        };
      } catch {
        if (cancelled) return;
        setStreamState("polling_fallback");
        const delay = getReconnectDelayMs(attemptRef.current);
        attemptRef.current += 1;
        reconnectTimer = setTimeout(connect, delay);
      }
    };

    connect();

    return () => {
      cancelled = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (wsRef.current) {
        try {
          wsRef.current.close();
        } catch {
          // Ignore close race
        }
        wsRef.current = null;
      }
      setStreamState("disconnected");
    };
  }, [enabled, isAuthenticated, queryClient]);

  return { streamState, lastEventAt };
}
