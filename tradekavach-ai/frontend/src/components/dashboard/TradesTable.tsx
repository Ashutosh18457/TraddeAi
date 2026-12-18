import { ExecutedTrade } from "@/lib/types";

export function TradesTable({ trades }: { trades: ExecutedTrade[] }) {
  if (trades.length === 0) {
    return (
      <p className="rounded-xl border border-dashed border-tk-border bg-tk-surface py-8 text-center text-xs text-tk-muted">
        No closed round-trip trades found for this view.
      </p>
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left text-xs">
        <thead>
          <tr className="border-b border-tk-border text-[11px] font-semibold uppercase tracking-wider text-tk-muted">
            <th className="py-3 pr-3">Instrument</th>
            <th className="py-3 pr-3">Segment</th>
            <th className="py-3 pr-3">Broker</th>
            <th className="py-3 pr-3">Qty</th>
            <th className="py-3 pr-3">Entry → Exit</th>
            <th className="py-3 pr-3">Gross P&amp;L</th>
            <th className="py-3 pr-3">Charges</th>
            <th className="py-3 pr-3">Net P&amp;L</th>
            <th className="py-3 pr-3">Rule / Source</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-tk-border">
          {trades.map((t) => (
            <tr key={t.id} className="transition hover:bg-tk-surface/70">
              <td className="py-3 pr-3 font-semibold text-tk-text">{t.symbol}</td>
              <td className="py-3 pr-3 text-tk-muted">{t.segment}</td>
              <td className="py-3 pr-3 uppercase text-tk-muted">{t.broker_name}</td>
              <td className="py-3 pr-3 tabular-nums text-tk-text">{t.quantity}</td>
              <td className="py-3 pr-3 tabular-nums text-tk-muted">
                ₹{t.entry_price} → ₹{t.exit_price}
              </td>
              <td
                className={`py-3 pr-3 font-medium tabular-nums ${
                  t.gross_pnl >= 0 ? "text-tk-positive" : "text-tk-negative"
                }`}
              >
                {t.gross_pnl >= 0 ? "+" : "-"}₹
                {Math.abs(t.gross_pnl).toLocaleString("en-IN")}
              </td>
              <td className="py-3 pr-3 tabular-nums text-tk-warning">
                ₹{t.total_charges.toLocaleString("en-IN")}
              </td>
              <td
                className={`py-3 pr-3 font-semibold tabular-nums ${
                  t.net_pnl >= 0 ? "text-tk-positive" : "text-tk-negative"
                }`}
              >
                {t.net_pnl >= 0 ? "+" : "-"}₹
                {Math.abs(t.net_pnl).toLocaleString("en-IN")}
              </td>
              <td className="py-3 pr-3">
                <span className="rounded-lg border border-tk-border bg-tk-surface px-2 py-0.5 text-[10px] font-medium text-tk-muted">
                  {t.charge_source} • {t.rule_version}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
