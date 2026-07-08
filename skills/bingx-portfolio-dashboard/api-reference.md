# API Endpoints

**Base URLs:** see [`references/base-urls.md`](../references/base-urls.md) | **Auth:** HMAC-SHA256 — see [`references/authentication.md`](../references/authentication.md)

---

## 1. Asset Overview (All Accounts)

`GET /openApi/account/v1/allAccountBalance`

Rate limit: 5/s per UID; 2/s per IP.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| accountType | string | No | Filter to one account type; omit for all. Options: `sopt`, `stdFutures`, `coinMPerp`, `USDTMPerp`, `copyTrading`, `grid`, `eran`, `c2c` |

**Response data:** array of `{ accountType, usdtBalance }`

---

## 2. USDT-M Positions

`GET /openApi/swap/v2/user/positions`

Rate limit: 5/s per UID.

**Response data (relevant fields):** `symbol`, `positionSide`, `positionAmt`, `positionValue` (notional), `initialMargin`, `leverage`, `unrealizedProfit`, `liquidationPrice`

---

## 3. Coin-M Positions

`GET /openApi/cswap/v1/user/positions`

Rate limit: 5/s per UID.

**Response data (relevant fields):** `symbol`, `positionSide`, `positionAmt`, `markPrice`, `initialMargin`, `leverage`, `unrealizedProfit`, `liquidationPrice`

No `positionValue` field is documented for Coin-M — notional is approximated as `abs(positionAmt) * markPrice`.

---

# aggregate.py Reference

`scripts/aggregate.py` is a stateless aggregator — it makes no network calls.

| Flag | Type | Required | Default | Description |
|------|------|----------|---------|-------------|
| `--all-account-balance` | JSON string | Yes | — | Array from endpoint 1 |
| `--swap-positions` | JSON string | No | `[]` | Array from endpoint 2 |
| `--cswap-positions` | JSON string | No | `[]` | Array from endpoint 3 |
| `--concentration-warn-pct` | float | No | 50.0 | Warn when one symbol exceeds this % of total notional |
| `--exposure-warn-pct` | float | No | 300.0 | Warn when total notional exceeds this % of equity |

**Output fields:** `equity.total_equity_usdt`, `equity.breakdown[]`, `positions[]`, `total_notional_exposure`, `total_margin_used`, `total_unrealized_pnl`, `exposure_pct_of_equity`, `margin_pct_of_equity`, `largest_concentration`, `warnings[]`

Positions with a zero `positionAmt` are dropped before aggregation (no open exposure). Positions are returned sorted by notional, descending.

BingX returns `data: null` (not `[]`) for `allAccountBalance`/positions endpoints when the account has no activity in that market — the script treats a `null` input the same as an empty array, so pass the raw response through as-is without special-casing it.
