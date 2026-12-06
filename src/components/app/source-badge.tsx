import type { SourceBadgeLabel } from "@/lib/source-mode-core";

export function SourceBadge({ label }: { label: SourceBadgeLabel | string }) {
  const upper = (label || "SIMULATED").toUpperCase();
  const styles =
    upper === "LIVE"
      ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-500"
      : upper === "MIXED SOURCES"
        ? "border-blue-500/30 bg-blue-500/10 text-blue-500"
        : "border-amber-500/30 bg-amber-500/10 text-amber-500";

  const dot =
    upper === "LIVE"
      ? "bg-emerald-500"
      : upper === "MIXED SOURCES"
        ? "bg-blue-500"
        : "bg-amber-500";

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[10px] font-semibold tracking-wide ${styles}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
      {upper}
    </span>
  );
}
