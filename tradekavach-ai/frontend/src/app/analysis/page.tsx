"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Activity,
  ArrowRight,
  Brain,
  FileText,
  ShieldAlert,
  Wallet,
} from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { EquityCurveChart } from "@/components/charts/EquityCurveChart";
import { ChargesBreakdown } from "@/components/dashboard/ChargesBreakdown";
import { TradesTable } from "@/components/dashboard/TradesTable";
import { api, getStoredToken, setStoredToken } from "@/lib/api";
import {
  BehaviourOverview,
  DashboardSummary,
  ExecutedTrade,
  RiskOverview,
  UserProfile,
} from "@/lib/types";

type TabId = "profit" | "performance" | "risk" | "options" | "reports";

const TABS: Array<{ id: TabId; label: string; icon: typeof Wallet }> = [
  { id: "profit", label: "My Profit", icon: Wallet },
  { id: "performance", label: "Trading Performance", icon: Brain },
  { id: "risk", label: "Risk Health", icon: ShieldAlert },
  { id: "options", label: "Options Insights", icon: Activity },
  { id: "reports", label: "My Reports", icon: FileText },
];

export default function AnalysisHubPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [tab, setTab] = useState<TabId>("profit");
  const [isDemo, setIsDemo] = useState(false);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [trades, setTrades] = useState<ExecutedTrade[]>([]);
  const [behaviour, setBehaviour] = useState<BehaviourOverview | null>(null);
  const [risk, setRisk] = useState<RiskOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [showTrades, setShowTrades] = useState(false);

  const loadData = useCallback(
    async (demoMode: boolean) => {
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
      } catch {
        setStoredToken(null);
        router.push("/login");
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
    loadData(isDemo);
  }, [isDemo, loadData, router]);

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

  return (
    <AppShell
      title="My Analysis"
      subtitle="Everything about your profit, habits, risk, and options in one clean place."
      userEmail={user?.email}
      onLogout={handleLogout}
      isDemo={isDemo}
      onToggleDemo={setIsDemo}
    >
      {/* Simplified 5-Section Tabs */}
      <div className="flex gap-2 overflow-x-auto pb-1">
        {TABS.map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`inline-flex shrink-0 items-center gap-2 rounded-full px-4 py-2 text-xs font-semibold transition ${
                active
                  ? "bg-[#182B49] text-white shadow-sm"
                  : "border border-[#E8EDF3] bg-white text-[#64748B] hover:text-[#182B49]"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      {loading ? (
        <div className="rounded-2xl border border-[#E8EDF3] bg-white py-16 text-center text-sm text-[#78869A]">
          Loading analysis...
        </div>
      ) : (
        <>
          {tab === "profit" && (
            <div className="space-y-6">
              <div className="grid gap-6 lg:grid-cols-3">
                <div className="rounded-2xl border border-[#E8EDF3] bg-white p-5 lg:col-span-2">
                  <h2 className="text-sm font-semibold text-[#182B49]">
                    Profit Over Time (Gross vs. After Charges)
                  </h2>
                  <p className="mb-4 text-xs text-[#78869A]">
                    Your cumulative realized profit from closed trades.
                  </p>
                  <EquityCurveChart points={summary?.equity_curve || []} />
                </div>
                <div className="rounded-2xl border border-[#E8EDF3] bg-white p-5">
                  <h2 className="text-sm font-semibold text-[#182B49]">
                    Charges &amp; Taxes
                  </h2>
                  <p className="mb-4 text-xs text-[#78869A]">
                    Breakdown of brokerage, STT &amp; fees.
                  </p>
                  <ChargesBreakdown
                    breakdown={summary?.charges_breakdown || {}}
                    totalCharges={summary?.total_charges || 0}
                    chargeSources={summary?.charge_sources || {}}
                  />
                </div>
              </div>

              <div className="rounded-2xl border border-[#E8EDF3] bg-white p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold text-[#182B49]">
                      Trade-by-Trade Details
                    </h3>
                    <p className="text-xs text-[#78869A]">
                      {trades.length} matched trades available
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <button
                      onClick={() => setShowTrades((v) => !v)}
                      className="tk-btn-secondary"
                    >
                      {showTrades ? "Hide Table" : "Show Table"}
                    </button>
                    <Link href="/terminal" className="tk-btn-secondary">
                      Open Pro Terminal
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  </div>
                </div>
                {showTrades && (
                  <div className="mt-4">
                    <TradesTable trades={trades} />
                  </div>
                )}
              </div>
            </div>
          )}

          {tab === "performance" && (
            <div className="space-y-4 rounded-2xl border border-[#E8EDF3] bg-white p-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-[#182B49]">
                    Trading Performance &amp; Habits
                  </h2>
                  <p className="text-xs text-[#78869A]">
                    Discipline score, overtrading checks, and your trading journal.
                  </p>
                </div>
                <Link href="/trading-mirror" className="tk-btn-primary">
                  Open Full Performance View
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="rounded-xl bg-[#F5F7FA] p-4">
                  <p className="text-xs text-[#78869A]">Discipline Score</p>
                  <p className="mt-1 text-2xl font-bold text-[#182B49]">
                    {behaviour?.discipline_score?.score ?? "Need 5+ trades"}
                  </p>
                </div>
                <div className="rounded-xl bg-[#F5F7FA] p-4">
                  <p className="text-xs text-[#78869A]">Trades Analysed</p>
                  <p className="mt-1 text-2xl font-bold text-[#182B49]">
                    {behaviour?.total_trades_analyzed ?? 0}
                  </p>
                </div>
              </div>
              {behaviour?.ai_explanations?.explanations?.slice(0, 3).map((line, i) => (
                <div key={i} className="rounded-xl border border-[#E8EDF3] p-4 text-sm text-[#182B49]">
                  {line}
                </div>
              ))}
            </div>
          )}

          {tab === "risk" && (
            <div className="space-y-4 rounded-2xl border border-[#E8EDF3] bg-white p-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-[#182B49]">
                    Risk Health &amp; Protection
                  </h2>
                  <p className="text-xs text-[#78869A]">
                    Daily loss limits, consecutive loss alerts, and cooldown timers.
                  </p>
                </div>
                <Link href="/risk-kavach" className="tk-btn-primary">
                  Manage Risk Rules
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
              <div className="grid gap-4 sm:grid-cols-3">
                <div className="rounded-xl bg-[#F5F7FA] p-4">
                  <p className="text-xs text-[#78869A]">Current Status</p>
                  <p className="mt-1 text-xl font-bold text-[#182B49]">
                    {risk?.overall_status || "SAFE"}
                  </p>
                </div>
                <div className="rounded-xl bg-[#F5F7FA] p-4">
                  <p className="text-xs text-[#78869A]">Remaining Loss Allowance</p>
                  <p className="mt-1 text-xl font-bold text-[#182B49]">
                    ₹{(risk?.daily_loss?.remaining_loss_allowance ?? 0).toLocaleString("en-IN")}
                  </p>
                </div>
                <div className="rounded-xl bg-[#F5F7FA] p-4">
                  <p className="text-xs text-[#78869A]">Open Alerts</p>
                  <p className="mt-1 text-xl font-bold text-[#182B49]">
                    {risk?.open_alerts_count ?? 0}
                  </p>
                </div>
              </div>
            </div>
          )}

          {tab === "options" && (
            <div className="space-y-4 rounded-2xl border border-[#E8EDF3] bg-white p-6">
              <h2 className="text-base font-semibold text-[#182B49]">
                Options Insights
              </h2>
              <p className="text-sm text-[#78869A]">
                Explore theoretical Black-Scholes Greeks, theta decay, implied volatility,
                and expiry payoff charts in a clean educational workspace.
              </p>
              <Link href="/option-lens" className="tk-btn-primary">
                Open Options Insights
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          )}

          {tab === "reports" && (
            <div className="space-y-4 rounded-2xl border border-[#E8EDF3] bg-white p-6">
              <h2 className="text-base font-semibold text-[#182B49]">
                My Reports
              </h2>
              <p className="text-sm text-[#78869A]">
                Generate and download clean Daily, Weekly, Monthly, or Custom trading reports
                in PDF, CSV, or Excel format.
              </p>
              <Link href="/trade-report" className="tk-btn-primary">
                Go to My Reports
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          )}
        </>
      )}
    </AppShell>
  );
}
