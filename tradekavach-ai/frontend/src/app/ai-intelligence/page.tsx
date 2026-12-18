"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Activity,
  Brain,
  Radar,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { KpiCard } from "@/components/dashboard/KpiCard";
import { api, getStoredToken, setStoredToken } from "@/lib/api";
import {
  BehaviourOverview,
  ExecutedTrade,
  RiskOverview,
  UserProfile,
} from "@/lib/types";

export default function AiIntelligencePage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isDemo, setIsDemo] = useState(false);
  const [behaviour, setBehaviour] = useState<BehaviourOverview | null>(null);
  const [risk, setRisk] = useState<RiskOverview | null>(null);
  const [trades, setTrades] = useState<ExecutedTrade[]>([]);
  const [reportsOverview, setReportsOverview] = useState<Awaited<
    ReturnType<typeof api.getReportsOverview>
  > | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const [profile, beh, rsk, tradeList, rep] = await Promise.all([
        api.me(),
        api.getBehaviourOverview({ isDemo }),
        api.getRiskOverview({ isDemo }),
        api.getTrades(isDemo),
        api.getReportsOverview(isDemo).catch(() => null),
      ]);
      setUser(profile);
      setBehaviour(beh);
      setRisk(rsk);
      setTrades(tradeList);
      setReportsOverview(rep);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load AI Intelligence.";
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

  // Deterministic Instrument Scanner built strictly over verified user/demo trades
  const instrumentScanner = useMemo(() => {
    const map = new Map<
      string,
      {
        symbol: string;
        segment: string;
        trades: number;
        wins: number;
        netPnl: number;
        charges: number;
        avgHoldMin: number;
      }
    >();
    trades.forEach((t) => {
      const prev = map.get(t.symbol) || {
        symbol: t.symbol,
        segment: t.segment,
        trades: 0,
        wins: 0,
        netPnl: 0,
        charges: 0,
        avgHoldMin: 0,
      };
      const totalHold = prev.avgHoldMin * prev.trades + t.holding_minutes;
      const nextCount = prev.trades + 1;
      map.set(t.symbol, {
        symbol: t.symbol,
        segment: t.segment,
        trades: nextCount,
        wins: prev.wins + (t.net_pnl > 0 ? 1 : 0),
        netPnl: Number((prev.netPnl + t.net_pnl).toFixed(2)),
        charges: Number((prev.charges + t.total_charges).toFixed(2)),
        avgHoldMin: Math.round(totalHold / nextCount),
      });
    });
    return Array.from(map.values()).sort((a, b) => b.netPnl - a.netPnl);
  }, [trades]);

  const discScore = behaviour?.discipline_score?.score;
  const scorecardVal = reportsOverview?.scorecard?.overall_score;

  return (
    <AppShell
      title="AI Intelligence — Research, Signals & Risk Scoring"
      subtitle="Explainable quantitative diagnostics, behavioral signals, and instrument attribution derived solely from verified backend records."
      userEmail={user?.email}
      onLogout={handleLogout}
      isDemo={isDemo}
      onToggleDemo={setIsDemo}
    >
      {error && (
        <div className="rounded-xl border border-tk-negative/25 bg-tk-negative-soft px-4 py-2.5 text-xs text-tk-negative">
          {error}
        </div>
      )}

      {loading ? (
        <div className="tk-card py-16 text-center text-sm text-tk-muted">
          Synthesizing cross-module AI intelligence...
        </div>
      ) : (
        <>
          {/* AI Risk & Quality Scoring */}
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="Discipline Risk Score"
              value={discScore !== null && discScore !== undefined ? `${discScore}/100` : "Insufficient"}
              subtext={`Confidence: ${behaviour?.discipline_score?.confidence || "INSUFFICIENT"}`}
              tone={
                discScore === null || discScore === undefined
                  ? "neutral"
                  : discScore >= 75
                    ? "positive"
                    : discScore >= 50
                      ? "warning"
                      : "negative"
              }
            />
            <KpiCard
              label="Performance Scorecard"
              value={
                scorecardVal !== null && scorecardVal !== undefined
                  ? `${scorecardVal}/100`
                  : "Insufficient"
              }
              subtext="Cross-module quantitative score"
              tone="accent"
            />
            <KpiCard
              label="Behavioral Sentiment"
              value={
                (behaviour?.revenge_patterns?.flagged_events_count || 0) > 0
                  ? "Elevated Impulse"
                  : trades.length > 0
                    ? "Steady Cadence"
                    : "No Baseline"
              }
              subtext={`${behaviour?.revenge_patterns?.flagged_events_count || 0} post-loss escalation signal(s)`}
              tone={
                (behaviour?.revenge_patterns?.flagged_events_count || 0) > 0
                  ? "warning"
                  : "positive"
              }
            />
            <KpiCard
              label="Risk Guardrail Status"
              value={risk?.overall_status || "SAFE"}
              subtext={`${risk?.open_alerts_count || 0} open alert(s) • ${risk?.daily_loss?.loss_limit_used_pct || 0}% limit used`}
              tone={risk?.overall_status === "BREACHED" ? "negative" : "positive"}
            />
          </section>

          {/* Explainable AI Signals + Quantitative Technical Profile */}
          <section className="grid gap-6 lg:grid-cols-2">
            <div className="tk-card p-5">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="flex items-center gap-2 text-sm font-semibold text-tk-text">
                  <Sparkles className="h-4 w-4 text-tk-accent" />
                  Explainable AI Signals &amp; Research Observations
                </h2>
                <span className="rounded-full border border-tk-accent/20 bg-tk-accent-soft px-2.5 py-0.5 text-[10px] font-semibold text-tk-accent">
                  {behaviour?.ai_explanations?.source || "Deterministic"}
                </span>
              </div>

              {!behaviour || behaviour.total_trades_analyzed === 0 ? (
                <div className="rounded-xl border border-dashed border-tk-border bg-tk-surface p-6 text-center text-xs text-tk-muted">
                  Upload a tradebook or select Demo View to generate evidence-backed AI observations.
                </div>
              ) : (
                <div className="space-y-2.5 text-xs">
                  {behaviour.ai_explanations.explanations.map((exp, idx) => (
                    <div
                      key={idx}
                      className="rounded-xl border border-tk-border bg-tk-surface p-3.5 leading-relaxed text-tk-text"
                    >
                      <span className="mb-1 inline-block rounded bg-tk-bg px-1.5 py-0.5 text-[10px] font-semibold text-tk-accent">
                        SIGNAL #{idx + 1}
                      </span>
                      <p>{exp}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="tk-card p-5">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="flex items-center gap-2 text-sm font-semibold text-tk-text">
                  <Activity className="h-4 w-4 text-tk-accent" />
                  Technical Execution &amp; Time-Session Diagnostics
                </h2>
                <span className="text-[11px] text-tk-muted">
                  Non-Predictive Statistical View
                </span>
              </div>

              {!behaviour || behaviour.total_trades_analyzed === 0 ? (
                <div className="rounded-xl border border-dashed border-tk-border bg-tk-surface p-6 text-center text-xs text-tk-muted">
                  No closed execution intervals available for technical attribution.
                </div>
              ) : (
                <div className="space-y-3 text-xs">
                  <div className="grid grid-cols-2 gap-3">
                    <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                      <span className="text-tk-muted">Profit Factor</span>
                      <p className="mt-1 text-base font-semibold tabular-nums text-tk-text">
                        {behaviour.win_loss.profit_factor ?? "N/A"}
                      </p>
                    </div>
                    <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                      <span className="text-tk-muted">Sizing Variation (CV)</span>
                      <p className="mt-1 text-base font-semibold tabular-nums text-tk-text">
                        {behaviour.position_sizing.variation_cv}
                      </p>
                    </div>
                  </div>

                  <p className="text-[11px] font-semibold uppercase tracking-wider text-tk-muted">
                    Session Attribution
                  </p>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {behaviour.time_analysis.sessions.map((s) => (
                      <div
                        key={s.bucket}
                        className="flex items-center justify-between rounded-xl border border-tk-border bg-tk-surface px-3 py-2.5"
                      >
                        <div>
                          <p className="font-medium text-tk-text">{s.bucket}</p>
                          <p className="text-[11px] text-tk-muted">
                            {s.trades} trades • {s.win_rate}% win
                          </p>
                        </div>
                        <span
                          className={`font-semibold tabular-nums ${
                            s.net_pnl >= 0 ? "text-tk-positive" : "text-tk-negative"
                          }`}
                        >
                          {s.net_pnl >= 0 ? "+" : "-"}₹{Math.abs(s.net_pnl)}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </section>

          {/* Portfolio Opportunity & Risk Scanner (Strictly Grounded in User Trades + Offline Market Notice) */}
          <section className="tk-card p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="flex items-center gap-2 text-sm font-semibold text-tk-text">
                  <Radar className="h-4 w-4 text-tk-accent" />
                  Portfolio Instrument Attribution &amp; Pattern Scanner
                </h2>
                <p className="text-[11px] text-tk-muted">
                  Scans your historical instruments for charges drag, win-rate consistency, and holding efficiency. Live market screener requires an authorized market-data feed.
                </p>
              </div>
              <span className="inline-flex items-center gap-1 rounded-full border border-tk-border bg-tk-surface px-3 py-1 text-[10px] font-semibold text-tk-muted">
                <ShieldCheck className="h-3.5 w-3.5 text-tk-positive" />
                Zero Buy/Sell Tips
              </span>
            </div>

            {instrumentScanner.length === 0 ? (
              <div className="rounded-xl border border-dashed border-tk-border bg-tk-surface p-8 text-center text-xs text-tk-muted">
                No historical instruments found. Upload a tradebook or load Demo View to run attribution scanning.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-tk-border text-[11px] font-semibold uppercase tracking-wider text-tk-muted">
                      <th className="py-2.5 pr-3">Instrument</th>
                      <th className="py-2.5 pr-3">Segment</th>
                      <th className="py-2.5 pr-3">Trades</th>
                      <th className="py-2.5 pr-3">Win Rate</th>
                      <th className="py-2.5 pr-3">Avg Hold</th>
                      <th className="py-2.5 pr-3">Charges</th>
                      <th className="py-2.5 pr-3">Net P&amp;L</th>
                      <th className="py-2.5">Signal Observation</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-tk-border">
                    {instrumentScanner.map((row) => {
                      const winRate = Math.round((row.wins / row.trades) * 100);
                      const observation =
                        row.netPnl < 0 && row.charges > Math.abs(row.netPnl) * 0.25
                          ? "High charges drag"
                          : row.netPnl > 0 && winRate >= 60
                            ? "Consistent execution"
                            : row.netPnl < 0
                              ? "Drawdown contributor"
                              : "Neutral expectancy";
                      return (
                        <tr key={row.symbol} className="hover:bg-tk-surface/70">
                          <td className="py-2.5 pr-3 font-semibold text-tk-text">
                            {row.symbol}
                          </td>
                          <td className="py-2.5 pr-3 text-tk-muted">{row.segment}</td>
                          <td className="py-2.5 pr-3 tabular-nums text-tk-text">
                            {row.trades}
                          </td>
                          <td className="py-2.5 pr-3 tabular-nums text-tk-text">
                            {winRate}%
                          </td>
                          <td className="py-2.5 pr-3 tabular-nums text-tk-muted">
                            {row.avgHoldMin} min
                          </td>
                          <td className="py-2.5 pr-3 tabular-nums text-tk-warning">
                            ₹{row.charges.toLocaleString("en-IN")}
                          </td>
                          <td
                            className={`py-2.5 pr-3 font-semibold tabular-nums ${
                              row.netPnl >= 0 ? "text-tk-positive" : "text-tk-negative"
                            }`}
                          >
                            {row.netPnl >= 0 ? "+" : "-"}₹
                            {Math.abs(row.netPnl).toLocaleString("en-IN")}
                          </td>
                          <td className="py-2.5">
                            <span
                              className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${
                                row.netPnl >= 0 && winRate >= 60
                                  ? "bg-tk-positive-soft text-tk-positive"
                                  : row.netPnl < 0
                                    ? "bg-tk-negative-soft text-tk-negative"
                                    : "border border-tk-border bg-tk-surface text-tk-muted"
                              }`}
                            >
                              <Brain className="h-3 w-3" />
                              {observation}
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </AppShell>
  );
}
