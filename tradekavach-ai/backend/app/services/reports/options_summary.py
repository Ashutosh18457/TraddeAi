import json
from decimal import Decimal, ROUND_HALF_UP
from typing import List

from app.models.entities import OptionAnalysisSession, OptionScenarioResult, OptionStrategySession
from app.services.behaviour import TradeRecord

TWO = Decimal("0.01")


def _r2(val: Decimal) -> float:
    return float(val.quantize(TWO, rounding=ROUND_HALF_UP))


def compute_options_summary(
    trades: List[TradeRecord],
    analysis_sessions: List[OptionAnalysisSession],
    strategy_sessions: List[OptionStrategySession],
    scenario_results: List[OptionScenarioResult],
) -> dict:
    """Summarize actual F&O trade performance alongside user OptionLens simulations."""
    opt_trades = [t for t in trades if t.segment == "FNO_OPT"]
    if not opt_trades and not analysis_sessions and not strategy_sessions and not scenario_results:
        return {
            "status": "UNAVAILABLE",
            "options_trades_count": 0,
            "options_net_pnl": None,
            "greeks_snapshots_count": 0,
            "strategies_simulated": [],
            "scenario_runs_count": 0,
            "observations": ["No options trades or OptionLens sessions recorded in this period."],
        }

    opt_net = _r2(sum((t.net_pnl for t in opt_trades), Decimal("0"))) if opt_trades else None
    opt_gross = _r2(sum((t.gross_pnl for t in opt_trades), Decimal("0"))) if opt_trades else None

    greeks_snapshots = [s for s in analysis_sessions if s.analysis_type == "GREEKS"]
    theta_iv_sessions = [s for s in analysis_sessions if s.analysis_type in ("THETA_DECAY", "IMPLIED_VOL")]

    strategies_summary = []
    for st in strategy_sessions[:10]:
        summary = json.loads(st.summary_json)
        strategies_summary.append(
            {
                "strategy_code": st.strategy_code,
                "underlying": st.underlying_symbol,
                "max_profit": summary.get("max_profit"),
                "max_loss": summary.get("max_loss"),
                "data_source": st.data_source,
            }
        )

    observations = []
    if opt_trades and opt_net is not None:
        observations.append(f"Executed {len(opt_trades)} options trade(s) with Net P&L INR {opt_net:,.2f}.")
    if theta_iv_sessions:
        observations.append(f"Completed {len(theta_iv_sessions)} theoretical Theta/IV analysis session(s) (manual input).")
    if scenario_results:
        observations.append(f"Ran {len(scenario_results)} hypothetical What-If scenario simulation(s).")

    return {
        "status": "OK",
        "options_trades_count": len(opt_trades),
        "options_gross_pnl": opt_gross,
        "options_net_pnl": opt_net,
        "greeks_snapshots_count": len(greeks_snapshots),
        "theta_iv_sessions_count": len(theta_iv_sessions),
        "strategies_simulated": strategies_summary,
        "scenario_runs_count": len(scenario_results),
        "observations": observations,
    }
