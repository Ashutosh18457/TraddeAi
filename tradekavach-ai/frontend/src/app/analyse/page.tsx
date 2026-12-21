"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Activity,
  AlertCircle,
  ArrowDownRight,
  ArrowUpRight,
  CheckCircle2,
  FlaskConical,
  Globe,
  IndianRupee,
  Loader2,
  Radar,
  Search,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { api, getStoredToken, GlobalSecurityReport } from "@/lib/api";
import { UserProfile } from "@/lib/types";

type MarketChoice = "INDIA" | "GLOBAL";
type ChartRange = "1W" | "1M" | "3M";
type AnalyseResult = Awaited<ReturnType<typeof api.analyseMarket>>;

function PriceSparkChart({
  series,
  isPositive,
}: {
  series: Array<{ date: string; close: number }>;
  isPositive: boolean;
}) {
  if (series.length < 2) return null;
  const w = 640;
  const h = 170;
  const pad = 10;
  const vals = series.map((d) => d.close);
  const minV = Math.min(...vals);
  const maxV = Math.max(...vals);
  const span = Math.max(maxV - minV, 1e-6);

  const points = series
    .map((d, i) => {
      const x = pad + (i / (series.length - 1)) * (w - pad * 2);
      const y = h - pad - ((d.close - minV) / span) * (h - pad * 2);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  const areaPoints = `${pad},${h - pad} ${points} ${w - pad},${h - pad}`;
  const stroke = isPositive ? "#137333" : "#C5221F";
  const fill = isPositive ? "rgba(19, 115, 51, 0.10)" : "rgba(197, 34, 31, 0.10)";

  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="h-44 w-full overflow-visible">
      <polygon points={areaPoints} fill={fill} />
      <polyline fill="none" stroke={stroke} strokeWidth="2.2" strokeLinejoin="round" points={points} />
    </svg>
  );
}

export default function AnalysePage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [market, setMarket] = useState<MarketChoice>("INDIA");
  const [chartRange, setChartRange] = useState<ChartRange>("3M");
  const [loading, setLoading] = useState(false);
  const [liveStreaming, setLiveStreaming] = useState(true);
  const [liveTimestamp, setLiveTimestamp] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sampleInfo, setSampleInfo] = useState<string | null>(null);
  const [result, setResult] = useState<AnalyseResult | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [horizon, setHorizon] = useState("1d");
  const [scannerFilter, setScannerFilter] = useState("ALL");
  const [globalOpps, setGlobalOpps] = useState<GlobalSecurityReport[]>([]);
  const [selectedSecurity, setSelectedSecurity] = useState<GlobalSecurityReport | null>(null);
  const [exchanges, setExchanges] = useState<Array<{ code: string; name: string; country: string; coverage_level: string; data_freshness: string; registered_securities: number; active_securities: number; integration_health: string }>>([]);
  const [globalBusy, setGlobalBusy] = useState(false);
  const inFlightRef = useRef(false);

  useEffect(() => {
    if (!getStoredToken()) {
      router.replace("/login");
      return;
    }
    api
      .me()
      .then((u) => {
        setUser(u);
        api.listGlobalExchanges().then((res) => setExchanges(res.exchanges)).catch(() => null);
      })
      .catch(() => router.replace("/login"));
  }, [router]);

  useEffect(() => {
    if (!result || !liveStreaming) return;
    const controller = new AbortController();
    const timer = setInterval(async () => {
      if (inFlightRef.current) return;
      inFlightRef.current = true;
      try {
        const tick = await api.liveMarketTicks(market, controller.signal);
        setLiveTimestamp(tick.timestamp);
        setResult((prev) =>
          prev && prev.market === tick.market
            ? {
                ...prev,
                market_structure: tick.market_structure,
                stock_predictions: tick.stock_predictions,
                up_stocks: tick.up_stocks,
                down_stocks: tick.down_stocks,
              }
            : prev
        );
      } catch {
        // ignore abort
      } finally {
        inFlightRef.current = false;
      }
    }, 1000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [result?.market, liveStreaming, market]);

  async function handleAnalyse() {
    setError(null);
    setSampleInfo(null);
    setLoading(true);
    try {
      const res = await api.analyseMarket(market);
      setResult(res);
      setLiveTimestamp(res.sync.last_synced_at);
      setLiveStreaming(true);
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

  async function handleGlobalSearch(e?: React.FormEvent) {
    if (e) e.preventDefault();
    setGlobalBusy(true);
    try {
      const res = await api.searchGlobalStocks({ q: searchQuery, horizon });
      setGlobalOpps(res.results);
      if (res.results.length > 0) setSelectedSecurity(res.results[0]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Global stock search failed.");
    } finally {
      setGlobalBusy(false);
    }
  }

  async function handleGlobalScan(filterVal: string) {
    setScannerFilter(filterVal);
    setGlobalBusy(true);
    try {
      const res = await api.scanGlobalOpportunities({ filter: filterVal, horizon });
      setGlobalOpps(res.opportunities);
      if (res.opportunities.length > 0) setSelectedSecurity(res.opportunities[0]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Global scanner failed.");
    } finally {
      setGlobalBusy(false);
    }
  }

  const slicedChart = useMemo(() => {
    if (!result?.chart_series) return [];
    const n = chartRange === "1W" ? 7 : chartRange === "1M" ? 22 : 60;
    return result.chart_series.slice(-n);
  }, [result?.chart_series, chartRange]);

  const benchmarkMove = result?.ml_outlook.price_forecast.expected_move_pct ?? 0;

  return (
    <AppShell
      title="Autonomous Market Intelligence"
      subtitle="Google Finance-style quote view · 7-Agent RESEARCH_ONLY Engine"
      userEmail={user?.email}
      onLogout={() => router.replace("/login")}
    >
      <div className="mx-auto max-w-6xl space-y-5">
        {/* Minimal Control Bar: Indian / Global Market + Analyse */}
        <section className="rounded-2xl border border-[#DADCE0] bg-white px-5 py-4 shadow-sm">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h1 className="text-lg font-semibold text-[#202124]">Multi-Market Analysis</h1>
              <p className="text-xs text-[#5F6368]">
                Select Indian or Global market and click Analyse for real-time 1s UP/DOWN &amp; 7-agent decision intelligence.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <div className="inline-flex rounded-xl border border-[#DADCE0] bg-[#F8F9FA] p-1">
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => setMarket("INDIA")}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                    market === "INDIA" ? "bg-[#1A73E8] text-white" : "text-[#5F6368] hover:text-[#202124]"
                  }`}
                >
                  <IndianRupee className="h-3.5 w-3.5" />
                  Indian Market
                </button>
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => setMarket("GLOBAL")}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                    market === "GLOBAL" ? "bg-[#1A73E8] text-white" : "text-[#5F6368] hover:text-[#202124]"
                  }`}
                >
                  <Globe className="h-3.5 w-3.5" />
                  Global Market
                </button>
              </div>

              <button
                type="button"
                disabled={loading}
                onClick={handleAnalyse}
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-[#1A73E8] px-5 py-2 text-sm font-semibold text-white transition hover:bg-[#1557B0] disabled:opacity-60"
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
            <div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#C5221F]/25 bg-[#FCE8E6] px-4 py-2.5 text-xs text-[#C5221F]">
              <div className="flex items-center gap-2">
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{error}</span>
              </div>
              <button
                type="button"
                disabled={loading}
                onClick={handleSampleFallback}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#DADCE0] bg-white px-3 py-1 text-[11px] font-semibold text-[#202124]"
              >
                <FlaskConical className="h-3.5 w-3.5 text-amber-600" />
                Load isolated sample dataset for preview
              </button>
            </div>
          )}

          {sampleInfo && (
            <div className="mt-3 rounded-xl border border-[#137333]/25 bg-[#E6F4EA] px-4 py-2.5 text-xs font-medium text-[#137333]">
              {sampleInfo}
            </div>
          )}
        </section>

        {loading && (
          <section className="rounded-2xl border border-[#DADCE0] bg-white p-10 text-center">
            <Loader2 className="mx-auto h-8 w-8 animate-spin text-[#1A73E8]" />
            <p className="mt-3 text-sm font-semibold text-[#202124]">
              {market === "INDIA" ? "Analysing Indian Market..." : "Analysing Global Market..."}
            </p>
            <p className="mt-1 text-xs text-[#5F6368]">
              Running 7-Agent Orchestrator: ETL Sync, GARCH/HMM, RF+XGBoost Ensemble, Strategy Discovery &amp; Risk Gate.
            </p>
          </section>
        )}

        {/* Google Finance-Inspired 2-Column Layout */}
        {!loading && result && (
          <div className="grid gap-5 lg:grid-cols-3">
            {/* LEFT 2/3: Quote Hero, Interactive Chart, UP vs DOWN Live Stock Cards */}
            <div className="space-y-5 lg:col-span-2">
              <section className="rounded-2xl border border-[#DADCE0] bg-white p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="rounded-md bg-[#F1F3F4] px-2 py-0.5 text-[11px] font-semibold text-[#3C4043]">
                        {result.market_meta.benchmark_symbol} : {result.market_meta.exchange}
                      </span>
                      <span className="text-[11px] text-[#5F6368]">
                        {result.market_meta.timezone} · {result.market_meta.currency}
                      </span>
                    </div>
                    <div className="mt-2 flex items-baseline gap-3">
                      <span className="text-3xl font-semibold tabular-nums text-[#202124]">
                        {result.market_meta.currency} {result.ml_outlook.price_forecast.last_close.toLocaleString()}
                      </span>
                      <span
                        className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-0.5 text-xs font-semibold ${
                          benchmarkMove >= 0 ? "bg-[#E6F4EA] text-[#137333]" : "bg-[#FCE8E6] text-[#C5221F]"
                        }`}
                      >
                        {benchmarkMove >= 0 ? "+" : ""}
                        {benchmarkMove.toFixed(2)}% forecast
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setLiveStreaming((v) => !v)}
                      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-semibold ${
                        liveStreaming
                          ? "border-[#137333]/30 bg-[#E6F4EA] text-[#137333]"
                          : "border-[#DADCE0] bg-[#F8F9FA] text-[#5F6368]"
                      }`}
                    >
                      <span className={`h-2 w-2 rounded-full ${liveStreaming ? "animate-pulse bg-[#137333]" : "bg-[#80868B]"}`} />
                      {liveStreaming ? "LIVE (1s)" : "PAUSED"}
                    </button>
                    <span className="inline-flex items-center gap-1 rounded-full bg-[#E8F0FE] px-3 py-1 text-[11px] font-semibold text-[#1967D2]">
                      <ShieldCheck className="h-3.5 w-3.5" />
                      {result.mode}
                    </span>
                  </div>
                </div>

                {/* Timeframe Selector */}
                <div className="mt-4 flex items-center justify-between border-b border-[#F1F3F4] pb-2">
                  <div className="flex gap-1.5">
                    {(["1W", "1M", "3M"] as ChartRange[]).map((r) => (
                      <button
                        key={r}
                        type="button"
                        onClick={() => setChartRange(r)}
                        className={`rounded-md px-2.5 py-1 text-xs font-semibold ${
                          chartRange === r ? "bg-[#E8F0FE] text-[#1967D2]" : "text-[#5F6368] hover:bg-[#F1F3F4]"
                        }`}
                      >
                        {r}
                      </button>
                    ))}
                  </div>
                  <span className="text-[11px] text-[#5F6368]">
                    {liveTimestamp ? `Tick: ${new Date(liveTimestamp).toLocaleTimeString()}` : ""}
                  </span>
                </div>

                <div className="mt-3">
                  <PriceSparkChart series={slicedChart} isPositive={benchmarkMove >= 0} />
                </div>
              </section>

              {/* Clear Stock-by-Stock UP vs DOWN Cards */}
              <section className="grid gap-4 md:grid-cols-2">
                <div className="rounded-2xl border border-[#137333]/25 bg-white p-4">
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#137333]">
                      <ArrowUpRight className="h-4 w-4" />
                      Uppar Jaane Wale (UP)
                    </span>
                    <span className="rounded-full bg-[#E6F4EA] px-2.5 py-0.5 text-[11px] font-semibold text-[#137333]">
                      {result.up_stocks.length}
                    </span>
                  </div>
                  <div className="mt-3 space-y-2">
                    {result.up_stocks.map((s) => (
                      <div key={s.symbol} className="rounded-xl border border-[#F1F3F4] bg-[#F8F9FA] px-3 py-2">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-semibold text-[#202124]">{s.symbol}</span>
                          <span className="font-semibold text-[#137333]">
                            {s.expected_move_pct >= 0 ? "+" : ""}
                            {s.expected_move_pct.toFixed(2)}% ({(s.probability_up * 100).toFixed(0)}%)
                          </span>
                        </div>
                        <p className="mt-0.5 text-[11px] text-[#5F6368]">
                          {s.currency} {s.current_price.toLocaleString()} → <strong>{s.predicted_next_close.toLocaleString()}</strong> · {s.reason}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="rounded-2xl border border-[#C5221F]/25 bg-white p-4">
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#C5221F]">
                      <ArrowDownRight className="h-4 w-4" />
                      Niche Jaane Wale (DOWN)
                    </span>
                    <span className="rounded-full bg-[#FCE8E6] px-2.5 py-0.5 text-[11px] font-semibold text-[#C5221F]">
                      {result.down_stocks.length}
                    </span>
                  </div>
                  <div className="mt-3 space-y-2">
                    {result.down_stocks.map((s) => (
                      <div key={s.symbol} className="rounded-xl border border-[#F1F3F4] bg-[#F8F9FA] px-3 py-2">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-semibold text-[#202124]">{s.symbol}</span>
                          <span className="font-semibold text-[#C5221F]">
                            {s.expected_move_pct.toFixed(2)}% ({((1 - s.probability_up) * 100).toFixed(0)}% Down)
                          </span>
                        </div>
                        <p className="mt-0.5 text-[11px] text-[#5F6368]">
                          {s.currency} {s.current_price.toLocaleString()} → <strong>{s.predicted_next_close.toLocaleString()}</strong> · {s.reason}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              </section>
            </div>

            {/* RIGHT 1/3: Google Finance-Style Key Stats, Final Decision & Performance Intelligence */}
            <div className="space-y-5">
              <section className="rounded-2xl border border-[#DADCE0] bg-white p-5">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-[#202124]">Final Decision Intelligence</h2>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                      result.decision.recommendation === "BUY_PAPER"
                        ? "bg-[#E6F4EA] text-[#137333]"
                        : result.decision.recommendation === "SELL_PAPER"
                          ? "bg-[#FCE8E6] text-[#C5221F]"
                          : "bg-[#F1F3F4] text-[#5F6368]"
                    }`}
                  >
                    {result.decision.recommendation}
                  </span>
                </div>
                <dl className="mt-3 divide-y divide-[#F1F3F4] text-xs">
                  <div className="flex justify-between py-2">
                    <dt className="text-[#5F6368]">Calibrated Prob Up</dt>
                    <dd className="font-semibold text-[#202124]">{(result.decision.probability_up * 100).toFixed(1)}% ({result.decision.confidence_calibration})</dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-[#5F6368]">Entry Zone</dt>
                    <dd className="font-semibold text-[#202124]">{result.decision.entry_zone.low} – {result.decision.entry_zone.high}</dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-[#5F6368]">Stop-Loss / Target</dt>
                    <dd className="font-semibold text-[#202124]">{result.decision.stop_loss} / {result.decision.target}</dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-[#5F6368]">Expected R:R</dt>
                    <dd className="font-semibold text-[#202124]">1 : {result.decision.expected_risk_reward}</dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-[#5F6368]">GARCH(1,1) / HMM</dt>
                    <dd className="font-semibold text-[#202124]">{result.decision.garch_volatility.vol_regime} · {result.decision.hmm_regime.current_regime}</dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-[#5F6368]">Market Breadth</dt>
                    <dd className="font-semibold text-[#202124]">{result.market_structure.advances}A / {result.market_structure.declines}D ({result.market_structure.conviction_score}/100)</dd>
                  </div>
                </dl>
              </section>

              <section className="rounded-2xl border border-[#DADCE0] bg-white p-5">
                <div className="flex items-center gap-2 text-sm font-semibold text-[#202124]">
                  <Activity className="h-4 w-4 text-[#1A73E8]" />
                  Performance Intelligence
                </div>
                <dl className="mt-3 divide-y divide-[#F1F3F4] text-xs">
                  <div className="flex justify-between py-1.5">
                    <dt className="text-[#5F6368]">OOS Accuracy</dt>
                    <dd className="font-semibold text-[#202124]">{(result.performance_intelligence.accuracy * 100).toFixed(1)}%</dd>
                  </div>
                  <div className="flex justify-between py-1.5">
                    <dt className="text-[#5F6368]">Log Loss / Brier</dt>
                    <dd className="font-semibold text-[#202124]">{result.performance_intelligence.log_loss} / {result.performance_intelligence.brier_score}</dd>
                  </div>
                  <div className="flex justify-between py-1.5">
                    <dt className="text-[#5F6368]">Calibration ECE</dt>
                    <dd className="font-semibold text-[#202124]">{result.performance_intelligence.calibration_ece}</dd>
                  </div>
                  <div className="flex justify-between py-1.5">
                    <dt className="text-[#5F6368]">Strategies (Acc / Rej)</dt>
                    <dd className="font-semibold text-[#202124]">{result.performance_intelligence.accepted_strategies} / {result.performance_intelligence.rejected_strategies}</dd>
                  </div>
                </dl>
              </section>

              <section className="rounded-2xl border border-[#DADCE0] bg-white p-5">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-[#5F6368]">
                  7-Agent Orchestrator Trace
                </h3>
                <ul className="mt-2.5 space-y-1.5">
                  {result.agent_traces.map((t) => (
                    <li key={t.agent} className="flex items-center justify-between text-xs">
                      <span className="text-[#202124]">{t.agent}</span>
                      <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#137333]">
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        {t.status}
                      </span>
                    </li>
                  ))}
                </ul>
              </section>
            </div>
          </div>
        )}

        {/* Global Stock Search + Autonomous AI Opportunity Scanner */}
        <section className="rounded-2xl border border-[#DADCE0] bg-white p-5 shadow-sm">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <h2 className="flex items-center gap-2 text-base font-semibold text-[#202124]">
                <Radar className="h-4 w-4 text-[#1A73E8]" />
                Global Stock Search &amp; AI Opportunity Scanner
              </h2>
              <p className="text-xs text-[#5F6368]">
                Search any global stock (Apple, NVIDIA, Reliance, TCS, SAP, Toyota) or scan risk-adjusted opportunities across exchanges.
              </p>
            </div>

            <form onSubmit={handleGlobalSearch} className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-[#5F6368]" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search NVDA, Apple, Reliance, ISIN..."
                  className="w-60 rounded-xl border border-[#DADCE0] bg-[#F8F9FA] py-1.5 pl-8 pr-3 text-xs text-[#202124] focus:border-[#1A73E8] focus:bg-white focus:outline-none"
                />
              </div>
              <select
                value={horizon}
                onChange={(e) => setHorizon(e.target.value)}
                className="rounded-xl border border-[#DADCE0] bg-[#F8F9FA] px-2.5 py-1.5 text-xs font-medium text-[#202124]"
              >
                {["15m", "1h", "1d", "1w", "1m", "3m", "6m", "1y"].map((h) => (
                  <option key={h} value={h}>
                    Horizon: {h}
                  </option>
                ))}
              </select>
              <button
                type="submit"
                disabled={globalBusy}
                className="rounded-xl bg-[#202124] px-4 py-1.5 text-xs font-semibold text-white hover:bg-[#3C4043] disabled:opacity-60"
              >
                {globalBusy ? "Scanning..." : "Search Stock"}
              </button>
            </form>
          </div>

          {/* Scanner Filter Pills */}
          <div className="mt-3 flex flex-wrap gap-2">
            {[
              { id: "ALL", label: "All Markets" },
              { id: "BULLISH", label: "Bullish Stocks" },
              { id: "BEARISH", label: "Bearish Stocks" },
              { id: "HIGH_MOMENTUM", label: "High Momentum" },
              { id: "BREAKOUT", label: "Potential Breakouts" },
              { id: "REVERSAL", label: "Reversals" },
              { id: "VOLATILITY_EXPANSION", label: "Volatility Expansion" },
              { id: "LOW_RISK", label: "Low Risk Setups" },
            ].map((f) => (
              <button
                key={f.id}
                type="button"
                onClick={() => handleGlobalScan(f.id)}
                className={`rounded-full px-3 py-1 text-[11px] font-semibold transition ${
                  scannerFilter === f.id
                    ? "bg-[#E8F0FE] text-[#1967D2]"
                    : "border border-[#DADCE0] bg-[#F8F9FA] text-[#5F6368] hover:text-[#202124]"
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>

          {globalOpps.length > 0 && (
            <div className="mt-4 grid gap-4 lg:grid-cols-3">
              <div className="space-y-2 lg:col-span-2">
                {globalOpps.slice(0, 6).map((item) => (
                  <button
                    key={item.security_id}
                    type="button"
                    onClick={() => setSelectedSecurity(item)}
                    className={`flex w-full items-center justify-between rounded-xl border px-3.5 py-2.5 text-left transition ${
                      selectedSecurity?.security_id === item.security_id
                        ? "border-[#1A73E8] bg-[#E8F0FE]/40"
                        : "border-[#F1F3F4] bg-[#F8F9FA] hover:border-[#DADCE0]"
                    }`}
                  >
                    <div>
                      <p className="text-xs font-semibold text-[#202124]">
                        {item.company_name} <span className="text-[#5F6368]">({item.symbol} · {item.exchange})</span>
                      </p>
                      <p className="text-[11px] text-[#5F6368]">
                        {item.country} · {item.sector} · {item.data_availability}
                      </p>
                    </div>
                    <div className="text-right">
                      <span
                        className={`inline-block rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                          item.market_view === "Bullish"
                            ? "bg-[#E6F4EA] text-[#137333]"
                            : item.market_view === "Bearish"
                              ? "bg-[#FCE8E6] text-[#C5221F]"
                              : "bg-[#F1F3F4] text-[#5F6368]"
                        }`}
                      >
                        {item.market_view} · {(Math.max(item.bullish_probability, item.bearish_probability) * 100).toFixed(0)}%
                      </span>
                      <p className="mt-0.5 text-[11px] text-[#5F6368]">
                        {item.currency} {item.current_price.toLocaleString()} · Risk: {item.risk_level}
                      </p>
                    </div>
                  </button>
                ))}
              </div>

              {/* Selected Stock AI Research Report */}
              {selectedSecurity && (
                <div className="rounded-xl border border-[#DADCE0] bg-[#F8F9FA] p-4 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-[#202124]">
                      {selectedSecurity.symbol} — AI Research Report
                    </span>
                    <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-semibold text-[#1967D2]">
                      {selectedSecurity.recommendation}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-[#5F6368]">
                    {selectedSecurity.company_name} ({selectedSecurity.exchange} · {selectedSecurity.prediction_horizon})
                  </p>
                  <div className="mt-2.5 grid grid-cols-3 gap-1.5 text-center">
                    <div className="rounded-lg bg-[#E6F4EA] p-1.5 text-[#137333]">
                      <p className="text-[10px]">Bullish</p>
                      <p className="font-semibold">{(selectedSecurity.bullish_probability * 100).toFixed(0)}%</p>
                    </div>
                    <div className="rounded-lg bg-[#FCE8E6] p-1.5 text-[#C5221F]">
                      <p className="text-[10px]">Bearish</p>
                      <p className="font-semibold">{(selectedSecurity.bearish_probability * 100).toFixed(0)}%</p>
                    </div>
                    <div className="rounded-lg bg-white p-1.5 text-[#5F6368]">
                      <p className="text-[10px]">Neutral</p>
                      <p className="font-semibold">{(selectedSecurity.neutral_probability * 100).toFixed(0)}%</p>
                    </div>
                  </div>
                  <dl className="mt-2.5 space-y-1 text-[11px]">
                    <div className="flex justify-between">
                      <dt className="text-[#5F6368]">Entry Zone</dt>
                      <dd className="font-semibold">{selectedSecurity.trading_plan.entry_zone.low} – {selectedSecurity.trading_plan.entry_zone.high}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-[#5F6368]">Stop Loss</dt>
                      <dd className="font-semibold text-[#C5221F]">{selectedSecurity.trading_plan.stop_loss}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-[#5F6368]">Target 1 / Target 2</dt>
                      <dd className="font-semibold text-[#137333]">{selectedSecurity.trading_plan.target_1} / {selectedSecurity.trading_plan.target_2}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-[#5F6368]">Risk / Reward</dt>
                      <dd className="font-semibold">1 : {selectedSecurity.trading_plan.risk_reward}</dd>
                    </div>
                  </dl>
                  <ul className="mt-2.5 space-y-1 text-[11px] text-[#3C4043]">
                    {selectedSecurity.ai_explanation.map((line, i) => (
                      <li key={i}>• {line}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </section>

        {/* Data Coverage Transparency (Honest Exchange Freshness & Health) */}
        {exchanges.length > 0 && (
          <section className="rounded-2xl border border-[#DADCE0] bg-white p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-[#202124]">
              Global Exchange Data Coverage Transparency
            </h2>
            <p className="text-xs text-[#5F6368]">
              Honest per-exchange coverage level, active securities count, data freshness, and feed health.
            </p>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#F1F3F4] text-[11px] text-[#5F6368]">
                    <th className="py-2 pr-3">Exchange</th>
                    <th className="py-2 pr-3">Country</th>
                    <th className="py-2 pr-3">Coverage</th>
                    <th className="py-2 pr-3">Active / Reg</th>
                    <th className="py-2 pr-3">Freshness</th>
                    <th className="py-2">Feed Health</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1F3F4]">
                  {exchanges.slice(0, 12).map((ex) => (
                    <tr key={ex.code}>
                      <td className="py-1.5 pr-3 font-semibold text-[#202124]">{ex.code}</td>
                      <td className="py-1.5 pr-3 text-[#5F6368]">{ex.country}</td>
                      <td className="py-1.5 pr-3 text-[#5F6368]">{ex.coverage_level}</td>
                      <td className="py-1.5 pr-3 tabular-nums text-[#202124]">{ex.active_securities} / {ex.registered_securities}</td>
                      <td className="py-1.5 pr-3 text-[#5F6368]">{ex.data_freshness}</td>
                      <td className="py-1.5">
                        <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${ex.integration_health === "CONNECTED" ? "bg-[#E6F4EA] text-[#137333]" : "bg-[#F1F3F4] text-[#5F6368]"}`}>
                          {ex.integration_health}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}
      </div>
    </AppShell>
  );
}
