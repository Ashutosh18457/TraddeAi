import Link from "next/link";
import {
  Activity,
  ArrowRight,
  BarChart3,
  Brain,
  CandlestickChart,
  FileSpreadsheet,
  Lock,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { Navbar } from "@/components/layout/Navbar";
import { DisclaimerBanner } from "@/components/layout/DisclaimerBanner";

const MODULES = [
  {
    title: "TrueProfit Engine",
    desc: "Versioned, effective-date statutory & brokerage accounting across segments with FIFO trade matching and provenance labels.",
    icon: BarChart3,
    tag: "Accounting",
  },
  {
    title: "Trading Terminal",
    desc: "Institutional white workspace with OHLC trade-fill charting, technical indicators, simulation order ticket, and FIFO history.",
    icon: CandlestickChart,
    tag: "Execution Lens",
  },
  {
    title: "TradingMirror AI",
    desc: "Evidence-backed overtrading, post-loss sizing escalation, time-of-day heat analysis, and a transparent discipline score.",
    icon: Brain,
    tag: "Behaviour",
  },
  {
    title: "RiskKavach Guardrails",
    desc: "Self-defined daily loss limits, loss-streak alerts, position thresholds, and manual trading pause cooldown timers.",
    icon: ShieldAlert,
    tag: "Risk Control",
  },
  {
    title: "OptionLens AI",
    desc: "European Black-Scholes Greeks, theta decay curves, implied volatility solver, and exact Decimal multi-leg payoff simulations.",
    icon: Activity,
    tag: "Derivatives",
  },
  {
    title: "TradeReport AI",
    desc: "Daily, weekly, and monthly executive intelligence reports with downloadable PDF, CSV, and XLSX audit exports.",
    icon: FileSpreadsheet,
    tag: "Reporting",
  },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-tk-surface text-tk-text">
      <DisclaimerBanner />
      <Navbar />

      <main className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:py-20">
        <div className="rounded-3xl border border-tk-border bg-tk-bg p-8 shadow-card sm:p-12 lg:p-14">
          <div className="max-w-3xl">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-tk-accent/20 bg-tk-accent-soft px-3 py-1 text-xs font-semibold text-tk-accent">
              <Sparkles className="h-3.5 w-3.5" />
              Independent Trading Risk Intelligence Platform
            </span>
            <h1 className="mt-5 text-3xl font-semibold tracking-tight text-tk-text sm:text-5xl sm:leading-[1.12]">
              Know Your Real P&amp;L. Understand Your Mistakes. Protect Your Trading Discipline.
            </h1>
            <p className="mt-5 text-base leading-relaxed text-tk-muted sm:text-lg">
              TradeKavach AI operates independently of any single broker. Upload
              contract notes or tradebooks from Groww, Angel One, Zerodha, and
              Upstox to uncover charges leakage, audit FIFO profitability, and
              enforce verifiable risk discipline.
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link href="/register" className="tk-btn-primary px-6 py-3 text-sm">
                Create Trader Account
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link href="/login" className="tk-btn-secondary px-6 py-3 text-sm">
                Sign In to Terminal
              </Link>
            </div>

            <div className="mt-8 flex flex-wrap items-center gap-6 border-t border-tk-border pt-6 text-xs text-tk-muted">
              <span className="flex items-center gap-1.5">
                <Lock className="h-3.5 w-3.5 text-tk-positive" />
                Isolated Per-User Encryption
              </span>
              <span className="flex items-center gap-1.5">
                <BarChart3 className="h-3.5 w-3.5 text-tk-accent" />
                Exact Decimal Calculations
              </span>
              <span className="flex items-center gap-1.5">
                <ShieldAlert className="h-3.5 w-3.5 text-tk-warning" />
                Non-Advisory &amp; Zero Fabricated Quotes
              </span>
            </div>
          </div>
        </div>

        <section className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {MODULES.map((m) => {
            const Icon = m.icon;
            return (
              <div key={m.title} className="tk-card p-6 hover:border-tk-accent/35">
                <div className="flex items-center justify-between">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-tk-accent/20 bg-tk-accent-soft text-tk-accent">
                    <Icon className="h-5 w-5" />
                  </div>
                  <span className="rounded-full border border-tk-border bg-tk-surface px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-tk-muted">
                    {m.tag}
                  </span>
                </div>
                <h2 className="mt-4 text-base font-semibold text-tk-text">
                  {m.title}
                </h2>
                <p className="mt-2 text-xs leading-relaxed text-tk-muted">
                  {m.desc}
                </p>
              </div>
            );
          })}
        </section>
      </main>
    </div>
  );
}
