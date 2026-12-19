"use client";

import { ReactNode, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BarChart2,
  FileText,
  Home,
  LogOut,
  Menu,
  Settings,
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

const PRIMARY_NAV = [
  { href: "/dashboard", label: "Home", icon: Home, match: ["/dashboard"] },
  {
    href: "/analysis",
    label: "My Analysis",
    icon: BarChart2,
    match: ["/analysis", "/terminal", "/ai-intelligence", "/trading-mirror", "/risk-kavach", "/option-lens"],
  },
  { href: "/trade-report", label: "My Reports", icon: FileText, match: ["/trade-report"] },
  { href: "/settings", label: "Settings", icon: Settings, match: ["/settings"] },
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
    <div className="flex h-full flex-col justify-between bg-white px-4 py-6">
      <div className="space-y-8">
        {/* Brand */}
        <Link href="/dashboard" className="flex items-center gap-2.5 px-2">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#182B49] text-white shadow-sm">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <p className="text-[15px] font-semibold tracking-tight text-[#182B49]">
              TradeKavach
            </p>
            <p className="text-[11px] text-[#78869A]">Simple Trading Insights</p>
          </div>
        </Link>

        {/* Primary Action */}
        <Link
          href="/analyse"
          onClick={() => setMobileOpen(false)}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#182B49] px-4 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-[#10203A] active:scale-[0.99]"
        >
          <Sparkles className="h-4 w-4" />
          Analyse My Trading
        </Link>

        {/* Minimal 4-Item Navigation */}
        <nav className="space-y-1" aria-label="Main navigation">
          {PRIMARY_NAV.map((item) => {
            const Icon = item.icon;
            const active = item.match.includes(pathname);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={`flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
                  active
                    ? "bg-[#F5F7FA] text-[#182B49] font-semibold"
                    : "text-[#64748B] hover:bg-[#F5F7FA]/70 hover:text-[#182B49]"
                }`}
              >
                <Icon
                  className={`h-4 w-4 shrink-0 ${
                    active ? "text-[#182B49]" : "text-[#94A3B8]"
                  }`}
                />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </div>

      {/* Clean Account Footer */}
      <div className="space-y-3 border-t border-[#E8EDF3] pt-4">
        <p className="px-2 text-[11px] leading-relaxed text-[#78869A]">
          Educational analytics only. No stock tips or live trading.
        </p>

        <div className="flex items-center justify-between gap-2 rounded-xl bg-[#F5F7FA] px-3 py-2.5">
          <div className="min-w-0">
            <p className="truncate text-xs font-semibold text-[#182B49]">
              {userEmail || "Your Account"}
            </p>
            <p className="text-[10px] text-[#78869A]">Private &amp; Encrypted</p>
          </div>
          <button
            onClick={onLogout}
            title="Sign out"
            aria-label="Sign out"
            className="rounded-lg p-1.5 text-[#78869A] transition hover:bg-[#FEECEE] hover:text-[#DC5260]"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#F5F7FA] text-[#182B49]">
      {/* Desktop Sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-[#E8EDF3] bg-white lg:block">
        {sidebarBody}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-[#182B49]/25 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
          />
          <div className="relative z-10 w-72 max-w-[82vw] border-r border-[#E8EDF3] bg-white shadow-xl">
            <button
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-4 rounded-lg p-1.5 text-[#78869A] hover:bg-[#F5F7FA]"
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
        <header className="sticky top-0 z-20 border-b border-[#E8EDF3] bg-white/95 backdrop-blur">
          <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-6 lg:px-8">
            <div className="flex items-center gap-3">
              <button
                onClick={() => setMobileOpen(true)}
                className="rounded-xl border border-[#E8EDF3] bg-white p-2 text-[#182B49] hover:bg-[#F5F7FA] lg:hidden"
                aria-label="Open navigation"
              >
                <Menu className="h-4 w-4" />
              </button>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="text-lg font-semibold tracking-tight text-[#182B49]">
                    {title}
                  </h1>
                  {isDemo !== undefined && isDemo && (
                    <span className="inline-flex items-center rounded-full bg-amber-50 px-2.5 py-0.5 text-[11px] font-medium text-amber-700 ring-1 ring-amber-200">
                      Sample Data
                    </span>
                  )}
                </div>
                {subtitle && (
                  <p className="text-xs text-[#78869A]">{subtitle}</p>
                )}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {isDemo !== undefined && onToggleDemo && (
                <div className="inline-flex rounded-xl border border-[#E8EDF3] bg-[#F5F7FA] p-0.5 text-xs">
                  <button
                    onClick={() => onToggleDemo(false)}
                    className={`rounded-lg px-3 py-1.5 font-medium transition ${
                      !isDemo
                        ? "bg-white text-[#182B49] shadow-sm"
                        : "text-[#78869A] hover:text-[#182B49]"
                    }`}
                  >
                    My Data
                  </button>
                  <button
                    onClick={() => onToggleDemo(true)}
                    className={`rounded-lg px-3 py-1.5 font-medium transition ${
                      isDemo
                        ? "bg-white text-amber-700 shadow-sm"
                        : "text-[#78869A] hover:text-[#182B49]"
                    }`}
                  >
                    Sample
                  </button>
                </div>
              )}
              {actions}
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-5xl flex-1 space-y-6 px-4 py-6 sm:px-6 lg:px-8">
          {children}
        </main>
      </div>
    </div>
  );
}
