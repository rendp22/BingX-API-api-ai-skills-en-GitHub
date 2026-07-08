import json, argparse, sys

LEVERAGE_TIERS = [1, 2, 3, 5, 10, 20, 50, 100]


def calc_size(balance: float, risk_pct: float, entry: float, stop: float,
              max_leverage: float, max_margin_pct: float, liq_safety_factor: float) -> dict:
    if entry <= 0 or stop <= 0:
        return {"error": "entry and stop must be positive prices"}
    if balance <= 0:
        return {"error": "balance must be positive"}
    distance = abs(entry - stop)
    if distance == 0:
        return {"error": "entry and stop cannot be equal"}
    distance_pct = distance / entry * 100

    risk_amount = balance * risk_pct / 100
    qty = risk_amount / distance
    notional = qty * entry

    margin_by_leverage = []
    for lev in LEVERAGE_TIERS:
        if lev > max_leverage:
            break
        margin = notional / lev
        margin_by_leverage.append({
            "leverage": lev,
            "required_margin": round(margin, 4),
            "margin_pct_of_balance": round(margin / balance * 100, 2),
            "within_margin_cap": margin <= balance * max_margin_pct / 100,
        })

    # Cap leverage so the stop distance stays a safety_factor away from the
    # rough liquidation buffer (100/leverage %). This is an approximation,
    # not an exact liquidation calculation (fees/maintenance margin excluded).
    liq_cap = int(100 / distance_pct * liq_safety_factor) if distance_pct > 0 else max_leverage
    margin_cap = next((m["leverage"] for m in margin_by_leverage if m["within_margin_cap"]), None)
    candidates = [lev for lev in [liq_cap, margin_cap, int(max_leverage)] if lev]
    recommended_leverage = max(1, min(candidates)) if candidates else 1
    recommended_leverage = min(t for t in LEVERAGE_TIERS if t >= recommended_leverage) if recommended_leverage <= LEVERAGE_TIERS[-1] else LEVERAGE_TIERS[-1]

    warnings = []
    if distance_pct > 15:
        warnings.append(f"Stop distance is {round(distance_pct, 2)}% from entry — unusually wide, position size will be small")
    if distance_pct < 0.3:
        warnings.append(f"Stop distance is only {round(distance_pct, 3)}% from entry — very tight, may be triggered by normal noise/spread")
    if liq_cap < 3:
        warnings.append("Stop distance is close to the estimated liquidation buffer even at low leverage — consider widening the stop")

    return {
        "risk_amount": round(risk_amount, 4),
        "stop_distance_pct": round(distance_pct, 4),
        "position_size": round(qty, 6),
        "notional_value": round(notional, 4),
        "margin_by_leverage": margin_by_leverage,
        "recommended_leverage": recommended_leverage,
        "liquidation_buffer_leverage_cap": liq_cap,
        "warnings": warnings,
    }


def calc_guard(balance: float, daily_pnl: float, max_daily_loss_pct: float) -> dict:
    if balance <= 0:
        return {"error": "balance must be positive"}
    loss_pct = -daily_pnl / balance * 100 if daily_pnl < 0 else 0.0
    limit_hit = loss_pct >= max_daily_loss_pct
    status = "STOP" if limit_hit else ("WARNING" if loss_pct >= max_daily_loss_pct * 0.7 else "OK")
    return {
        "status": status,
        "daily_pnl": round(daily_pnl, 4),
        "loss_pct_of_balance": round(loss_pct, 3),
        "max_daily_loss_pct": max_daily_loss_pct,
        "message": {
            "STOP": f"Daily loss limit reached ({round(loss_pct, 2)}% >= {max_daily_loss_pct}%). Stop opening new positions today.",
            "WARNING": f"Approaching daily loss limit ({round(loss_pct, 2)}% of {max_daily_loss_pct}%). Consider reducing size or stopping soon.",
            "OK": f"Within daily loss limit ({round(loss_pct, 2)}% of {max_daily_loss_pct}%).",
        }[status],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True, choices=["size", "guard"])
    parser.add_argument("--balance", type=float, required=True)
    parser.add_argument("--risk-pct", type=float, default=1.0)
    parser.add_argument("--entry-price", type=float)
    parser.add_argument("--stop-price", type=float)
    parser.add_argument("--max-leverage", type=float, default=20)
    parser.add_argument("--max-margin-pct", type=float, default=20)
    parser.add_argument("--liq-safety-factor", type=float, default=0.5)
    parser.add_argument("--daily-pnl", type=float)
    parser.add_argument("--max-daily-loss-pct", type=float, default=3.0)
    args = parser.parse_args()

    if args.mode == "size":
        if args.entry_price is None or args.stop_price is None:
            print(json.dumps({"error": "--entry-price and --stop-price are required for mode=size"}))
            sys.exit(1)
        result = calc_size(args.balance, args.risk_pct, args.entry_price, args.stop_price,
                            args.max_leverage, args.max_margin_pct, args.liq_safety_factor)
    else:
        if args.daily_pnl is None:
            print(json.dumps({"error": "--daily-pnl is required for mode=guard"}))
            sys.exit(1)
        result = calc_guard(args.balance, args.daily_pnl, args.max_daily_loss_pct)

    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
