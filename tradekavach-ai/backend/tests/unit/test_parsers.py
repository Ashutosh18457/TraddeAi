from app.services.parsers import parse_tradebook_bytes


def test_parse_valid_csv_with_broker_aliases():
    csv_bytes = (
        b"tradingsymbol,side,qty,trade_price,tradetime,broker\n"
        b"NIFTY26DEC24500CE,B,75,110.50,2026-12-18 09:22:00,Zerodha\n"
        b"NIFTY26DEC24500CE,S,75,125.00,2026-12-18 09:45:00,Zerodha\n"
    )
    res = parse_tradebook_bytes(csv_bytes, "zerodha_export.csv")
    assert len(res.errors) == 0
    assert len(res.fills) == 2
    assert res.fills[0].side == "BUY"
    assert res.fills[0].segment == "FNO_OPT"
    assert res.fills[0].broker_name == "zerodha"


def test_parse_invalid_and_empty_csv():
    empty_res = parse_tradebook_bytes(b"", "empty.csv")
    assert len(empty_res.fills) == 0
    assert empty_res.errors

    bad_cols = parse_tradebook_bytes(b"foo,bar\n1,2\n", "bad.csv")
    assert len(bad_cols.fills) == 0
    assert "Missing required columns" in bad_cols.errors[0]

    bad_ext = parse_tradebook_bytes(b"hello", "payload.exe")
    assert len(bad_ext.fills) == 0
    assert "Unsupported file type" in bad_ext.errors[0]


def test_csv_formula_injection_sanitization():
    csv_bytes = (
        b"symbol,trade_type,quantity,price,order_execution_time\n"
        b"=CMD|'/C calc'!A0,BUY,10,100,2026-12-18 10:00:00\n"
    )
    res = parse_tradebook_bytes(csv_bytes, "sanitize.csv")
    assert len(res.fills) == 1
    assert not res.fills[0].symbol.startswith("=")
