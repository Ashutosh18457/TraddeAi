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
    { href: "/dashboard", label: "Home" },
    { href: "/analysis", label: "My Analysis" },
    { href: "/trade-report", label: "My Reports" },
    { href: "/settings", label: "Settings" },
  ];

  return (
    <header className="sticky top-0 z-30 border-b border-[#E8EDF3] bg-white/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
        <Link href={userEmail ? "/dashboard" : "/"} className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#182B49] text-white">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <span className="text-[15px] font-semibold tracking-tight text-[#182B49]">
            TradeKavach
          </span>
        </Link>

        <nav className="hidden items-center gap-1 md:flex" aria-label="Primary">
          {userEmail &&
            links.map((item) => {
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`rounded-lg px-3.5 py-2 text-sm font-medium transition ${
                    active
                      ? "bg-[#F5F7FA] text-[#182B49]"
                      : "text-[#64748B] hover:bg-[#F5F7FA]/70 hover:text-[#182B49]"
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
              <span className="hidden text-xs font-medium text-[#78869A] sm:inline">
                {userEmail}
              </span>
              {onLogout && (
                <button onClick={onLogout} className="tk-btn-secondary">
                  <LogOut className="h-3.5 w-3.5 text-[#78869A]" />
                  Sign out
                </button>
              )}
            </>
          ) : (
            <>
              <Link
                href="/login"
                className="rounded-xl px-3.5 py-2 text-sm font-medium text-[#182B49] transition hover:bg-[#F5F7FA]"
              >
                Sign In
              </Link>
              <Link
                href="/register"
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#182B49] px-4 py-2 text-sm font-semibold text-white transition hover:bg-[#10203A]"
              >
                Get Started
                <ArrowRight className="h-4 w-4" />
              </Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
