import { ShieldCheck } from "lucide-react";

export function DisclaimerBanner({ isDemo }: { isDemo?: boolean }) {
  return (
    <div className="border-b border-tk-border bg-tk-bg px-4 py-2 text-center text-[11px] text-tk-muted">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-center gap-2">
        <span className="inline-flex items-center gap-1.5">
          <ShieldCheck className="h-3.5 w-3.5 text-tk-accent" />
          <strong className="font-semibold text-tk-text">Non-Advisory Notice:</strong>
          TradeKavach AI provides independent deterministic P&amp;L accounting and behavioral risk analytics only. No buy/sell tips or profit guarantees.
        </span>
        {isDemo !== undefined && (
          <span
            className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[10px] font-semibold tracking-wide ${
              isDemo
                ? "border-tk-warning/25 bg-tk-warning-soft text-tk-warning"
                : "border-tk-positive/25 bg-tk-positive-soft text-tk-positive"
            }`}
          >
            {isDemo ? "VIEWING DEMO DATASET" : "AUTOMATED MARKET & ACCOUNT SYNC"}
          </span>
        )}
      </div>
    </div>
  );
}
