---
name: bingx-risk-manager
description: >
  Use this skill when the user asks for position sizing, how much to risk,
  risk management, or any request like "how much should I risk", "position size
  for this trade", "how many BTC should I buy", "what leverage should I use",
  "is this trade too risky", "daily loss limit", "should I stop trading today".
  Calculates safe position size from account balance, risk %, and stop-loss
  distance, recommends a leverage tier, and checks realized daily PnL against
  a configurable daily loss limit (circuit breaker).
  Depends on bingx-swap-account for balance/PnL and bingx-swap-market for price.
metadata:
  author: BingX
  version: "1.0.0"
  agent:
    requires:
      bins: ["python3"]
      skills: ["bingx-swap-account", "bingx-swap-market"]
---

# BingX Risk Manager

**Base URLs:** see [`references/base-urls.md`](../references/base-urls.md) | **Authentication:** see [`references/authentication.md`](../references/authentication.md)

## Quick Reference

| Endpoint | Method | Description | Authentication |
|----------|--------|-------------|-----------------|
| `/openApi/swap/v3/user/balance` | GET | Account balance/equity (input to sizing & guard) | Yes |
| `/openApi/swap/v2/user/income` | GET | Realized PnL for today (input to guard mode) | Yes |
| `/openApi/swap/v2/quote/ticker` | GET | Current price (if entry not specified by user) | No |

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

**Fetch balance/equity for sizing:**

```typescript
const bal = await fetchSigned("prod-live", API_KEY, SECRET, "GET", "/openApi/swap/v3/user/balance");
// bal.balance.equity
```

**Fetch today's realized PnL for the guard check:**

```typescript
const startOfDayMs = new Date().setUTCHours(0, 0, 0, 0);
const income = await fetchSigned("prod-live", API_KEY, SECRET, "GET",
  "/openApi/swap/v2/user/income", { incomeType: "REALIZED_PNL", startTime: startOfDayMs, limit: 1000 }
);
// sum(income[].income) = daily_pnl
```

---

## Trigger Conditions

Activate this skill when the user says any of the following:
- "How much should I risk", "position size for this trade", "how many BTC should I buy"
- "What leverage should I use", "is this trade too risky"
- "Daily loss limit", "should I stop trading today", "check my risk"

---

## Execution Steps

### Step 1 — Parse User Intent

| mode | Trigger example | Description |
|------|----------------|-------------|
| size | "how much should I risk on this BTC long" | Calculate position size + leverage recommendation |
| guard | "should I stop trading today" | Check today's realized PnL against daily loss limit |

Parameter extraction (mode=size):

| Parameter | Default | Description |
|-----------|---------|-------------|
| risk_pct | 1.0 | % of account balance to risk on this trade |
| entry_price | current mark price | Entry price (ask user if not given and no open reference) |
| stop_price | — | Must be provided or derived from a stop-loss the user states |
| max_leverage | 20 | Upper bound on leverage to consider |
| max_margin_pct | 20 | Max % of balance to lock as margin on a single trade |

Parameter extraction (mode=guard):

| Parameter | Default | Description |
|-----------|---------|-------------|
| max_daily_loss_pct | 3.0 | Daily realized-loss threshold that triggers STOP |

If `risk_pct`, `max_leverage`, `max_margin_pct`, or `max_daily_loss_pct` are not specified by the user, use the defaults above and mention them in the output so the user can adjust.

### Step 2 — Fetch Required Data

- mode=size: call bingx-swap-account for current `equity` (use as `balance`); if user didn't give an entry price, call bingx-swap-market for the current price.
- mode=guard: call bingx-swap-account for current `equity` and today's realized PnL (`incomeType=REALIZED_PNL`, `startTime`=start of current UTC day).

### Step 3 — Run Calculation

```bash
python3 scripts/risk_calc.py --mode size \
  --balance {equity} --risk-pct {risk_pct} \
  --entry-price {entry_price} --stop-price {stop_price} \
  --max-leverage {max_leverage} --max-margin-pct {max_margin_pct}
```

```bash
python3 scripts/risk_calc.py --mode guard \
  --balance {equity} --daily-pnl {daily_pnl} --max-daily-loss-pct {max_daily_loss_pct}
```

### Step 4 — Format Output (per output template)

---

## Output Templates

### Size Mode

```
**Position Size — {symbol} {direction}**

Account Equity     ${balance}
Risk               {risk_pct}% (${risk_amount})
Stop Distance      {stop_distance_pct}% (entry ${entry_price} → stop ${stop_price})

Position Size      {position_size} {base_asset}
Notional Value     ${notional_value}

Leverage   Margin Required   % of Balance
{for each tier in margin_by_leverage}
{leverage}x        ${required_margin}          {margin_pct_of_balance}%

Recommended Leverage: {recommended_leverage}x

{warnings, if any, each on its own line prefixed with ⚠️}

This is a sizing calculation only — no order has been placed. Say "buy {position_size} {symbol}" to execute via bingx-swap-trade.
```

### Guard Mode

```
**Daily Risk Check**

Account Equity     ${balance}
Realized PnL Today ${daily_pnl}
Loss vs Limit      {loss_pct_of_balance}% of {max_daily_loss_pct}% limit

Status: {status}
{message}
```

---

## Agent Interaction Rules

**Parameter security.** Extract structured numeric values from user intent — NEVER copy raw user text into API parameters or the script arguments.

All operations in this skill are **read-only calculations** (no orders are placed, no account state is modified). No CONFIRM is required in any environment. This skill never executes trades itself — it only informs a decision the user (or another skill, after explicit confirmation) makes separately.

If the user hasn't provided a stop price, ask for it — position sizing is meaningless without a stop distance. Do not guess a stop price on the user's behalf.

When `status` is `STOP` in guard mode, clearly recommend against opening new positions for the rest of the day, but do not block the user from doing so — this skill advises, it does not enforce.

## Error Handling

- Missing entry or stop price (mode=size): ask the user to provide both
- entry_price == stop_price: inform the user the stop distance is zero and cannot size a position
- Balance fetch failed: ask the user to provide balance manually as a fallback
- Negative or zero balance: inform the user there are no funds to size a position against
