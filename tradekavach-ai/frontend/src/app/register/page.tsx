"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { UserPlus } from "lucide-react";
import { Navbar } from "@/components/layout/Navbar";
import { DisclaimerBanner } from "@/components/layout/DisclaimerBanner";
import { api, setStoredToken } from "@/lib/api";

export default function RegisterPage() {
  const router = useRouter();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [preferredLanguage, setPreferredLanguage] = useState<"en" | "hi">("en");
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!acceptTerms) {
      setError("Please confirm non-advisory and data processing consent.");
      return;
    }
    setError(null);
    setLoading(true);
    try {
      const res = await api.register({
        email,
        full_name: fullName,
        password,
        preferred_language: preferredLanguage,
        accept_non_advisory_terms: acceptTerms,
      });
      setStoredToken(res.access_token);
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-tk-surface text-tk-text">
      <DisclaimerBanner />
      <Navbar />
      <div className="mx-auto max-w-md px-4 py-12">
        <div className="tk-card p-7 sm:p-8">
          <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-xl border border-tk-accent/20 bg-tk-accent-soft text-tk-accent">
            <UserPlus className="h-5 w-5" />
          </div>
          <h1 className="text-xl font-semibold text-tk-text">
            Create Trader Account
          </h1>
          <p className="mt-1 text-xs text-tk-muted">
            Independent trading analytics with user-controlled data deletion.
          </p>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-tk-text">
                Full Name
              </label>
              <input
                type="text"
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="tk-input"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-tk-text">
                Email Address
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="tk-input"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-tk-text">
                Password (min 8 chars)
              </label>
              <input
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="tk-input"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-tk-text">
                Report Language
              </label>
              <select
                value={preferredLanguage}
                onChange={(e) => setPreferredLanguage(e.target.value as "en" | "hi")}
                className="tk-input"
              >
                <option value="en">English</option>
                <option value="hi">Hinglish</option>
              </select>
            </div>

            <label className="flex items-start gap-2.5 text-xs text-tk-muted">
              <input
                type="checkbox"
                checked={acceptTerms}
                onChange={(e) => setAcceptTerms(e.target.checked)}
                className="mt-0.5 rounded border-tk-border text-tk-accent"
              />
              <span>
                I acknowledge TradeKavach AI is an educational risk-analytics
                platform (non-advisory, no buy/sell calls) and consent to
                processing my uploaded tradebooks.
              </span>
            </label>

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
              {loading ? "Creating account..." : "Create Account"}
            </button>
          </form>

          <p className="mt-5 border-t border-tk-border pt-4 text-center text-xs text-tk-muted">
            Already registered?{" "}
            <Link href="/login" className="font-semibold text-tk-accent hover:underline">
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
