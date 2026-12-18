interface KpiCardProps {
  label: string;
  value: string;
  subtext: string;
  tone?: "neutral" | "positive" | "negative" | "warning" | "accent";
}

export function KpiCard({
  label,
  value,
  subtext,
  tone = "neutral",
}: KpiCardProps) {
  const toneClass =
    tone === "positive"
      ? "text-tk-positive"
      : tone === "negative"
        ? "text-tk-negative"
        : tone === "warning"
          ? "text-tk-warning"
          : tone === "accent"
            ? "text-tk-accent"
            : "text-tk-text";

  const pillClass =
    tone === "positive"
      ? "bg-tk-positive-soft text-tk-positive"
      : tone === "negative"
        ? "bg-tk-negative-soft text-tk-negative"
        : tone === "warning"
          ? "bg-tk-warning-soft text-tk-warning"
          : tone === "accent"
            ? "bg-tk-accent-soft text-tk-accent"
            : "bg-tk-surface text-tk-muted";

  return (
    <div className="tk-card p-5 hover:border-tk-accent/30">
      <div className="flex items-center justify-between gap-2">
        <p className="text-[11px] font-semibold uppercase tracking-wider text-tk-muted">
          {label}
        </p>
        <span className={`h-2 w-2 rounded-full ${pillClass.split(" ")[0]}`} />
      </div>
      <p
        className={`mt-2.5 text-2xl font-semibold tracking-tight tabular-nums ${toneClass}`}
      >
        {value}
      </p>
      <p className="mt-1.5 text-xs text-tk-muted">{subtext}</p>
    </div>
  );
}
