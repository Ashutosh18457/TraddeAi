"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  BarChart2,
  CheckCircle2,
  FileText,
  FlaskConical,
  ShieldCheck,
  Sparkles,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { api, getStoredToken, setStoredToken } from "@/lib/api";
import {
  BehaviourOverview,
  DashboardSummary,
  ExecutedTrade,
  RiskOverview,
  UserProfile,
} from "@/lib/types";

function formatINR(value: number): string {
  return `₹${Math.abs(value).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
}

export default function DashboardPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isDemo, setIsDemo] = useState(false);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [trades, setTrades] = useState<ExecutedTrade[]>([]);
  const [behaviour, setBehaviour] = useState<BehaviourOverview | null>(null);
  const [risk, setRisk] = useState<RiskOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingDemo, setLoadingDemo] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(
    async (demoMode: boolean) => {
      setError(null);
      try {
        const [profile, dash, tradeList, beh, rsk] = await Promise.all([
          api.me(),
          api.getDashboard(demoMode),
          api.getTrades(demoMode),
          api.getBehaviourOverview({ isDemo: demoMode }).catch(() => null),
          api.getRiskOverview({ isDemo: demoMode }).catch(() => null),
        ]);
        setUser(profile);
        setSummary(dash);
        setTrades(tradeList);
        setBehaviour(beh);
        setRisk(rsk);
      } catch (err) {
        const msg = err instanceof Error ? err.message : "Could not load your dashboard.";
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
      // ignore
    } finally {
      setStoredToken(null);
      router.push("/login");
    }
  }

  async function handleTrySample() {
    setLoadingDemo(true);
    setError(null);
    try {
      await api.loadDemoDataset();
      setIsDemo(true);
      await loadAll(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load sample data.");
    } finally {
      setLoadingDemo(false);
    }
  }

  const firstName = user?.full_name
    ? user.full_name.split(" ")[0]
    : user?.email?.split("@")[0] || "Trader";

  const hasTrades = (summary?.total_trades ?? 0) > 0;
  const netPnl = summary?.net_pnl ?? 0;
  const winRate = summary?.win_rate ?? 0;
  const totalTrades = summary?.total_trades ?? 0;

  // Simple, plain-language performance label
  const performanceLabel = !hasTrades
    ? "Ready to start"
    : netPnl > 0 && winRate >= 50
      ? "Strong"
      : netPnl >= 0
        ? "Steady"
        : "Needs review";

  const performanceTone = !hasTrades
    ? "bg-[#F5F7FA] text-[#64748B]"
    : netPnl > 0
      ? "bg-[#E8F7F2] text-[#16A37B]"
      : "bg-[#FEECEE] text-[#DC5260]";

  const riskLabel =
    risk?.overall_status === "BREACHED"
      ? "High Risk"
      : risk?.overall_status === "WARNING"
        ? "Caution"
        : "Healthy";

  const recentActivity = trades.slice(0, 4);

  return (
    <AppShell
      title="Home"
      subtitle={`Welcome back, ${firstName}`}
      userEmail={user?.email}
      onLogout={handleLogout}
      isDemo={isDemo}
      onToggleDemo={setIsDemo}
    >
      {error && (
        <div className="rounded-2xl border border-[#DC5260]/25 bg-[#FEECEE] px-4 py-3 text-sm text-[#DC5260]">
          {error}
        </div>
      )}

      {loading ? (
        <div className="rounded-2xl border border-[#E8EDF3] bg-white px-6 py-20 text-center text-sm text-[#78869A]">
          Loading your trading summary...
        </div>
      ) : (
        <div className="space-y-6">
          {/* Hero Summary Card — Google-Pay Simplicity */}
          <section className="rounded-3xl border border-[#E8EDF3] bg-white p-6 shadow-sm sm:p-8">
            <div className="flex flex-col justify-between gap-6 md:flex-row md:items-center">
              <div className="space-y-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-medium uppercase tracking-wider text-[#78869A]">
                    Net Trading P&amp;L
                  </span>
                  <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${performanceTone}`}>
                    {performanceLabel}
                  </span>
                </div>

                {hasTrades ? (
                  <p
                    className={`text-4xl font-bold tracking-tight tabular-nums sm:text-5xl ${
                      netPnl >= 0 ? "text-[#16A37B]" : "text-[#DC5260]"
                    }`}
                  >
                    {netPnl >= 0 ? "+" : "-"}
                    {formatINR(netPnl)}
                  </p>
                ) : (
                  <p className="text-3xl font-semibold tracking-tight text-[#182B49] sm:text-4xl">
                    See your real profit in seconds
                  </p>
                )}

                <p className="text-sm text-[#78869A]">
                  {hasTrades
                    ? `After all brokerage, taxes & charges across ${totalTrades} trades.`
                    : "Automated multi-market ETL pipelines continuously sync INDIA & GLOBAL market data and account analytics."}
                </p>
              </div>

              <div className="flex shrink-0 flex-col gap-2.5 sm:flex-row md:flex-col">
                <Link
                  href="/analyse"
                  className="inline-flex items-center justify-center gap-2 rounded-2xl bg-[#182B49] px-7 py-4 text-sm font-semibold text-white shadow-sm transition hover:bg-[#10203A] active:scale-[0.99]"
                >
                  <Sparkles className="h-4 w-4" />
                  Analyse My Trading
                  <ArrowRight className="h-4 w-4" />
                </Link>
                {!hasTrades && (
                  <button
                    onClick={handleTrySample}
                    disabled={loadingDemo}
                    className="inline-flex items-center justify-center gap-2 rounded-2xl border border-[#E8EDF3] bg-[#F5F7FA] px-5 py-2.5 text-xs font-medium text-[#182B49] transition hover:bg-[#E8EDF3]/60 disabled:opacity-60"
                  >
                    <FlaskConical className="h-3.5 w-3.5 text-amber-600" />
                    {loadingDemo ? "Loading sample..." : "Try with sample data"}
                  </button>
                )}
              </div>
            </div>

            {/* Clean 3-stat strip */}
            {hasTrades && (
              <div className="mt-8 grid grid-cols-3 gap-4 border-t border-[#E8EDF3] pt-6">
                <div>
                  <p className="text-xs text-[#78869A]">Total Trades</p>
                  <p className="mt-1 text-xl font-semibold tabular-nums text-[#182B49] sm:text-2xl">
                    {totalTrades}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-[#78869A]">Win Rate</p>
                  <p className="mt-1 text-xl font-semibold tabular-nums text-[#182B49] sm:text-2xl">
                    {winRate}%
                  </p>
                </div>
                <div>
                  <p className="text-xs text-[#78869A]">Risk Health</p>
                  <p
                    className={`mt-1 text-xl font-semibold sm:text-2xl ${
                      riskLabel === "High Risk"
                        ? "text-[#DC5260]"
                        : riskLabel === "Caution"
                          ? "text-amber-600"
                          : "text-[#16A37B]"
                    }`}
                  >
                    {riskLabel}
                  </p>
                </div>
              </div>
            )}
          </section>

          {/* Empty state guidance OR Recent Analysis + Simple Activity */}
          {!hasTrades ? (
            <section className="grid gap-4 sm:grid-cols-3">
              {[
                {
                  step: "1",
                  title: "Automated Market Sync",
                  desc: "INDIA (NSE/IST) & GLOBAL (NYSE/NASDAQ/FOREX) candles sync automatically after market close.",
                },
                {
                  step: "2",
                  title: "Autonomous Drift & Gate",
                  desc: "Models retrain only on drift or schedule and pass Champion-vs-Challenger holdout checks.",
                },
                {
                  step: "3",
                  title: "Clear Paper Analytics",
                  desc: "Inspect real-time P&L, behavioral risk, and downloadable PDF reports with zero manual uploads.",
                },
              ].map((item) => (
                <div
                  key={item.step}
                  className="rounded-2xl border border-[#E8EDF3] bg-white p-5"
                >
                  <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-[#F5F7FA] text-xs font-semibold text-[#182B49]">
                    {item.step}
                  </span>
                  <h2 className="mt-3 text-sm font-semibold text-[#182B49]">
                    {item.title}
                  </h2>
                  <p className="mt-1 text-xs leading-relaxed text-[#78869A]">
                    {item.desc}
                  </p>
                </div>
              ))}
            </section>
          ) : (
            <section className="grid gap-6 md:grid-cols-2">
              {/* Recent Analysis Summary */}
              <div className="rounded-2xl border border-[#E8EDF3] bg-white p-6">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-[#182B49]">
                    Recent Analysis
                  </h2>
                  <Link
                    href="/analysis"
                    className="inline-flex items-center gap-1 text-xs font-semibold text-[#182B49] hover:underline"
                  >
                    View all
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>

                <div className="mt-4 space-y-3">
                  <div className="flex items-center justify-between rounded-xl bg-[#F5F7FA] px-4 py-3 text-sm">
                    <span className="text-[#64748B]">Charges paid</span>
                    <span className="font-semibold tabular-nums text-[#182B49]">
                      -{formatINR(summary?.total_charges ?? 0)}
                    </span>
                  </div>
                  <div className="flex items-center justify-between rounded-xl bg-[#F5F7FA] px-4 py-3 text-sm">
                    <span className="text-[#64748B]">Discipline score</span>
                    <span className="font-semibold tabular-nums text-[#182B49]">
                      {behaviour?.discipline_score?.score !== null &&
                      behaviour?.discipline_score?.score !== undefined
                        ? `${behaviour.discipline_score.score} / 100`
                        : "Add 5+ trades"}
                    </span>
                  </div>
                  <div className="flex items-center justify-between rounded-xl bg-[#F5F7FA] px-4 py-3 text-sm">
                    <span className="text-[#64748B]">Account status</span>
                    <span className="inline-flex items-center gap-1 font-semibold text-[#16A37B]">
                      <CheckCircle2 className="h-4 w-4" />
                      Verified FIFO
                    </span>
                  </div>
                </div>

                <div className="mt-5 flex gap-2">
                  <Link
                    href="/analysis"
                    className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-[#E8EDF3] bg-white px-3.5 py-2.5 text-xs font-semibold text-[#182B49] transition hover:bg-[#F5F7FA]"
                  >
                    <BarChart2 className="h-3.5 w-3.5" />
                    My Analysis
                  </Link>
                  <Link
                    href="/trade-report"
                    className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-[#E8EDF3] bg-white px-3.5 py-2.5 text-xs font-semibold text-[#182B49] transition hover:bg-[#F5F7FA]"
                  >
                    <FileText className="h-3.5 w-3.5" />
                    My Reports
                  </Link>
                </div>
              </div>

              {/* Simple Trading Activity Summary */}
              <div className="rounded-2xl border border-[#E8EDF3] bg-white p-6">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-[#182B49]">
                    Recent Activity
                  </h2>
                  <span className="text-xs text-[#78869A]">
                    Latest {recentActivity.length} trades
                  </span>
                </div>

                <div className="mt-4 divide-y divide-[#E8EDF3]">
                  {recentActivity.map((t) => {
                    const positive = t.net_pnl >= 0;
                    return (
                      <div
                        key={t.id}
                        className="flex items-center justify-between py-3 first:pt-1 last:pb-1"
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <div
                            className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${
                              positive
                                ? "bg-[#E8F7F2] text-[#16A37B]"
                                : "bg-[#FEECEE] text-[#DC5260]"
                            }`}
                          >
                            {positive ? (
                              <TrendingUp className="h-4 w-4" />
                            ) : (
                              <TrendingDown className="h-4 w-4" />
                            )}
                          </div>
                          <div className="min-w-0">
                            <p className="truncate text-sm font-medium text-[#182B49]">
                              {t.symbol}
                            </p>
                            <p className="text-xs text-[#78869A]">
                              {t.exit_time.slice(0, 10)} · Qty {t.quantity}
                            </p>
                          </div>
                        </div>
                        <span
                          className={`shrink-0 text-sm font-semibold tabular-nums ${
                            positive ? "text-[#16A37B]" : "text-[#DC5260]"
                          }`}
                        >
                          {positive ? "+" : "-"}
                          {formatINR(t.net_pnl)}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            </section>
          )}

          {/* Subtle Trust Strip */}
          <div className="flex items-center justify-center gap-2 text-xs text-[#78869A]">
            <ShieldCheck className="h-3.5 w-3.5 text-[#16A37B]" />
            Your statements are encrypted, private, and never used for live trading or tips.
          </div>
        </div>
      )}
    </AppShell>
  );
}
