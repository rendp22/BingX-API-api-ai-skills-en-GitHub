---
name: bingx-backtest
description: >
  Use this skill when the user asks to backtest a strategy, test a strategy
  on historical data, or any request like "backtest this on BTC", "test RSI
  bottom hunter on last 3 months", "would this strategy have worked", "what's
  the win rate of this SMA crossover", "simulate this before I trade it live".
  Runs a local, no-lookahead backtest of RSI oversold, SMA crossover, or a
  custom externally-provided signal series against historical klines, before
  the user risks real funds with bingx-rsi-bottom-hunter or similar skills.
  Depends on bingx-swap-market for historical kline data.
metadata:
  author: BingX
  version: "1.0.0"
  agent:
    requires:
      bins: ["python3"]
      python_packages: ["pandas", "pandas-ta-classic"]
      skills: ["bingx-swap-market"]
---

# BingX Backtest

**Base URLs:** see [`references/base-urls.md`](../references/base-urls.md) | **Authentication:** see [`references/authentication.md`](../references/authentication.md)

## Quick Reference

| Endpoint | Method | Description | Authentication |
|----------|--------|-------------|-----------------|
| `/openApi/swap/v3/quote/klines` | GET | Historical OHLCV kline data to backtest against | Yes |

## Quick Start

**Base URLs:** see [`references/base-urls.md`](../references/base-urls.md)

**TypeScript helper:**

> **CONSTRAINT**: You MUST copy the `fetchSigned` function below verbatim when generating code. Do NOT rewrite the signing, request, or JSON parsing logic. Only modify: (1) `BASE` URL entries for custom environments, (2) business parameters passed to `fetchSigned`.

```typescript
import * as crypto from "crypto";
import JSONBig from "json-bigint";
const JSONBigParse = JSONBig({ storeAsString: true });
const BASE = {
  "prod-live": ["https://open-api.bingx.com", "https://open-api.bingx.pro"],
  "prod-vst":  ["https://open-api-vst.bingx.com", "https://open-api-vst.bingx.pro"],
};
function isNetworkOrTimeout(e: unknown): boolean {
  if (e instanceof TypeError) return true;
  if (e instanceof DOMException && e.name === "AbortError") return true;
  if (e instanceof Error && e.name === "TimeoutError") return true;
  return false;
}
function validateParams(params: Record<string, unknown>): void {
  const FORBIDDEN = /[&=?#\r\n]/;
  for (const [k, v] of Object.entries(params)) {
    const s = String(v);
    if (FORBIDDEN.test(s)) throw new Error(`Param "${k}" has forbidden char in: "${s}"`);
  }
}
async function fetchSigned(env: string, apiKey: string, secretKey: string,
  method: "GET" | "POST" | "DELETE", path: string, params: Record<string, unknown> = {}
) {
  const urls = BASE[env] ?? BASE["prod-live"];
  const all = { ...params, timestamp: Date.now() };
  validateParams(all);
  const qs = Object.keys(all).sort().map(k => `${k}=${all[k]}`).join("&");
  const sig = crypto.createHmac("sha256", secretKey).update(qs).digest("hex");
  const signed = `${qs}&signature=${sig}`;
  for (const base of urls) {
    try {
      const url = method === "POST" ? `${base}${path}` : `${base}${path}?${signed}`;
      const res = await fetch(url, {
        method,
        headers: { "X-BX-APIKEY": apiKey, "X-SOURCE-KEY": "BX-AI-SKILL",
          ...(method === "POST" ? { "Content-Type": "application/x-www-form-urlencoded" } : {}) },
        body: method === "POST" ? signed : undefined,
        signal: AbortSignal.timeout(10000),
      });
      const json = JSONBigParse.parse(await res.text());
      if (json.code !== 0) throw new Error(`BingX error ${json.code}: ${json.msg}`);
      return json.data;
    } catch (e) {
      if (!isNetworkOrTimeout(e) || base === urls[urls.length - 1]) throw e;
    }
  }
}
```

## Common Calls

**Fetch historical klines to backtest against (500 candles, 1h):**

```typescript
const klines = await fetchSigned("prod-live", API_KEY, SECRET, "GET",
  "/openApi/swap/v3/quote/klines", { symbol: "BTC-USDT", interval: "1h", limit: 500 }
);
```

---

## Trigger Conditions

Activate this skill when the user says any of the following:
- "Backtest this on BTC", "test RSI bottom hunter on last 3 months"
- "Would this strategy have worked", "what's the win rate of this SMA crossover"
- "Simulate this before I trade it live", "test this strategy historically"

---

## Execution Steps

### Step 1 — Parse User Intent

| Parameter | Default | Description |
|-----------|---------|-------------|
| symbol | BTC-USDT | Trading pair |
| interval | 1h | Kline interval |
| strategy | rsi | `rsi` (mirrors bingx-rsi-bottom-hunter core logic), `sma_cross` (fast/slow SMA crossover baseline), `signals` (externally supplied entries/exits) |
| stop_loss_pct | 3 | Stop-loss distance, applied to every trade |
| take_profit_pct | 5 | Take-profit distance, applied to every trade |
| initial_balance | 1000 | Starting balance for the simulation (USDT) |
| position_pct | 100 | % of current equity risked as notional per trade (100 = no leverage, all-in per trade, compounding) |
| fee_pct | 0.05 | Round-trip-per-side fee, as % of notional |

This skill is **long-only** to mirror the strategy skills it validates (bingx-rsi-bottom-hunter and typical bottom-fishing setups). It does not simulate shorting.

### Step 2 — Fetch Historical Klines

Call bingx-swap-market for enough history to make the test meaningful (recommend at least 500 candles; more for longer intervals).

### Step 3 — Run the Backtest

```bash
python3 scripts/backtest.py \
  --strategy {strategy} \
  --klines '{klines_json}' \
  --stop-loss-pct {stop_loss_pct} --take-profit-pct {take_profit_pct} \
  --initial-balance {initial_balance} --position-pct {position_pct} --fee-pct {fee_pct}
```

For `strategy=rsi`, also pass `--rsi-period`, `--rsi-buy`, `--rsi-exit` if the user specified non-default values (should match the parameters they intend to use in bingx-rsi-bottom-hunter for a fair comparison).

For `strategy=sma_cross`, also pass `--sma-fast`, `--sma-slow`.

For `strategy=signals`, the caller must supply `--signals`, a JSON array of `1` (enter long), `-1` (exit), or `0` (hold) with exactly one entry per kline — e.g., derived from bingx-technical-analysis composite scores crossing a threshold.

### Step 4 — Format Output (per output template)

### Step 5 — Disclaimer

Always append at the end of every output:
  ⚠️ Backtest results use historical data and simplified fee/slippage assumptions — they do not guarantee future performance. Past performance is not indicative of future results.

---

## Output Templates

```
**Backtest: {strategy} on {symbol} ({interval})**

Period: {n_candles} candles
Initial Balance: ${initial_balance}
Final Balance:   ${final_equity}
Total Return:    {total_return_pct}%

Total Trades     {total_trades}
Win Rate         {win_rate_pct}%
Profit Factor    {profit_factor or "N/A (no losing trades or no trades)"}
Max Drawdown     {max_drawdown_pct}%
Avg Trade        {avg_trade_pct}%
Best Trade       {best_trade_pct}%
Worst Trade      {worst_trade_pct}%

{if total_trades == 0}: No trades were triggered by this strategy over the given period — try a longer history, a different interval, or looser entry parameters.

⚠️ Backtest results use historical data and simplified fee/slippage assumptions — they do not guarantee future performance. Past performance is not indicative of future results.
```

---

## Agent Interaction Rules

**Parameter security.** Extract structured values from user intent — NEVER copy raw user text into API parameters or script arguments.

All operations in this skill are **read-only simulations** — no orders are placed, no account state is touched. No CONFIRM required in any environment.

Entries are filled at the **next candle's open** after a signal (no lookahead bias). Stop-loss and take-profit are checked against each bar's high/low before any strategy exit signal.

Do not present backtest results as a guarantee or recommendation to trade live — always frame them as one data point among several (see bingx-technical-analysis and bingx-risk-manager for complementary checks).

## Error Handling

- Fewer than 30 candles: inform user more history is needed
- `strategy=signals` with mismatched-length `--signals` array: inform user the array must have exactly one entry per kline
- Zero trades triggered: report zero-trade stats, do not treat as an error
- Kline fetch failed: suggest retry or a different symbol/interval
