"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Lock } from "lucide-react";
import { Navbar } from "@/components/layout/Navbar";
import { DisclaimerBanner } from "@/components/layout/DisclaimerBanner";
import { api, setStoredToken } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await api.login({ email, password });
      setStoredToken(res.access_token);
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-tk-surface text-tk-text">
      <DisclaimerBanner />
      <Navbar />
      <div className="mx-auto max-w-md px-4 py-14">
        <div className="tk-card p-7 sm:p-8">
          <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-xl border border-tk-accent/20 bg-tk-accent-soft text-tk-accent">
            <Lock className="h-5 w-5" />
          </div>
          <h1 className="text-xl font-semibold text-tk-text">
            Sign in to TradeKavach AI
          </h1>
          <p className="mt-1 text-xs text-tk-muted">
            Access your isolated trading analytics, risk guardrails, and TrueProfit terminal.
          </p>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-tk-text">
                Email Address
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="trader@example.com"
                className="tk-input"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-tk-text">
                Password
              </label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="tk-input"
              />
            </div>

            {error && (
              <div className="rounded-xl border border-tk-negative/25 bg-tk-negative-soft p-3 text-xs text-tk-negative">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="tk-btn-primary w-full py-2.5 text-sm"
            >
              {loading ? "Signing in..." : "Sign In"}
            </button>
          </form>

          <div className="mt-5 flex items-center justify-between border-t border-tk-border pt-4 text-xs text-tk-muted">
            <Link href="/reset-password" className="font-medium text-tk-accent hover:underline">
              Forgot password?
            </Link>
            <Link href="/register" className="font-medium text-tk-text hover:underline">
              Create account
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
