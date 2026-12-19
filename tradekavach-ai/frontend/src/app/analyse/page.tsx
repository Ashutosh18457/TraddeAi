"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  ChevronDown,
  Download,
  FileSpreadsheet,
  FlaskConical,
  Loader2,
  ShieldCheck,
  Sparkles,
  UploadCloud,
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

const STEPS = [
  { id: 1, label: "Welcome" },
  { id: 2, label: "Upload" },
  { id: 3, label: "Detect" },
  { id: 4, label: "Review" },
  { id: 5, label: "Analyse" },
  { id: 6, label: "Insights" },
  { id: 7, label: "Report" },
];

const BROKERS = [
  { id: "zerodha", label: "Zerodha" },
  { id: "angelone", label: "Angel One" },
  { id: "upstox", label: "Upstox" },
  { id: "groww", label: "Groww" },
];

function formatINR(value: number): string {
  return `₹${Math.abs(value).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
}

interface DetectedMeta {
  sourceName: string;
  brokerLabel: string;
  fillsImported: number;
  closedTrades: number;
  isDemo: boolean;
}

export default function AnalyseFlowPage() {
  const router = useRouter();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [user, setUser] = useState<UserProfile | null>(null);
  const [step, setStep] = useState(1);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [broker, setBroker] = useState("zerodha");
  const [dragActive, setDragActive] = useState(false);

  const [detected, setDetected] = useState<DetectedMeta | null>(null);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [trades, setTrades] = useState<ExecutedTrade[]>([]);
  const [behaviour, setBehaviour] = useState<BehaviourOverview | null>(null);
  const [risk, setRisk] = useState<RiskOverview | null>(null);

  const [busy, setBusy] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showAdvanced, setShowAdvanced] = useState(false);

  useEffect(() => {
    if (!getStoredToken()) {
      router.push("/login");
      return;
    }
    api
      .me()
      .then(setUser)
      .catch(() => {
        setStoredToken(null);
        router.push("/login");
      });
  }, [router]);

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

  const validateAndPickFile = useCallback((file: File | null) => {
    setError(null);
    if (!file) return;
    const lower = file.name.toLowerCase();
    if (!lower.endsWith(".csv") && !lower.endsWith(".xlsx")) {
      setError("Please upload a .csv or .xlsx broker statement.");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setError("This file is larger than 10 MB. Please export a shorter date range.");
      return;
    }
    setSelectedFile(file);
  }, []);

  async function runDetection(useDemo: boolean) {
    setError(null);
    setBusy(true);
    setStep(3);
    try {
      if (useDemo) {
        const res = await api.loadDemoDataset();
        setDetected({
          sourceName: "Sample Broker Statement",
          brokerLabel: "Sample Format (Isolated)",
          fillsImported: res.closed_trades_matched * 2,
          closedTrades: res.closed_trades_matched,
          isDemo: true,
        });
      } else {
        if (!selectedFile) {
          setError("Please select a broker statement file first.");
          setStep(2);
          setBusy(false);
          return;
        }
        const res = await api.uploadTradebook(selectedFile, broker);
        const brokerLabel = BROKERS.find((b) => b.id === broker)?.label || broker;
        setDetected({
          sourceName: res.filename,
          brokerLabel,
          fillsImported: res.fills_imported,
          closedTrades: res.closed_trades_matched,
          isDemo: false,
        });
      }
      setStep(4);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not read this file. Please double-check the format and try again."
      );
      setStep(2);
    } finally {
      setBusy(false);
    }
  }

  async function runAnalysis() {
    if (!detected) return;
    setError(null);
    setBusy(true);
    setStep(5);
    try {
      const [dash, tradeList, beh, rsk] = await Promise.all([
        api.getDashboard(detected.isDemo),
        api.getTrades(detected.isDemo),
        api.getBehaviourOverview({ isDemo: detected.isDemo }).catch(() => null),
        api.getRiskOverview({ isDemo: detected.isDemo }).catch(() => null),
      ]);
      setSummary(dash);
      setTrades(tradeList);
      setBehaviour(beh);
      setRisk(rsk);
      setStep(6);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Analysis failed. Please try again.");
      setStep(4);
    } finally {
      setBusy(false);
    }
  }

  async function handleDownloadPdf() {
    if (!detected) return;
    setDownloading(true);
    setError(null);
    try {
      await api.downloadPdfReport(detected.isDemo);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not download the PDF report.");
    } finally {
      setDownloading(false);
    }
  }

  // Derived plain-language answers
  const totalEarned = trades.filter((t) => t.net_pnl > 0).reduce((s, t) => s + t.net_pnl, 0);
  const totalLost = trades.filter((t) => t.net_pnl < 0).reduce((s, t) => s + Math.abs(t.net_pnl), 0);
  const bestTrade = [...trades].sort((a, b) => b.net_pnl - a.net_pnl)[0] || null;
  const worstTrade = [...trades].sort((a, b) => a.net_pnl - b.net_pnl)[0] || null;
  const chargeSources = Object.keys(summary?.charge_sources ?? {});
  const hasEstimatedCharges = chargeSources.some((k) => k.includes("ESTIMATED"));
  const riskLabel =
    risk?.overall_status === "BREACHED"
      ? "High — Pause & Review"
      : risk?.overall_status === "WARNING"
        ? "Moderate — Stay Cautious"
        : "Healthy — Within Limits";
  const topTip =
    behaviour?.ai_explanations?.explanations?.[0] ||
    "Keep tracking your trades consistently to spot recurring strengths and mistakes.";

  return (
    <AppShell
      title="Analyse My Trading"
      subtitle="Guided step-by-step checkup — takes under a minute"
      userEmail={user?.email}
      onLogout={handleLogout}
    >
      {/* 7-Step Progress Indicator */}
      <nav aria-label="Progress" className="rounded-2xl border border-[#E8EDF3] bg-white px-4 py-4 sm:px-6">
        <ol className="flex items-center justify-between gap-2 overflow-x-auto">
          {STEPS.map((s, idx) => {
            const done = step > s.id;
            const current = step === s.id;
            return (
              <li key={s.id} className="flex flex-1 items-center gap-2 min-w-fit">
                <div className="flex items-center gap-2">
                  <span
                    className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold transition ${
                      done
                        ? "bg-[#16A37B] text-white"
                        : current
                          ? "bg-[#182B49] text-white"
                          : "bg-[#F5F7FA] text-[#94A3B8]"
                    }`}
                  >
                    {done ? <Check className="h-3.5 w-3.5" /> : s.id}
                  </span>
                  <span
                    className={`hidden text-xs font-medium sm:inline ${
                      current ? "text-[#182B49]" : done ? "text-[#16A37B]" : "text-[#94A3B8]"
                    }`}
                  >
                    {s.label}
                  </span>
                </div>
                {idx < STEPS.length - 1 && (
                  <div
                    className={`h-0.5 flex-1 rounded-full ${
                      step > s.id ? "bg-[#16A37B]" : "bg-[#E8EDF3]"
                    }`}
                  />
                )}
              </li>
            );
          })}
        </ol>
      </nav>

      {error && (
        <div className="flex items-start gap-2.5 rounded-2xl border border-[#DC5260]/25 bg-[#FEECEE] px-4 py-3 text-sm text-[#DC5260]">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Main Step Card */}
      <section className="rounded-3xl border border-[#E8EDF3] bg-white p-6 shadow-sm sm:p-10">
        {/* STEP 1 — Welcome */}
        {step === 1 && (
          <div className="mx-auto max-w-lg space-y-6 text-center">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-[#F5F7FA] text-[#182B49]">
              <Sparkles className="h-7 w-7" />
            </div>
            <div className="space-y-2">
              <h2 className="text-2xl font-semibold tracking-tight text-[#182B49]">
                Let&apos;s understand your trading
              </h2>
              <p className="text-sm leading-relaxed text-[#78869A]">
                Upload your broker statement once. We automatically detect your trades,
                charges, and taxes — then explain everything in plain language.
              </p>
            </div>
            <button
              onClick={() => setStep(2)}
              className="inline-flex w-full items-center justify-center gap-2 rounded-2xl bg-[#182B49] px-6 py-4 text-sm font-semibold text-white transition hover:bg-[#10203A]"
            >
              Start Analysis
              <ArrowRight className="h-4 w-4" />
            </button>
            <p className="flex items-center justify-center gap-1.5 text-xs text-[#78869A]">
              <ShieldCheck className="h-3.5 w-3.5 text-[#16A37B]" />
              Private &amp; encrypted. We never place orders or give stock tips.
            </p>
          </div>
        )}

        {/* STEP 2 — Upload Broker Statement */}
        {step === 2 && (
          <div className="mx-auto max-w-xl space-y-6">
            <div className="space-y-1 text-center">
              <h2 className="text-xl font-semibold text-[#182B49]">
                Upload your broker statement
              </h2>
              <p className="text-sm text-[#78869A]">
                Export your tradebook as CSV or Excel (.xlsx) and drop it below.
              </p>
            </div>

            {/* Broker selector pills */}
            <div className="flex flex-wrap justify-center gap-2">
              {BROKERS.map((b) => (
                <button
                  key={b.id}
                  type="button"
                  onClick={() => setBroker(b.id)}
                  className={`rounded-full px-4 py-1.5 text-xs font-medium transition ${
                    broker === b.id
                      ? "bg-[#182B49] text-white"
                      : "border border-[#E8EDF3] bg-[#F5F7FA] text-[#64748B] hover:text-[#182B49]"
                  }`}
                >
                  {b.label}
                </button>
              ))}
            </div>

            {/* Drag & Drop Zone */}
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragActive(false);
                validateAndPickFile(e.dataTransfer.files?.[0] || null);
              }}
              onClick={() => fileInputRef.current?.click()}
              className={`cursor-pointer rounded-2xl border-2 border-dashed p-10 text-center transition ${
                dragActive
                  ? "border-[#182B49] bg-[#F5F7FA]"
                  : selectedFile
                    ? "border-[#16A37B] bg-[#E8F7F2]/40"
                    : "border-[#CBD5E1] bg-[#F5F7FA]/50 hover:border-[#182B49]/50"
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv,.xlsx"
                className="hidden"
                onChange={(e) => validateAndPickFile(e.target.files?.[0] || null)}
              />
              {selectedFile ? (
                <div className="space-y-2">
                  <FileSpreadsheet className="mx-auto h-10 w-10 text-[#16A37B]" />
                  <p className="text-sm font-semibold text-[#182B49]">
                    {selectedFile.name}
                  </p>
                  <p className="text-xs text-[#78869A]">
                    {(selectedFile.size / 1024).toFixed(1)} KB · Click to change file
                  </p>
                </div>
              ) : (
                <div className="space-y-2">
                  <UploadCloud className="mx-auto h-10 w-10 text-[#64748B]" />
                  <p className="text-sm font-medium text-[#182B49]">
                    Drag &amp; drop your file here, or click to browse
                  </p>
                  <p className="text-xs text-[#78869A]">
                    Supports .csv and .xlsx up to 10 MB
                  </p>
                </div>
              )}
            </div>

            <div className="flex flex-col gap-3 sm:flex-row">
              <button
                type="button"
                onClick={() => setStep(1)}
                className="inline-flex items-center justify-center gap-1.5 rounded-2xl border border-[#E8EDF3] px-5 py-3.5 text-sm font-medium text-[#64748B] hover:bg-[#F5F7FA]"
              >
                <ArrowLeft className="h-4 w-4" />
                Back
              </button>
              <button
                type="button"
                disabled={!selectedFile || busy}
                onClick={() => runDetection(false)}
                className="inline-flex flex-1 items-center justify-center gap-2 rounded-2xl bg-[#182B49] px-6 py-3.5 text-sm font-semibold text-white transition hover:bg-[#10203A] disabled:opacity-50"
              >
                Detect My Trades
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>

            <div className="text-center">
              <button
                type="button"
                disabled={busy}
                onClick={() => runDetection(true)}
                className="inline-flex items-center gap-1.5 text-xs font-medium text-[#64748B] underline-offset-4 hover:text-[#182B49] hover:underline"
              >
                <FlaskConical className="h-3.5 w-3.5 text-amber-600" />
                Don&apos;t have a file right now? Try with a sample statement
              </button>
            </div>
          </div>
        )}

        {/* STEP 3 — Automatic Data Detection */}
        {step === 3 && (
          <div className="mx-auto max-w-md space-y-5 py-8 text-center">
            <Loader2 className="mx-auto h-10 w-10 animate-spin text-[#182B49]" />
            <h2 className="text-xl font-semibold text-[#182B49]">
              Reading your statement...
            </h2>
            <p className="text-sm text-[#78869A]">
              Checking broker format, trade records, charges, and duplicate entries automatically.
            </p>
          </div>
        )}

        {/* STEP 4 — Review & Confirm */}
        {step === 4 && detected && (
          <div className="mx-auto max-w-lg space-y-6">
            <div className="space-y-1 text-center">
              <CheckCircle2 className="mx-auto h-10 w-10 text-[#16A37B]" />
              <h2 className="text-xl font-semibold text-[#182B49]">
                Statement ready to analyse
              </h2>
              <p className="text-sm text-[#78869A]">
                Please confirm these detected details before we generate your insights.
              </p>
            </div>

            <div className="space-y-2.5 rounded-2xl bg-[#F5F7FA] p-5 text-sm">
              <div className="flex justify-between">
                <span className="text-[#64748B]">File</span>
                <span className="font-semibold text-[#182B49]">{detected.sourceName}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#64748B]">Detected Broker</span>
                <span className="font-semibold text-[#182B49]">{detected.brokerLabel}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#64748B]">Trades Matched</span>
                <span className="font-semibold text-[#182B49]">
                  {detected.closedTrades} closed trades
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#64748B]">Data Quality</span>
                <span className="rounded-full bg-[#E8F7F2] px-2.5 py-0.5 text-xs font-semibold text-[#16A37B]">
                  Verified &amp; Ready
                </span>
              </div>
            </div>

            <div className="flex flex-col gap-3 sm:flex-row">
              <button
                type="button"
                onClick={() => setStep(2)}
                className="inline-flex items-center justify-center gap-1.5 rounded-2xl border border-[#E8EDF3] px-5 py-3.5 text-sm font-medium text-[#64748B] hover:bg-[#F5F7FA]"
              >
                <ArrowLeft className="h-4 w-4" />
                Change File
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={runAnalysis}
                className="inline-flex flex-1 items-center justify-center gap-2 rounded-2xl bg-[#182B49] px-6 py-3.5 text-sm font-semibold text-white transition hover:bg-[#10203A] disabled:opacity-50"
              >
                Generate Trading Analysis
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        )}

        {/* STEP 5 — Generating Analysis */}
        {step === 5 && (
          <div className="mx-auto max-w-md space-y-5 py-8 text-center">
            <Loader2 className="mx-auto h-10 w-10 animate-spin text-[#182B49]" />
            <h2 className="text-xl font-semibold text-[#182B49]">
              Preparing your insights...
            </h2>
            <p className="text-sm text-[#78869A]">
              Calculating verified profit, charges breakdown, risk health, and plain-language tips.
            </p>
          </div>
        )}

        {/* STEP 6 — View Insights & Recommendations */}
        {step === 6 && summary && (
          <div className="space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-xl font-semibold text-[#182B49]">
                  Your Trading Summary
                </h2>
                <p className="text-sm text-[#78869A]">
                  Calculated deterministically from your {summary.total_trades} trades.
                </p>
              </div>
              <span
                className={`rounded-full px-3 py-1 text-xs font-semibold ${
                  hasEstimatedCharges
                    ? "bg-amber-50 text-amber-700"
                    : "bg-[#E8F7F2] text-[#16A37B]"
                }`}
              >
                {hasEstimatedCharges ? "Includes Estimated Charges" : "Verified Values"}
              </span>
            </div>

            {/* Plain-language Q&A Cards */}
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <div className="rounded-2xl bg-[#F5F7FA] p-5">
                <p className="text-xs text-[#78869A]">How much did I earn?</p>
                <p className="mt-1 text-2xl font-bold tabular-nums text-[#16A37B]">
                  +{formatINR(totalEarned)}
                </p>
              </div>
              <div className="rounded-2xl bg-[#F5F7FA] p-5">
                <p className="text-xs text-[#78869A]">How much did I lose?</p>
                <p className="mt-1 text-2xl font-bold tabular-nums text-[#DC5260]">
                  -{formatINR(totalLost)}
                </p>
              </div>
              <div className="rounded-2xl bg-[#F5F7FA] p-5">
                <p className="text-xs text-[#78869A]">How much did I pay in charges?</p>
                <p className="mt-1 text-2xl font-bold tabular-nums text-[#182B49]">
                  {formatINR(summary.total_charges)}
                </p>
              </div>
              <div className="rounded-2xl bg-[#F5F7FA] p-5">
                <p className="text-xs text-[#78869A]">Which trade performed best?</p>
                <p className="mt-1 text-base font-semibold text-[#182B49]">
                  {bestTrade ? `${bestTrade.symbol} (+${formatINR(bestTrade.net_pnl)})` : "Unavailable"}
                </p>
              </div>
              <div className="rounded-2xl bg-[#F5F7FA] p-5">
                <p className="text-xs text-[#78869A]">Where am I losing money?</p>
                <p className="mt-1 text-base font-semibold text-[#DC5260]">
                  {worstTrade && worstTrade.net_pnl < 0
                    ? `${worstTrade.symbol} (-${formatINR(worstTrade.net_pnl)})`
                    : "No losing trades"}
                </p>
              </div>
              <div className="rounded-2xl bg-[#F5F7FA] p-5">
                <p className="text-xs text-[#78869A]">What is my risk level?</p>
                <p className="mt-1 text-base font-semibold text-[#182B49]">{riskLabel}</p>
              </div>
            </div>

            {/* Plain-language tip */}
            <div className="rounded-2xl border border-[#E8EDF3] bg-white p-5">
              <p className="text-xs font-semibold uppercase tracking-wider text-[#78869A]">
                What should I improve?
              </p>
              <p className="mt-2 text-sm leading-relaxed text-[#182B49]">{topTip}</p>
            </div>

            {/* Progressive disclosure: advanced stats */}
            <div className="rounded-2xl border border-[#E8EDF3]">
              <button
                type="button"
                onClick={() => setShowAdvanced((v) => !v)}
                className="flex w-full items-center justify-between px-5 py-3.5 text-left text-xs font-semibold text-[#64748B] hover:text-[#182B49]"
              >
                <span>Show advanced numbers</span>
                <ChevronDown
                  className={`h-4 w-4 transition ${showAdvanced ? "rotate-180" : ""}`}
                />
              </button>
              {showAdvanced && (
                <div className="grid gap-3 border-t border-[#E8EDF3] p-5 text-xs sm:grid-cols-4">
                  <div>
                    <p className="text-[#78869A]">Gross P&amp;L</p>
                    <p className="mt-1 font-semibold tabular-nums text-[#182B49]">
                      {formatINR(summary.gross_pnl)}
                    </p>
                  </div>
                  <div>
                    <p className="text-[#78869A]">Net P&amp;L</p>
                    <p className="mt-1 font-semibold tabular-nums text-[#182B49]">
                      {summary.net_pnl >= 0 ? "+" : "-"}
                      {formatINR(summary.net_pnl)}
                    </p>
                  </div>
                  <div>
                    <p className="text-[#78869A]">Win Rate</p>
                    <p className="mt-1 font-semibold tabular-nums text-[#182B49]">
                      {summary.win_rate}%
                    </p>
                  </div>
                  <div>
                    <p className="text-[#78869A]">Discipline Score</p>
                    <p className="mt-1 font-semibold tabular-nums text-[#182B49]">
                      {behaviour?.discipline_score?.score ?? "N/A"}
                    </p>
                  </div>
                </div>
              )}
            </div>

            <div className="flex flex-col gap-3 sm:flex-row">
              <button
                type="button"
                onClick={() => setStep(4)}
                className="inline-flex items-center justify-center gap-1.5 rounded-2xl border border-[#E8EDF3] px-5 py-3.5 text-sm font-medium text-[#64748B] hover:bg-[#F5F7FA]"
              >
                <ArrowLeft className="h-4 w-4" />
                Back
              </button>
              <button
                type="button"
                onClick={() => setStep(7)}
                className="inline-flex flex-1 items-center justify-center gap-2 rounded-2xl bg-[#182B49] px-6 py-3.5 text-sm font-semibold text-white transition hover:bg-[#10203A]"
              >
                Continue to Report
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        )}

        {/* STEP 7 — Download Trading Report */}
        {step === 7 && (
          <div className="mx-auto max-w-lg space-y-6 text-center">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-[#E8F7F2] text-[#16A37B]">
              <CheckCircle2 className="h-7 w-7" />
            </div>
            <div className="space-y-2">
              <h2 className="text-2xl font-semibold text-[#182B49]">
                Your report is ready
              </h2>
              <p className="text-sm text-[#78869A]">
                Download a clean PDF summary of your verified profit, charges, and trading insights.
              </p>
            </div>

            <button
              type="button"
              disabled={downloading}
              onClick={handleDownloadPdf}
              className="inline-flex w-full items-center justify-center gap-2 rounded-2xl bg-[#182B49] px-6 py-4 text-sm font-semibold text-white transition hover:bg-[#10203A] disabled:opacity-60"
            >
              <Download className="h-4 w-4" />
              {downloading ? "Preparing PDF..." : "Download Trading Report (PDF)"}
            </button>

            <div className="flex flex-col gap-2 sm:flex-row">
              <Link
                href="/analysis"
                className="inline-flex flex-1 items-center justify-center rounded-2xl border border-[#E8EDF3] bg-[#F5F7FA] px-4 py-3 text-xs font-semibold text-[#182B49] hover:bg-[#E8EDF3]/60"
              >
                Open My Analysis
              </Link>
              <Link
                href="/dashboard"
                className="inline-flex flex-1 items-center justify-center rounded-2xl border border-[#E8EDF3] bg-white px-4 py-3 text-xs font-semibold text-[#64748B] hover:bg-[#F5F7FA]"
              >
                Back to Home
              </Link>
            </div>
          </div>
        )}
      </section>
    </AppShell>
  );
}
