import json
from typing import List, Optional

import httpx

from app.core.config import settings
from app.services.behaviour import TradeRecord
from app.services.behaviour.overtrading import analyze_overtrading
from app.services.behaviour.position_sizing import analyze_position_sizing
from app.services.behaviour.revenge_patterns import analyze_revenge_patterns
from app.services.behaviour.scoring import compute_discipline_score
from app.services.behaviour.time_analysis import analyze_time_performance
from app.services.behaviour.win_loss_analysis import analyze_win_loss


def generate_educational_explanations(
    overtrading: dict,
    revenge: dict,
    sizing: dict,
    win_loss: dict,
    time_perf: dict,
    discipline: dict,
    language: str = "en",
) -> dict:
    """Generate educational explanations strictly from calculated metrics.

    Uses optional LLM if OPENAI_API_KEY is configured, otherwise uses deterministic templates.
    Never invents numbers, never claims psychological certainty, never gives buy/sell tips.
    """
    deterministic = _deterministic_explanations(
        overtrading, revenge, sizing, win_loss, time_perf, discipline, language
    )

    if not settings.openai_api_key or win_loss.get("total_trades", 0) == 0:
        return {"source": "DETERMINISTIC_ENGINE", "explanations": deterministic}

    metrics_payload = {
        "total_trades": win_loss.get("total_trades"),
        "win_rate_pct": win_loss.get("win_rate"),
        "profit_factor": win_loss.get("profit_factor"),
        "max_consecutive_losses": win_loss.get("max_consecutive_losses"),
        "overtrading_days_count": len(overtrading.get("overtrading_days", [])),
        "revenge_flagged_events_count": revenge.get("flagged_events_count"),
        "avg_interval_after_loss_min": revenge.get("avg_interval_after_loss_min"),
        "post_loss_size_change_pct": sizing.get("post_loss_size_change_pct"),
        "discipline_score": discipline.get("score"),
    }

    prompt = (
        "You are an educational trading risk analytics narrator for TradeKavach AI. "
        "Given ONLY these verified historical metrics, write 3 concise, neutral observations "
        f"in {'Hinglish' if language == 'hi' else 'English'}. "
        "Do NOT invent any numbers, do NOT claim to know mental state, do NOT give buy/sell advice or promise profits. "
        f"Metrics: {json.dumps(metrics_payload)}"
    )

    try:
        resp = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={
                "model": "gpt-4o-mini",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.2,
                "max_tokens": 280,
            },
            timeout=6.0,
        )
        if resp.status_code == 200:
            text = resp.json()["choices"][0]["message"]["content"].strip()
            lines = [
                ln.lstrip("-•0123456789. ").replace("<", "").replace(">", "").strip()[:400]
                for ln in text.splitlines()
                if ln.strip()
            ]
            if lines and not any("guaranteed" in ln.lower() or "buy now" in ln.lower() for ln in lines):
                return {"source": "LLM_VERIFIED_METRICS", "explanations": lines[:4]}
    except Exception:
        pass

    return {"source": "DETERMINISTIC_ENGINE", "explanations": deterministic}


def _deterministic_explanations(
    overtrading: dict,
    revenge: dict,
    sizing: dict,
    win_loss: dict,
    time_perf: dict,
    discipline: dict,
    language: str,
) -> List[str]:
    total = win_loss.get("total_trades", 0)
    if total == 0:
        return [
            "No closed trades available in the selected range. Upload tradebooks to generate behavioural insights."
            if language != "hi"
            else "Selected range mein koi closed trades nahi mile. Behavioural insights dekhne ke liye tradebook upload karein."
        ]

    notes: List[str] = []
    pct_change = sizing.get("post_loss_size_change_pct")
    if pct_change is not None and pct_change > 15:
        notes.append(
            f"Your historical data shows position size increased by {pct_change}% following losing trades. Consider reviewing your predefined position sizing rules."
            if language != "hi"
            else f"Aapke historical data mein losing trades ke baad position size {pct_change}% badha hai. Apne predefined position sizing rules review karna helpful ho sakta hai."
        )

    rev_count = revenge.get("flagged_events_count", 0)
    if rev_count > 0:
        notes.append(
            f"Observed {rev_count} rapid or escalated re-entry event(s) after losing trades. Enforcing a cooldown window after losses can help protect discipline."
            if language != "hi"
            else f"Losing trades ke baad {rev_count} rapid ya size-escalated re-entry events dekhe gaye. Loss ke baad cooldown rule rakhna discipline protect kar sakta hai."
        )

    over_days = len(overtrading.get("overtrading_days", []))
    if over_days > 0:
        notes.append(
            f"Trading frequency exceeded your daily baseline/rule on {over_days} day(s), with an overall average of {overtrading.get('avg_trades_per_day')} trades/day."
            if language != "hi"
            else f"{over_days} din aapki trading frequency daily rule/baseline se zyada rahi (overall average {overtrading.get('avg_trades_per_day')} trades/day)."
        )

    sessions = time_perf.get("sessions", [])
    if len(sessions) >= 2:
        best = max(sessions, key=lambda s: s["net_pnl"])
        worst = min(sessions, key=lambda s: s["net_pnl"])
        if best["bucket"] != worst["bucket"]:
            notes.append(
                f"Session breakdown: strongest net performance occurred in {best['bucket']} (INR {best['net_pnl']:,.2f}), while {worst['bucket']} showed INR {worst['net_pnl']:,.2f}."
                if language != "hi"
                else f"Session breakdown: best net performance {best['bucket']} mein rahi (INR {best['net_pnl']:,.2f}), jabki {worst['bucket']} mein INR {worst['net_pnl']:,.2f} rahi."
            )

    if not notes:
        notes.append(
            f"Analyzed {total} closed trades with a {win_loss.get('win_rate')}% net win rate and {len(sizing.get('unusual_spikes', []))} unusual sizing spike(s)."
            if language != "hi"
            else f"{total} closed trades analyze kiye gaye: net win rate {win_loss.get('win_rate')}% aur {len(sizing.get('unusual_spikes', []))} unusual sizing spike(s) mile."
        )
    return notes


def run_full_behaviour_analysis(
    trades: List[TradeRecord],
    journal_count: int = 0,
    max_daily_loss_rule: float = 5000.0,
    max_trades_per_day_rule: int = 10,
    max_consec_losses_rule: int = 3,
    cooldown_minutes: int = 15,
    language: str = "en",
) -> dict:
    """Run all TradingMirror AI modules deterministically over a filtered set of TradeRecords."""
    overtrading = analyze_overtrading(trades, max_trades_per_day_rule=max_trades_per_day_rule)
    revenge = analyze_revenge_patterns(trades, cooldown_minutes=cooldown_minutes)
    sizing = analyze_position_sizing(trades)
    win_loss = analyze_win_loss(trades)
    time_perf = analyze_time_performance(trades)
    discipline = compute_discipline_score(
        total_trades=len(trades),
        overtrading=overtrading,
        revenge=revenge,
        sizing=sizing,
        win_loss=win_loss,
        journal_count=journal_count,
        max_daily_loss_rule=max_daily_loss_rule,
        max_consec_losses_rule=max_consec_losses_rule,
        daily_series=time_perf.get("daily", []),
    )
    ai_narrative = generate_educational_explanations(
        overtrading, revenge, sizing, win_loss, time_perf, discipline, language=language
    )

    return {
        "total_trades_analyzed": len(trades),
        "overtrading": overtrading,
        "revenge_patterns": revenge,
        "position_sizing": sizing,
        "win_loss": win_loss,
        "time_analysis": time_perf,
        "discipline_score": discipline,
        "ai_explanations": ai_narrative,
    }
