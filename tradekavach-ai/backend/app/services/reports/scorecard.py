def compute_performance_scorecard(
    performance: dict,
    charges: dict,
    behaviour: dict,
    risk: dict,
) -> dict:
    """Compute a transparent multi-factor Trading Performance Scorecard (0-100).

    Does not penalize users for unavailable sub-metrics and returns None when < 5 closed trades exist.
    Not a scientifically validated predictive score.
    """
    methodology = (
        "Normalized weighted evaluation across available performance, cost-efficiency, "
        "risk-adherence, and behavioural consistency metrics. Unavailable components are excluded "
        "from the denominator rather than penalized. Requires at least 5 closed trades."
    )
    disclaimer = (
        "This scorecard summarizes historical realized metrics only. "
        "It is not a predictive indicator or investment advice."
    )

    total_trades = performance.get("total_trades", 0)
    if total_trades < 5:
        return {
            "overall_score": None,
            "confidence": "INSUFFICIENT",
            "methodology": methodology,
            "disclaimer": disclaimer,
            "components": [],
            "reason": f"Only {total_trades} closed trade(s) available; at least 5 closed trades required.",
        }

    components = []

    # 1. Net Profitability (20)
    net_pnl = performance.get("net_pnl", 0.0)
    gross_pnl = performance.get("gross_pnl", 0.0)
    if net_pnl > 0:
        prof_score = 20 if gross_pnl > 0 and (net_pnl / gross_pnl) >= 0.7 else 15
    elif net_pnl == 0:
        prof_score = 10
    else:
        prof_score = 5
    components.append({"name": "Net Profitability", "score": prof_score, "max_score": 20, "available": True})

    # 2. Win/Loss Consistency (15)
    win_rate = performance.get("win_rate", 0.0)
    avg_win = performance.get("avg_profit_per_win")
    avg_loss = performance.get("avg_loss_per_loss")
    wl_score = min(15, round((win_rate / 100.0) * 10) + (5 if (avg_win and avg_loss and avg_win >= abs(avg_loss)) else 2))
    components.append({"name": "Win/Loss Consistency", "score": wl_score, "max_score": 15, "available": True})

    # 3. Risk Management (20)
    loss_viol = risk.get("daily_loss_violations", 0)
    pos_viol = risk.get("position_violations_count", 0)
    risk_score = max(0, 20 - (loss_viol * 8) - (pos_viol * 4))
    components.append({"name": "Risk Management", "score": risk_score, "max_score": 20, "available": True})

    # 4. Position Sizing (15)
    cv = behaviour.get("sizing_variation_cv")
    if cv is not None:
        sizing_score = max(0, round(15 - min(15, cv * 10)))
        components.append({"name": "Position Sizing", "score": sizing_score, "max_score": 15, "available": True})

    # 5. Trading Discipline (15)
    disc_score_raw = behaviour.get("discipline_score")
    if disc_score_raw is not None:
        disc_component = round((disc_score_raw / 100.0) * 15)
        components.append({"name": "Trading Discipline", "score": disc_component, "max_score": 15, "available": True})

    # 6. Trading Frequency (10)
    over_days = behaviour.get("overtrading_days", 0)
    freq_score = max(0, 10 - over_days * 4)
    components.append({"name": "Trading Frequency", "score": freq_score, "max_score": 10, "available": True})

    # 7. Charges Efficiency (15)
    pct_gross = charges.get("charges_pct_of_gross")
    if pct_gross is not None:
        if pct_gross <= 15:
            chg_score = 15
        elif pct_gross <= 35:
            chg_score = 10
        elif pct_gross <= 60:
            chg_score = 5
        else:
            chg_score = 2
        components.append({"name": "Charges Efficiency", "score": chg_score, "max_score": 15, "available": True})

    earned = sum(c["score"] for c in components)
    possible = sum(c["max_score"] for c in components)
    overall = round((earned / possible) * 100) if possible > 0 else None
    confidence = "LOW" if total_trades < 15 else ("MEDIUM" if total_trades < 40 else "HIGH")

    return {
        "overall_score": overall,
        "confidence": confidence,
        "methodology": methodology,
        "disclaimer": disclaimer,
        "components": components,
        "reason": None,
    }
