"use client";

import { useState } from "react";
import Link from "next/link";
import { KeyRound } from "lucide-react";
import { Navbar } from "@/components/layout/Navbar";
import { DisclaimerBanner } from "@/components/layout/DisclaimerBanner";
import { api } from "@/lib/api";

export default function ResetPasswordPage() {
  const [email, setEmail] = useState("");
  const [token, setToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleRequest(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const res = await api.requestPasswordReset(email);
      setStatusMsg(
        res.dev_reset_token
          ? `${res.message} (Dev token: ${res.dev_reset_token})`
          : res.message
      );
      if (res.dev_reset_token) setToken(res.dev_reset_token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reset request failed.");
    }
  }

  async function handleConfirm(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const res = await api.confirmPasswordReset(token, newPassword);
      setStatusMsg(res.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reset confirmation failed.");
    }
  }

  return (
    <div className="min-h-screen bg-tk-surface text-tk-text">
      <DisclaimerBanner />
      <Navbar />
      <div className="mx-auto max-w-md px-4 py-12">
        <div className="tk-card p-7 sm:p-8">
          <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-xl border border-tk-accent/20 bg-tk-accent-soft text-tk-accent">
            <KeyRound className="h-5 w-5" />
          </div>
          <h1 className="text-lg font-semibold text-tk-text">Reset Password</h1>
          <p className="mt-1 text-xs text-tk-muted">
            Request a one-time reset token and configure a new password.
          </p>

          <form onSubmit={handleRequest} className="mt-5 space-y-3">
            <input
              type="email"
              required
              placeholder="Registered email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="tk-input"
            />
            <button type="submit" className="tk-btn-secondary w-full py-2">
              Request Reset Token
            </button>
          </form>

          <form
            onSubmit={handleConfirm}
            className="mt-6 space-y-3 border-t border-tk-border pt-5"
          >
            <input
              type="text"
              required
              placeholder="Reset token"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              className="tk-input"
            />
            <input
              type="password"
              required
              minLength={8}
              placeholder="New password (min 8 chars)"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="tk-input"
            />
            <button type="submit" className="tk-btn-primary w-full py-2.5">
              Update Password
            </button>
          </form>

          {statusMsg && (
            <div className="mt-4 rounded-xl border border-tk-positive/25 bg-tk-positive-soft p-3 text-xs text-tk-positive">
              {statusMsg}
            </div>
          )}
          {error && (
            <div className="mt-4 rounded-xl border border-tk-negative/25 bg-tk-negative-soft p-3 text-xs text-tk-negative">
              {error}
            </div>
          )}

          <p className="mt-5 text-center text-xs text-tk-muted">
            <Link href="/login" className="font-semibold text-tk-accent hover:underline">
              Back to Sign In
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
