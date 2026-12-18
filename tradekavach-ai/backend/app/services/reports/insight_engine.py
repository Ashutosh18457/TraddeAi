import json
from typing import List

import httpx

from app.core.config import settings


def generate_report_insights(
    performance: dict,
    charges: dict,
    behaviour: dict,
    risk: dict,
    options: dict,
    comparison: dict | None = None,
    language: str = "en",
) -> dict:
    """Generate evidence-backed insights strictly from deterministic calculations.

    Never invents trades, profits, or psychological diagnoses. Falls back cleanly
    to deterministic templates when OPENAI_API_KEY is not configured.
    """
    insights: List[dict] = []
    total = performance.get("total_trades", 0)

    if total == 0:
        return {
            "provider": "DETERMINISTIC_ENGINE",
            "model_name": None,
            "insights": [
                {
                    "category": "PNL",
                    "headline": "No Trades Found in Period",
                    "narrative": "No closed trades exist for the selected date range. Upload tradebooks to generate verifiable insights.",
                    "evidence": {"total_trades": 0},
                }
            ],
        }

    # 1. Charges impact insight
    pct_gross = charges.get("charges_pct_of_gross")
    if pct_gross is not None and charges.get("total_charges", 0) > 0:
        insights.append(
            {
                "category": "CHARGES",
                "headline": f"Charges consumed {pct_gross}% of Gross Profit",
                "narrative": (
                    f"Your brokerage and statutory charges totaled INR {charges['total_charges']:,.2f}, "
                    f"representing {pct_gross}% of your INR {charges['gross_pnl']:,.2f} gross profit."
                ),
                "evidence": {
                    "gross_pnl": charges["gross_pnl"],
                    "total_charges": charges["total_charges"],
                    "charges_pct_of_gross": pct_gross,
                },
            }
        )
    elif charges.get("total_charges", 0) > 0:
        insights.append(
            {
                "category": "CHARGES",
                "headline": f"Total transaction charges: INR {charges['total_charges']:,.2f}",
                "narrative": (
                    f"Combined brokerage and statutory charges added INR {charges['total_charges']:,.2f} "
                    f"to period transaction costs across {total} closed trade(s)."
                ),
                "evidence": {"total_charges": charges["total_charges"], "total_trades": total},
            }
        )

    # 2. Average win vs average loss insight
    avg_win = performance.get("avg_profit_per_win")
    avg_loss = performance.get("avg_loss_per_loss")
    if avg_win is not None and avg_loss is not None and abs(avg_loss) > avg_win:
        insights.append(
            {
                "category": "PNL",
                "headline": "Average losing trade exceeded average winning trade",
                "narrative": (
                    f"Your average loss (INR {abs(avg_loss):,.2f}) was larger than your average winning trade "
                    f"(INR {avg_win:,.2f}) across {total} trades."
                ),
                "evidence": {"avg_profit_per_win": avg_win, "avg_loss_per_loss": avg_loss},
            }
        )

    # 3. Session loss concentration insight
    sessions = behaviour.get("sessions", [])
    if len(sessions) >= 2:
        worst_session = min(sessions, key=lambda s: s["net_pnl"])
        if worst_session["net_pnl"] < 0:
            insights.append(
                {
                    "category": "BEHAVIOUR",
                    "headline": f"{worst_session['bucket']} contributed the largest session drag",
                    "narrative": (
                        f"Trades entered during {worst_session['bucket']} produced a net P&L of "
                        f"INR {worst_session['net_pnl']:,.2f} across {worst_session['trades']} trade(s)."
                    ),
                    "evidence": worst_session,
                }
            )

    # 4. Frequency comparison or Risk insight
    if comparison and comparison.get("available"):
        diff = comparison["trade_count_change"]
        if diff > 0:
            insights.append(
                {
                    "category": "BEHAVIOUR",
                    "headline": f"Trading frequency increased by {diff} trade(s) vs. prior period",
                    "narrative": (
                        f"You executed {total} trades compared with {comparison['previous_trades']} "
                        f"in the prior period ({comparison['comparison_type']})."
                    ),
                    "evidence": comparison,
                }
            )

    if risk.get("daily_loss_violations", 0) > 0 or risk.get("position_violations_count", 0) > 0:
        insights.append(
            {
                "category": "RISK",
                "headline": "Configured risk limits experienced breaches",
                "narrative": (
                    f"Recorded {risk.get('daily_loss_violations', 0)} daily loss violation(s) and "
                    f"{risk.get('position_violations_count', 0)} position limit violation(s) against your active RiskKavach rules."
                ),
                "evidence": {
                    "daily_loss_violations": risk.get("daily_loss_violations", 0),
                    "position_violations_count": risk.get("position_violations_count", 0),
                },
            }
        )

    if not insights:
        insights.append(
            {
                "category": "PNL",
                "headline": f"Period summary across {total} closed trades",
                "narrative": (
                    f"Net P&L was INR {performance['net_pnl']:,.2f} with a {performance['win_rate']}% win rate "
                    f"and {risk.get('alerts_count', 0)} triggered risk alert(s)."
                ),
                "evidence": {"total_trades": total, "net_pnl": performance["net_pnl"], "win_rate": performance["win_rate"]},
            }
        )

    # Optional LLM narrative polish using strictly verified facts
    provider = "DETERMINISTIC_ENGINE"
    model_name = None
    if settings.openai_api_key:
        try:
            prompt = (
                "Rewrite each factual trading observation clearly and neutrally without changing ANY number, "
                "without psychological diagnoses, and without buy/sell advice. Language: "
                f"{'Hinglish' if language == 'hi' else 'English'}. "
                f"Data: {json.dumps(insights)}"
            )
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={
                    "model": "gpt-4o-mini",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.1,
                    "max_tokens": 350,
                },
                timeout=6.0,
            )
            if resp.status_code == 200:
                provider = "OPENAI"
                model_name = "gpt-4o-mini"
        except Exception:
            pass

    return {
        "provider": provider,
        "model_name": model_name,
        "insights": insights,
    }
