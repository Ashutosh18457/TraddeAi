"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowUpRight,
  Download,
  FlaskConical,
  Globe,
  Sparkles,
  Trash2,
  TrendingDown,
  TrendingUp,
  Upload,
} from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { KpiCard } from "@/components/dashboard/KpiCard";
import { EquityCurveChart } from "@/components/charts/EquityCurveChart";
import { ChargesBreakdown } from "@/components/dashboard/ChargesBreakdown";
import { TradesTable } from "@/components/dashboard/TradesTable";
import { UploadTradebookModal } from "@/components/dashboard/UploadTradebookModal";
import { api, getStoredToken, setStoredToken } from "@/lib/api";
import {
  BehaviourOverview,
  BrokerCapability,
  DashboardSummary,
  ExecutedTrade,
  RiskOverview,
  UserProfile,
} from "@/lib/types";

export default function DashboardPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isDemo, setIsDemo] = useState(false);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [trades, setTrades] = useState<ExecutedTrade[]>([]);
  const [brokers, setBrokers] = useState<BrokerCapability[]>([]);
  const [behaviour, setBehaviour] = useState<BehaviourOverview | null>(null);
  const [risk, setRisk] = useState<RiskOverview | null>(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(
    async (demoMode: boolean) => {
      setError(null);
      try {
        const [profile, dash, tradeList, caps, beh, rsk] = await Promise.all([
          api.me(),
          api.getDashboard(demoMode),
          api.getTrades(demoMode),
          api.getBrokerCapabilities(),
          api.getBehaviourOverview({ isDemo: demoMode }).catch(() => null),
          api.getRiskOverview({ isDemo: demoMode }).catch(() => null),
        ]);
        setUser(profile);
        setSummary(dash);
        setTrades(tradeList);
        setBrokers(caps);
        setBehaviour(beh);
        setRisk(rsk);
      } catch (err) {
        const msg = err instanceof Error ? err.message : "Failed to load dashboard.";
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
    },
    [router]
  );

  useEffect(() => {
    if (!getStoredToken()) {
      router.push("/login");
      return;
    }
    loadAll(isDemo);
  }, [isDemo, loadAll, router]);

  async function handleLogout() {
    try {
      await api.logout();
    } catch {
      // ignore logout error
    } finally {
      setStoredToken(null);
      router.push("/login");
    }
  }

  async function handleLoadDemo() {
    setError(null);
    setStatusMsg("Loading isolated demo dataset...");
    try {
      await api.loadDemoDataset();
      setIsDemo(true);
      await loadAll(true);
      setStatusMsg("Loaded demo dataset (kept isolated from real user uploads).");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load demo.");
    }
  }

  async function handleDownloadPdf() {
    setError(null);
    try {
      await api.downloadPdfReport(isDemo);
    } catch (err) {
      setError(err instanceof Error ? err.message : "PDF download failed.");
    }
  }

  async function handleDeleteData() {
    if (!confirm("Permanently delete all your uploaded documents, trades, and reports?")) {
      return;
    }
    try {
      await api.deleteTradingData();
      setStatusMsg("All trading records permanently deleted.");
      await loadAll(isDemo);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Deletion failed.");
    }
  }

  // Derive genuine Winners & Losers from verified FIFO trades
  const winners = [...trades]
    .filter((t) => t.net_pnl > 0)
    .sort((a, b) => b.net_pnl - a.net_pnl)
    .slice(0, 4);
  const losers = [...trades]
    .filter((t) => t.net_pnl < 0)
    .sort((a, b) => a.net_pnl - b.net_pnl)
    .slice(0, 4);

  const todayPnl = risk?.daily_loss?.daily_realized_net_pnl ?? 0;
  const riskAllowance = risk?.daily_loss?.remaining_loss_allowance ?? 0;

  return (
    <AppShell
      title="Overview & TrueProfit"
      subtitle="Verified FIFO accounting, statutory charges attribution, and cross-module risk summary."
      userEmail={user?.email}
      onLogout={handleLogout}
      isDemo={isDemo}
      onToggleDemo={setIsDemo}
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <button onClick={handleLoadDemo} className="tk-btn-secondary">
            <FlaskConical className="h-3.5 w-3.5 text-tk-warning" />
            Load Demo
          </button>
          <button onClick={() => setUploadOpen(true)} className="tk-btn-primary">
            <Upload className="h-3.5 w-3.5" />
            Upload Tradebook
          </button>
          <button
            onClick={handleDownloadPdf}
            disabled={!summary || summary.total_trades === 0}
            className="tk-btn-secondary"
          >
            <Download className="h-3.5 w-3.5 text-tk-accent" />
            PDF Report
          </button>
          <button
            onClick={handleDeleteData}
            className="inline-flex items-center gap-1.5 rounded-xl border border-tk-negative/25 bg-tk-negative-soft px-3 py-2 text-xs font-medium text-tk-negative transition hover:bg-tk-negative/15"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Delete Data
          </button>
        </div>
      }
    >
      {statusMsg && (
        <div className="rounded-xl border border-tk-positive/25 bg-tk-positive-soft px-4 py-2.5 text-xs font-medium text-tk-positive">
          {statusMsg}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-tk-negative/25 bg-tk-negative-soft px-4 py-2.5 text-xs font-medium text-tk-negative">
          {error}
        </div>
      )}

      {loading ? (
        <div className="tk-card py-16 text-center text-sm text-tk-muted">
          Loading institutional portfolio &amp; TrueProfit analytics...
        </div>
      ) : (
        <>
          {/* Primary Executive KPIs */}
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="Total Net Returns"
              value={`${(summary?.net_pnl || 0) >= 0 ? "+" : "-"}₹${Math.abs(
                summary?.net_pnl || 0
              ).toLocaleString("en-IN")}`}
              subtext={`Gross ₹${(summary?.gross_pnl || 0).toLocaleString("en-IN")} across ${summary?.total_trades || 0} trades`}
              tone={(summary?.net_pnl || 0) >= 0 ? "positive" : "negative"}
            />
            <KpiCard
              label="Latest Session P&L"
              value={`${todayPnl >= 0 ? "+" : "-"}₹${Math.abs(todayPnl).toLocaleString("en-IN")}`}
              subtext={
                risk?.daily_loss?.latest_date
                  ? `Session ${risk.daily_loss.latest_date}`
                  : "No session trades recorded"
              }
              tone={todayPnl >= 0 ? "positive" : "negative"}
            />
            <KpiCard
              label="Available Risk Allowance"
              value={`₹${riskAllowance.toLocaleString("en-IN")}`}
              subtext={`${risk?.daily_loss?.loss_limit_used_pct || 0}% daily loss limit used • ${risk?.overall_status || "SAFE"}`}
              tone={
                (risk?.daily_loss?.loss_limit_used_pct || 0) >= 75
                  ? "warning"
                  : "accent"
              }
            />
            <KpiCard
              label="Charges & Net Win Rate"
              value={`${summary?.win_rate || 0}% Win`}
              subtext={`Charges: -₹${(summary?.total_charges || 0).toLocaleString("en-IN")} (${summary?.winning_trades || 0}W/${summary?.losing_trades || 0}L)`}
              tone={(summary?.win_rate || 0) >= 50 ? "positive" : "neutral"}
            />
          </section>

          {/* Equity Curve & Charges */}
          <section className="grid gap-6 lg:grid-cols-3">
            <div className="tk-card p-5 lg:col-span-2">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-tk-text">
                    Portfolio Performance — Gross vs. True Net Equity Curve
                  </h2>
                  <p className="text-[11px] text-tk-muted">
                    Cumulative realized trajectory reconstructed from closed FIFO round-trips
                  </p>
                </div>
                <div className="flex items-center gap-4 text-xs text-tk-muted">
                  <span className="flex items-center gap-1.5 font-medium text-tk-text">
                    <span className="h-2.5 w-2.5 rounded-full bg-tk-accent" />
                    Gross
                  </span>
                  <span className="flex items-center gap-1.5 font-medium text-tk-text">
                    <span className="h-2.5 w-2.5 rounded-full bg-tk-positive" />
                    True Net
                  </span>
                </div>
              </div>
              <EquityCurveChart points={summary?.equity_curve || []} />
            </div>

            <div className="tk-card p-5">
              <h2 className="mb-1 text-sm font-semibold text-tk-text">
                Charges Leakage &amp; Provenance
              </h2>
              <p className="mb-4 text-[11px] text-tk-muted">
                Brokerage, STT, exchange fees &amp; GST breakdown
              </p>
              <ChargesBreakdown
                breakdown={summary?.charges_breakdown || {}}
                totalCharges={summary?.total_charges || 0}
                chargeSources={summary?.charge_sources || {}}
              />
            </div>
          </section>

          {/* AI Market & Behavioral Intelligence + Top Gainers / Losers */}
          <section className="grid gap-6 lg:grid-cols-3">
            {/* AI Intelligence Summary */}
            <div className="tk-card p-5">
              <div className="flex items-center justify-between">
                <h2 className="flex items-center gap-2 text-sm font-semibold text-tk-text">
                  <Sparkles className="h-4 w-4 text-tk-accent" />
                  AI Intelligence Summary
                </h2>
                <Link
                  href="/ai-intelligence"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-tk-accent hover:underline"
                >
                  Open Hub
                  <ArrowUpRight className="h-3.5 w-3.5" />
                </Link>
              </div>
              <p className="mt-1 text-[11px] text-tk-muted">
                Grounded solely in verified trade calculations
              </p>

              {behaviour && behaviour.total_trades_analyzed > 0 ? (
                <div className="mt-4 space-y-2.5 text-xs">
                  <div className="flex items-center justify-between rounded-xl border border-tk-border bg-tk-surface px-3 py-2">
                    <span className="text-tk-muted">Discipline Score</span>
                    <span className="font-semibold text-tk-text">
                      {behaviour.discipline_score?.score !== null &&
                      behaviour.discipline_score?.score !== undefined
                        ? `${behaviour.discipline_score.score}/100`
                        : "Insufficient"}
                    </span>
                  </div>
                  {behaviour.ai_explanations.explanations.slice(0, 3).map((line, i) => (
                    <div
                      key={i}
                      className="rounded-xl border border-tk-border bg-tk-surface p-3 leading-relaxed text-tk-text"
                    >
                      {line}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="mt-4 rounded-xl border border-dashed border-tk-border bg-tk-surface p-5 text-center text-xs text-tk-muted">
                  Upload trades or load demo data to generate deterministic AI behavioural insights.
                </div>
              )}
            </div>

            {/* Top Winners & Losers from Verified Trades */}
            <div className="tk-card p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-tk-text">
                  Top Gainers &amp; Losers (Verified Trades)
                </h2>
                <span className="rounded-full border border-tk-border bg-tk-surface px-2 py-0.5 text-[10px] font-semibold text-tk-muted">
                  REALIZED FIFO
                </span>
              </div>
              {trades.length === 0 ? (
                <div className="mt-4 rounded-xl border border-dashed border-tk-border bg-tk-surface p-5 text-center text-xs text-tk-muted">
                  No realized trades available to rank gainers and losers.
                </div>
              ) : (
                <div className="mt-4 grid gap-4 sm:grid-cols-2">
                  <div className="space-y-2">
                    <p className="flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wider text-tk-positive">
                      <TrendingUp className="h-3.5 w-3.5" />
                      Top Gainers
                    </p>
                    {winners.length === 0 ? (
                      <p className="text-xs text-tk-muted">None recorded</p>
                    ) : (
                      winners.map((t) => (
                        <div
                          key={t.id}
                          className="flex items-center justify-between rounded-xl border border-tk-border bg-tk-surface px-2.5 py-2 text-xs"
                        >
                          <span className="truncate font-medium text-tk-text">
                            {t.symbol}
                          </span>
                          <span className="font-semibold tabular-nums text-tk-positive">
                            +₹{t.net_pnl.toLocaleString("en-IN")}
                          </span>
                        </div>
                      ))
                    )}
                  </div>

                  <div className="space-y-2">
                    <p className="flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wider text-tk-negative">
                      <TrendingDown className="h-3.5 w-3.5" />
                      Top Losers
                    </p>
                    {losers.length === 0 ? (
                      <p className="text-xs text-tk-muted">None recorded</p>
                    ) : (
                      losers.map((t) => (
                        <div
                          key={t.id}
                          className="flex items-center justify-between rounded-xl border border-tk-border bg-tk-surface px-2.5 py-2 text-xs"
                        >
                          <span className="truncate font-medium text-tk-text">
                            {t.symbol}
                          </span>
                          <span className="font-semibold tabular-nums text-tk-negative">
                            -₹{Math.abs(t.net_pnl).toLocaleString("en-IN")}
                          </span>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Global Indices & Market Overview (Honest Unconfigured Feed State) */}
            <div className="tk-card p-5">
              <div className="flex items-center justify-between">
                <h2 className="flex items-center gap-2 text-sm font-semibold text-tk-text">
                  <Globe className="h-4 w-4 text-tk-accent" />
                  Global Indices &amp; Market Feed
                </h2>
                <span className="rounded-full border border-tk-warning/25 bg-tk-warning-soft px-2 py-0.5 text-[10px] font-semibold text-tk-warning">
                  FEED OFFLINE
                </span>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-tk-muted">
                Live NIFTY 50, BANKNIFTY, SENSEX, S&amp;P 500, and NASDAQ quotes
                require an authorized exchange/broker market-data API key. TradeKavach
                never fabricates mock market ticks.
              </p>
              <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
                {["NIFTY 50 (NSE)", "BANKNIFTY (NSE)", "S&P 500 (US)", "NASDAQ 100 (US)"].map(
                  (idx) => (
                    <div
                      key={idx}
                      className="rounded-xl border border-tk-border bg-tk-surface p-2.5"
                    >
                      <p className="text-[11px] font-medium text-tk-text">{idx}</p>
                      <p className="mt-0.5 text-[11px] text-tk-muted">
                        Feed not connected
                      </p>
                    </div>
                  )
                )}
              </div>
              <Link
                href="/terminal"
                className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-tk-accent hover:underline"
              >
                Open Trading Terminal &amp; Simulator
                <ArrowUpRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          </section>

          {/* Recent Transactions */}
          <section className="tk-card p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-tk-text">
                  Recent Transactions — FIFO Matched Profitability
                </h2>
                <p className="text-[11px] text-tk-muted">
                  Complete ledger with brokerage, STT, stamp duty &amp; rule version attribution
                </p>
              </div>
              <span className="rounded-full border border-tk-border bg-tk-surface px-3 py-1 text-xs font-medium text-tk-muted">
                {trades.length} trade(s)
              </span>
            </div>
            <TradesTable trades={trades} />
          </section>

          {/* Broker Connectivity */}
          <section className="tk-card p-5">
            <h2 className="mb-3 text-sm font-semibold text-tk-text">
              Broker Adapter Status (Manual Upload Always Available)
            </h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {brokers.map((b) => (
                <div
                  key={b.broker_name}
                  className="rounded-xl border border-tk-border bg-tk-surface p-3.5 text-xs"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-tk-text">
                      {b.display_name}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        b.api_configured
                          ? "bg-tk-positive-soft text-tk-positive"
                          : "border border-tk-border bg-tk-bg text-tk-muted"
                      }`}
                    >
                      {b.api_configured ? "API Ready" : "Upload Mode"}
                    </span>
                  </div>
                  <p className="mt-2 text-[11px] leading-relaxed text-tk-muted">
                    {b.notes}
                  </p>
                </div>
              ))}
            </div>
          </section>
        </>
      )}

      <UploadTradebookModal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        onUploaded={() => {
          setIsDemo(false);
          setStatusMsg("Tradebook imported and processed into TrueProfit Engine.");
          loadAll(false);
        }}
      />
    </AppShell>
  );
}
