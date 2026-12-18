"""Standalone CLI for Phase 9 Quantitative Intelligence Engine (`amie`)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional, Sequence

from amie.backtest import run_backtest
from amie.config import load_config
from amie.data import CSVBarSource, OHLCValidationError, generate_synthetic_ohlc
from amie.validation import evaluate_model


def _write_json(payload: dict, output_path: Optional[str]) -> None:
    text = json.dumps(payload, indent=2)
    if output_path:
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
        print(f"Report written to {dest}")
    else:
        print(text)


def _cmd_validate_data(args: argparse.Namespace) -> int:
    source = CSVBarSource(args.data_dir)
    try:
        df = source.load(args.symbol)
    except (OHLCValidationError, FileNotFoundError) as exc:
        print(f"VALIDATION FAILED [{args.symbol}]: {exc}")
        return 1

    summary = {
        "status": "VALID",
        "symbol": args.symbol,
        "rows": int(len(df)),
        "first_timestamp": str(df["timestamp"].iloc[0]),
        "last_timestamp": str(df["timestamp"].iloc[-1]),
    }
    _write_json(summary, args.output)
    return 0


def _cmd_evaluate(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    df = CSVBarSource(args.data_dir).load(args.symbol)
    report = evaluate_model(df, args.symbol, args.model, cfg)
    _write_json(report, args.output)
    return 0


def _cmd_backtest(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    df = CSVBarSource(args.data_dir).load(args.symbol)
    report = run_backtest(df, args.symbol, args.model, cfg)
    _write_json(report, args.output)
    return 0


def _cmd_sample(args: argparse.Namespace) -> int:
    out_dir = Path(args.data_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for sym in ("EURUSD", "NIFTY50"):
        dest = out_dir / f"{sym}.csv"
        if dest.exists() and not args.force:
            print(f"Skipping existing file: {dest} (pass --force to overwrite)")
            continue
        df = generate_synthetic_ohlc(sym, bars=args.bars, seed=args.seed)
        df.to_csv(dest, index=False)
        print(f"Generated synthetic fixture: {dest} ({len(df)} bars)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="amie",
        description="TradeKavach AI — Phase 9 Quantitative Intelligence Engine CLI (paper-only)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate-data", help="Strictly validate OHLC CSV file for a symbol.")
    p_val.add_argument("--symbol", required=True, choices=["EURUSD", "NIFTY50"])
    p_val.add_argument("--data-dir", default="data")
    p_val.add_argument("--output", default=None)
    p_val.set_defaults(func=_cmd_validate_data)

    p_eval = sub.add_parser("evaluate", help="Run purged walk-forward ML evaluation.")
    p_eval.add_argument("--symbol", required=True, choices=["EURUSD", "NIFTY50"])
    p_eval.add_argument("--model", required=True, choices=["random_forest", "xgboost"])
    p_eval.add_argument("--data-dir", default="data")
    p_eval.add_argument("--config", default=None)
    p_eval.add_argument("--output", default=None)
    p_eval.set_defaults(func=_cmd_evaluate)

    p_bt = sub.add_parser("backtest", help="Run deterministic next-open paper backtest.")
    p_bt.add_argument("--symbol", required=True, choices=["EURUSD", "NIFTY50"])
    p_bt.add_argument("--model", required=True, choices=["random_forest", "xgboost"])
    p_bt.add_argument("--data-dir", default="data")
    p_bt.add_argument("--config", default=None)
    p_bt.add_argument("--output", default=None)
    p_bt.set_defaults(func=_cmd_backtest)

    p_sample = sub.add_parser("sample", help="Generate synthetic EURUSD & NIFTY50 OHLC fixtures.")
    p_sample.add_argument("--data-dir", default="data")
    p_sample.add_argument("--bars", type=int, default=360)
    p_sample.add_argument("--seed", type=int, default=42)
    p_sample.add_argument("--force", action="store_true")
    p_sample.set_defaults(func=_cmd_sample)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
