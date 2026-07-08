# API Endpoints

**Base URLs:** see [`references/base-urls.md`](../references/base-urls.md) | **Auth:** HMAC-SHA256 — see [`references/authentication.md`](../references/authentication.md)

---

## 1. Get Klines

`GET /openApi/swap/v3/quote/klines`

Rate limit: 1/s per IP.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| symbol | string | Yes | Trading pair, e.g. BTC-USDT |
| interval | string | Yes | Kline interval |
| limit | int | No | Number of candles, default 500, max 1440 |

**Response data:** array of objects with `time`/`open`/`high`/`low`/`close`/`volume` fields (or equivalent array-of-arrays format — `backtest.py` lower-cases column names and coerces numeric types on load).

---

# backtest.py Reference

`scripts/backtest.py` is a stateless simulator — it makes no network calls.

## Shared Flags

| Flag | Type | Required | Default | Description |
|------|------|----------|---------|-------------|
| `--klines` | JSON string | Yes | — | Kline array from endpoint 1 |
| `--strategy` | string | Yes | — | `rsi`, `sma_cross`, or `signals` |
| `--initial-balance` | float | No | 1000 | Starting simulated balance (USDT) |
| `--position-pct` | float | No | 100 | % of current equity used as notional per trade |
| `--stop-loss-pct` | float | No | 3 | Stop-loss distance from entry, % |
| `--take-profit-pct` | float | No | 5 | Take-profit distance from entry, % |
| `--fee-pct` | float | No | 0.05 | Fee per side, % of notional (charged on both entry and exit) |

## Strategy: rsi

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--rsi-period` | int | 14 | RSI lookback period |
| `--rsi-buy` | float | 30 | Oversold entry threshold |
| `--rsi-exit` | float | 55 | RSI level that triggers a signal exit |

Entry condition: RSI below `rsi_buy` for two consecutive closed candles, with the current candle closing above its open (reversal candle) — mirrors the core condition in `bingx-rsi-bottom-hunter`, without its optional multi-timeframe confirmation layer.

## Strategy: sma_cross

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--sma-fast` | int | 10 | Fast SMA period |
| `--sma-slow` | int | 30 | Slow SMA period |

Entry: fast SMA crosses above slow SMA (golden cross). Signal exit: fast SMA crosses back below slow SMA (death cross).

## Strategy: signals

| Flag | Type | Required | Description |
|------|------|----------|-------------|
| `--signals` | JSON string | Yes | Array of `1` (enter long) / `-1` (signal exit) / `0` (hold), one entry per kline, same length and order as `--klines` |

---

## Simulation Mechanics

- **Long-only.** No short positions are simulated.
- **No lookahead.** A signal computed using data available through candle `i` is filled at candle `i+1`'s open.
- **Exit priority per bar:** stop-loss (bar low touches SL) → take-profit (bar high touches TP) → strategy signal exit (bar close). Only one exit is recorded per bar.
- **Sizing:** each trade's notional = equity-at-entry-time × `position_pct` / 100. Only one position is open at a time, so gains/losses compound sequentially trade-to-trade.
- **Fees:** `fee_pct` is deducted once on entry notional and once on exit notional (round-trip cost = `2 × fee_pct`).

## Output Fields

**`stats`:** `total_trades`, `win_rate_pct`, `final_equity`, `total_return_pct`, `profit_factor` (null when there are no losing trades, or no trades at all — check `total_trades` to disambiguate), `max_drawdown_pct` (peak-to-trough on the mark-to-market equity curve), `avg_trade_pct`, `best_trade_pct`, `worst_trade_pct`.

**`trades[]`:** `entry_index`, `exit_index` (positions in the input kline array), `entry_price`, `exit_price`, `exit_reason` (`stop_loss` / `take_profit` / `signal`), `pnl`, `pnl_pct`, `bars_held`.
