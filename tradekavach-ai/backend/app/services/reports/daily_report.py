from app.services.reports.performance_analysis import compute_performance_analysis


def build_daily_section(performance: dict, behaviour: dict, risk: dict, options: dict) -> dict:
    """Structure Daily Trading Report specifics."""
    return {
        "report_granularity": "DAILY",
        "profit_and_loss": performance,
        "behaviour": behaviour,
        "risk": risk,
        "options": options,
    }
