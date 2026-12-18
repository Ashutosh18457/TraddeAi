"use client";

import { ReactNode, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BarChart3,
  Brain,
  CandlestickChart,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";

interface AppShellProps {
  title: string;
  subtitle?: string;
  userEmail?: string | null;
  onLogout: () => void;
  isDemo?: boolean;
  onToggleDemo?: (demo: boolean) => void;
  actions?: ReactNode;
  children: ReactNode;
}

const NAV_GROUPS = [
  {
    label: "Terminal & Core",
    items: [
      { href: "/dashboard", label: "Overview & TrueProfit", icon: LayoutDashboard },
      { href: "/terminal", label: "Trading Terminal", icon: CandlestickChart },
      { href: "/ai-intelligence", label: "AI Intelligence", icon: Sparkles },
    ],
  },
  {
    label: "Analytics & Guardrails",
    items: [
      { href: "/trading-mirror", label: "TradingMirror AI", icon: Brain },
      { href: "/risk-kavach", label: "RiskKavach", icon: ShieldAlert },
      { href: "/option-lens", label: "OptionLens AI", icon: Activity },
      { href: "/trade-report", label: "TradeReport AI", icon: FileText },
    ],
  },
];

export function AppShell({
  title,
  subtitle,
  userEmail,
  onLogout,
  isDemo,
  onToggleDemo,
  actions,
  children,
}: AppShellProps) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);

  const sidebarBody = (
    <div className="flex h-full flex-col justify-between bg-tk-bg px-4 py-5">
      <div className="space-y-6">
        {/* Brand */}
        <Link href="/dashboard" className="flex items-center gap-2.5 px-2">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-tk-accent/20 bg-tk-accent-soft text-tk-accent">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <p className="text-[15px] font-semibold tracking-tight text-tk-text">
              TradeKavach <span className="text-tk-accent">AI</span>
            </p>
            <p className="text-[10px] font-medium uppercase tracking-wider text-tk-muted">
              Institutional Suite
            </p>
          </div>
        </Link>

        {/* Navigation Groups */}
        <nav className="space-y-5">
          {NAV_GROUPS.map((group) => (
            <div key={group.label}>
              <p className="mb-2 px-2.5 text-[10px] font-semibold uppercase tracking-wider text-tk-muted">
                {group.label}
              </p>
              <div className="space-y-1">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  const active = pathname === item.href;
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      onClick={() => setMobileOpen(false)}
                      className={`flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-medium transition ${
                        active
                          ? "bg-tk-accent-soft text-tk-accent shadow-sm ring-1 ring-tk-accent/15"
                          : "text-tk-muted hover:bg-tk-surface hover:text-tk-text"
                      }`}
                    >
                      <Icon
                        className={`h-4 w-4 shrink-0 ${
                          active ? "text-tk-accent" : "text-tk-muted"
                        }`}
                      />
                      <span>{item.label}</span>
                    </Link>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>
      </div>

      {/* Bottom Trust & Session */}
      <div className="space-y-3 border-t border-tk-border pt-4">
        <div className="rounded-xl border border-tk-border bg-tk-surface p-3 text-[11px] leading-relaxed text-tk-muted">
          <div className="mb-1 flex items-center gap-1.5 font-semibold text-tk-text">
            <BarChart3 className="h-3.5 w-3.5 text-tk-accent" />
            Non-Advisory Sandbox
          </div>
          Deterministic accounting &amp; self-defined risk analytics. No live tips or execution.
        </div>

        <div className="flex items-center justify-between gap-2 rounded-xl border border-tk-border bg-tk-bg px-3 py-2">
          <div className="min-w-0">
            <p className="text-[10px] uppercase tracking-wider text-tk-muted">
              Account
            </p>
            <p className="truncate text-xs font-medium text-tk-text">
              {userEmail || "Authenticated Trader"}
            </p>
          </div>
          <button
            onClick={onLogout}
            title="Sign out"
            className="rounded-lg p-1.5 text-tk-muted transition hover:bg-tk-negative-soft hover:text-tk-negative"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-tk-surface text-tk-text">
      {/* Desktop Left Sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-tk-border bg-tk-bg lg:block">
        {sidebarBody}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-tk-text/25 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
          />
          <div className="relative z-10 w-72 max-w-[82vw] border-r border-tk-border bg-tk-bg shadow-elevated">
            <button
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-4 rounded-lg p-1.5 text-tk-muted hover:bg-tk-surface"
              aria-label="Close navigation"
            >
              <X className="h-4 w-4" />
            </button>
            {sidebarBody}
          </div>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex min-h-screen flex-col lg:pl-64">
        {/* Minimalist White Top Navigation Bar */}
        <header className="sticky top-0 z-20 border-b border-tk-border bg-tk-bg/95 backdrop-blur">
          <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3.5 sm:px-6 lg:px-8">
            <div className="flex items-center gap-3">
              <button
                onClick={() => setMobileOpen(true)}
                className="rounded-xl border border-tk-border bg-tk-bg p-2 text-tk-text hover:bg-tk-surface lg:hidden"
                aria-label="Open navigation"
              >
                <Menu className="h-4 w-4" />
              </button>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="text-base font-semibold tracking-tight text-tk-text sm:text-lg">
                    {title}
                  </h1>
                  {isDemo !== undefined && (
                    <span
                      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                        isDemo
                          ? "border-tk-warning/25 bg-tk-warning-soft text-tk-warning"
                          : "border-tk-positive/25 bg-tk-positive-soft text-tk-positive"
                      }`}
                    >
                      {isDemo ? "DEMO DATASET" : "REAL UPLOADS"}
                    </span>
                  )}
                </div>
                {subtitle && (
                  <p className="text-xs text-tk-muted">{subtitle}</p>
                )}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {isDemo !== undefined && onToggleDemo && (
                <div className="inline-flex rounded-xl border border-tk-border bg-tk-surface p-0.5 text-xs">
                  <button
                    onClick={() => onToggleDemo(false)}
                    className={`rounded-lg px-3 py-1 font-medium transition ${
                      !isDemo
                        ? "bg-tk-bg text-tk-text shadow-sm"
                        : "text-tk-muted hover:text-tk-text"
                    }`}
                  >
                    Real Data
                  </button>
                  <button
                    onClick={() => onToggleDemo(true)}
                    className={`rounded-lg px-3 py-1 font-medium transition ${
                      isDemo
                        ? "bg-tk-bg text-tk-warning shadow-sm"
                        : "text-tk-muted hover:text-tk-text"
                    }`}
                  >
                    Demo View
                  </button>
                </div>
              )}
              {actions}
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 space-y-6 px-4 py-6 sm:px-6 lg:px-8">
          {children}
        </main>
      </div>
    </div>
  );
}
