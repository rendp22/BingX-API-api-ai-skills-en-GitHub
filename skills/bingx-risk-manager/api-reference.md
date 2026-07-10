# API Endpoints

**Base URLs:** see [`references/base-urls.md`](../references/base-urls.md) | **Auth:** HMAC-SHA256 — see [`references/authentication.md`](../references/authentication.md)

---

## 1. Get Account Balance

`GET /openApi/swap/v3/user/balance`

Rate limit: 1/s per UID.

Used to source `balance` (equity) for both sizing and guard calculations.

**Response data (relevant fields):** `balance.equity`, `balance.availableMargin`

---

## 2. Get Realized PnL (Today)

`GET /openApi/swap/v2/user/income`

Rate limit: 1/s per UID.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| incomeType | string | No | `REALIZED_PNL` to isolate trading PnL from funding/fees |
| startTime | int64 | No | Start of current UTC day, in milliseconds |
| limit | int | No | Max 1000 |

**Response data:** array of `{ incomeType, income, symbol, time }` — sum `income` across the array to get `daily_pnl`.

---

## 3. Get Current Price (optional)

`GET /openApi/swap/v2/quote/ticker`

Rate limit: 100/10s per IP. No authentication required.

Used only when the user asks to size a trade without giving an explicit entry price.

---

# risk_calc.py Reference

`scripts/risk_calc.py` is a stateless calculator — it makes no network calls and stores no data.

## Mode: size

| Flag | Type | Required | Default | Description |
|------|------|----------|---------|-------------|
| `--balance` | float | Yes | — | Account equity in USDT |
| `--risk-pct` | float | No | 1.0 | % of balance to risk on this trade |
| `--entry-price` | float | Yes | — | Planned entry price |
| `--stop-price` | float | Yes | — | Planned stop-loss price |
| `--max-leverage` | float | No | 20 | Upper bound on leverage tiers considered |
| `--max-margin-pct` | float | No | 20 | Max % of balance to lock as margin |
| `--liq-safety-factor` | float | No | 0.5 | Fraction of the rough liquidation buffer (100/leverage%) the stop distance must stay within |

**Output fields:** `risk_amount`, `stop_distance_pct`, `position_size`, `notional_value`, `margin_by_leverage[]`, `recommended_leverage`, `liquidation_buffer_leverage_cap`, `warnings[]`

**Leverage recommendation logic:** the script computes two independent caps — one from `max_margin_pct` (don't lock up too much balance as margin) and one from `liq_safety_factor` (don't let the stop sit too close to the approximate liquidation buffer) — and recommends the lower of the two, rounded up to the nearest standard tier (1/2/3/5/10/20/50/100x), never exceeding `--max-leverage`.

> The liquidation buffer estimate (`100 / stop_distance_pct * liq_safety_factor`) is a rough approximation based on price distance alone. It does **not** account for maintenance margin tiers, funding fees, or cross-margin sharing across positions — always leave extra room versus the exchange's actual liquidation price shown in `bingx-swap-account` positions.

## Mode: guard

| Flag | Type | Required | Default | Description |
|------|------|----------|---------|-------------|
| `--balance` | float | Yes | — | Account equity in USDT |
| `--daily-pnl` | float | Yes | — | Sum of today's realized PnL (negative = loss) |
| `--max-daily-loss-pct` | float | No | 3.0 | Loss threshold, as % of balance, that triggers STOP |

**Output fields:** `status` (`OK` / `WARNING` / `STOP`), `daily_pnl`, `loss_pct_of_balance`, `max_daily_loss_pct`, `message`

`WARNING` triggers at 70% of `max_daily_loss_pct`; `STOP` triggers at or above 100%.
