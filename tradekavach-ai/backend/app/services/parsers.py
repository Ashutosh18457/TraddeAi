import io
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import List, Optional

import pandas as pd


COLUMN_ALIASES = {
    "symbol": ["symbol", "tradingsymbol", "scrip", "instrument", "stockname", "contract"],
    "side": ["tradetype", "side", "type", "buysell", "action", "bs"],
    "quantity": ["quantity", "qty", "filledqty", "shares", "lotqty"],
    "price": ["price", "tradeprice", "avgprice", "rate", "executionprice", "netrate"],
    "executed_at": ["orderexecutiontime", "tradetime", "datetime", "timestamp", "time", "executedat", "tradedate"],
    "segment": ["segment", "exchange", "product", "instrumenttype"],
    "broker": ["broker", "platform", "source"],
    "order_id": ["orderid", "externalorderid", "tradeid", "exchangeorderid"],
    "brokerage": ["brokerage", "actualbrokerage", "brok"],
    "statutory_charges": ["statutorycharges", "taxes", "charges", "totalcharges"],
}


@dataclass
class ParsedFill:
    symbol: str
    segment: str
    exchange: str
    side: str
    quantity: Decimal
    price: Decimal
    executed_at: datetime
    broker_name: str
    external_order_id: Optional[str]
    imported_brokerage: Optional[Decimal]
    imported_statutory_charges: Optional[Decimal]


@dataclass
class ParseResult:
    fills: List[ParsedFill]
    errors: List[str]


def _normalize_col(col: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(col).strip().lower())


def _find_col(normalized_headers: dict[str, str], field: str) -> Optional[str]:
    for alias in COLUMN_ALIASES[field]:
        if alias in normalized_headers:
            return normalized_headers[alias]
    return None


def _parse_decimal(val) -> Optional[Decimal]:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    cleaned = str(val).replace(",", "").replace("₹", "").strip()
    if not cleaned or cleaned.lower() == "nan":
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def _parse_datetime(val, row_idx: int) -> Optional[datetime]:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    if isinstance(val, datetime):
        return val
    if isinstance(val, pd.Timestamp):
        return val.to_pydatetime()

    raw = str(val).strip()
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%d-%m-%Y %H:%M:%S",
        "%d-%m-%Y %H:%M",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%Y-%m-%d",
        "%d-%m-%Y",
    ):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    return None


def _infer_segment(symbol: str, raw_seg: str) -> str:
    combined = f"{symbol} {raw_seg}".upper()
    if re.search(r"(CE|PE)\b", combined) or "OPT" in combined:
        return "FNO_OPT"
    if "FUT" in combined:
        return "FNO_FUT"
    if "CNC" in combined or "DELIVERY" in combined:
        return "EQ_DELIVERY"
    return "EQ_INTRADAY"


def parse_tradebook_bytes(content: bytes, filename: str, default_broker: str = "generic") -> ParseResult:
    """Parse CSV or Excel (.xlsx) tradebook bytes into validated ParsedFill objects."""
    if not content:
        return ParseResult(fills=[], errors=["Uploaded file is empty."])

    lower_name = filename.lower()
    try:
        if lower_name.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(content))
        elif lower_name.endswith(".xlsx"):
            df = pd.read_excel(io.BytesIO(content), engine="openpyxl")
        else:
            return ParseResult(fills=[], errors=["Unsupported file type. Upload .csv or .xlsx files only."])
    except Exception as exc:
        return ParseResult(fills=[], errors=[f"Failed to read tradebook file: {exc}"])

    if df.empty:
        return ParseResult(fills=[], errors=["Tradebook contains no trade rows."])

    normalized_headers = {_normalize_col(col): col for col in df.columns}
    symbol_col = _find_col(normalized_headers, "symbol")
    side_col = _find_col(normalized_headers, "side")
    qty_col = _find_col(normalized_headers, "quantity")
    price_col = _find_col(normalized_headers, "price")

    if not all([symbol_col, side_col, qty_col, price_col]):
        return ParseResult(
            fills=[],
            errors=[
                "Missing required columns. Required: symbol/tradingsymbol, trade_type/side (BUY/SELL), quantity, price."
            ],
        )

    time_col = _find_col(normalized_headers, "executed_at")
    seg_col = _find_col(normalized_headers, "segment")
    broker_col = _find_col(normalized_headers, "broker")
    order_col = _find_col(normalized_headers, "order_id")
    brok_col = _find_col(normalized_headers, "brokerage")
    stat_col = _find_col(normalized_headers, "statutory_charges")

    fills: List[ParsedFill] = []
    errors: List[str] = []

    for idx, row in df.iterrows():
        raw_symbol = str(row.get(symbol_col, "")).strip()
        if raw_symbol.startswith(("=", "+", "-", "@")):
            raw_symbol = raw_symbol.lstrip("=+-@")
        raw_side = str(row.get(side_col, "")).strip().upper()
        side = "BUY" if raw_side in ("BUY", "B") else ("SELL" if raw_side in ("SELL", "S") else "")
        qty = _parse_decimal(row.get(qty_col))
        price = _parse_decimal(row.get(price_col))

        if not raw_symbol or not side or qty is None or qty <= 0 or price is None or price < 0:
            errors.append(f"Row {idx + 2}: invalid symbol, side, quantity, or price.")
            continue

        executed_at = _parse_datetime(row.get(time_col), idx) if time_col else None
        if executed_at is None:
            errors.append(f"Row {idx + 2}: missing or unparseable execution timestamp.")
            continue

        raw_seg = str(row.get(seg_col, "")) if seg_col else ""
        segment = _infer_segment(raw_symbol, raw_seg)
        broker_name = (str(row.get(broker_col, "")).strip().lower() if broker_col else "") or default_broker
        if broker_name == "nan":
            broker_name = default_broker

        order_id = str(row.get(order_col, "")).strip() if order_col else None
        if order_id == "nan":
            order_id = None

        imp_brok = _parse_decimal(row.get(brok_col)) if brok_col else None
        imp_stat = _parse_decimal(row.get(stat_col)) if stat_col else None

        fills.append(
            ParsedFill(
                symbol=raw_symbol,
                segment=segment,
                exchange="NSE",
                side=side,
                quantity=qty,
                price=price,
                executed_at=executed_at,
                broker_name=broker_name,
                external_order_id=order_id,
                imported_brokerage=imp_brok,
                imported_statutory_charges=imp_stat,
            )
        )

    fills.sort(key=lambda f: f.executed_at)
    return ParseResult(fills=fills, errors=errors)
