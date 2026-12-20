"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Activity,
  AlertCircle,
  FlaskConical,
  Globe,
  IndianRupee,
  Loader2,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { api, getStoredToken } from "@/lib/api";
import { UserProfile } from "@/lib/types";

type MarketChoice = "INDIA" | "GLOBAL";
type AnalyseResult = Awaited<ReturnType<typeof api.analyseMarket>>;

export default function AnalysePage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [market, setMarket] = useState<MarketChoice>("INDIA");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sampleInfo, setSampleInfo] = useState<string | null>(null);
  const [result, setResult] = useState<AnalyseResult | null>(null);

  useEffect(() => {
    if (!getStoredToken()) {
      router.replace("/login");
      return;
    }
    api
      .me()
      .then(setUser)
      .catch(() => router.replace("/login"));
  }, [router]);

  async function handleAnalyse() {
    setError(null);
    setSampleInfo(null);
    setLoading(true);
    try {
      const res = await api.analyseMarket(market);
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Analysis failed. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  async function handleSampleFallback() {
    setError(null);
    setLoading(true);
    try {
      const res = await api.loadDemoDataset();
      setSampleInfo(`Isolated sample dataset loaded (${res.closed_trades_matched} trades ready for preview).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sample preview unavailable.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <AppShell
      title="Multi-Market Analysis"
      subtitle="Zero-upload automated INDIA & GLOBAL analysis"
      userEmail={user?.email}
      onLogout={() => router.replace("/login")}
    >
      <div className="mx-auto max-w-4xl space-y-6">
        {/* Minimal Control Bar: Market Toggle + Single Analyse CTA */}
        <section className="rounded-3xl border border-[#E8EDF3] bg-white p-6 shadow-[0_1px_2px_rgba(24,43,73,0.04)] sm:p-8">
          <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h1 className="text-xl font-semibold text-[#182B49]">
                Multi-Market Analysis
              </h1>
              <p className="mt-1 text-xs text-[#78869A]">
                Select a market and click Analyse. Sync, validation, ML outlook, and report summary run automatically.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              {/* Segmented Market Toggle */}
              <div className="inline-flex rounded-2xl border border-[#E8EDF3] bg-[#F5F7FA] p-1">
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => setMarket("INDIA")}
                  className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold transition ${
                    market === "INDIA"
                      ? "bg-[#182B49] text-white shadow-sm"
                      : "text-[#64748B] hover:text-[#182B49]"
                  }`}
                >
                  <IndianRupee className="h-3.5 w-3.5" />
                  Indian Market
                </button>
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => setMarket("GLOBAL")}
                  className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold transition ${
                    market === "GLOBAL"
                      ? "bg-[#182B49] text-white shadow-sm"
                      : "text-[#64748B] hover:text-[#182B49]"
                  }`}
                >
                  <Globe className="h-3.5 w-3.5" />
                  Global Market
                </button>
              </div>

              {/* Single Primary CTA */}
              <button
                type="button"
                disabled={loading}
                onClick={handleAnalyse}
                className="inline-flex items-center justify-center gap-2 rounded-2xl bg-[#182B49] px-6 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-[#10203A] disabled:opacity-60"
              >
                {loading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    {market === "INDIA" ? "Analysing Indian Market..." : "Analysing Global Market..."}
                  </>
                ) : (
                  <>
                    <Sparkles className="h-4 w-4" />
                    Analyse
                  </>
                )}
              </button>
            </div>
          </div>

          {error && (
            <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#DC5260]/25 bg-[#DC5260]/10 px-4 py-3 text-xs text-[#DC5260]">
              <div className="flex items-center gap-2">
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{error}</span>
              </div>
              <button
                type="button"
                disabled={loading}
                onClick={handleSampleFallback}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#E8EDF3] bg-white px-3 py-1.5 text-[11px] font-semibold text-[#182B49] hover:bg-[#F5F7FA]"
              >
                <FlaskConical className="h-3.5 w-3.5 text-amber-600" />
                Load isolated sample dataset for preview
              </button>
            </div>
          )}

          {sampleInfo && (
            <div className="mt-4 rounded-2xl border border-[#16A37B]/25 bg-[#E8F7F2] px-4 py-3 text-xs font-medium text-[#16A37B]">
              {sampleInfo}
            </div>
          )}
        </section>

        {/* Loading State */}
        {loading && (
          <section className="rounded-3xl border border-[#E8EDF3] bg-white p-10 text-center">
            <Loader2 className="mx-auto h-8 w-8 animate-spin text-[#182B49]" />
            <p className="mt-3 text-sm font-semibold text-[#182B49]">
              {market === "INDIA" ? "Analysing Indian Market..." : "Analysing Global Market..."}
            </p>
            <p className="mt-1 text-xs text-[#78869A]">
              Running automated ETL sync, OHLC validation, ML outlook, and risk checks.
            </p>
          </section>
        )}

        {/* Unified Single-View Output */}
        {!loading && result && (
          <div className="space-y-5">
            {/* Headline & Market Partition Banner */}
            <section className="rounded-3xl border border-[#E8EDF3] bg-white p-6">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-[#F5F7FA] px-3 py-1 text-[11px] font-semibold text-[#182B49]">
                    {result.market_meta.market_region} · {result.market_meta.exchange} · {result.market_meta.timezone} · {result.market_meta.currency}
                  </span>
                  <h2 className="mt-2 text-lg font-semibold text-[#182B49]">
                    {result.report_summary.headline}
                  </h2>
                </div>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-[#16A37B]/25 bg-[#E8F7F2] px-3 py-1 text-[11px] font-semibold text-[#16A37B]">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  {result.mode} · Paper-Only
                </span>
              </div>
              <p className="mt-2 text-xs text-[#78869A]">
                {result.report_summary.non_advisory_notice}
              </p>
            </section>

            {/* Core Metrics Grid */}
            <section className="grid gap-4 sm:grid-cols-3">
              <div className="rounded-3xl border border-[#E8EDF3] bg-white p-5">
                <p className="text-xs text-[#78869A]">ML Outlook ({result.ml_outlook.symbol})</p>
                <p className="mt-1 text-2xl font-semibold text-[#182B49]">
                  {result.ml_outlook.signal}
                </p>
                <p className="mt-1 text-xs text-[#64748B]">
                  Prob Up: {(result.ml_outlook.probability_up * 100).toFixed(1)}% · Regime: {result.ml_outlook.market_regime}
                </p>
              </div>

              <div className="rounded-3xl border border-[#E8EDF3] bg-white p-5">
                <p className="text-xs text-[#78869A]">Account TrueProfit ({result.analytics.total_trades} trades)</p>
                <p className="mt-1 text-2xl font-semibold tabular-nums text-[#182B49]">
                  {result.market_meta.currency} {result.analytics.net_pnl.toLocaleString()}
                </p>
                <p className="mt-1 text-xs text-[#64748B]">
                  Win rate: {result.analytics.win_rate}% · Charges: {result.analytics.total_charges}
                </p>
              </div>

              <div className="rounded-3xl border border-[#E8EDF3] bg-white p-5">
                <p className="text-xs text-[#78869A]">Pipeline &amp; Risk Health</p>
                <p className="mt-1 text-2xl font-semibold text-[#16A37B]">
                  {result.risk_and_behaviour.risk_status}
                </p>
                <p className="mt-1 text-xs text-[#64748B]">
                  {result.sync.total_region_bars} bars synced · {result.risk_and_behaviour.active_alerts} active alerts
                </p>
              </div>
            </section>

            {/* Insights & Report Summary */}
            <section className="rounded-3xl border border-[#E8EDF3] bg-white p-6">
              <div className="flex items-center gap-2 text-sm font-semibold text-[#182B49]">
                <Activity className="h-4 w-4 text-[#16A37B]" />
                Unified Insights &amp; Report Summary
              </div>
              <ul className="mt-3 space-y-2">
                {result.insights.map((item, idx) => (
                  <li key={idx} className="rounded-2xl bg-[#F5F7FA] px-4 py-2.5 text-xs text-[#182B49]">
                    {item}
                  </li>
                ))}
              </ul>
              <p className="mt-3 text-[11px] text-[#78869A]">
                Last synced: {result.sync.last_synced_at} · Data source: {result.market_meta.data_source}
              </p>
            </section>
          </div>
        )}
      </div>
    </AppShell>
  );
}
