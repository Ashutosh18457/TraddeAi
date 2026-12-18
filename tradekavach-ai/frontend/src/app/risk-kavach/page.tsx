"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  CheckCircle2,
  PauseCircle,
  PlayCircle,
  ShieldAlert,
  Trash2,
} from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { KpiCard } from "@/components/dashboard/KpiCard";
import { api, getStoredToken, setStoredToken } from "@/lib/api";
import {
  CooldownStatus,
  RiskAlertItem,
  RiskOverview,
  RiskRuleItem,
  UserProfile,
} from "@/lib/types";

export default function RiskKavachPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isDemo, setIsDemo] = useState(false);
  const [openExposure, setOpenExposure] = useState("0");
  const [overview, setOverview] = useState<RiskOverview | null>(null);
  const [rules, setRules] = useState<RiskRuleItem[]>([]);
  const [alerts, setAlerts] = useState<RiskAlertItem[]>([]);
  const [cooldown, setCooldown] = useState<CooldownStatus | null>(null);
  const [countdownSec, setCountdownSec] = useState(0);

  const [ruleName, setRuleName] = useState("Intraday Guardrail");
  const [maxLoss, setMaxLoss] = useState("2000");
  const [maxTradesDay, setMaxTradesDay] = useState("15");
  const [maxTradesHour, setMaxTradesHour] = useState("5");
  const [maxConsec, setMaxConsec] = useState("3");
  const [cooldownMin, setCooldownMin] = useState("30");
  const [maxPosVal, setMaxPosVal] = useState("50000");

  const [cdReason, setCdReason] = useState("Manual risk cooldown");
  const [cdDuration, setCdDuration] = useState("30");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const [profile, ov, rList, aList, cd] = await Promise.all([
        api.me(),
        api.getRiskOverview({ isDemo, openExposure: Number(openExposure) || 0 }),
        api.listRiskRules(),
        api.listRiskAlerts(isDemo),
        api.getCooldown(),
      ]);
      setUser(profile);
      setOverview(ov);
      setRules(rList);
      setAlerts(aList);
      setCooldown(cd);
      setCountdownSec(cd.remaining_seconds || 0);
    } catch (err) {
      const m = err instanceof Error ? err.message : "Failed to load RiskKavach.";
      if (
        m.toLowerCase().includes("token") ||
        m.toLowerCase().includes("authentication")
      ) {
        setStoredToken(null);
        router.push("/login");
        return;
      }
      setError(m);
    } finally {
      setLoading(false);
    }
  }, [isDemo, openExposure, router]);

  useEffect(() => {
    if (!getStoredToken()) {
      router.push("/login");
      return;
    }
    loadAll();
  }, [loadAll, router]);

  useEffect(() => {
    if (countdownSec <= 0) return;
    const timer = setInterval(() => {
      setCountdownSec((prev) => Math.max(0, prev - 1));
    }, 1000);
    return () => clearInterval(timer);
  }, [countdownSec]);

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

  async function handleCreateRule(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api.createRiskRule({
        rule_name: ruleName,
        max_daily_loss: Number(maxLoss) || 2000,
        max_trades_per_day: Number(maxTradesDay) || 15,
        max_trades_per_hour: Number(maxTradesHour) || 5,
        max_consecutive_losses: Number(maxConsec) || 3,
        cooldown_minutes: Number(cooldownMin) || 30,
        max_position_value: Number(maxPosVal) || null,
      });
      setMsg("New risk rule created.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create rule.");
    }
  }

  async function handleToggleRule(r: RiskRuleItem) {
    try {
      await api.updateRiskRule(r.id, { is_enabled: !r.is_enabled });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update rule.");
    }
  }

  async function handleDeleteRule(id: string) {
    try {
      await api.deleteRiskRule(id);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete rule.");
    }
  }

  async function handleAcknowledge(id: string) {
    try {
      await api.acknowledgeRiskAlert(id);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to acknowledge alert.");
    }
  }

  async function handleStartCooldown(e: React.FormEvent) {
    e.preventDefault();
    try {
      await api.startCooldown(cdReason, Number(cdDuration) || 30);
      setMsg("Cooldown timer activated.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start cooldown.");
    }
  }

  async function handleEndCooldown() {
    try {
      await api.endCooldown();
      setMsg("Cooldown and manual trading pause ended.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to end cooldown.");
    }
  }

  const mm = String(Math.floor(countdownSec / 60)).padStart(2, "0");
  const ss = String(countdownSec % 60).padStart(2, "0");
  const dl = overview?.daily_loss;
  const ls = overview?.loss_streak;
  const pl = overview?.position_limits;
  const tf = overview?.trade_frequency;

  return (
    <AppShell
      title="RiskKavach — Self-Defined Risk Monitoring"
      subtitle={
        overview?.monitoring_notice ||
        "Monitors imported or authorized trade data against your self-defined limits. Does not block external broker orders."
      }
      userEmail={user?.email}
      onLogout={handleLogout}
      isDemo={isDemo}
      onToggleDemo={setIsDemo}
      actions={
        <label className="flex items-center gap-2 text-xs text-tk-muted">
          Est. Open Exposure (₹)
          <input
            type="number"
            min={0}
            value={openExposure}
            onChange={(e) => setOpenExposure(e.target.value)}
            className="tk-input w-28 py-1.5 text-xs"
          />
        </label>
      }
    >
      {msg && (
        <div className="rounded-xl border border-tk-positive/25 bg-tk-positive-soft px-4 py-2.5 text-xs text-tk-positive">
          {msg}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-tk-negative/25 bg-tk-negative-soft px-4 py-2.5 text-xs text-tk-negative">
          {error}
        </div>
      )}

      {loading ? (
        <div className="tk-card py-16 text-center text-sm text-tk-muted">
          Evaluating RiskKavach limits...
        </div>
      ) : (
        <>
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="Risk Status"
              value={overview?.overall_status || "SAFE"}
              subtext={`Open Alerts: ${overview?.open_alerts_count || 0}`}
              tone={
                overview?.overall_status === "BREACHED"
                  ? "negative"
                  : overview?.overall_status === "WARNING" ||
                      overview?.overall_status === "PAUSED"
                    ? "warning"
                    : "positive"
              }
            />
            <KpiCard
              label="Latest Daily Realized P&L"
              value={`${(dl?.daily_realized_net_pnl || 0) >= 0 ? "+" : "-"}₹${Math.abs(
                dl?.daily_realized_net_pnl || 0
              ).toLocaleString("en-IN")}`}
              subtext={dl?.latest_date ? `Date: ${dl.latest_date}` : "No trades loaded"}
              tone={(dl?.daily_realized_net_pnl || 0) >= 0 ? "positive" : "negative"}
            />
            <KpiCard
              label="Remaining Loss Allowance"
              value={`₹${(dl?.remaining_loss_allowance || 0).toLocaleString("en-IN")}`}
              subtext={`${dl?.loss_limit_used_pct || 0}% of limit utilized`}
              tone={(dl?.loss_limit_used_pct || 0) >= 75 ? "warning" : "accent"}
            />
            <KpiCard
              label="Cooldown Timer"
              value={cooldown?.is_active ? `${mm}:${ss}` : "INACTIVE"}
              subtext={
                cooldown?.manual_pause_active
                  ? "Manual trading pause active"
                  : "No active cooldown"
              }
              tone={cooldown?.is_active ? "warning" : "positive"}
            />
          </section>

          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="tk-card p-4 text-xs">
              <h2 className="font-semibold text-tk-text">Daily Loss Monitor</h2>
              <p className="mt-2 text-tk-muted">
                Status: <strong className="text-tk-positive">{dl?.status}</strong>
              </p>
              <p className="mt-1 text-tk-muted">
                Historical Limit Violations: {dl?.violations_count || 0}
              </p>
              <p className="mt-1 text-tk-muted">
                Open Exposure Input: ₹{(dl?.estimated_open_exposure || 0).toLocaleString("en-IN")}
              </p>
            </div>

            <div className="tk-card p-4 text-xs">
              <h2 className="font-semibold text-tk-text">Position Limits</h2>
              <p className="mt-2 text-tk-muted">
                Status: <strong className="text-tk-text">{pl?.status}</strong>
              </p>
              <p className="mt-1 text-tk-muted">
                Max Observed Size: ₹{(pl?.max_observed_position_value || 0).toLocaleString("en-IN")}
              </p>
              <p className="mt-1 text-tk-muted">
                Max Daily Exposure: ₹{(pl?.max_daily_exposure || 0).toLocaleString("en-IN")}
              </p>
            </div>

            <div className="tk-card p-4 text-xs">
              <h2 className="font-semibold text-tk-text">Consecutive Loss Monitor</h2>
              <p className="mt-2 text-tk-muted">
                Current / Max Streak:{" "}
                <strong className="text-tk-text">
                  {ls?.current_loss_streak || 0} / {ls?.max_loss_streak || 0}
                </strong>{" "}
                (Limit {ls?.threshold})
              </p>
              <p className="mt-1 text-tk-muted">
                {ls?.cooldown_recommended
                  ? `Cooldown recommended (${ls.cooldown_minutes} min)`
                  : "Within loss streak threshold"}
              </p>
            </div>

            <div className="tk-card p-4 text-xs">
              <h2 className="font-semibold text-tk-text">Trade Frequency Monitor</h2>
              <p className="mt-2 text-tk-muted">
                Max Observed/Day:{" "}
                <strong className="text-tk-text">{tf?.max_trades_day_observed || 0}</strong>
              </p>
              <p className="mt-1 text-tk-muted">
                Max Observed/Hour: {tf?.max_trades_hour_observed || 0}
              </p>
              <p className="mt-1 text-tk-muted">
                Rapid Post-Loss Entries: {tf?.rapid_post_loss_count || 0}
              </p>
            </div>
          </section>

          <section className="grid gap-6 lg:grid-cols-2">
            <div className="tk-card p-5">
              <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-tk-text">
                <PauseCircle className="h-4 w-4 text-tk-warning" />
                Cooldown Timer &amp; Manual Trading Pause
              </h2>
              <form onSubmit={handleStartCooldown} className="grid gap-3 text-xs sm:grid-cols-3">
                <input
                  type="text"
                  value={cdReason}
                  onChange={(e) => setCdReason(e.target.value)}
                  placeholder="Reason"
                  className="tk-input py-2 text-xs sm:col-span-2"
                />
                <input
                  type="number"
                  min={1}
                  value={cdDuration}
                  onChange={(e) => setCdDuration(e.target.value)}
                  placeholder="Minutes"
                  className="tk-input py-2 text-xs"
                />
                <div className="flex gap-2 sm:col-span-3">
                  <button
                    type="submit"
                    className="inline-flex items-center gap-1.5 rounded-xl bg-tk-warning px-4 py-2 font-semibold text-white transition hover:opacity-90"
                  >
                    <PauseCircle className="h-3.5 w-3.5" />
                    Start Cooldown Pause
                  </button>
                  <button type="button" onClick={handleEndCooldown} className="tk-btn-secondary">
                    <PlayCircle className="h-3.5 w-3.5 text-tk-positive" />
                    End Pause
                  </button>
                </div>
              </form>

              {cooldown?.history && cooldown.history.length > 0 && (
                <div className="mt-4 space-y-1.5 text-[11px] text-tk-muted">
                  <p className="font-semibold text-tk-text">Recent Cooldown History</p>
                  {cooldown.history.slice(0, 4).map((h) => (
                    <div
                      key={h.id}
                      className="flex justify-between rounded-xl border border-tk-border bg-tk-surface px-3 py-2"
                    >
                      <span>
                        {h.reason} ({h.duration_minutes}m)
                      </span>
                      <span className="font-medium text-tk-text">{h.status}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="tk-card p-5">
              <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-tk-text">
                <ShieldAlert className="h-4 w-4 text-tk-negative" />
                Risk Alerts ({alerts.length})
              </h2>
              {alerts.length === 0 ? (
                <p className="rounded-xl border border-dashed border-tk-border bg-tk-surface p-4 text-xs text-tk-muted">
                  No risk alerts triggered for the current dataset.
                </p>
              ) : (
                <div className="max-h-72 space-y-2.5 overflow-y-auto text-xs">
                  {alerts.map((a) => (
                    <div
                      key={a.id}
                      className="rounded-xl border border-tk-border bg-tk-surface p-3"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <span className="font-semibold text-tk-text">
                            {a.triggered_rule}
                          </span>
                          <p className="mt-0.5 text-[11px] text-tk-text">
                            Observed: <strong>{a.actual_value}</strong> vs Limit:{" "}
                            <strong>{a.configured_threshold}</strong>
                          </p>
                          <p className="mt-1 text-[11px] text-tk-muted">{a.message}</p>
                        </div>
                        {a.resolution_status === "OPEN" ? (
                          <button
                            onClick={() => handleAcknowledge(a.id)}
                            className="shrink-0 rounded-lg bg-tk-accent-soft px-2.5 py-1 text-[11px] font-semibold text-tk-accent hover:bg-tk-accent hover:text-white"
                          >
                            Acknowledge
                          </button>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-tk-positive">
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            {a.resolution_status}
                          </span>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>

          <section className="grid gap-6 lg:grid-cols-2">
            <div className="tk-card p-5">
              <h2 className="mb-3 text-sm font-semibold text-tk-text">
                Configure Risk Rules
              </h2>
              <form onSubmit={handleCreateRule} className="grid grid-cols-2 gap-3 text-xs">
                <input
                  type="text"
                  value={ruleName}
                  onChange={(e) => setRuleName(e.target.value)}
                  placeholder="Rule Name"
                  className="tk-input col-span-2 py-2 text-xs"
                />
                <label className="text-tk-muted">
                  Daily Loss Limit (₹)
                  <input
                    type="number"
                    value={maxLoss}
                    onChange={(e) => setMaxLoss(e.target.value)}
                    className="tk-input mt-1 py-1.5 text-xs"
                  />
                </label>
                <label className="text-tk-muted">
                  Max Trades / Day
                  <input
                    type="number"
                    value={maxTradesDay}
                    onChange={(e) => setMaxTradesDay(e.target.value)}
                    className="tk-input mt-1 py-1.5 text-xs"
                  />
                </label>
                <label className="text-tk-muted">
                  Max Trades / Hour
                  <input
                    type="number"
                    value={maxTradesHour}
                    onChange={(e) => setMaxTradesHour(e.target.value)}
                    className="tk-input mt-1 py-1.5 text-xs"
                  />
                </label>
                <label className="text-tk-muted">
                  Max Loss Streak
                  <input
                    type="number"
                    value={maxConsec}
                    onChange={(e) => setMaxConsec(e.target.value)}
                    className="tk-input mt-1 py-1.5 text-xs"
                  />
                </label>
                <label className="text-tk-muted">
                  Cooldown (min)
                  <input
                    type="number"
                    value={cooldownMin}
                    onChange={(e) => setCooldownMin(e.target.value)}
                    className="tk-input mt-1 py-1.5 text-xs"
                  />
                </label>
                <label className="text-tk-muted">
                  Max Position Value (₹)
                  <input
                    type="number"
                    value={maxPosVal}
                    onChange={(e) => setMaxPosVal(e.target.value)}
                    className="tk-input mt-1 py-1.5 text-xs"
                  />
                </label>
                <button type="submit" className="tk-btn-primary col-span-2 mt-1 py-2.5">
                  Create Risk Rule Profile
                </button>
              </form>

              <div className="mt-4 space-y-2 text-xs">
                {rules.map((r) => (
                  <div
                    key={r.id}
                    className="flex items-center justify-between rounded-xl border border-tk-border bg-tk-surface px-3 py-2.5"
                  >
                    <div>
                      <span className="font-semibold text-tk-text">{r.rule_name}</span>
                      <p className="text-[11px] text-tk-muted">
                        Loss ₹{r.max_daily_loss} • {r.max_trades_per_day}/day • {r.max_consecutive_losses} streak
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => handleToggleRule(r)}
                        className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold ${
                          r.is_enabled
                            ? "bg-tk-positive-soft text-tk-positive"
                            : "border border-tk-border bg-tk-bg text-tk-muted"
                        }`}
                      >
                        {r.is_enabled ? "Enabled" : "Disabled"}
                      </button>
                      <button
                        onClick={() => handleDeleteRule(r.id)}
                        className="text-tk-muted transition hover:text-tk-negative"
                        aria-label="Delete rule"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="tk-card p-5">
              <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-tk-text">
                <AlertTriangle className="h-4 w-4 text-tk-accent" />
                Historical Daily Risk Adherence
              </h2>
              {overview?.adherence_trends.length === 0 ? (
                <p className="rounded-xl border border-dashed border-tk-border bg-tk-surface p-4 text-xs text-tk-muted">
                  Upload trades or load demo data to view daily adherence history.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-tk-border text-[11px] uppercase tracking-wider text-tk-muted">
                        <th className="py-2.5">Date</th>
                        <th className="py-2.5">Trades</th>
                        <th className="py-2.5">Realized Net</th>
                        <th className="py-2.5">Breaches</th>
                        <th className="py-2.5">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-tk-border">
                      {overview?.adherence_trends.map((row) => (
                        <tr key={row.date}>
                          <td className="py-2.5 font-medium text-tk-text">{row.date}</td>
                          <td className="py-2.5 tabular-nums text-tk-muted">{row.trades_count}</td>
                          <td
                            className={`py-2.5 font-semibold tabular-nums ${
                              row.realized_net_pnl >= 0 ? "text-tk-positive" : "text-tk-negative"
                            }`}
                          >
                            {row.realized_net_pnl >= 0 ? "+" : "-"}₹
                            {Math.abs(row.realized_net_pnl).toLocaleString("en-IN")}
                          </td>
                          <td className="py-2.5 tabular-nums text-tk-text">{row.rules_breached}</td>
                          <td className="py-2.5">
                            <span
                              className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${
                                row.status === "BREACHED"
                                  ? "bg-tk-negative-soft text-tk-negative"
                                  : row.status === "WARNING"
                                    ? "bg-tk-warning-soft text-tk-warning"
                                    : "bg-tk-positive-soft text-tk-positive"
                              }`}
                            >
                              {row.status}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </section>
        </>
      )}
    </AppShell>
  );
}
