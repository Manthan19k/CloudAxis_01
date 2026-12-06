import { createContext, useContext, useState, type ReactNode } from "react";
import {
  DEFAULT_SOURCE_MODE,
  SOURCE_MODE_STORAGE_KEY,
  type SourceBadgeLabel,
  type SourceMode,
  getSourceBadgeLabel,
  normalizeSourceMode,
} from "./source-mode-core";

export type { SourceMode, SourceBadgeLabel };
export { getProviderBadgeLabel, getSourceBadgeLabel, normalizeSourceMode } from "./source-mode-core";

interface SourceModeContextValue {
  sourceMode: SourceMode;
  sourceBadge: SourceBadgeLabel;
  setSourceMode: (mode: SourceMode) => void;
}

const SourceModeCtx = createContext<SourceModeContextValue>({
  sourceMode: DEFAULT_SOURCE_MODE,
  sourceBadge: getSourceBadgeLabel(DEFAULT_SOURCE_MODE),
  setSourceMode: () => {},
});

function readStoredMode(): SourceMode {
  if (typeof localStorage === "undefined") return DEFAULT_SOURCE_MODE;
  const raw = localStorage.getItem(SOURCE_MODE_STORAGE_KEY);
  return raw ? normalizeSourceMode(raw) : DEFAULT_SOURCE_MODE;
}

export function SourceModeProvider({ children }: { children: ReactNode }) {
  const [sourceMode, setModeState] = useState<SourceMode>(() => readStoredMode());

  const setSourceMode = (mode: SourceMode) => {
    const normalized = normalizeSourceMode(mode);
    setModeState(normalized);
    if (typeof localStorage !== "undefined") {
      localStorage.setItem(SOURCE_MODE_STORAGE_KEY, normalized);
    }
  };

  return (
    <SourceModeCtx.Provider
      value={{
        sourceMode,
        sourceBadge: getSourceBadgeLabel(sourceMode),
        setSourceMode,
      }}
    >
      {children}
    </SourceModeCtx.Provider>
  );
}

export const useSourceMode = () => useContext(SourceModeCtx);
