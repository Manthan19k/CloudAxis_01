/**
 * Pure state classification helper for Dashboard UI loading/error/empty/stale/active states.
 */
export type DashboardViewState = "loading" | "error" | "empty" | "stale" | "active";

export interface DashboardStateInput {
  isLoading: boolean;
  isError: boolean;
  hasData?: boolean;
  dataStatus?: string;
}

export function evaluateDashboardViewState(input: DashboardStateInput): DashboardViewState {
  if (input.isLoading) return "loading";
  if (input.isError) return "error";
  if (!input.hasData) return "empty";
  if (input.dataStatus === "stale") return "stale";
  return "active";
}
