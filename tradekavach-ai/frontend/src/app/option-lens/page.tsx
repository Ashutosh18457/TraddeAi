"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AppShell } from "@/components/layout/AppShell";
import { PayoffChart } from "@/components/charts/PayoffChart";
import { api, getStoredToken, setStoredToken } from "@/lib/api";
import {
  GreeksResponse,
  OptionHealthResponse,
  OptionHistoryItem,
  PayoffResponse,
  UserProfile,
} from "@/lib/types";

const GREEK_EXPLANATIONS: Record<string, string> = {
  Delta: "Estimated option price change per ₹1 move in underlying spot (theoretical).",
  Gamma: "Rate of change of Delta per ₹1 move in underlying spot.",
  "Theta / Day": "Estimated theoretical time-value decay per calendar day, holding spot & IV constant.",
  "Vega (1% IV)": "Estimated option price change per 1% absolute change in implied volatility.",
  "Rho (1% Rate)": "Estimated option price change per 1% change in risk-free interest rate.",
};

export default function OptionLensPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [health, setHealth] = useState<OptionHealthResponse | null>(null);
  const [history, setHistory] = useState<OptionHistoryItem[]>([]);
  const [activeSection, setActiveSection] = useState<
    "greeks" | "theta" | "iv" | "payoff" | "strategies" | "scenario" | "history"
  >("greeks");

  const [symbol, setSymbol] = useState("NIFTY");
  const [spot, setSpot] = useState("24500");
  const [strike, setStrike] = useState("24500");
  const [optionType, setOptionType] = useState("CALL");
  const [dte, setDte] = useState("10");
  const [volPct, setVolPct] = useState("18");
  const [ratePct, setRatePct] = useState("7");
  const [divPct, setDivPct] = useState("0");

  const [greeksRes, setGreeksRes] = useState<GreeksResponse | null>(null);
  const [thetaRes, setThetaRes] = useState<Awaited<ReturnType<typeof api.calcThetaDecay>> | null>(null);
  const [marketPrice, setMarketPrice] = useState("225");
  const [saveIvSnap, setSaveIvSnap] = useState(false);
  const [ivRes, setIvRes] = useState<Awaited<ReturnType<typeof api.calcImpliedVol>> | null>(null);

  const [legs, setLegs] = useState([
    { option_type: "CALL", side: "BUY", strike: 24500, premium: 150, quantity: 75 },
  ]);
  const [payoffRes, setPayoffRes] = useState<PayoffResponse | null>(null);

  const [strategyCatalog, setStrategyCatalog] = useState<
    Array<{ code: string; name: string; outlook: string; risk_explanation: string }>
  >([]);
  const [strategyCode, setStrategyCode] = useState("BULL_CALL_SPREAD");
  const [stepWidth, setStepWidth] = useState("100");
  const [stratQty, setStratQty] = useState("75");
  const [stratRes, setStratRes] = useState<Awaited<ReturnType<typeof api.simulateStrategy>> | null>(null);

  const [customSpotShift, setCustomSpotShift] = useState("3");
  const [customIvShift, setCustomIvShift] = useState("-2");
  const [customDaysElapsed, setCustomDaysElapsed] = useState("2");
  const [scenarioRes, setScenarioRes] = useState<Awaited<ReturnType<typeof api.runScenario>> | null>(null);

  const [error, setError] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

  const loadBootstrap = useCallback(async () => {
    try {
      const [profile, h, catalog, hist] = await Promise.all([
        api.me(),
        api.getOptionsHealth(),
        api.listStrategies(),
        api.listOptionsHistory(),
      ]);
      setUser(profile);
      setHealth(h);
      setStrategyCatalog(catalog.strategies);
      setHistory(hist);
    } catch (err) {
      const m = err instanceof Error ? err.message : "Failed to initialize OptionLens.";
      if (
        m.toLowerCase().includes("token") ||
        m.toLowerCase().includes("authentication")
      ) {
        setStoredToken(null);
        router.push("/login");
        return;
      }
      setError(m);
    }
  }, [router]);

  useEffect(() => {
    if (!getStoredToken()) {
      router.push("/login");
      return;
    }
    loadBootstrap();
  }, [loadBootstrap, router]);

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

  async function runGreeks() {
    setError(null);
    try {
      const res = await api.calcGreeks({
        underlying_symbol: symbol,
        spot: Number(spot),
        strike: Number(strike),
        option_type: optionType,
        volatility: Number(volPct) / 100,
        risk_free_rate: Number(ratePct) / 100,
        dividend_yield: Number(divPct) / 100,
        days_to_expiry: Number(dte),
      });
      setGreeksRes(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Greeks calculation error.");
    }
  }

  async function runTheta() {
    setError(null);
    try {
      const res = await api.calcThetaDecay({
        underlying_symbol: symbol,
        spot: Number(spot),
        strike: Number(strike),
        option_type: optionType,
        days_to_expiry: Number(dte),
        volatility: Number(volPct) / 100,
        risk_free_rate: Number(ratePct) / 100,
      });
      setThetaRes(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Theta decay calculation error.");
    }
  }

  async function runIV() {
    setError(null);
    try {
      const res = await api.calcImpliedVol({
        underlying_symbol: symbol,
        market_price: Number(marketPrice),
        spot: Number(spot),
        strike: Number(strike),
        option_type: optionType,
        days_to_expiry: Number(dte),
        risk_free_rate: Number(ratePct) / 100,
        save_snapshot: saveIvSnap,
      });
      setIvRes(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "IV calculation error.");
    }
  }

  async function runPayoff() {
    setError(null);
    try {
      const res = await api.calcPayoff({
        underlying_symbol: symbol,
        current_spot: Number(spot),
        days_to_expiry: Number(dte),
        volatility: Number(volPct) / 100,
        legs,
      });
      setPayoffRes(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Payoff simulation error.");
    }
  }

  async function runStrategy() {
    setError(null);
    try {
      const res = await api.simulateStrategy({
        underlying_symbol: symbol,
        strategy_code: strategyCode,
        spot: Number(spot),
        step_width: Number(stepWidth),
        quantity: Number(stratQty),
        days_to_expiry: Number(dte),
        volatility: Number(volPct) / 100,
      });
      setStratRes(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Strategy simulation error.");
    }
  }

  async function runScenario() {
    setError(null);
    try {
      const res = await api.runScenario({
        underlying_symbol: symbol,
        spot: Number(spot),
        strike: Number(strike),
        option_type: optionType,
        days_to_expiry: Number(dte),
        volatility: Number(volPct) / 100,
        risk_free_rate: Number(ratePct) / 100,
        custom_spot_shift_pct: Number(customSpotShift),
        custom_iv_shift_pct: Number(customIvShift),
        custom_days_elapsed: Number(customDaysElapsed),
      });
      setScenarioRes(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Scenario simulation error.");
    }
  }

  async function saveToHistory(
    category: string,
    title: string,
    outputs: Record<string, unknown>
  ) {
    try {
      await api.saveOptionsHistory({
        category,
        title,
        inputs: { symbol, spot, strike, optionType, dte, volPct, ratePct },
        outputs,
        data_source: "MANUAL_INPUT",
      });
      setInfoMsg("Saved analysis snapshot to your OptionLens history.");
      const updated = await api.listOptionsHistory();
      setHistory(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to save history.");
    }
  }

  return (
    <AppShell
      title="OptionLens AI — Quantitative Options Analytics"
      subtitle="European Black-Scholes-Merton analytics & exact Decimal payoff simulator. No live prices fabricated."
      userEmail={user?.email}
      onLogout={handleLogout}
      actions={
        <div className="flex flex-wrap gap-2 text-[11px]">
          <span className="rounded-full border border-tk-positive/25 bg-tk-positive-soft px-3 py-1 font-semibold text-tk-positive">
            MANUAL INPUT READY
          </span>
          <span className="rounded-full border border-tk-border bg-tk-surface px-3 py-1 font-medium text-tk-muted">
            Live Feed:{" "}
            {health?.live_feed_configured ? "Configured" : "Offline (Manual Mode)"}
          </span>
        </div>
      }
    >
      {/* Shared Contract Parameters */}
      <section className="tk-card p-5">
        <div className="grid gap-3 text-xs sm:grid-cols-4 lg:grid-cols-8">
          <label className="text-tk-muted">
            Symbol
            <input value={symbol} onChange={(e) => setSymbol(e.target.value)} className="tk-input mt-1 py-1.5 text-xs" />
          </label>
          <label className="text-tk-muted">
            Spot (₹)
            <input type="number" value={spot} onChange={(e) => setSpot(e.target.value)} className="tk-input mt-1 py-1.5 text-xs" />
          </label>
          <label className="text-tk-muted">
            Strike (₹)
            <input type="number" value={strike} onChange={(e) => setStrike(e.target.value)} className="tk-input mt-1 py-1.5 text-xs" />
          </label>
          <label className="text-tk-muted">
            Option Type
            <select value={optionType} onChange={(e) => setOptionType(e.target.value)} className="tk-input mt-1 py-1.5 text-xs">
              <option value="CALL">CALL</option>
              <option value="PUT">PUT</option>
            </select>
          </label>
          <label className="text-tk-muted">
            Days to Expiry
            <input type="number" step="0.5" min="0" value={dte} onChange={(e) => setDte(e.target.value)} className="tk-input mt-1 py-1.5 text-xs" />
          </label>
          <label className="text-tk-muted">
            IV (%)
            <input type="number" step="0.5" value={volPct} onChange={(e) => setVolPct(e.target.value)} className="tk-input mt-1 py-1.5 text-xs" />
          </label>
          <label className="text-tk-muted">
            Risk-Free (%)
            <input type="number" step="0.25" value={ratePct} onChange={(e) => setRatePct(e.target.value)} className="tk-input mt-1 py-1.5 text-xs" />
          </label>
          <label className="text-tk-muted">
            Div Yield (%)
            <input type="number" step="0.1" value={divPct} onChange={(e) => setDivPct(e.target.value)} className="tk-input mt-1 py-1.5 text-xs" />
          </label>
        </div>
      </section>

      {error && (
        <div className="rounded-xl border border-tk-negative/25 bg-tk-negative-soft px-4 py-2.5 text-xs text-tk-negative">
          {error}
        </div>
      )}
      {infoMsg && (
        <div className="rounded-xl border border-tk-positive/25 bg-tk-positive-soft px-4 py-2.5 text-xs text-tk-positive">
          {infoMsg}
        </div>
      )}

      {/* Navigation Tabs */}
      <nav className="flex flex-wrap gap-2 text-xs font-medium">
        {[
          ["greeks", "Greeks Calculator"],
          ["theta", "Theta Decay"],
          ["iv", "Implied Volatility"],
          ["payoff", "Payoff Simulator"],
          ["strategies", "Strategy Builder"],
          ["scenario", "What-If Analysis"],
          ["history", `History (${history.length})`],
        ].map(([key, label]) => (
          <button
            key={key}
            onClick={() => setActiveSection(key as typeof activeSection)}
            className={`rounded-xl border px-3.5 py-2 transition ${
              activeSection === key
                ? "border-tk-accent bg-tk-accent text-white shadow-sm"
                : "border-tk-border bg-tk-bg text-tk-muted hover:text-tk-text"
            }`}
          >
            {label}
          </button>
        ))}
      </nav>

      {activeSection === "greeks" && (
        <section className="tk-card space-y-4 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-tk-text">
              Theoretical European Greeks (Black-Scholes-Merton)
            </h2>
            <div className="flex gap-2">
              <button onClick={runGreeks} className="tk-btn-primary">
                Calculate Greeks
              </button>
              {greeksRes && (
                <button
                  onClick={() =>
                    saveToHistory(
                      "GREEKS",
                      `${symbol} ${strike} ${optionType}`,
                      greeksRes as unknown as Record<string, unknown>
                    )
                  }
                  className="tk-btn-secondary"
                >
                  Save Snapshot
                </button>
              )}
            </div>
          </div>

          {greeksRes ? (
            <div className="space-y-4">
              <div className="grid gap-3 text-xs sm:grid-cols-3 lg:grid-cols-6">
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Theoretical Value</span>
                  <p className="mt-1 text-lg font-semibold tabular-nums text-tk-positive">
                    ₹{greeksRes.theoretical_price}
                  </p>
                  <span className="text-[10px] text-tk-muted">{greeksRes.data_label}</span>
                </div>
                {[
                  ["Delta", greeksRes.greeks.delta],
                  ["Gamma", greeksRes.greeks.gamma],
                  ["Theta / Day", greeksRes.greeks.theta_per_day],
                  ["Vega (1% IV)", greeksRes.greeks.vega_per_1pct],
                  ["Rho (1% Rate)", greeksRes.greeks.rho_per_1pct],
                ].map(([lbl, val]) => (
                  <div key={String(lbl)} className="rounded-xl border border-tk-border bg-tk-surface p-3">
                    <span className="text-tk-muted">{lbl}</span>
                    <p className="mt-1 text-lg font-semibold tabular-nums text-tk-text">{val}</p>
                    <span className="text-[10px] text-tk-muted">{GREEK_EXPLANATIONS[String(lbl)]}</span>
                  </div>
                ))}
              </div>
              <div className="rounded-xl border border-tk-border bg-tk-surface p-3 text-[11px] text-tk-muted">
                <strong className="text-tk-text">Model Assumptions:</strong>{" "}
                {greeksRes.assumptions.join(" • ")}
              </div>
            </div>
          ) : (
            <p className="text-xs text-tk-muted">
              Enter manual contract inputs above and click Calculate Greeks.
            </p>
          )}
        </section>
      )}

      {activeSection === "theta" && (
        <section className="tk-card space-y-4 p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-tk-text">Theta Time-Decay Analyzer</h2>
            <button onClick={runTheta} className="tk-btn-primary">
              Analyze Theta Decay
            </button>
          </div>
          {thetaRes ? (
            <div className="space-y-4 text-xs">
              <div className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Theoretical Option Price</span>
                  <p className="mt-1 text-lg font-semibold tabular-nums text-tk-text">₹{thetaRes.current_price}</p>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Extrinsic Time Value</span>
                  <p className="mt-1 text-lg font-semibold tabular-nums text-tk-positive">₹{thetaRes.current_time_value}</p>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Current Theta / Day</span>
                  <p className="mt-1 text-lg font-semibold tabular-nums text-tk-warning">₹{thetaRes.current_theta_per_day}</p>
                </div>
              </div>
              <div className="grid gap-4 lg:grid-cols-2">
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <h3 className="mb-2 font-semibold text-tk-text">Expiry-Day Sensitivity</h3>
                  {thetaRes.expiry_day_sensitivity.map((s) => (
                    <div key={s.label} className="flex justify-between border-b border-tk-border py-1.5 text-tk-muted">
                      <span className="text-tk-text">{s.label}</span>
                      <span className="tabular-nums">Value: ₹{s.theoretical_price} (Time: ₹{s.time_value})</span>
                    </div>
                  ))}
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <h3 className="mb-2 font-semibold text-tk-text">Comparison Across Expiries</h3>
                  {thetaRes.expiry_comparison.map((c) => (
                    <div key={c.days_to_expiry} className="flex justify-between border-b border-tk-border py-1.5 text-tk-muted">
                      <span className="text-tk-text">{c.days_to_expiry} DTE</span>
                      <span className="tabular-nums">Price: ₹{c.theoretical_price} | Theta/d: ₹{c.theta_per_day}</span>
                    </div>
                  ))}
                </div>
              </div>
              <p className="text-[11px] text-tk-muted">{thetaRes.disclosure}</p>
            </div>
          ) : (
            <p className="text-xs text-tk-muted">Click Analyze Theta Decay to project theoretical decay schedules.</p>
          )}
        </section>
      )}

      {activeSection === "iv" && (
        <section className="tk-card space-y-4 p-5">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="flex flex-wrap items-end gap-3 text-xs">
              <label className="text-tk-muted">
                Observed Option Price (₹ Manual Input)
                <input type="number" step="0.5" value={marketPrice} onChange={(e) => setMarketPrice(e.target.value)} className="tk-input mt-1 block w-44 py-1.5 text-xs" />
              </label>
              <label className="flex items-center gap-2 pb-1.5 text-tk-text">
                <input type="checkbox" checked={saveIvSnap} onChange={(e) => setSaveIvSnap(e.target.checked)} />
                Save IV Snapshot (for genuine historical rank)
              </label>
            </div>
            <button onClick={runIV} className="tk-btn-primary">
              Solve Implied Volatility
            </button>
          </div>
          {ivRes ? (
            <div className="space-y-3 text-xs">
              <div className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Solved IV (Annualized)</span>
                  <p className="mt-1 text-xl font-semibold tabular-nums text-tk-positive">{ivRes.implied_volatility_pct}%</p>
                  <span className="text-[10px] text-tk-muted">Solver: {ivRes.solver_method}</span>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">IV Rank / Percentile</span>
                  <p className="mt-1 text-base font-semibold text-tk-text">
                    {ivRes.historical_iv_metrics.available
                      ? `${ivRes.historical_iv_metrics.iv_rank}% / ${ivRes.historical_iv_metrics.iv_percentile}%`
                      : "Unavailable (< 5 snapshots)"}
                  </p>
                  <span className="text-[10px] text-tk-muted">{ivRes.historical_iv_metrics.note}</span>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Model Price Re-Check</span>
                  <p className="mt-1 text-base font-semibold tabular-nums text-tk-text">₹{ivRes.model_price_check}</p>
                </div>
              </div>
              <div className="grid gap-2 sm:grid-cols-5">
                {ivRes.iv_scenarios.map((sc) => (
                  <div key={sc.label} className="rounded-xl border border-tk-border bg-tk-surface p-2.5 text-center">
                    <span className="text-tk-muted">{sc.label} ({sc.iv_pct}%)</span>
                    <p className="mt-1 font-semibold tabular-nums text-tk-text">₹{sc.theoretical_price}</p>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <p className="text-xs text-tk-muted">Enter an observed option market price within arbitrage bounds to solve IV.</p>
          )}
        </section>
      )}

      {activeSection === "payoff" && (
        <section className="tk-card space-y-4 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-tk-text">Payoff Simulator (Decimal Engine)</h2>
            <div className="flex gap-2">
              <button
                onClick={() => setLegs([...legs, { option_type: "CALL", side: "SELL", strike: Number(strike) + 200, premium: 60, quantity: 75 }])}
                className="tk-btn-secondary"
              >
                + Add Leg
              </button>
              <button onClick={runPayoff} className="tk-btn-primary">
                Simulate Payoff
              </button>
            </div>
          </div>

          <div className="space-y-2 text-xs">
            {legs.map((leg, i) => (
              <div key={i} className="grid grid-cols-5 gap-2 rounded-xl border border-tk-border bg-tk-surface p-2.5">
                <select value={leg.side} onChange={(e) => { const next = [...legs]; next[i].side = e.target.value; setLegs(next); }} className="tk-input py-1 text-xs">
                  <option value="BUY">BUY</option>
                  <option value="SELL">SELL</option>
                </select>
                <select value={leg.option_type} onChange={(e) => { const next = [...legs]; next[i].option_type = e.target.value; setLegs(next); }} className="tk-input py-1 text-xs">
                  <option value="CALL">CALL</option>
                  <option value="PUT">PUT</option>
                </select>
                <input type="number" value={leg.strike} onChange={(e) => { const next = [...legs]; next[i].strike = Number(e.target.value); setLegs(next); }} placeholder="Strike" className="tk-input py-1 text-xs" />
                <input type="number" value={leg.premium} onChange={(e) => { const next = [...legs]; next[i].premium = Number(e.target.value); setLegs(next); }} placeholder="Premium" className="tk-input py-1 text-xs" />
                <input type="number" value={leg.quantity} onChange={(e) => { const next = [...legs]; next[i].quantity = Number(e.target.value); setLegs(next); }} placeholder="Qty" className="tk-input py-1 text-xs" />
              </div>
            ))}
          </div>

          {payoffRes && (
            <div className="space-y-4">
              <div className="grid gap-3 text-xs sm:grid-cols-4">
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Net Premium ({payoffRes.premium_type})</span>
                  <p className="mt-1 text-base font-semibold tabular-nums text-tk-text">₹{payoffRes.net_premium}</p>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Max Profit</span>
                  <p className="mt-1 text-base font-semibold tabular-nums text-tk-positive">
                    {typeof payoffRes.max_profit === "number" ? `₹${payoffRes.max_profit}` : payoffRes.max_profit}
                  </p>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Max Loss</span>
                  <p className="mt-1 text-base font-semibold tabular-nums text-tk-negative">
                    {typeof payoffRes.max_loss === "number" ? `₹${payoffRes.max_loss}` : payoffRes.max_loss}
                  </p>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Breakeven(s)</span>
                  <p className="mt-1 text-base font-semibold tabular-nums text-tk-text">
                    {payoffRes.breakeven_points.join(", ") || "None"}
                  </p>
                </div>
              </div>
              <PayoffChart points={payoffRes.payoff_curve} />
              <p className="text-[11px] text-tk-muted">{payoffRes.disclosure}</p>
            </div>
          )}
        </section>
      )}

      {activeSection === "strategies" && (
        <section className="tk-card space-y-4 p-5">
          <div className="flex flex-wrap items-end justify-between gap-3 text-xs">
            <div className="flex flex-wrap gap-3">
              <label className="text-tk-muted">
                Educational Strategy
                <select value={strategyCode} onChange={(e) => setStrategyCode(e.target.value)} className="tk-input mt-1 block py-1.5 text-xs">
                  {strategyCatalog.map((s) => (
                    <option key={s.code} value={s.code}>
                      {s.name} ({s.outlook})
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-tk-muted">
                Strike Step
                <input type="number" value={stepWidth} onChange={(e) => setStepWidth(e.target.value)} className="tk-input mt-1 block w-28 py-1.5 text-xs" />
              </label>
              <label className="text-tk-muted">
                Qty
                <input type="number" value={stratQty} onChange={(e) => setStratQty(e.target.value)} className="tk-input mt-1 block w-28 py-1.5 text-xs" />
              </label>
            </div>
            <button onClick={runStrategy} className="tk-btn-primary">
              Simulate Strategy
            </button>
          </div>
          {stratRes && (
            <div className="space-y-4 text-xs">
              <div className="rounded-xl border border-tk-border bg-tk-surface p-3.5">
                <p className="font-semibold text-tk-text">
                  {stratRes.strategy.name} — {stratRes.strategy.outlook}
                </p>
                <p className="mt-1 text-tk-muted">{stratRes.strategy.risk_explanation}</p>
                <p className="mt-1 text-[11px] font-medium text-tk-warning">
                  Premium Source: {stratRes.premium_source} • {stratRes.educational_note}
                </p>
              </div>
              <div className="grid gap-3 sm:grid-cols-4">
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Net Premium</span>
                  <p className="mt-1 font-semibold tabular-nums text-tk-text">₹{stratRes.net_premium}</p>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Max Profit</span>
                  <p className="mt-1 font-semibold tabular-nums text-tk-positive">{stratRes.max_profit}</p>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Max Loss</span>
                  <p className="mt-1 font-semibold tabular-nums text-tk-negative">{stratRes.max_loss}</p>
                </div>
                <div className="rounded-xl border border-tk-border bg-tk-surface p-3">
                  <span className="text-tk-muted">Breakeven(s)</span>
                  <p className="mt-1 font-semibold tabular-nums text-tk-text">{stratRes.breakeven_points.join(", ")}</p>
                </div>
              </div>
              <PayoffChart points={stratRes.payoff_curve} />
            </div>
          )}
        </section>
      )}

      {activeSection === "scenario" && (
        <section className="tk-card space-y-4 p-5">
          <div className="flex flex-wrap items-end justify-between gap-3 text-xs">
            <div className="flex flex-wrap gap-3">
              <label className="text-tk-muted">
                Custom Spot Shift (%)
                <input type="number" value={customSpotShift} onChange={(e) => setCustomSpotShift(e.target.value)} className="tk-input mt-1 block w-32 py-1.5 text-xs" />
              </label>
              <label className="text-tk-muted">
                Custom IV Shift (%)
                <input type="number" value={customIvShift} onChange={(e) => setCustomIvShift(e.target.value)} className="tk-input mt-1 block w-32 py-1.5 text-xs" />
              </label>
              <label className="text-tk-muted">
                Days Elapsed
                <input type="number" value={customDaysElapsed} onChange={(e) => setCustomDaysElapsed(e.target.value)} className="tk-input mt-1 block w-32 py-1.5 text-xs" />
              </label>
            </div>
            <button onClick={runScenario} className="tk-btn-primary">
              Run Hypothetical Scenarios
            </button>
          </div>
          {scenarioRes && (
            <div className="space-y-3 text-xs">
              <p className="font-medium text-tk-warning">
                {scenarioRes.data_label} — {scenarioRes.disclosure}
              </p>
              <div className="overflow-x-auto">
                <table className="w-full text-left">
                  <thead>
                    <tr className="border-b border-tk-border text-[11px] uppercase tracking-wider text-tk-muted">
                      <th className="py-2.5">Scenario</th>
                      <th className="py-2.5">Spot</th>
                      <th className="py-2.5">IV %</th>
                      <th className="py-2.5">DTE</th>
                      <th className="py-2.5">Theo Price</th>
                      <th className="py-2.5">Est. Change</th>
                      <th className="py-2.5">Delta</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-tk-border">
                    {scenarioRes.scenarios.map((s) => (
                      <tr key={s.scenario_name}>
                        <td className="py-2.5 font-semibold text-tk-text">{s.scenario_name}</td>
                        <td className="py-2.5 tabular-nums text-tk-muted">{s.spot}</td>
                        <td className="py-2.5 tabular-nums text-tk-muted">{s.volatility_pct}%</td>
                        <td className="py-2.5 tabular-nums text-tk-muted">{s.days_to_expiry}</td>
                        <td className="py-2.5 tabular-nums text-tk-text">₹{s.theoretical_price}</td>
                        <td
                          className={`py-2.5 font-semibold tabular-nums ${
                            s.estimated_pnl_change >= 0 ? "text-tk-positive" : "text-tk-negative"
                          }`}
                        >
                          {s.estimated_pnl_change >= 0 ? "+" : ""}₹{s.estimated_pnl_change}
                        </td>
                        <td className="py-2.5 tabular-nums text-tk-muted">{s.greeks.delta}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </section>
      )}

      {activeSection === "history" && (
        <section className="tk-card space-y-3 p-5">
          <h2 className="text-base font-semibold text-tk-text">
            Saved OptionLens Analysis History
          </h2>
          {history.length === 0 ? (
            <p className="text-xs text-tk-muted">
              No saved OptionLens calculations yet. Save a Greeks or Scenario run to track history.
            </p>
          ) : (
            <div className="space-y-2 text-xs">
              {history.map((h) => (
                <div
                  key={h.id}
                  className="rounded-xl border border-tk-border bg-tk-surface p-3"
                >
                  <div className="flex justify-between">
                    <span className="font-semibold text-tk-text">
                      {h.title} ({h.category})
                    </span>
                    <span className="text-tk-muted">
                      {h.data_source} • {h.model_version}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </AppShell>
  );
}
