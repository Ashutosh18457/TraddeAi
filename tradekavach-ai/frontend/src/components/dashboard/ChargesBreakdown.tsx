export function ChargesBreakdown({
  breakdown,
  totalCharges,
  chargeSources,
}: {
  breakdown: Record<string, number>;
  totalCharges: number;
  chargeSources: Record<string, number>;
}) {
  const entries = Object.entries(breakdown);
  const denom = Math.max(1, totalCharges);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {Object.entries(chargeSources).map(([src, count]) => (
          <span
            key={src}
            className={`rounded-full border px-2.5 py-0.5 text-[10px] font-semibold ${
              src === "ACTUAL_IMPORTED"
                ? "border-tk-positive/25 bg-tk-positive-soft text-tk-positive"
                : "border-tk-border bg-tk-surface text-tk-muted"
            }`}
          >
            {src}: {count} trade(s)
          </span>
        ))}
      </div>

      {entries.length === 0 ? (
        <p className="rounded-xl border border-dashed border-tk-border bg-tk-surface p-4 text-center text-xs text-tk-muted">
          No charge entries recorded yet.
        </p>
      ) : (
        <div className="space-y-3">
          {entries.map(([key, val]) => {
            const pct = Math.min(100, Math.round((val / denom) * 100));
            return (
              <div
                key={key}
                className="grid grid-cols-[120px_1fr_84px] items-center gap-3 text-xs"
              >
                <span className="truncate font-medium text-tk-text">{key}</span>
                <div className="h-2 overflow-hidden rounded-full bg-tk-surface">
                  <div
                    className="h-full rounded-full bg-tk-accent transition-all"
                    style={{ width: `${pct}%` }}
                  />
                </div>
                <span className="text-right font-semibold tabular-nums text-tk-text">
                  ₹{val.toLocaleString("en-IN", { maximumFractionDigits: 2 })}
                </span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
