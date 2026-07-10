import json, argparse, sys


def to_float(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def build_equity_breakdown(all_account_balance: list) -> dict:
    breakdown = []
    total = 0.0
    for entry in all_account_balance:
        usdt = to_float(entry.get("usdtBalance"))
        breakdown.append({"accountType": entry.get("accountType", "unknown"), "usdt_value": round(usdt, 4)})
        total += usdt
    for b in breakdown:
        b["pct_of_total"] = round(b["usdt_value"] / total * 100, 2) if total > 0 else 0.0
    return {"total_equity_usdt": round(total, 4), "breakdown": breakdown}


def build_positions(swap_positions: list, cswap_positions: list) -> list:
    rows = []
    for p in swap_positions:
        amt = to_float(p.get("positionAmt"))
        if amt == 0:
            continue
        notional = to_float(p.get("positionValue"), abs(amt) * to_float(p.get("avgPrice")))
        rows.append({
            "market": "USDT-M",
            "symbol": p.get("symbol"),
            "side": p.get("positionSide"),
            "notional": round(abs(notional), 4),
            "margin": round(to_float(p.get("initialMargin")), 4),
            "leverage": p.get("leverage"),
            "unrealized_pnl": round(to_float(p.get("unrealizedProfit")), 4),
            "liquidation_price": p.get("liquidationPrice"),
        })
    for p in cswap_positions:
        amt = to_float(p.get("positionAmt"))
        if amt == 0:
            continue
        notional = abs(amt) * to_float(p.get("markPrice"))
        rows.append({
            "market": "Coin-M",
            "symbol": p.get("symbol"),
            "side": p.get("positionSide"),
            "notional": round(notional, 4),
            "notional_is_approximate": True,
            "margin": round(to_float(p.get("initialMargin")), 4),
            "leverage": p.get("leverage"),
            "unrealized_pnl": round(to_float(p.get("unrealizedProfit")), 4),
            "liquidation_price": p.get("liquidationPrice"),
        })
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--all-account-balance", required=True)
    parser.add_argument("--swap-positions", default="[]")
    parser.add_argument("--cswap-positions", default="[]")
    parser.add_argument("--concentration-warn-pct", type=float, default=50.0)
    parser.add_argument("--exposure-warn-pct", type=float, default=300.0)
    args = parser.parse_args()

    try:
        all_account_balance = json.loads(args.all_account_balance) or []
        swap_positions = json.loads(args.swap_positions) or []
        cswap_positions = json.loads(args.cswap_positions) or []
    except json.JSONDecodeError as e:
        print(json.dumps({"error": f"Invalid JSON input: {e}"}))
        sys.exit(1)

    equity = build_equity_breakdown(all_account_balance)
    positions = build_positions(swap_positions, cswap_positions)

    total_notional = sum(p["notional"] for p in positions)
    total_unrealized_pnl = sum(p["unrealized_pnl"] for p in positions)
    total_margin = sum(p["margin"] for p in positions)
    equity_total = equity["total_equity_usdt"]

    exposure_pct = round(total_notional / equity_total * 100, 2) if equity_total > 0 else 0.0
    margin_pct = round(total_margin / equity_total * 100, 2) if equity_total > 0 else 0.0

    by_symbol = {}
    for p in positions:
        by_symbol[p["symbol"]] = by_symbol.get(p["symbol"], 0.0) + p["notional"]
    largest_symbol, largest_notional = max(by_symbol.items(), key=lambda kv: kv[1]) if by_symbol else (None, 0.0)
    concentration_pct = round(largest_notional / total_notional * 100, 2) if total_notional > 0 else 0.0

    warnings = []
    if exposure_pct > args.exposure_warn_pct:
        warnings.append(f"Total notional exposure is {exposure_pct}% of equity — above the {args.exposure_warn_pct}% warning threshold")
    if concentration_pct > args.concentration_warn_pct and largest_symbol:
        warnings.append(f"{largest_symbol} accounts for {concentration_pct}% of total notional exposure — concentrated in one symbol")
    if total_unrealized_pnl < 0 and equity_total > 0 and abs(total_unrealized_pnl) / equity_total * 100 > 10:
        warnings.append(f"Unrealized loss is {round(abs(total_unrealized_pnl)/equity_total*100, 2)}% of equity")

    result = {
        "equity": equity,
        "positions": sorted(positions, key=lambda p: p["notional"], reverse=True),
        "total_notional_exposure": round(total_notional, 4),
        "total_margin_used": round(total_margin, 4),
        "total_unrealized_pnl": round(total_unrealized_pnl, 4),
        "exposure_pct_of_equity": exposure_pct,
        "margin_pct_of_equity": margin_pct,
        "largest_concentration": {"symbol": largest_symbol, "pct_of_notional": concentration_pct} if largest_symbol else None,
        "warnings": warnings,
    }
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
