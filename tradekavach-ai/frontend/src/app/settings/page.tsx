"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { LogOut, ShieldCheck, Trash2 } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { api, getStoredToken, setStoredToken } from "@/lib/api";
import { BrokerCapability, UserProfile } from "@/lib/types";

export default function SettingsPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [brokers, setBrokers] = useState<BrokerCapability[]>([]);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!getStoredToken()) {
      router.push("/login");
      return;
    }
    Promise.all([api.me(), api.getBrokerCapabilities()])
      .then(([profile, caps]) => {
        setUser(profile);
        setBrokers(caps);
      })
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

  async function handleDeleteData() {
    if (!confirm("Permanently delete all your uploaded statements, trades, and reports?")) {
      return;
    }
    setError(null);
    setStatusMsg(null);
    try {
      await api.deleteTradingData();
      setStatusMsg("All your trading data has been permanently deleted.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete trading data.");
    }
  }

  return (
    <AppShell
      title="Settings"
      subtitle="Manage your account, broker connections, and privacy."
      userEmail={user?.email}
      onLogout={handleLogout}
    >
      {statusMsg && (
        <div className="rounded-2xl border border-[#16A37B]/25 bg-[#E8F7F2] px-4 py-3 text-sm text-[#16A37B]">
          {statusMsg}
        </div>
      )}
      {error && (
        <div className="rounded-2xl border border-[#DC5260]/25 bg-[#FEECEE] px-4 py-3 text-sm text-[#DC5260]">
          {error}
        </div>
      )}

      {/* Account */}
      <section className="rounded-2xl border border-[#E8EDF3] bg-white p-6 space-y-4">
        <h2 className="text-sm font-semibold text-[#182B49]">Account</h2>
        <div className="rounded-xl bg-[#F5F7FA] px-4 py-3 text-sm">
          <p className="text-xs text-[#78869A]">Signed in as</p>
          <p className="font-semibold text-[#182B49]">{user?.email || "..."}</p>
        </div>
        <button onClick={handleLogout} className="tk-btn-secondary">
          <LogOut className="h-3.5 w-3.5" />
          Sign out
        </button>
      </section>

      {/* Supported Brokers */}
      <section className="rounded-2xl border border-[#E8EDF3] bg-white p-6 space-y-4">
        <div>
          <h2 className="text-sm font-semibold text-[#182B49]">Supported Brokers</h2>
          <p className="text-xs text-[#78869A]">
            Statement upload works right away with no API keys needed.
          </p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          {brokers.map((b) => (
            <div
              key={b.broker_name}
              className="flex items-center justify-between rounded-xl border border-[#E8EDF3] bg-[#F5F7FA] px-4 py-3 text-sm"
            >
              <span className="font-medium text-[#182B49]">{b.display_name}</span>
              <span className="rounded-full bg-white px-2.5 py-0.5 text-[11px] font-semibold text-[#16A37B] ring-1 ring-[#E8EDF3]">
                {b.api_configured ? "Connected" : "Upload Ready"}
              </span>
            </div>
          ))}
        </div>
      </section>

      {/* Privacy & Data Control */}
      <section className="rounded-2xl border border-[#E8EDF3] bg-white p-6 space-y-4">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-[#16A37B]" />
          <h2 className="text-sm font-semibold text-[#182B49]">Privacy &amp; Data</h2>
        </div>
        <p className="text-xs leading-relaxed text-[#78869A]">
          Your uploaded broker statements are encrypted and strictly isolated to your account.
          You can permanently remove all trading records at any time.
        </p>
        <button
          onClick={handleDeleteData}
          className="inline-flex items-center gap-2 rounded-xl border border-[#DC5260]/25 bg-[#FEECEE] px-4 py-2.5 text-xs font-semibold text-[#DC5260] transition hover:bg-[#DC5260]/15"
        >
          <Trash2 className="h-3.5 w-3.5" />
          Delete All My Trading Data
        </button>
      </section>
    </AppShell>
  );
}
