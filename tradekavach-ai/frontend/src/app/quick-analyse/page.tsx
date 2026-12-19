"use client";

import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2, Shield, Sparkles } from "lucide-react";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000/api/v1";

interface InstrumentItem {
  symbol: string;
  name: string;
  market: string;
  timeframe: string;
  data_available: boolean;
  data_source_type: string;
}

interface IntelligenceResult {
  symbol: string;
  name: string;
  market: string;
  market_outlook: string;
  bullish_probability: number | null;
  bearish_probability: number | null;
  probability_status: string;
  expected_movement_range: { low: number; high: number; approx_pct: number };
  volatility: string;
  risk_level: string;
  market_trend: string;
  market_regime: string;
  prediction_horizon: string;
  supporting_factors: string[];
  risk_factors: string[];
  model_validation_status: string;
  data_source_type: string;
  data_freshness: string;
  data_quality: string;
  data_timestamp: string;
  note: string;
}

export default function QuickAnalysePage() {
  const [instruments, setInstruments] = useState<InstrumentItem[]>([]);
  const [market, setMarket] = useState<string>("ALL");
  const [symbol, setSymbol] = useState<string>("NIFTY50");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<IntelligenceResult | null>(null);

  useEffect(() => {
    fetch(`${API_BASE}/intelligence/instruments`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((data) => {
        const list: InstrumentItem[] = data.instruments || [];
        setInstruments(list);
        if (list.length > 0) setSymbol(list[0].symbol);
      })
      .catch(() => setError("Unable to reach the TradeKavach engine API right now."));
  }, []);

  const markets = useMemo(() => {
    const uniq = Array.from(new Set(instruments.map((i) => i.market)));
    return ["ALL", ...uniq];
  }, [instruments]);

  const filtered = useMemo(
    () => (market === "ALL" ? instruments : instruments.filter((i) => i.market === market)),
    [instruments, market]
  );

  async function runAnalyse() {
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const res = await fetch(`${API_BASE}/intelligence/analyse`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ symbol }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Analysis failed.");
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Analysis failed.");
    } finally {
      setLoading(false);
    }
  }

  const outlookColor =
    result?.market_outlook === "BULLISH"
      ? "text-emerald-700 bg-emerald-50 border-emerald-200"
      : result?.market_outlook === "BEARISH"
      ? "text-rose-700 bg-rose-50 border-rose-200"
      : "text-slate-700 bg-slate-50 border-slate-200";

  return (
    <main className="min-h-screen bg-slate-50 px-4 py-10">
      <div className="mx-auto max-w-2xl space-y-6">
        <header className="space-y-1 text-center">
          <div className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-600">
            <Shield className="h-3.5 w-3.5 text-emerald-600" />
            Analysis-Only Mode · No Live Orders
          </div>
          <h1 className="text-3xl font-semibold tracking-tight text-slate-900">TradeKavach AI</h1>
          <p className="text-sm text-slate-600">Select a market and click Analyse for instant intelligence.</p>
        </header>

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="space-y-1 text-sm">
              <span className="font-medium text-slate-700">Market</span>
              <select
                value={market}
                onChange={(e) => {
                  const next = e.target.value;
                  setMarket(next);
                  const first = next === "ALL" ? instruments[0] : instruments.find((i) => i.market === next);
                  if (first) setSymbol(first.symbol);
                }}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
              >
                {markets.map((m) => (
                  <option key={m} value={m}>
                    {m === "ALL" ? "All Markets" : m}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1 text-sm">
              <span className="font-medium text-slate-700">Instrument</span>
              <select
                value={symbol}
                onChange={(e) => setSymbol(e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
              >
                {filtered.map((item) => (
                  <option key={item.symbol} value={item.symbol}>
                    {item.name} ({item.symbol})
                  </option>
                ))}
              </select>
            </label>
          </div>

          <button
            onClick={runAnalyse}
            disabled={loading || !symbol}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-3 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:opacity-50"
          >
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
            {loading ? "Analysing..." : "ANALYSE"}
          </button>

          {error && (
            <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}
        </section>

        {result && (
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-xl font-semibold text-slate-900">{result.name}</h2>
                <p className="text-xs text-slate-500">
                  {result.market} · Horizon: {result.prediction_horizon}
                </p>
              </div>
              <span className={`rounded-full border px-3 py-1 text-sm font-semibold ${outlookColor}`}>
                {result.market_outlook}
              </span>
            </div>

            {result.data_source_type !== "REAL_MARKET" && (
              <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>
                  <strong>Research Data Notice:</strong> Live market data is not connected. Showing results from local{" "}
                  <strong>{result.data_source_type}</strong> data ({result.model_validation_status}).
                </span>
              </div>
            )}

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 text-sm">
              <div className="rounded-xl bg-slate-50 p-3">
                <div className="text-xs text-slate-500">Risk Level</div>
                <div className="font-semibold text-slate-900">{result.risk_level}</div>
              </div>
              <div className="rounded-xl bg-slate-50 p-3">
                <div className="text-xs text-slate-500">Trend</div>
                <div className="font-semibold text-slate-900">{result.market_trend}</div>
              </div>
              <div className="rounded-xl bg-slate-50 p-3">
                <div className="text-xs text-slate-500">Volatility</div>
                <div className="font-semibold text-slate-900">{result.volatility}</div>
              </div>
              <div className="rounded-xl bg-slate-50 p-3">
                <div className="text-xs text-slate-500">Est. Range</div>
                <div className="font-semibold text-slate-900">±{result.expected_movement_range.approx_pct}%</div>
              </div>
            </div>

            <div className="rounded-xl border border-slate-100 bg-slate-50 p-3 text-xs text-slate-700 space-y-1">
              <div className="font-medium text-slate-800">Directional Probabilities</div>
              <div>{result.probability_status}</div>
              {result.bullish_probability !== null && result.bearish_probability !== null && (
                <div>
                  Bullish: {(result.bullish_probability * 100).toFixed(1)}% · Bearish:{" "}
                  {(result.bearish_probability * 100).toFixed(1)}%
                </div>
              )}
            </div>

            <div className="grid gap-4 sm:grid-cols-2 text-sm">
              <div className="space-y-2">
                <div className="font-medium text-slate-800">Supporting Factors</div>
                <ul className="space-y-1 text-slate-600">
                  {result.supporting_factors.map((f, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                      <span>{f}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div className="space-y-2">
                <div className="font-medium text-slate-800">Risk Factors</div>
                <ul className="space-y-1 text-slate-600">
                  {result.risk_factors.map((f, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                      <span>{f}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>

            <footer className="border-t border-slate-100 pt-3 text-xs text-slate-500 space-y-1">
              <div>
                Data Quality: <strong>{result.data_quality}</strong> · Freshness:{" "}
                <strong>{result.data_freshness}</strong> · Timestamp: {result.data_timestamp}
              </div>
              <div>{result.note}</div>
            </footer>
          </section>
        )}
      </div>
    </main>
  );
}
