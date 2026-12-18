"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Download, FileText, Sparkles, Trash2 } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { KpiCard } from "@/components/dashboard/KpiCard";
import { api, getStoredToken, setStoredToken } from "@/lib/api";
import {
  FullGeneratedReport,
  GeneratedReportItem,
  ReportSchedulePrefs,
  UserProfile,
} from "@/lib/types";

export default function TradeReportPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isDemo, setIsDemo] = useState(false);
  const [periodStart, setPeriodStart] = useState("2026-12-12");
  const [periodEnd, setPeriodEnd] = useState("2026-12-18");
  const [history, setHistory] = useState<GeneratedReportItem[]>([]);
  const [activeReport, setActiveReport] = useState<FullGeneratedReport | null>(null);
  const [schedule, setSchedule] = useState<ReportSchedulePrefs | null>(null);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setError(null);
    try {
      const [profile, listResp, sched] = await Promise.all([
        api.me(),
        api.listGeneratedReports(isDemo),
        api.getReportSchedule(),
      ]);
      setUser(profile);
      setHistory(listResp.items);
      setSchedule(sched);
      if (listResp.items.length > 0) {
        const latest = await api.getGeneratedReport(listResp.items[0].id);
        setActiveReport(latest);
      } else {
        setActiveReport(null);
      }
    } catch (err) {
      const m = err instanceof Error ? err.message : "Unable to load TradeReport AI.";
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

  async function handleGenerate(type: "DAILY" | "WEEKLY" | "MONTHLY" | "CUSTOM") {
    setGenerating(true);
    setError(null);
    setMsg(null);
    try {
      const created = await api.generateReport({
        report_type: type,
        period_start: periodStart || undefined,
        period_end: periodEnd || undefined,
        is_demo_data: isDemo,
      });
      setActiveReport(created);
      setMsg(`${type} report generated from verified user data.`);
      const listResp = await api.listGeneratedReports(isDemo);
      setHistory(listResp.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Report generation failed.");
    } finally {
      setGenerating(false);
    }
  }

  async function handleScheduleSave() {
    if (!schedule) return;
    try {
      const updated = await api.updateReportSchedule(schedule);
      setSchedule(updated);
      setMsg("Automated schedule preferences saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to save schedule.");
    }
  }

  return (
    <AppShell
      title="TradeReport AI — Intelligent Trading Reports"
      subtitle="Consolidates TrueProfit, TradingMirror AI, RiskKavach, and OptionLens with evidence-backed PDF/CSV/Excel exports."
      userEmail={user?.email}
      onLogout={handleLogout}
      isDemo={isDemo}
      onToggleDemo={setIsDemo}
    >
      <section className="tk-card p-5">
        <div className="flex flex-wrap items-end gap-3 text-xs">
          <label className="text-tk-muted">
            Period Start
            <input
              type="date"
              value={periodStart}
              onChange={(e) => setPeriodStart(e.target.value)}
              className="tk-input mt-1 block py-1.5 text-xs"
            />
          </label>
          <label className="text-tk-muted">
            Period End
            <input
              type="date"
              value={periodEnd}
              onChange={(e) => setPeriodEnd(e.target.value)}
              className="tk-input mt-1 block py-1.5 text-xs"
            />
          </label>

          {(["DAILY", "WEEKLY", "MONTHLY", "CUSTOM"] as const).map((rtype) => (
            <button
              key={rtype}
              disabled={generating}
              onClick={() => handleGenerate(rtype)}
              className="tk-btn-primary"
            >
              <FileText className="h-3.5 w-3.5" />
              {generating ? "Generating..." : `Generate ${rtype}`}
            </button>
          ))}
        </div>
      </section>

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

      {activeReport ? (
        <>
          <section className="tk-card flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 text-xs">
            <div>
              <span className="font-semibold text-tk-text">
                Active Report: {activeReport.report_type} ({activeReport.period_start} → {activeReport.period_end})
              </span>
              <span className="ml-2 rounded-full border border-tk-accent/20 bg-tk-accent-soft px-2.5 py-0.5 text-[10px] font-semibold text-tk-accent">
                AI Provider: {activeReport.ai_insights.provider}
              </span>
            </div>
            <div className="flex gap-2">
              {(["pdf", "csv", "xlsx"] as const).map((fmt) => (
                <button
                  key={fmt}
                  onClick={() => api.downloadGeneratedReport(activeReport.id, fmt)}
                  className="tk-btn-secondary py-1.5"
                >
                  <Download className="h-3.5 w-3.5 text-tk-accent" />
                  {fmt.toUpperCase()}
                </button>
              ))}
            </div>
          </section>

          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="Realized Net P&L"
              value={`${activeReport.performance.net_pnl >= 0 ? "+" : "-"}₹${Math.abs(
                activeReport.performance.net_pnl
              ).toLocaleString("en-IN")}`}
              subtext={`Gross: ₹${activeReport.performance.gross_pnl.toLocaleString("en-IN")} | ${activeReport.performance.total_trades} trades`}
              tone={activeReport.performance.net_pnl >= 0 ? "positive" : "negative"}
            />
            <KpiCard
              label="Charges Leakage"
              value={`-₹${activeReport.charges.total_charges.toLocaleString("en-IN")}`}
              subtext={
                activeReport.charges.charges_pct_of_gross !== null
                  ? `${activeReport.charges.charges_pct_of_gross}% of gross profit`
                  : "No positive gross"
              }
              tone="warning"
            />
            <KpiCard
              label="Performance Scorecard"
              value={
                activeReport.scorecard.overall_score !== null
                  ? `${activeReport.scorecard.overall_score}/100`
                  : "Insufficient"
              }
              subtext={`Confidence: ${activeReport.scorecard.confidence}`}
              tone={
                activeReport.scorecard.overall_score !== null &&
                activeReport.scorecard.overall_score >= 70
                  ? "positive"
                  : "neutral"
              }
            />
            <KpiCard
              label="Risk & Discipline"
              value={activeReport.risk.overall_status}
              subtext={`Violations: ${activeReport.risk.daily_loss_violations} | Revenge events: ${activeReport.behaviour.revenge_events_count}`}
              tone={activeReport.risk.overall_status === "BREACHED" ? "negative" : "positive"}
            />
          </section>

          <section className="grid gap-6 lg:grid-cols-2">
            <div className="tk-card p-5">
              <h2 className="mb-3 text-sm font-semibold text-tk-text">
                Performance Scorecard
              </h2>
              {activeReport.scorecard.overall_score === null ? (
                <p className="text-xs text-tk-muted">{activeReport.scorecard.reason}</p>
              ) : (
                <div className="space-y-3 text-xs">
                  {activeReport.scorecard.components.map((c) => (
                    <div key={c.name}>
                      <div className="mb-1 flex justify-between font-medium text-tk-text">
                        <span>{c.name}</span>
                        <span className="tabular-nums">
                          {c.score}/{c.max_score}
                        </span>
                      </div>
                      <div className="h-2 overflow-hidden rounded-full bg-tk-surface">
                        <div
                          className="h-full rounded-full bg-tk-positive"
                          style={{ width: `${Math.round((c.score / c.max_score) * 100)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
              <p className="mt-3 text-[11px] text-tk-muted">{activeReport.scorecard.disclaimer}</p>
            </div>

            <div className="tk-card p-5">
              <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-tk-text">
                <Sparkles className="h-4 w-4 text-tk-accent" />
                Evidence-Backed Insights ({activeReport.ai_insights.provider})
              </h2>
              <div className="space-y-2.5 text-xs">
                {activeReport.ai_insights.insights.map((ins, i) => (
                  <div key={i} className="rounded-xl border border-tk-border bg-tk-surface p-3">
                    <p className="font-semibold text-tk-text">{ins.headline}</p>
                    <p className="mt-1 text-tk-muted">{ins.narrative}</p>
                  </div>
                ))}
              </div>
            </div>
          </section>

          <section className="grid gap-4 text-xs sm:grid-cols-2 lg:grid-cols-4">
            <div className="tk-card p-4">
              <h3 className="font-semibold text-tk-text">Charges Analysis</h3>
              <p className="mt-2 font-medium tabular-nums text-tk-text">
                Total: ₹{activeReport.charges.total_charges}
              </p>
              <p className="mt-1 text-[11px] text-tk-muted">
                Unrealized P&amp;L:{" "}
                {activeReport.performance.unrealized_pnl === null
                  ? "Unavailable (no live feed)"
                  : `₹${activeReport.performance.unrealized_pnl}`}
              </p>
            </div>
            <div className="tk-card p-4">
              <h3 className="font-semibold text-tk-text">Behavioural Trends</h3>
              <p className="mt-2 text-tk-text">
                Overtrading Days: {activeReport.behaviour.overtrading_days}
              </p>
              <p className="mt-1 text-tk-muted">
                Discipline Score: {activeReport.behaviour.discipline_score ?? "Insufficient"}
              </p>
            </div>
            <div className="tk-card p-4">
              <h3 className="font-semibold text-tk-text">Risk Summary</h3>
              <p className="mt-2 text-tk-text">
                Open Alerts: {activeReport.risk.open_alerts_count}
              </p>
              <p className="mt-1 text-tk-muted">
                Cooldowns: {activeReport.risk.cooldown_sessions_count}
              </p>
            </div>
            <div className="tk-card p-4">
              <h3 className="font-semibold text-tk-text">Options Summary</h3>
              <p className="mt-2 text-tk-text">
                Options Trades: {activeReport.options.options_trades_count}
              </p>
              <p className="mt-1 text-tk-muted">
                Options Net P&amp;L:{" "}
                {activeReport.options.options_net_pnl !== null
                  ? `₹${activeReport.options.options_net_pnl}`
                  : "Unavailable"}
              </p>
            </div>
          </section>
        </>
      ) : (
        <div className="tk-card border-dashed p-10 text-center text-xs text-tk-muted">
          No generated reports yet for this view. Click Generate DAILY, WEEKLY, MONTHLY, or CUSTOM above.
        </div>
      )}

      <section className="grid gap-6 lg:grid-cols-3">
        <div className="tk-card p-5 lg:col-span-2">
          <h2 className="mb-3 text-sm font-semibold text-tk-text">
            Report History ({history.length})
          </h2>
          <div className="space-y-2 text-xs">
            {history.map((h) => (
              <div
                key={h.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-tk-border bg-tk-surface px-3.5 py-2.5"
              >
                <button
                  onClick={async () => setActiveReport(await api.getGeneratedReport(h.id))}
                  className="text-left font-medium text-tk-text hover:text-tk-accent"
                >
                  {h.report_type} ({h.period_start} → {h.period_end}) • {h.total_trades} trades • Net ₹{h.net_pnl}
                </button>
                <button
                  onClick={async () => {
                    await api.deleteGeneratedReport(h.id);
                    await loadAll();
                  }}
                  className="text-tk-muted hover:text-tk-negative"
                  aria-label="Delete report"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="tk-card p-5 text-xs">
          <h2 className="mb-3 text-sm font-semibold text-tk-text">
            Automated Report Schedule
          </h2>
          {schedule && (
            <div className="space-y-2.5 text-tk-text">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={schedule.daily_enabled}
                  onChange={(e) => setSchedule({ ...schedule, daily_enabled: e.target.checked })}
                />
                Daily Automated Report
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={schedule.weekly_enabled}
                  onChange={(e) => setSchedule({ ...schedule, weekly_enabled: e.target.checked })}
                />
                Weekly Automated Report
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={schedule.monthly_enabled}
                  onChange={(e) => setSchedule({ ...schedule, monthly_enabled: e.target.checked })}
                />
                Monthly Automated Report
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={schedule.email_delivery_consented}
                  onChange={(e) =>
                    setSchedule({ ...schedule, email_delivery_consented: e.target.checked })
                  }
                />
                Consent to Email Delivery (when SMTP configured)
              </label>
              <input
                value={schedule.timezone}
                onChange={(e) => setSchedule({ ...schedule, timezone: e.target.value })}
                className="tk-input py-1.5 text-xs"
              />
              <button onClick={handleScheduleSave} className="tk-btn-primary w-full py-2">
                Save Schedule Preferences
              </button>
            </div>
          )}
        </div>
      </section>
    </AppShell>
  );
}
