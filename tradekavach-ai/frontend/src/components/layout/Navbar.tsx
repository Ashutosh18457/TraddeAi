"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ShieldCheck, LogOut, ArrowRight } from "lucide-react";

interface NavbarProps {
  userEmail?: string | null;
  onLogout?: () => void;
}

export function Navbar({ userEmail, onLogout }: NavbarProps) {
  const pathname = usePathname();
  const links = [
    { href: "/dashboard", label: "Dashboard" },
    { href: "/terminal", label: "Trading Terminal" },
    { href: "/ai-intelligence", label: "AI Intelligence" },
    { href: "/trading-mirror", label: "TradingMirror" },
    { href: "/risk-kavach", label: "RiskKavach" },
    { href: "/option-lens", label: "OptionLens" },
    { href: "/trade-report", label: "TradeReport" },
  ];

  return (
    <header className="sticky top-0 z-30 border-b border-tk-border bg-tk-bg/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
        <Link href="/" className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-tk-accent/20 bg-tk-accent-soft text-tk-accent">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div className="flex flex-col">
            <span className="text-[15px] font-semibold tracking-tight text-tk-text">
              TradeKavach <span className="text-tk-accent">AI</span>
            </span>
            <span className="text-[10px] font-medium uppercase tracking-wider text-tk-muted">
              Risk Intelligence Terminal
            </span>
          </div>
        </Link>

        <nav className="hidden items-center gap-1 lg:flex">
          {userEmail &&
            links.map((item) => {
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                    active
                      ? "bg-tk-accent-soft text-tk-accent"
                      : "text-tk-muted hover:bg-tk-surface hover:text-tk-text"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
        </nav>

        <div className="flex items-center gap-2.5">
          {userEmail ? (
            <>
              <span className="hidden text-xs font-medium text-tk-muted sm:inline">
                {userEmail}
              </span>
              {onLogout && (
                <button onClick={onLogout} className="tk-btn-secondary">
                  <LogOut className="h-3.5 w-3.5 text-tk-muted" />
                  Logout
                </button>
              )}
            </>
          ) : (
            <>
              <Link
                href="/login"
                className="rounded-xl px-3.5 py-2 text-xs font-medium text-tk-text transition hover:bg-tk-surface"
              >
                Sign In
              </Link>
              <Link href="/register" className="tk-btn-primary">
                Get Started
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
