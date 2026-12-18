from typing import List


def compute_discipline_score(
    total_trades: int,
    overtrading: dict,
    revenge: dict,
    sizing: dict,
    win_loss: dict,
    journal_count: int,
    max_daily_loss_rule: float,
    max_consec_losses_rule: int,
    daily_series: List[dict],
) -> dict:
    """Compute a transparent, rule-based Trading Discipline Score (0-100).

    Explicitly NOT a psychological or predictive metric. Requires >= 5 closed trades.
    """
    methodology = (
        "Deterministic weighted score (0-100) across 5 observable behavioural factors: "
        "Position Sizing Consistency (25), Risk Rule Adherence (25), Frequency Consistency (20), "
        "Post-Loss Discipline (20), and Journal Consistency (10). Requires at least 5 closed trades."
    )
    disclaimer = (
        "This score summarizes historical rule and consistency metrics only. "
        "It is not a scientifically validated psychological or predictive trading indicator."
    )

    if total_trades < 5:
        return {
            "score": None,
            "confidence": "INSUFFICIENT",
            "data_completeness_pct": round((total_trades / 5) * 100, 1),
            "methodology": methodology,
            "disclaimer": disclaimer,
            "components": [],
            "supporting_evidence": [
                f"Only {total_trades} closed trade(s) available. At least 5 closed trades are required to compute a meaningful discipline score."
            ],
            "observations": [
                "Import at least 5 closed trades to unlock your Trading Discipline Score."
            ],
        }

    # 1. Position Sizing Consistency (25 pts)
    cv = sizing.get("variation_cv", 0.0) or 0.0
    spikes = len(sizing.get("unusual_spikes", []))
    sizing_score = max(0, round(25 - min(15, cv * 12) - min(10, spikes * 4)))

    # 2. User-Defined Risk Adherence (25 pts)
    loss_breach_days = sum(1 for d in daily_series if float(d.get("net_pnl", 0)) <= -abs(max_daily_loss_rule))
    consec_breach = 1 if win_loss.get("max_consecutive_losses", 0) >= max_consec_losses_rule else 0
    risk_score = max(0, 25 - min(20, loss_breach_days * 10) - (consec_breach * 5))

    # 3. Trading Frequency Consistency (20 pts)
    over_days = len(overtrading.get("overtrading_days", []))
    freq_score = max(0, 20 - min(20, over_days * 7))

    # 4. Loss Recovery Behaviour Indicators (20 pts)
    revenge_events = revenge.get("flagged_events_count", 0)
    recovery_score = max(0, 20 - min(20, revenge_events * 6))

    # 5. Journal Consistency (10 pts)
    journal_ratio = min(1.0, journal_count / max(1, min(total_trades, 10)))
    journal_score = round(10 * journal_ratio)

    total_score = max(0, min(100, sizing_score + risk_score + freq_score + recovery_score + journal_score))

    confidence = "LOW" if total_trades < 15 else ("MEDIUM" if total_trades < 40 else "HIGH")
    completeness = min(100.0, round((total_trades / 30) * 100, 1))

    evidence = [
        f"Sizing variation (CV): {cv}, unusual size spikes (>2x median): {spikes}.",
        f"Days exceeding daily loss rule (INR {max_daily_loss_rule:,.0f}): {loss_breach_days}.",
        f"Days exceeding frequency baseline/limit: {over_days}.",
        f"Post-loss rapid/escalated entries observed: {revenge_events}.",
        f"Journal entries logged: {journal_count}.",
    ]

    observations = []
    if recovery_score < 14:
        observations.append("Reviewing your cooldown period after losing trades could improve consistency.")
    if sizing_score < 18:
        observations.append("Position sizing varied noticeably across trades; consider enforcing a fixed per-trade capital band.")
    if journal_score < 5:
        observations.append("Logging setup notes on more trades improves post-session review clarity.")
    if not observations:
        observations.append("Historical metrics show consistent adherence to sizing and trading frequency parameters.")

    return {
        "score": total_score,
        "confidence": confidence,
        "data_completeness_pct": completeness,
        "methodology": methodology,
        "disclaimer": disclaimer,
        "components": [
            {"name": "Position Sizing Consistency", "score": sizing_score, "max_score": 25},
            {"name": "User-Defined Risk Adherence", "score": risk_score, "max_score": 25},
            {"name": "Trading Frequency Consistency", "score": freq_score, "max_score": 20},
            {"name": "Loss Recovery Indicators", "score": recovery_score, "max_score": 20},
            {"name": "Journal Consistency", "score": journal_score, "max_score": 10},
        ],
        "supporting_evidence": evidence,
        "observations": observations,
    }
