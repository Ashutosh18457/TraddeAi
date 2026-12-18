import json
from dataclasses import asdict
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.adapters.options_market_data import options_market_adapter
from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import (
    OptionAnalysisSession,
    OptionCalculationHistory,
    OptionMarketSnapshot,
    OptionScenarioResult,
    OptionStrategySession,
    User,
)
from app.schemas.options import (
    GreeksRequest,
    HistorySaveRequest,
    ImpliedVolatilityRequest,
    PayoffRequest,
    ScenarioRequest,
    StrategySimulateRequest,
    ThetaDecayRequest,
)
from app.services.audit import record_audit_event
from app.services.options.greeks import calculate_greeks
from app.services.options.implied_volatility import analyze_iv_context
from app.services.options.options_validation import OptionsValidationError, validate_option_inputs
from app.services.options.payoff_engine import OptionLeg, simulate_payoff
from app.services.options.scenario_engine import run_what_if_scenarios
from app.services.options.strategy_builder import STRATEGY_CATALOG, build_and_simulate_strategy
from app.services.options.theta_decay import analyze_theta_decay

router = APIRouter(prefix="/options", tags=["OptionLens AI"])


def _handle_validation(exc: OptionsValidationError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/health")
def options_health(current_user: User = Depends(get_current_user)):
    """Check OptionLens calculation engine status and market data provider availability."""
    providers = [asdict(p) for p in options_market_adapter.list_providers()]
    live_configured = any(p["configured"] and p["data_mode"] == "LIVE" for p in providers)
    return {
        "status": "ok",
        "module": "OptionLens AI",
        "model": "BLACK_SCHOLES_MERTON_EUROPEAN",
        "manual_mode_ready": True,
        "live_feed_configured": live_configured,
        "providers": providers,
    }


@router.post("/greeks")
def compute_greeks(
    payload: GreeksRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Calculate theoretical European Black-Scholes option price and Greeks."""
    try:
        inp = validate_option_inputs(
            spot=payload.spot,
            strike=payload.strike,
            option_type=payload.option_type,
            volatility=payload.volatility,
            risk_free_rate=payload.risk_free_rate,
            dividend_yield=payload.dividend_yield,
            days_to_expiry=payload.days_to_expiry,
            expiry_datetime=payload.expiry_datetime,
        )
    except OptionsValidationError as exc:
        raise _handle_validation(exc)

    result = calculate_greeks(inp)
    db.add(
        OptionAnalysisSession(
            user_id=current_user.id,
            analysis_type="GREEKS",
            underlying_symbol=payload.underlying_symbol.upper(),
            inputs_json=payload.model_dump_json(),
            results_json=json.dumps(result),
            data_source="MANUAL_INPUT",
        )
    )
    db.commit()
    return {"underlying_symbol": payload.underlying_symbol.upper(), "data_source": "MANUAL_INPUT", **result}


@router.post("/theta-decay")
def compute_theta_decay(
    payload: ThetaDecayRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Model theoretical option time-value decay as expiry approaches."""
    try:
        result = analyze_theta_decay(
            spot=payload.spot,
            strike=payload.strike,
            option_type=payload.option_type,
            days_to_expiry=payload.days_to_expiry,
            volatility=payload.volatility,
            risk_free_rate=payload.risk_free_rate,
            dividend_yield=payload.dividend_yield,
            comparison_expiries_days=payload.comparison_expiries_days,
        )
    except OptionsValidationError as exc:
        raise _handle_validation(exc)

    db.add(
        OptionAnalysisSession(
            user_id=current_user.id,
            analysis_type="THETA_DECAY",
            underlying_symbol=payload.underlying_symbol.upper(),
            inputs_json=payload.model_dump_json(),
            results_json=json.dumps(result),
            data_source="MANUAL_INPUT",
        )
    )
    db.commit()
    return {"underlying_symbol": payload.underlying_symbol.upper(), "data_source": "MANUAL_INPUT", **result}


@router.post("/implied-volatility")
def compute_implied_volatility(
    payload: ImpliedVolatilityRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Solve implied volatility from observed option price and compare against genuine stored snapshots."""
    sym = payload.underlying_symbol.upper()
    historical_rows = (
        db.query(OptionMarketSnapshot)
        .filter(
            OptionMarketSnapshot.user_id == current_user.id,
            OptionMarketSnapshot.underlying_symbol == sym,
        )
        .order_by(OptionMarketSnapshot.observed_at.desc())
        .limit(252)
        .all()
    )
    historical_ivs = [float(r.implied_volatility) for r in historical_rows]

    try:
        result = analyze_iv_context(
            market_price=payload.market_price,
            spot=payload.spot,
            strike=payload.strike,
            option_type=payload.option_type,
            days_to_expiry=payload.days_to_expiry,
            risk_free_rate=payload.risk_free_rate,
            dividend_yield=payload.dividend_yield,
            strike_quotes=[q.model_dump() for q in payload.strike_quotes] if payload.strike_quotes else None,
            expiry_quotes=[q.model_dump() for q in payload.expiry_quotes] if payload.expiry_quotes else None,
            historical_ivs=historical_ivs,
        )
    except OptionsValidationError as exc:
        raise _handle_validation(exc)

    if payload.save_snapshot:
        db.add(
            OptionMarketSnapshot(
                user_id=current_user.id,
                underlying_symbol=sym,
                spot_price=Decimal(str(payload.spot)),
                strike_price=Decimal(str(payload.strike)),
                implied_volatility=Decimal(str(result["implied_volatility"])),
                data_source="MANUAL_INPUT",
            )
        )

    db.add(
        OptionAnalysisSession(
            user_id=current_user.id,
            analysis_type="IMPLIED_VOL",
            underlying_symbol=sym,
            inputs_json=payload.model_dump_json(),
            results_json=json.dumps(result),
            data_source="MANUAL_INPUT",
        )
    )
    db.commit()
    return {"underlying_symbol": sym, "data_source": "MANUAL_INPUT", **result}


@router.post("/payoff")
def compute_payoff(
    payload: PayoffRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Simulate deterministic Decimal expiry payoff and optional theoretical current MTM."""
    try:
        legs = [
            OptionLeg(
                option_type=l.option_type.upper(),
                side=l.side.upper(),
                strike=Decimal(str(l.strike)),
                premium=Decimal(str(l.premium)),
                quantity=Decimal(str(l.quantity)),
            )
            for l in payload.legs
        ]
        result = simulate_payoff(
            legs=legs,
            current_spot=payload.current_spot,
            days_to_expiry=payload.days_to_expiry,
            volatility=payload.volatility,
            risk_free_rate=payload.risk_free_rate,
            dividend_yield=payload.dividend_yield,
        )
    except OptionsValidationError as exc:
        raise _handle_validation(exc)

    db.add(
        OptionAnalysisSession(
            user_id=current_user.id,
            analysis_type="PAYOFF",
            underlying_symbol=payload.underlying_symbol.upper(),
            inputs_json=payload.model_dump_json(),
            results_json=json.dumps(result),
            data_source="MANUAL_INPUT",
        )
    )
    db.commit()
    return {"underlying_symbol": payload.underlying_symbol.upper(), "data_source": "MANUAL_INPUT", **result}


@router.post("/scenario")
def compute_scenarios(
    payload: ScenarioRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Run hypothetical What-If scenarios on spot, IV, DTE, and risk-free rate."""
    try:
        result = run_what_if_scenarios(
            spot=payload.spot,
            strike=payload.strike,
            option_type=payload.option_type,
            days_to_expiry=payload.days_to_expiry,
            volatility=payload.volatility,
            risk_free_rate=payload.risk_free_rate,
            dividend_yield=payload.dividend_yield,
            custom_spot_shift_pct=payload.custom_spot_shift_pct,
            custom_iv_shift_pct=payload.custom_iv_shift_pct,
            custom_days_elapsed=payload.custom_days_elapsed,
            custom_rate_shift_pct=payload.custom_rate_shift_pct,
        )
    except OptionsValidationError as exc:
        raise _handle_validation(exc)

    db.add(
        OptionScenarioResult(
            user_id=current_user.id,
            underlying_symbol=payload.underlying_symbol.upper(),
            base_inputs_json=payload.model_dump_json(),
            scenarios_json=json.dumps(result),
            data_source="HYPOTHETICAL_SIMULATION",
        )
    )
    db.commit()
    return {"underlying_symbol": payload.underlying_symbol.upper(), **result}


@router.get("/strategies")
def list_strategies(current_user: User = Depends(get_current_user)):
    """Return educational catalog of supported multi-leg options strategies."""
    return {
        "strategies": list(STRATEGY_CATALOG.values()),
        "educational_note": "Educational reference templates only. Not suitability advice.",
    }


@router.post("/strategies/simulate")
def simulate_strategy(
    payload: StrategySimulateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Simulate an educational multi-leg strategy payoff and breakevens."""
    try:
        result = build_and_simulate_strategy(
            strategy_code=payload.strategy_code,
            spot=payload.spot,
            step_width=payload.step_width,
            quantity=payload.quantity,
            days_to_expiry=payload.days_to_expiry,
            volatility=payload.volatility,
            risk_free_rate=payload.risk_free_rate,
            dividend_yield=payload.dividend_yield,
            custom_legs=[l.model_dump() for l in payload.custom_legs] if payload.custom_legs else None,
        )
    except OptionsValidationError as exc:
        raise _handle_validation(exc)

    db.add(
        OptionStrategySession(
            user_id=current_user.id,
            strategy_code=payload.strategy_code.upper(),
            underlying_symbol=payload.underlying_symbol.upper(),
            legs_json=json.dumps(result["legs"]),
            summary_json=json.dumps(
                {
                    "net_premium": result["net_premium"],
                    "max_profit": result["max_profit"],
                    "max_loss": result["max_loss"],
                    "breakeven_points": result["breakeven_points"],
                }
            ),
            data_source=result["premium_source"],
        )
    )
    db.commit()
    return {"underlying_symbol": payload.underlying_symbol.upper(), **result}


@router.get("/history")
def list_calculation_history(
    category: Optional[str] = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List saved OptionLens calculation history strictly scoped to the authenticated user."""
    query = db.query(OptionCalculationHistory).filter(OptionCalculationHistory.user_id == current_user.id)
    if category:
        query = query.filter(OptionCalculationHistory.category == category.upper())
    rows = query.order_by(OptionCalculationHistory.created_at.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "category": r.category,
            "title": r.title,
            "inputs": json.loads(r.inputs_json),
            "outputs": json.loads(r.outputs_json),
            "model_version": r.model_version,
            "data_source": r.data_source,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/history", status_code=status.HTTP_201_CREATED)
def save_calculation_history(
    payload: HistorySaveRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Explicitly save an OptionLens calculation snapshot to the user's history."""
    row = OptionCalculationHistory(
        user_id=current_user.id,
        category=payload.category,
        title=payload.title.strip(),
        inputs_json=json.dumps(payload.inputs),
        outputs_json=json.dumps(payload.outputs),
        data_source=payload.data_source,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    record_audit_event(
        db,
        action="OPTIONLENS_HISTORY_SAVED",
        user_id=current_user.id,
        resource_type="option_calculation_history",
        resource_id=row.id,
    )
    return {
        "id": row.id,
        "category": row.category,
        "title": row.title,
        "data_source": row.data_source,
        "created_at": row.created_at,
    }
