"use client";

import { useState } from "react";
import { BookOpen, Pencil, Plus, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { ExecutedTrade, JournalEntry } from "@/lib/types";

interface TradingJournalPanelProps {
  entries: JournalEntry[];
  trades: ExecutedTrade[];
  onRefresh: () => void;
}

export function TradingJournalPanel({
  entries,
  trades,
  onRefresh,
}: TradingJournalPanelProps) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [executedTradeId, setExecutedTradeId] = useState<string>("");
  const [tradeDate, setTradeDate] = useState<string>(
    new Date().toISOString().slice(0, 10)
  );
  const [setupName, setSetupName] = useState("");
  const [entryReason, setEntryReason] = useState("");
  const [exitReason, setExitReason] = useState("");
  const [observations, setObservations] = useState("");
  const [notes, setNotes] = useState("");
  const [tagsRaw, setTagsRaw] = useState("");
  const [ruleFollowed, setRuleFollowed] = useState(true);
  const [tagFilter, setTagFilter] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function resetForm() {
    setEditingId(null);
    setExecutedTradeId("");
    setSetupName("");
    setEntryReason("");
    setExitReason("");
    setObservations("");
    setNotes("");
    setTagsRaw("");
    setRuleFollowed(true);
  }

  function startEdit(entry: JournalEntry) {
    setEditingId(entry.id);
    setExecutedTradeId(entry.executed_trade_id || "");
    setTradeDate(entry.trade_date);
    setSetupName(entry.setup_name || "");
    setEntryReason(entry.entry_reason || "");
    setExitReason(entry.exit_reason || "");
    setObservations(entry.observations || "");
    setNotes(entry.notes);
    setTagsRaw(entry.tags.join(", "));
    setRuleFollowed(entry.rule_followed);
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!notes.trim()) {
      setError("Journal notes are required.");
      return;
    }
    setSaving(true);
    setError(null);
    const tags = tagsRaw
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);

    try {
      if (editingId) {
        await api.updateJournal(editingId, {
          setup_name: setupName || undefined,
          entry_reason: entryReason || undefined,
          exit_reason: exitReason || undefined,
          observations: observations || undefined,
          notes,
          rule_followed: ruleFollowed,
          tags,
        });
      } else {
        await api.createJournal({
          executed_trade_id: executedTradeId || null,
          trade_date: tradeDate,
          setup_name: setupName || undefined,
          entry_reason: entryReason || undefined,
          exit_reason: exitReason || undefined,
          observations: observations || undefined,
          notes,
          rule_followed: ruleFollowed,
          tags,
        });
      }
      resetForm();
      onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save journal.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(id: string) {
    try {
      await api.deleteJournal(id);
      onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed.");
    }
  }

  const filteredEntries = tagFilter.trim()
    ? entries.filter((e) =>
        e.tags.some((t) => t.includes(tagFilter.trim().toLowerCase()))
      )
    : entries;

  return (
    <div className="grid gap-6 lg:grid-cols-5">
      <form
        onSubmit={handleSubmit}
        className="space-y-3 rounded-2xl border border-tk-border bg-tk-surface p-4 lg:col-span-2"
      >
        <div className="flex items-center justify-between">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-tk-text">
            <BookOpen className="h-4 w-4 text-tk-accent" />
            {editingId ? "Edit Journal Entry" : "New Trading Journal Entry"}
          </h3>
          {editingId && (
            <button
              type="button"
              onClick={resetForm}
              className="text-xs font-medium text-tk-muted hover:text-tk-text"
            >
              Cancel Edit
            </button>
          )}
        </div>

        <div className="grid grid-cols-2 gap-2.5">
          <div>
            <label className="mb-1 block text-[11px] font-medium text-tk-muted">
              Trade Date
            </label>
            <input
              type="date"
              value={tradeDate}
              onChange={(e) => setTradeDate(e.target.value)}
              className="tk-input py-1.5 text-xs"
            />
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-medium text-tk-muted">
              Link Executed Trade
            </label>
            <select
              value={executedTradeId}
              onChange={(e) => setExecutedTradeId(e.target.value)}
              className="tk-input py-1.5 text-xs"
            >
              <option value="">General Session Note</option>
              {trades.slice(0, 50).map((t) => (
                <option key={t.id} value={t.id}>
                  {t.symbol} ({t.net_pnl >= 0 ? "+" : "-"}₹
                  {Math.abs(t.net_pnl)})
                </option>
              ))}
            </select>
          </div>
        </div>

        <input
          type="text"
          placeholder="Setup Name (e.g. VWAP Pullback, ORB)"
          value={setupName}
          onChange={(e) => setSetupName(e.target.value)}
          className="tk-input py-1.5 text-xs"
        />
        <input
          type="text"
          placeholder="Entry Reason"
          value={entryReason}
          onChange={(e) => setEntryReason(e.target.value)}
          className="tk-input py-1.5 text-xs"
        />
        <input
          type="text"
          placeholder="Exit Reason"
          value={exitReason}
          onChange={(e) => setExitReason(e.target.value)}
          className="tk-input py-1.5 text-xs"
        />
        <textarea
          rows={2}
          required
          placeholder="Key Notes (required)"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          className="tk-input py-1.5 text-xs"
        />
        <input
          type="text"
          placeholder="Personal Observations"
          value={observations}
          onChange={(e) => setObservations(e.target.value)}
          className="tk-input py-1.5 text-xs"
        />
        <input
          type="text"
          placeholder="Tags (comma-separated: expiry, disciplined)"
          value={tagsRaw}
          onChange={(e) => setTagsRaw(e.target.value)}
          className="tk-input py-1.5 text-xs"
        />

        <label className="flex items-center gap-2 text-xs text-tk-text">
          <input
            type="checkbox"
            checked={ruleFollowed}
            onChange={(e) => setRuleFollowed(e.target.checked)}
            className="rounded border-tk-border text-tk-accent"
          />
          Followed predefined risk rules
        </label>

        {error && <p className="text-xs text-tk-negative">{error}</p>}

        <button type="submit" disabled={saving} className="tk-btn-primary w-full">
          <Plus className="h-3.5 w-3.5" />
          {saving ? "Saving..." : editingId ? "Update Entry" : "Save Journal Entry"}
        </button>
      </form>

      <div className="space-y-3 lg:col-span-3">
        <div className="flex items-center justify-between gap-3">
          <h3 className="text-sm font-semibold text-tk-text">
            Previous Journal Sessions ({filteredEntries.length})
          </h3>
          <input
            type="text"
            placeholder="Filter by tag..."
            value={tagFilter}
            onChange={(e) => setTagFilter(e.target.value)}
            className="tk-input w-44 py-1 text-xs"
          />
        </div>

        {filteredEntries.length === 0 ? (
          <div className="rounded-xl border border-dashed border-tk-border bg-tk-surface p-8 text-center text-xs text-tk-muted">
            No journal entries logged yet. Document setups and post-session observations to build historical discipline context.
          </div>
        ) : (
          <div className="space-y-2.5">
            {filteredEntries.map((entry) => (
              <div
                key={entry.id}
                className="rounded-xl border border-tk-border bg-tk-bg p-3.5 text-xs shadow-sm"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <span className="font-semibold text-tk-text">
                      {entry.setup_name || "Session Note"}
                    </span>
                    {entry.trade_symbol && (
                      <span className="ml-2 rounded-md bg-tk-accent-soft px-1.5 py-0.5 text-[10px] font-semibold text-tk-accent">
                        {entry.trade_symbol}
                      </span>
                    )}
                    <span className="ml-2 text-[11px] text-tk-muted">
                      {entry.trade_date}
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        entry.rule_followed
                          ? "bg-tk-positive-soft text-tk-positive"
                          : "bg-tk-negative-soft text-tk-negative"
                      }`}
                    >
                      {entry.rule_followed ? "Rule Followed" : "Rule Broken"}
                    </span>
                    <button
                      onClick={() => startEdit(entry)}
                      className="text-tk-muted transition hover:text-tk-text"
                      aria-label="Edit journal"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                    </button>
                    <button
                      onClick={() => handleDelete(entry.id)}
                      className="text-tk-muted transition hover:text-tk-negative"
                      aria-label="Delete journal"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
                <p className="mt-2 text-tk-text">{entry.notes}</p>
                {(entry.entry_reason || entry.exit_reason || entry.observations) && (
                  <p className="mt-1.5 text-[11px] text-tk-muted">
                    {entry.entry_reason && `Entry: ${entry.entry_reason} • `}
                    {entry.exit_reason && `Exit: ${entry.exit_reason} • `}
                    {entry.observations && `Obs: ${entry.observations}`}
                  </p>
                )}
                {entry.tags.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {entry.tags.map((tg) => (
                      <span
                        key={tg}
                        className="rounded-md border border-tk-border bg-tk-surface px-2 py-0.5 text-[10px] text-tk-muted"
                      >
                        #{tg}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
