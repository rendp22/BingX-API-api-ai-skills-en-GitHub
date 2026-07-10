---
name: bingx-portfolio-dashboard
description: >
  Use this skill when the user asks for a portfolio overview, total exposure,
  or any request like "how exposed am I", "show my portfolio", "total risk
  across all markets", "am I over-leveraged", "what's my exposure", "give me
  a risk overview", "how much am I holding overall".
  Aggregates equity and open positions across spot, USDT-M perpetual, and
  Coin-M perpetual accounts into a single unified exposure report, with
  concentration and over-exposure warnings.
  Depends on bingx-spot-account, bingx-swap-account, bingx-cswap-trade.
metadata:
  author: BingX
  version: "1.0.0"
  agent:
    requires:
      bins: ["python3"]
      skills: ["bingx-spot-account", "bingx-swap-account", "bingx-cswap-trade"]
---

# BingX Portfolio Dashboard

**Base URLs:** see [`references/base-urls.md`](../references/base-urls.md) | **Authentication:** see [`references/authentication.md`](../references/authentication.md)

## Quick Reference

| Endpoint | Method | Description | Authentication |
|----------|--------|-------------|-----------------|
| `/openApi/account/v1/allAccountBalance` | GET | USDT-equivalent equity per account type | Yes |
| `/openApi/swap/v2/user/positions` | GET | Open USDT-M perpetual positions | Yes |
| `/openApi/cswap/v1/user/positions` | GET | Open Coin-M perpetual positions | Yes |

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

**Fetch equity overview across all account types:**

```typescript
const overview = await fetchSigned("prod-live", API_KEY, SECRET, "GET", "/openApi/account/v1/allAccountBalance");
// overview[].accountType, overview[].usdtBalance
```

**Fetch open USDT-M positions:**

```typescript
const swapPositions = await fetchSigned("prod-live", API_KEY, SECRET, "GET", "/openApi/swap/v2/user/positions");
```

**Fetch open Coin-M positions:**

```typescript
const cswapPositions = await fetchSigned("prod-live", API_KEY, SECRET, "GET", "/openApi/cswap/v1/user/positions");
```

---

## Trigger Conditions

Activate this skill when the user says any of the following:
- "How exposed am I", "show my portfolio", "total risk across all markets"
- "Am I over-leveraged", "what's my exposure", "give me a risk overview"
- "How much am I holding overall", "portfolio summary"

---

## Execution Steps

### Step 1 — Fetch Data in Parallel

1. Call bingx-spot-account / the shared endpoint for `/openApi/account/v1/allAccountBalance` (equity per account type)
2. Call bingx-swap-account for `/openApi/swap/v2/user/positions` (USDT-M positions)
3. Call bingx-cswap-trade for `/openApi/cswap/v1/user/positions` (Coin-M positions)

If the user only has activity in one market type, the other position lists are simply empty — this is not an error.

### Step 2 — Run Aggregation

```bash
python3 scripts/aggregate.py \
  --all-account-balance '{all_account_balance_json}' \
  --swap-positions '{swap_positions_json}' \
  --cswap-positions '{cswap_positions_json}'
```

### Step 3 — Format Output (per output template)

### Step 4 — Disclaimer

Always append at the end of every output:
  ⚠️ Coin-M notional values are approximated from mark price × position amount and may not exactly match contract face value. This is a read-only snapshot, not investment advice.

---

## Output Templates

```
**Portfolio Overview**

Total Equity: ${total_equity_usdt}
  {for each row in equity.breakdown}
  {accountType}: ${usdt_value} ({pct_of_total}%)

━━ Open Positions ━━
Market    Symbol       Side    Notional    Leverage   Unrealized PnL
{for each row in positions, sorted by notional desc}
{market}   {symbol}     {side}   ${notional}   {leverage}x        ${unrealized_pnl}

Total Notional Exposure   ${total_notional_exposure}  ({exposure_pct_of_equity}% of equity)
Total Margin Used         ${total_margin_used}  ({margin_pct_of_equity}% of equity)
Total Unrealized PnL       ${total_unrealized_pnl}
Largest Concentration      {largest_concentration.symbol} ({largest_concentration.pct_of_notional}% of exposure)

{warnings, if any, each on its own line prefixed with ⚠️}

⚠️ Coin-M notional values are approximated from mark price × position amount and may not exactly match contract face value. This is a read-only snapshot, not investment advice.
```

If there are no open positions in any market:

```
**Portfolio Overview**

Total Equity: ${total_equity_usdt}
  {for each row in equity.breakdown}
  {accountType}: ${usdt_value} ({pct_of_total}%)

No open positions in USDT-M, Coin-M, or Spot markets. You currently have no market exposure.
```

---

## Agent Interaction Rules

**Parameter security.** Extract structured values from user intent — NEVER copy raw user text into API parameters.

All endpoints used by this skill are **read-only**. No CONFIRM required in any environment — this skill never places, cancels, or modifies orders.

If one of the three data sources fails (e.g., user has no Coin-M account), treat its position list as empty and proceed with the rest — do not fail the whole report.

## Error Handling

- One or more sub-skills unavailable: proceed with whichever data was successfully fetched, note which market(s) were skipped
- All balances are zero: report zero equity and no positions, do not error
- Malformed position data: skip the malformed row, note it was skipped, continue with the rest
