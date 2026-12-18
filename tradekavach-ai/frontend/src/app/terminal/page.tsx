"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Activity,
  Calculator,
  CandlestickChart as CandleIcon,
  Layers,
  ShieldAlert,
} from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { CandlePoint, CandlestickChart } from "@/components/charts/CandlestickChart";
import { TradesTable } from "@/components/dashboard/TradesTable";
import { api, getStoredToken, setStoredToken } from "@/lib/api";
import { ExecutedTrade, RiskOverview, UserProfile } from "@/lib/types";

export default function TradingTerminalPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isDemo, setIsDemo] = useState(false);
  const [trades, setTrades] = useState<ExecutedTrade[]>([]);
  const [risk, setRisk] = useState<RiskOverview | null>(null);
  const [selectedSymbol, setSelectedSymbol] = useState<string>("ALL");
  const [showSma, setShowSma] = useState(true);
  const [showEma, setShowEma] = useState(true);
  const [bottomTab, setBottomTab] = useState<"history" | "positions">("history");

  // Non-executing Pre-Trade Simulation Ticket
  const [simSide, setSimSide] = useState<"BUY" | "SELL">("BUY");
  const [segment, setSegment] = useState<
    "FNO_OPT" | "FNO_FUT" | "EQ_INTRADAY" | "EQ_DELIVERY"
  >("FNO_OPT");
  const [qty, setQty] = useState("75");
  const [entryPrice, setEntryPrice] = useState("150");
  const [exitPrice, setExitPrice] = useState("180");
  const [simRes, setSimRes] = useState<Awaited<
    ReturnType<typeof api.simulateBreakeven>
  > | null>(null);
  const [simLoading, setSimLoading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const [profile, tradeList, rsk] = await Promise.all([
        api.me(),
        api.getTrades(isDemo),
        api.getRiskOverview({ isDemo }).catch(() => null),
      ]);
      setUser(profile);
      setTrades(tradeList);
      setRisk(rsk);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load Trading Terminal.";
      if (
        msg.toLowerCase().includes("token") ||
        msg.toLowerCase().includes("authentication")
      ) {
        setStoredToken(null);
        router.push("/login");
        return;
      }
      setError(msg);
    } finally {
      setLoading(false);
    }
  }, [isDemo, router]);

  useEffect(() => {
    if (!getStoredToken()) {
      router.push("/login");
      return;
    }
    loadAll();
  }, [loadAll, router]);

  async function handleLogout() {
    try {
      await api.logout();
    } catch {
      // ignore
    } finally {
      setStoredToken(null);
      router.push("/login");
    }
  }

  const symbols = useMemo(() => {
    const uniq = Array.from(new Set(trades.map((t) => t.symbol)));
    return ["ALL", ...uniq];
  }, [trades]);

  const filteredTrades = useMemo(() => {
    const list =
      selectedSymbol === "ALL"
        ? trades
        : trades.filter((t) => t.symbol === selectedSymbol);
    return [...list].sort(
      (a, b) => new Date(a.exit_time).getTime() - new Date(b.exit_time).getTime()
    );
  }, [selectedSymbol, trades]);

  // Build deterministic OHLC bars strictly from real/demo closed trade fills
  const candles: CandlePoint[] = useMemo(() => {
    return filteredTrades.map((t, idx) => {
      const hi = Math.max(t.entry_price, t.exit_price);
      const lo = Math.min(t.entry_price, t.exit_price);
      return {
        label: `#${idx + 1} ${t.symbol.slice(0, 10)}`,
        open: t.entry_price,
        high: hi,
        low: lo,
        close: t.exit_price,
      };
    });
  }, [filteredTrades]);

  async function runSimulation(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSimLoading(true);
    try {
      const buyP = simSide === "BUY" ? Number(entryPrice) : Number(exitPrice);
      const sellP = simSide === "BUY" ? Number(exitPrice) : Number(entryPrice);
      const res = await api.simulateBreakeven({
        segment,
        quantity: Number(qty),
        entry_price: buyP,
        expected_exit_price: sellP,
      });
      setSimRes(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Pre-trade simulation failed.");
    } finally {
      setSimLoading(false);
    }
  }

  const notionalOrderValue = (Number(qty) || 0) * (Number(entryPrice) || 0);
  const maxPosRule = risk?.active_rule?.max_position_value ?? null;
  const exceedsPositionRule =
    maxPosRule !== null && notionalOrderValue > maxPosRule;

  return (
    <AppShell
      title="Trading Terminal — Execution & Risk Simulator"
      subtitle="OHLC execution chart from your verified fills, fill ladder, and non-executing TrueProfit charge & RiskKavach pre-trade simulator."
      userEmail={user?.email}
      onLogout={handleLogout}
      isDemo={isDemo}
      onToggleDemo={setIsDemo}
      actions={
        <div className="flex items-center gap-2 text-xs">
          <span className="text-tk-muted">Instrument:</span>
          <select
            value={selectedSymbol}
            onChange={(e) => setSelectedSymbol(e.target.value)}
            className="tk-input w-44 py-1.5 text-xs"
          >
            {symbols.map((sym) => (
              <option key={sym} value={sym}>
                {sym === "ALL" ? "All Instruments" : sym}
              </option>
            ))}
          </select>
        </div>
      }
    >
      {error && (
        <div className="rounded-xl border border-tk-negative/25 bg-tk-negative-soft px-4 py-2.5 text-xs text-tk-negative">
          {error}
        </div>
      )}

      {loading ? (
        <div className="tk-card py-16 text-center text-sm text-tk-muted">
          Initializing Trading Terminal workspace...
        </div>
      ) : (
        <>
          <section className="grid gap-6 xl:grid-cols-12">
            {/* Candlestick Chart + Controls */}
            <div className="tk-card p-5 xl:col-span-6">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <CandleIcon className="h-4 w-4 text-tk-accent" />
                  <h2 className="text-sm font-semibold text-tk-text">
                    Execution Candlestick Chart ({selectedSymbol})
                  </h2>
                </div>
                <div className="flex items-center gap-2 text-xs">
                  <button
                    onClick={() => setShowSma((s) => !s)}
                    className={`rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                      showSma
                        ? "border-tk-accent bg-tk-accent-soft text-tk-accent"
                        : "border-tk-border bg-tk-surface text-tk-muted"
                    }`}
                  >
                    SMA (3)
                  </button>
                  <button
                    onClick={() => setShowEma((s) => !s)}
                    className={`rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                      showEma
                        ? "border-tk-warning/40 bg-tk-warning-soft text-tk-warning"
                        : "border-tk-border bg-tk-surface text-tk-muted"
                    }`}
                  >
                    EMA (3)
                  </button>
                </div>
              </div>

              <CandlestickChart
                candles={candles}
                showSma={showSma}
                showEma={showEma}
                provenanceLabel={
                  candles.length > 0
                    ? "RECONSTRUCTED FROM TRADEBOOK FILLS"
                    : "NO LIVE FEED CONNECTED"
                }
              />
            </div>

            {/* Market Depth / Executed Fill Price Ladder */}
            <div className="tk-card p-5 xl:col-span-3">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="flex items-center gap-1.5 text-sm font-semibold text-tk-text">
                  <Layers className="h-4 w-4 text-tk-accent" />
                  Order Book &amp; Fill Ladder
                </h2>
                <span className="rounded-full border border-tk-warning/25 bg-tk-warning-soft px-2 py-0.5 text-[10px] font-semibold text-tk-warning">
                  L2 OFFLINE
                </span>
              </div>
              <p className="mb-3 rounded-xl border border-tk-border bg-tk-surface p-2.5 text-[11px] text-tk-muted">
                Live exchange Level-2 bid/ask depth requires an authorized broker quote stream. Below are your verified executed prices:
              </p>

              {filteredTrades.length === 0 ? (
                <p className="py-8 text-center text-xs text-tk-muted">
                  No executed fills to display.
                </p>
              ) : (
                <div className="space-y-1.5 text-xs">
                  <div className="grid grid-cols-3 border-b border-tk-border pb-1.5 text-[10px] font-semibold uppercase tracking-wider text-tk-muted">
                    <span>Symbol</span>
                    <span className="text-right">Entry → Exit</span>
                    <span className="text-right">Net P&amp;L</span>
                  </div>
                  {filteredTrades.slice(-8).reverse().map((t) => (
                    <div
                      key={t.id}
                      className="grid grid-cols-3 items-center rounded-lg px-1.5 py-1.5 hover:bg-tk-surface"
                    >
                      <span className="truncate font-medium text-tk-text">
                        {t.symbol}
                      </span>
                      <span className="text-right tabular-nums text-tk-muted">
                        ₹{t.entry_price} → ₹{t.exit_price}
                      </span>
                      <span
                        className={`text-right font-semibold tabular-nums ${
                          t.net_pnl >= 0 ? "text-tk-positive" : "text-tk-negative"
                        }`}
                      >
                        {t.net_pnl >= 0 ? "+" : "-"}₹{Math.abs(t.net_pnl)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Pre-Trade Simulation & Risk Check Ticket */}
            <div className="tk-card p-5 xl:col-span-3">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="flex items-center gap-1.5 text-sm font-semibold text-tk-text">
                  <Calculator className="h-4 w-4 text-tk-accent" />
                  Pre-Trade Simulator
                </h2>
                <span className="rounded-full border border-tk-accent/20 bg-tk-accent-soft px-2 py-0.5 text-[10px] font-semibold text-tk-accent">
                  NON-EXECUTING
                </span>
              </div>

              <div className="mb-3 grid grid-cols-2 rounded-xl border border-tk-border bg-tk-surface p-1 text-xs">
                <button
                  type="button"
                  onClick={() => setSimSide("BUY")}
                  className={`rounded-lg py-1.5 font-semibold transition ${
                    simSide === "BUY"
                      ? "bg-tk-positive text-white shadow-sm"
                      : "text-tk-muted"
                  }`}
                >
                  Simulate BUY
                </button>
                <button
                  type="button"
                  onClick={() => setSimSide("SELL")}
                  className={`rounded-lg py-1.5 font-semibold transition ${
                    simSide === "SELL"
                      ? "bg-tk-negative text-white shadow-sm"
                      : "text-tk-muted"
                  }`}
                >
                  Simulate SELL
                </button>
              </div>

              <form onSubmit={runSimulation} className="space-y-3 text-xs">
                <label className="block text-tk-muted">
                  Segment (Statutory Rules)
                  <select
                    value={segment}
                    onChange={(e) =>
                      setSegment(
                        e.target.value as
                          | "FNO_OPT"
                          | "FNO_FUT"
                          | "EQ_INTRADAY"
                          | "EQ_DELIVERY"
                      )
                    }
                    className="tk-input mt-1 py-1.5 text-xs"
                  >
                    <option value="FNO_OPT">F&amp;O Options</option>
                    <option value="FNO_FUT">F&amp;O Futures</option>
                    <option value="EQ_INTRADAY">Equity Intraday</option>
                    <option value="EQ_DELIVERY">Equity Delivery</option>
                  </select>
                </label>
                <div className="grid grid-cols-3 gap-2">
                  <label className="text-tk-muted">
                    Qty
                    <input
                      type="number"
                      min="1"
                      value={qty}
                      onChange={(e) => setQty(e.target.value)}
                      className="tk-input mt-1 py-1.5 text-xs"
                    />
                  </label>
                  <label className="text-tk-muted">
                    Entry ₹
                    <input
                      type="number"
                      step="0.05"
                      min="0.05"
                      value={entryPrice}
                      onChange={(e) => setEntryPrice(e.target.value)}
                      className="tk-input mt-1 py-1.5 text-xs"
                    />
                  </label>
                  <label className="text-tk-muted">
                    Exit ₹
                    <input
                      type="number"
                      step="0.05"
                      min="0.05"
                      value={exitPrice}
                      onChange={(e) => setExitPrice(e.target.value)}
                      className="tk-input mt-1 py-1.5 text-xs"
                    />
                  </label>
                </div>

                {exceedsPositionRule && (
                  <div className="flex items-start gap-1.5 rounded-xl border border-tk-warning/30 bg-tk-warning-soft p-2.5 text-[11px] text-tk-warning">
                    <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    <span>
                      Notional ₹{notionalOrderValue.toLocaleString("en-IN")} exceeds your RiskKavach position limit (₹{maxPosRule?.toLocaleString("en-IN")}).
                    </span>
                  </div>
                )}

                <button
                  type="submit"
                  disabled={simLoading}
                  className="tk-btn-primary w-full py-2"
                >
                  {simLoading ? "Calculating..." : "Simulate Charges & Breakeven"}
                </button>
              </form>

              {simRes && (
                <div className="mt-3 space-y-1.5 rounded-xl border border-tk-border bg-tk-surface p-3 text-xs">
                  <div className="flex justify-between">
                    <span className="text-tk-muted">Gross P&amp;L</span>
                    <span className="font-semibold tabular-nums text-tk-text">
                      ₹{simRes.gross_pnl.toLocaleString("en-IN")}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-tk-muted">Est. Charges</span>
                    <span className="font-semibold tabular-nums text-tk-warning">
                      -₹{simRes.total_charges.toLocaleString("en-IN")}
                    </span>
                  </div>
                  <div className="flex justify-between border-t border-tk-border pt-1.5">
                    <span className="font-semibold text-tk-text">True Net P&amp;L</span>
                    <span
                      className={`font-semibold tabular-nums ${
                        simRes.net_pnl >= 0 ? "text-tk-positive" : "text-tk-negative"
                      }`}
                    >
                      {simRes.net_pnl >= 0 ? "+" : "-"}₹
                      {Math.abs(simRes.net_pnl).toLocaleString("en-IN")}
                    </span>
                  </div>
                  <div className="flex justify-between text-[11px] text-tk-muted">
                    <span>Breakeven Move</span>
                    <span className="font-medium text-tk-accent">
                      +₹{simRes.breakeven_points} pts
                    </span>
                  </div>
                </div>
              )}
            </div>
          </section>

          {/* Bottom Execution Blotter: Open Positions & Trade History */}
          <section className="tk-card p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div className="inline-flex rounded-xl border border-tk-border bg-tk-surface p-1 text-xs">
                <button
                  onClick={() => setBottomTab("history")}
                  className={`rounded-lg px-3.5 py-1.5 font-medium transition ${
                    bottomTab === "history"
                      ? "bg-tk-bg text-tk-text shadow-sm"
                      : "text-tk-muted"
                  }`}
                >
                  Trade History ({filteredTrades.length})
                </button>
                <button
                  onClick={() => setBottomTab("positions")}
                  className={`rounded-lg px-3.5 py-1.5 font-medium transition ${
                    bottomTab === "positions"
                      ? "bg-tk-bg text-tk-text shadow-sm"
                      : "text-tk-muted"
                  }`}
                >
                  Open Positions
                </button>
              </div>
              <span className="flex items-center gap-1.5 text-xs text-tk-muted">
                <Activity className="h-3.5 w-3.5 text-tk-accent" />
                Orders are never placed directly from TradeKavach AI.
              </span>
            </div>

            {bottomTab === "history" ? (
              <TradesTable trades={filteredTrades} />
            ) : (
              <div className="rounded-xl border border-dashed border-tk-border bg-tk-surface p-8 text-center text-xs text-tk-muted">
                Live broker open-position streaming is offline (upload-based analytics mode active). All closed round-trip positions appear in Trade History.
              </div>
            )}
          </section>
        </>
      )}
    </AppShell>
  );
}
