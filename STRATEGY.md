# STRATEGY.md — BTC Ledger bot: broad-surge rider

## The game in one paragraph

The bot starts with 1 BTC of paper money and trades ETH, SOL and RAY
against BTC on 15-minute candles. Every order fills at the *next*
candle's open and pays a 0.3% fee; every order is 20–100% of total
holdings. Score = final BTC × (1 − worst drawdown), so a trade has to
earn more than the drawdown it causes — a 5% gain with a 5% drawdown
scores *below* just holding BTC (1.0000). Positions still held at the
end are force-sold at the latest close with the fee. At least one filled
trade is required to take a prize; a hold-only entry ranks below every
trader even if it scores 1.0000.

## What the data showed

Backtested on the practice window (1–4 Dec 2026) plus four out-of-sample
windows of Binance 15-minute ETHBTC / SOLBTC / RAYBTC candles
(15–18, 18–21, 24–27, 27–30 Nov 2026; RAY via RAYUSDT/BTCUSDT, as
Binance lists no RAYBTC pair):

- 15-minute returns have ~zero or negative lag-1 autocorrelation: the
  kit momentum baseline (buy 20% on every up candle, sell on every down
  candle) churns 400+ trades, pays the fee 400 times and scores
  **0.59–0.62** on every window — catastrophic.
- Most windows are flat chop (assets finish −3% to +1.4% vs BTC over
  3 days). Any strategy that trades often loses ~2–5% to fees and
  adverse fills (fill at the next open, one candle after the signal).
- The practice window is the exception: the first ~54 hours are flat,
  then the last 12 hours surge +4–5% per asset (the 3 Dec BTC crash,
  alts falling less in USD). Buy-and-hold ETH for the whole window
  scores 1.0689 — but buy-and-hold scores 0.91–0.99 on the flat
  windows, so it is a bad worst case.
- Conclusion: trade rarely, only on a *broad* surge, with size, and
  get out fast when it breaks. In flat windows the bot should be
  almost entirely in BTC.

## The rules

Per asset the bot keeps the last closes, the high close since entry,
and a cooldown step. It mirrors the house ledger in exact integers
(BTC balance, positions, pending fills with the ×9970/10000 fee), so it
never issues a buy the replay would reject for insufficient BTC, and
it knows a pending order filled only when the asset's next line closes
exactly 15 minutes after the decision line.

1. **Warm-up (12 closes).** No decision before 12 closes exist.
2. **Surge entry.** On each line, compute every asset's 12-candle
   (3-hour) return. If at least **2 of 3** assets are up more than
   **+1.5%**, and *this* asset is the strongest of the three, and its
   6-candle return is above **+0.2%** (never buy a price that is
   already falling), buy **70%** of total holdings in it.
3. **Ride.** While holding, exit (sell 100%) when the price falls
   **1.5%** below the highest close since entry (trailing stop) or
   when the 6-candle return drops below **−0.8%**. After any exit,
   that asset cannot be re-bought for **12 steps** — the first trace
   showed the naive version re-buying a broken surge five times in
   eight steps and giving the whole gain back.
4. **End of window.** No new buys after step **272**; sell every
   position at step **280**, so the bot never holds into the final
   chop or the forced liquidation at the latest close.
5. **Safety trade.** If no surge ever comes, buy **20%** of the
   strongest asset at step **200** and sell it at step 280. This is
   the prize-eligibility guarantee: at least one filled trade in
   every window, at a worst observed cost of 0.26% of equity. It
   never buys into a freefall: while the best asset's 12-candle
   return is below **−1%** the trade waits; from step **260** it
   fires regardless, so the guard can never cost eligibility.

## Parameters

| Parameter | Value | Why |
|---|---|---|
| Lookback (surge return) | 12 candles (3 h) | 24-candle entry was too late; 8-candle too noisy |
| Entry threshold | +1.5% | +1.0% fired on chop and lost ~2% per flat window; +1.8% missed surges |
| Min. confirming assets | 2 of 3 | 1 fires on single-asset spikes (RAY chop); 3 almost never fires |
| Buy size | 70% of holdings | 60% left gains on the table; 80% hits a cliff (practice 0.9998) |
| Trailing stop | 1.5% | 1.0–3.0% all similar; 1.5% is the middle of the plateau |
| Exit (6-candle return) | −0.8% | −0.5% exits too early; −1.2%+ rides reversals down |
| Short-trend filter | 6-candle return > +0.2% | blocks buying into an already-falling price |
| Cooldown after exit | 12 steps | 0 steps re-buys broken trends; 24 steps misses re-entries |
| No buys after / force sell | step 272 / 280 | avoids final-chop losses and the end liquidation |
| Safety trade | 20% at step 200 (force at 260) | guarantees ≥1 filled trade; worst observed cost 0.26% |

## Measured results (exact-integer local replay engine)

Score = final BTC × (1 − worst drawdown), in BTC (1.0000 = hold).

| Window | Score | Final BTC | Worst DD | Trades |
|---|---|---|---|---|
| Practice 1–4 Dec | **1.0232** | 1.0417 | 1.78% | 8 |
| Holdout 15–18 Nov | 0.9969 | 1.0003 | 0.34% | 2 |
| OOS 18–21 Nov | 0.9947 | 0.9974 | 0.26% | 2 |
| OOS 24–27 Nov | 0.9992 | 1.0121 | 1.27% | 4 |
| OOS 27–30 Nov | 0.9958 | 0.9987 | 0.29% | 2 |

Worst window 0.9947, mean 1.0020 across the five windows. The
parameter neighbourhood is a plateau, not a peak: entry 1.3–1.8%,
trail 1.5–3.0%, buy 60–75% and cooldown 6–12 all give worst ≥ 0.9947,
and the holdout window (fetched after tuning) confirms 0.9969. The
one rejected direction was a slower 16-candle lookback: it scored
1.0399 on practice but only 0.9798 on the holdout — a
practice-only peak, discarded.

For comparison on the same engine: kit momentum baseline 0.59–0.62
everywhere; EMA trend-follower 0.90–0.97; mean-reversion 0.92–1.00;
relative-strength rotation 0.85–0.95; volatility-targeted trend with
drawdown guard 0.97–0.98. Buy-and-hold a single asset scores up to
1.0689 on practice but 0.91 on flat windows.

## Behavioural guarantees

- Deterministic: no randomness, no clock, no network; two runs on the
  same candles give byte-identical decisions (verified).
- Lockstep: exactly one JSON line out per line in, flushed before the
  next line is read; exits cleanly at EOF.
- Fast: ~0.07 s for a full 864-line window (limit 300 s).
- Robust input: any unparseable line (bad JSON, missing keys, unknown
  asset, non-digit prices) is answered with `{"action":"hold"}`.
- Standard library only (`json`, `sys`); Python 3.13.

## Risks (honest)

The final window (11–14 Dec) is unseen. If it surges like the
practice window, this bot should score ~1.02; if it is flat chop, it
should score ~0.995 — near-hold, but prize-eligible, which hold is
not. If it crashes steadily, the bot stays mostly in BTC and the
safety trade fires late at step 260 for a small, bounded loss. The
design deliberately sacrifices upside in a slow grind (it needs a
sharp broad surge to enter) in exchange for never bleeding out in
chop — the failure mode that kills every frequent-trading bot on this
scoring rule.
