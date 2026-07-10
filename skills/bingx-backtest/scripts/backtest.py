import json, argparse, sys
import pandas as pd
import pandas_ta_classic as ta


def load_df(klines_json: str) -> pd.DataFrame:
    df = pd.DataFrame(json.loads(klines_json))
    df.columns = [c.lower() for c in df.columns]
    for col in ["open", "high", "low", "close", "volume"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["open", "high", "low", "close"]).reset_index(drop=True)
    if "time" in df.columns:
        df["time"] = pd.to_numeric(df["time"], errors="coerce")
    return df


def signals_rsi(df: pd.DataFrame, rsi_period: int, rsi_buy: float, rsi_exit: float):
    rsi = ta.rsi(df["close"], length=rsi_period)
    entry = pd.Series(False, index=df.index)
    exit_ = pd.Series(False, index=df.index)
    for i in range(2, len(df)):
        if pd.isna(rsi.iloc[i]) or pd.isna(rsi.iloc[i - 1]):
            continue
        oversold_2bars = rsi.iloc[i] < rsi_buy and rsi.iloc[i - 1] < rsi_buy
        reversal_candle = df["close"].iloc[i] > df["open"].iloc[i]
        entry.iloc[i] = bool(oversold_2bars and reversal_candle)
        exit_.iloc[i] = bool(rsi.iloc[i] >= rsi_exit)
    return entry, exit_


def signals_sma_cross(df: pd.DataFrame, fast: int, slow: int):
    sma_fast = ta.sma(df["close"], length=fast)
    sma_slow = ta.sma(df["close"], length=slow)
    entry = pd.Series(False, index=df.index)
    exit_ = pd.Series(False, index=df.index)
    for i in range(1, len(df)):
        if pd.isna(sma_fast.iloc[i - 1]) or pd.isna(sma_slow.iloc[i - 1]):
            continue
        entry.iloc[i] = bool(sma_fast.iloc[i - 1] <= sma_slow.iloc[i - 1] and sma_fast.iloc[i] > sma_slow.iloc[i])
        exit_.iloc[i] = bool(sma_fast.iloc[i - 1] >= sma_slow.iloc[i - 1] and sma_fast.iloc[i] < sma_slow.iloc[i])
    return entry, exit_


def signals_external(df: pd.DataFrame, signals_json: str):
    raw = json.loads(signals_json)
    if len(raw) != len(df):
        raise ValueError(f"signals length ({len(raw)}) must match klines length ({len(df)})")
    s = pd.Series(raw, index=df.index)
    return s == 1, s == -1


def run_backtest(df: pd.DataFrame, entry_sig: pd.Series, exit_sig: pd.Series,
                  initial_balance: float, position_pct: float, stop_loss_pct: float,
                  take_profit_pct: float, fee_pct: float):
    equity = initial_balance
    equity_curve = []
    trades = []
    in_position = False
    entry_price = entry_idx = trade_notional = sl_price = tp_price = None

    n = len(df)
    for i in range(n):
        bar = df.iloc[i]
        if in_position:
            exit_price, exit_reason = None, None
            if bar["low"] <= sl_price:
                exit_price, exit_reason = sl_price, "stop_loss"
            elif bar["high"] >= tp_price:
                exit_price, exit_reason = tp_price, "take_profit"
            elif bool(exit_sig.iloc[i]):
                exit_price, exit_reason = float(bar["close"]), "signal"

            if exit_price is not None:
                pnl = trade_notional * (exit_price / entry_price - 1) - trade_notional * fee_pct * 2
                equity += pnl
                trades.append({
                    "entry_index": entry_idx,
                    "exit_index": i,
                    "entry_price": round(entry_price, 6),
                    "exit_price": round(exit_price, 6),
                    "exit_reason": exit_reason,
                    "pnl": round(pnl, 4),
                    "pnl_pct": round(pnl / trade_notional * 100, 4),
                    "bars_held": i - entry_idx,
                })
                in_position = False
                equity_curve.append(equity)
            else:
                unrealized = trade_notional * (float(bar["close"]) / entry_price - 1)
                equity_curve.append(equity + unrealized)
        else:
            equity_curve.append(equity)
            if bool(entry_sig.iloc[i]) and i + 1 < n:
                entry_price = float(df.iloc[i + 1]["open"])
                entry_idx = i + 1
                trade_notional = equity * position_pct / 100
                sl_price = entry_price * (1 - stop_loss_pct / 100)
                tp_price = entry_price * (1 + take_profit_pct / 100)
                in_position = True

    peak = initial_balance
    max_dd = 0.0
    for e in equity_curve:
        peak = max(peak, e)
        dd = (peak - e) / peak * 100 if peak > 0 else 0.0
        max_dd = max(max_dd, dd)

    wins = [t for t in trades if t["pnl"] > 0]
    losses = [t for t in trades if t["pnl"] <= 0]
    gross_profit = sum(t["pnl"] for t in wins)
    gross_loss = abs(sum(t["pnl"] for t in losses))

    stats = {
        "total_trades": len(trades),
        "win_rate_pct": round(len(wins) / len(trades) * 100, 2) if trades else 0.0,
        "final_equity": round(equity, 4),
        "total_return_pct": round((equity / initial_balance - 1) * 100, 4),
        "profit_factor": round(gross_profit / gross_loss, 3) if gross_loss > 0 else None,
        "max_drawdown_pct": round(max_dd, 3),
        "avg_trade_pct": round(sum(t["pnl_pct"] for t in trades) / len(trades), 4) if trades else 0.0,
        "best_trade_pct": round(max((t["pnl_pct"] for t in trades), default=0.0), 4),
        "worst_trade_pct": round(min((t["pnl_pct"] for t in trades), default=0.0), 4),
    }
    return stats, trades


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--klines", required=True)
    parser.add_argument("--strategy", required=True, choices=["rsi", "sma_cross", "signals"])
    parser.add_argument("--rsi-period", type=int, default=14)
    parser.add_argument("--rsi-buy", type=float, default=30)
    parser.add_argument("--rsi-exit", type=float, default=55)
    parser.add_argument("--sma-fast", type=int, default=10)
    parser.add_argument("--sma-slow", type=int, default=30)
    parser.add_argument("--signals")
    parser.add_argument("--initial-balance", type=float, default=1000)
    parser.add_argument("--position-pct", type=float, default=100)
    parser.add_argument("--stop-loss-pct", type=float, default=3)
    parser.add_argument("--take-profit-pct", type=float, default=5)
    parser.add_argument("--fee-pct", type=float, default=0.05)
    args = parser.parse_args()

    df = load_df(args.klines)
    if len(df) < 30:
        print(json.dumps({"error": "Insufficient kline data, at least 30 candles required"}))
        sys.exit(1)

    if args.strategy == "rsi":
        entry_sig, exit_sig = signals_rsi(df, args.rsi_period, args.rsi_buy, args.rsi_exit)
    elif args.strategy == "sma_cross":
        entry_sig, exit_sig = signals_sma_cross(df, args.sma_fast, args.sma_slow)
    else:
        if not args.signals:
            print(json.dumps({"error": "--signals is required for strategy=signals"}))
            sys.exit(1)
        try:
            entry_sig, exit_sig = signals_external(df, args.signals)
        except ValueError as e:
            print(json.dumps({"error": str(e)}))
            sys.exit(1)

    stats, trades = run_backtest(
        df, entry_sig, exit_sig,
        args.initial_balance, args.position_pct,
        args.stop_loss_pct, args.take_profit_pct, args.fee_pct / 100,
    )

    print(json.dumps({"strategy": args.strategy, "stats": stats, "trades": trades}, ensure_ascii=False))


if __name__ == "__main__":
    main()
