"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AppShell } from "@/components/layout/AppShell";
import { KpiCard } from "@/components/dashboard/KpiCard";
import { TradingJournalPanel } from "@/components/dashboard/TradingJournalPanel";
import { api, getStoredToken, setStoredToken } from "@/lib/api";
import {
  BehaviourOverview,
  ExecutedTrade,
  JournalEntry,
  UserProfile,
} from "@/lib/types";

export default function TradingMirrorPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isDemo, setIsDemo] = useState(false);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [data, setData] = useState<BehaviourOverview | null>(null);
  const [trades, setTrades] = useState<ExecutedTrade[]>([]);
  const [journal, setJournal] = useState<JournalEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const [profile, overview, tradeList, journalResp] = await Promise.all([
        api.me(),
        api.getBehaviourOverview({
          isDemo,
          dateFrom: dateFrom || undefined,
          dateTo: dateTo || undefined,
        }),
        api.getTrades(isDemo),
        api.listJournal({ limit: 50, offset: 0 }),
      ]);
      setUser(profile);
      setData(overview);
      setTrades(tradeList);
      setJournal(journalResp.items);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Unable to load TradingMirror AI.";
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
  }, [dateFrom, dateTo, isDemo, router]);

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

  const disc = data?.discipline_score;
  const wl = data?.win_loss;
  const ot = data?.overtrading;
  const rev = data?.revenge_patterns;
  const sz = data?.position_sizing;

  return (
    <AppShell
      title="TradingMirror AI — Behavioural Analytics"
      subtitle="Evidence-based pattern detection over verified closed trades. No psychological diagnoses or buy/sell tips."
      userEmail={user?.email}
      onLogout={handleLogout}
      isDemo={isDemo}
      onToggleDemo={setIsDemo}
      actions={
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            aria-label="Date From"
            className="tk-input w-auto py-1.5 text-xs"
          />
          <span className="text-tk-muted">to</span>
          <input
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            aria-label="Date To"
            className="tk-input w-auto py-1.5 text-xs"
          />
          {(dateFrom || dateTo) && (
            <button
              onClick={() => {
                setDateFrom("");
                setDateTo("");
              }}
              className="tk-btn-secondary py-1.5"
            >
              Reset
            </button>
          )}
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
          Running deterministic behavioural analytics...
        </div>
      ) : !data || data.total_trades_analyzed === 0 ? (
        <div className="space-y-6">
          <div className="tk-card border-dashed p-10 text-center">
            <h2 className="text-base font-semibold text-tk-text">
              No Closed Trades Found in Selected Range
            </h2>
            <p className="mt-2 text-xs text-tk-muted">
              Upload a tradebook on the Overview dashboard or switch to Demo View to inspect TradingMirror AI analytics.
            </p>
          </div>
          <section className="tk-card p-5">
            <h2 className="mb-4 text-sm font-semibold text-tk-text">
              Trading Journal
            </h2>
            <TradingJournalPanel entries={journal} trades={trades} onRefresh={loadAll} />
          </section>
        </div>
      ) : (
        <>
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="Trades Analyzed"
              value={String(data.total_trades_analyzed)}
              subtext={`${ot?.active_days || 0} active trading day(s)`}
              tone="accent"
            />
            <KpiCard
              label="Net Win Rate / Profit Factor"
              value={`${wl?.win_rate || 0}%`}
              subtext={`Profit Factor: ${wl?.profit_factor ?? "N/A"}`}
              tone={(wl?.win_rate || 0) >= 50 ? "positive" : "warning"}
            />
            <KpiCard
              label="Flagged Revenge Events"
              value={String(rev?.flagged_events_count || 0)}
              subtext={`Overtrading days: ${ot?.overtrading_days.length || 0}`}
              tone={(rev?.flagged_events_count || 0) > 0 ? "negative" : "positive"}
            />
            <KpiCard
              label="Discipline Score"
              value={
                disc?.score !== null && disc?.score !== undefined
                  ? `${disc.score}/100`
                  : "Insufficient"
              }
              subtext={`Confidence: ${disc?.confidence || "INSUFFICIENT"}`}
              tone={
                disc?.score === null || disc?.score === undefined
                  ? "neutral"
                  : disc.score >= 75
                    ? "positive"
                    : disc.score >= 50
                      ? "warning"
                      : "negative"
              }
            />
          </section>

          <section className="grid gap-6 lg:grid-cols-2">
            <div className="tk-card p-5">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-tk-text">
                  1. Behaviour Overview &amp; AI Explanations
                </h2>
                <span className="rounded-full border border-tk-accent/20 bg-tk-accent-soft px-2.5 py-0.5 text-[10px] font-semibold text-tk-accent">
                  {data.ai_explanations.source}
                </span>
              </div>
              <ul className="space-y-2.5 text-xs leading-relaxed text-tk-text">
                {data.ai_explanations.explanations.map((line, idx) => (
                  <li
                    key={idx}
                    className="rounded-xl border border-tk-border bg-tk-surface p-3"
                  >
                    {line}
                  </li>
                ))}
              </ul>
            </div>

            <div className="tk-card p-5">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-tk-text">
                  8. Trading Discipline Score (0–100)
                </h2>
                <span className="text-xs text-tk-muted">
                  Completeness: {disc?.data_completeness_pct}% • {disc?.confidence}
                </span>
              </div>

              {disc?.score === null ? (
                <div className="rounded-xl border border-tk-border bg-tk-surface p-4 text-xs text-tk-muted">
                  {disc.supporting_evidence[0]}
                </div>
              ) : (
                <div className="space-y-3">
                  {disc?.components.map((c) => {
                    const pct = Math.round((c.score / c.max_score) * 100);
                    return (
                      <div key={c.name} className="text-xs">
                        <div className="mb-1 flex justify-between font-medium text-tk-text">
                          <span>{c.name}</span>
                          <span className="tabular-nums">
                            {c.score}/{c.max_score}
                          </span>
                        </div>
                        <div className="h-2 overflow-hidden rounded-full bg-tk-surface">
                          <div
                            className="h-full rounded-full bg-tk-positive"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
              <p className="mt-3 text-[11px] text-tk-muted">{disc?.disclaimer}</p>
            </div>
          </section>

          <section className="grid gap-6 lg:grid-cols-2">
            <div className="tk-card p-5">
              <h2 className="mb-3 text-sm font-semibold text-tk-text">
                2. Overtrading Analysis
              </h2>
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Avg Trades / Day</span>
                  <p className="mt-1 text-base font-semibold tabular-nums text-tk-text">
                    {ot?.avg_trades_per_day}
                  </p>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Avg Interval</span>
                  <p className="mt-1 text-base font-semibold tabular-nums text-tk-text">
                    {ot?.avg_minutes_between_trades ?? "N/A"} min
                  </p>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Max in a Day</span>
                  <p className="mt-1 text-base font-semibold tabular-nums text-tk-text">
                    {ot?.max_trades_in_a_day}
                  </p>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Frequency Trend</span>
                  <p className="mt-1 text-base font-semibold text-tk-accent">
                    {ot?.frequency_trend}
                  </p>
                </div>
              </div>
            </div>

            <div className="tk-card p-5">
              <h2 className="mb-3 text-sm font-semibold text-tk-text">
                3. Revenge Pattern Analysis (Evidence-Based)
              </h2>
              <div className="mb-3 flex flex-wrap gap-4 text-xs text-tk-muted">
                <span>
                  Avg gap after loss:{" "}
                  <strong className="text-tk-text">
                    {rev?.avg_interval_after_loss_min ?? "N/A"} min
                  </strong>
                </span>
                <span>
                  Avg gap after win:{" "}
                  <strong className="text-tk-text">
                    {rev?.avg_interval_after_win_min ?? "N/A"} min
                  </strong>
                </span>
              </div>
              {rev?.events.length === 0 ? (
                <p className="rounded-xl border border-dashed border-tk-border bg-tk-surface p-4 text-xs text-tk-muted">
                  No post-loss escalation or rapid re-entry patterns observed.
                </p>
              ) : (
                <div className="space-y-2 text-xs">
                  {rev?.events.slice(0, 5).map((ev) => (
                    <div
                      key={ev.trade_id}
                      className="rounded-xl border border-tk-negative/25 bg-tk-negative-soft p-3"
                    >
                      <div className="flex justify-between font-semibold text-tk-negative">
                        <span>
                          {ev.label} • {ev.symbol}
                        </span>
                        <span className="tabular-nums">
                          {ev.interval_minutes}m gap • {ev.size_multiplier}x size
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] text-tk-text">
                        Prior trade Net P&amp;L: ₹{ev.previous_trade_net_pnl} • Consecutive losses prior: {ev.consecutive_losses_before}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>

          <section className="grid gap-6 lg:grid-cols-2">
            <div className="tk-card p-5">
              <h2 className="mb-3 text-sm font-semibold text-tk-text">
                4. Position Sizing Analysis
              </h2>
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Median / Max Size</span>
                  <p className="mt-1 font-semibold tabular-nums text-tk-text">
                    ₹{sz?.median_position_value.toLocaleString("en-IN")} / ₹
                    {sz?.max_position_value.toLocaleString("en-IN")}
                  </p>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Variation (CV)</span>
                  <p className="mt-1 font-semibold tabular-nums text-tk-text">
                    {sz?.variation_cv}
                  </p>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Avg After Win</span>
                  <p className="mt-1 font-semibold tabular-nums text-tk-positive">
                    {sz?.avg_size_after_win !== null
                      ? `₹${sz?.avg_size_after_win.toLocaleString("en-IN")}`
                      : "N/A"}
                  </p>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Avg After Loss</span>
                  <p className="mt-1 font-semibold tabular-nums text-tk-warning">
                    {sz?.avg_size_after_loss !== null
                      ? `₹${sz?.avg_size_after_loss.toLocaleString("en-IN")}`
                      : "N/A"}
                    {sz?.post_loss_size_change_pct !== null &&
                    sz?.post_loss_size_change_pct !== undefined
                      ? ` (${sz.post_loss_size_change_pct > 0 ? "+" : ""}${sz.post_loss_size_change_pct}%)`
                      : ""}
                  </p>
                </div>
              </div>
            </div>

            <div className="tk-card p-5">
              <h2 className="mb-3 text-sm font-semibold text-tk-text">
                5. Win/Loss Analytics
              </h2>
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Avg Win / Avg Loss</span>
                  <p className="mt-1 font-semibold tabular-nums text-tk-text">
                    +₹{wl?.avg_win.toLocaleString("en-IN")} / ₹
                    {wl?.avg_loss.toLocaleString("en-IN")}
                  </p>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Largest Win / Loss</span>
                  <p className="mt-1 font-semibold tabular-nums text-tk-text">
                    +₹{wl?.largest_win.toLocaleString("en-IN")} / ₹
                    {wl?.largest_loss.toLocaleString("en-IN")}
                  </p>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Max Consec Wins / Losses</span>
                  <p className="mt-1 font-semibold tabular-nums text-tk-text">
                    {wl?.max_consecutive_wins}W / {wl?.max_consecutive_losses}L
                  </p>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Profit Factor</span>
                  <p className="mt-1 font-semibold tabular-nums text-tk-positive">
                    {wl?.profit_factor ?? "N/A"}
                  </p>
                </div>
              </div>
              <p className="mt-2.5 text-[11px] text-tk-muted">{wl?.methodology}</p>
            </div>
          </section>

          <section className="tk-card p-5">
            <h2 className="mb-3 text-sm font-semibold text-tk-text">
              6. Time-Based Performance (Session &amp; Hourly Breakdown)
            </h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {data.time_analysis.sessions.map((s) => (
                <div
                  key={s.bucket}
                  className="rounded-xl border border-tk-border bg-tk-surface p-3.5 text-xs"
                >
                  <p className="font-semibold text-tk-text">{s.bucket}</p>
                  <p
                    className={`mt-1 text-lg font-semibold tabular-nums ${
                      s.net_pnl >= 0 ? "text-tk-positive" : "text-tk-negative"
                    }`}
                  >
                    {s.net_pnl >= 0 ? "+" : "-"}₹
                    {Math.abs(s.net_pnl).toLocaleString("en-IN")}
                  </p>
                  <p className="mt-1 text-[11px] text-tk-muted">
                    {s.trades} trades • {s.win_rate}% win rate
                  </p>
                </div>
              ))}
            </div>
          </section>

          <section className="tk-card p-5">
            <h2 className="mb-4 text-sm font-semibold text-tk-text">
              7. Trading Journal
            </h2>
            <TradingJournalPanel
              entries={journal}
              trades={trades}
              onRefresh={loadAll}
            />
          </section>
        </>
      )}
    </AppShell>
  );
}
