"use client";

import { useState } from "react";
import { Upload, X } from "lucide-react";
import { api } from "@/lib/api";

interface UploadTradebookModalProps {
  open: boolean;
  onClose: () => void;
  onUploaded: () => void;
}

export function UploadTradebookModal({
  open,
  onClose,
  onUploaded,
}: UploadTradebookModalProps) {
  const [file, setFile] = useState<File | null>(null);
  const [broker, setBroker] = useState("groww");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) {
      setError("Please select a .csv or .xlsx tradebook file.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      await api.uploadTradebook(file, broker);
      onUploaded();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-tk-text/30 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-2xl border border-tk-border bg-tk-bg p-6 shadow-elevated">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-tk-text">
            Import Broker Tradebook
          </h2>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-tk-muted transition hover:bg-tk-surface hover:text-tk-text"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="mt-1 text-xs text-tk-muted">
          Upload .csv or .xlsx tradebook exports from Groww, Angel One, Zerodha,
          or Upstox. Max size 10 MB.
        </p>

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          <div>
            <label className="mb-1 block text-xs font-medium text-tk-text">
              Broker Source
            </label>
            <select
              value={broker}
              onChange={(e) => setBroker(e.target.value)}
              className="tk-input"
            >
              <option value="groww">Groww</option>
              <option value="angelone">Angel One</option>
              <option value="zerodha">Zerodha</option>
              <option value="upstox">Upstox</option>
              <option value="generic">Generic / Other</option>
            </select>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-tk-text">
              Tradebook File (.csv / .xlsx)
            </label>
            <input
              type="file"
              accept=".csv,.xlsx"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="w-full rounded-xl border border-tk-border bg-tk-surface p-2 text-xs text-tk-muted file:mr-3 file:rounded-lg file:border-0 file:bg-tk-accent-soft file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-tk-accent"
            />
          </div>

          {error && (
            <div className="rounded-xl border border-tk-negative/25 bg-tk-negative-soft p-2.5 text-xs text-tk-negative">
              {error}
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} className="tk-btn-secondary">
              Cancel
            </button>
            <button type="submit" disabled={loading} className="tk-btn-primary">
              <Upload className="h-3.5 w-3.5" />
              {loading ? "Parsing & Matching..." : "Import & Analyze"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
