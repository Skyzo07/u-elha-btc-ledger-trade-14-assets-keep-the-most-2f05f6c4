# BTC Ledger bot — "Trade 14 Assets, Keep the Most BTC"

[![BTC Ledger: Trade 14 Assets, Keep the Most BTC](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![Rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/Skyzo07/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![Reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/Skyzo07/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A trading bot for the make.fun `btc-ledger/v1` competition
(`u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4`).

It starts with 1 BTC of paper money, trades ETH, SOL and RAY against
BTC on 15-minute candles, and is scored on final BTC × (1 − worst
drawdown). The bot sits in BTC through flat chop and only buys big
(70% of holdings) into a broad surge — at least two of the three
assets up more than 1.5% over 3 hours — riding the strongest asset
with a 1.5% trailing stop. A small 20% trade at step 200 guarantees at
least one filled trade (required to take a prize) even in a flat
window. See [STRATEGY.md](STRATEGY.md) for the full reasoning,
parameters and backtest results.

## Run

```sh
python3 -P -s main.py
```

Reads JSON candle lines on stdin, one decision line on stdout per
line, until EOF, then exits. Standard library only, no network, no
randomness — the same input always gives the same output.

```sh
echo '{"asset":"ETH","t":1796084100000,"open":"28000000000","high":"28000000000","low":"27900000000","close":"27950000000","volume":"0"}' | python3 -P -s main.py
# {"action":"hold"}
```

## Measured results (local exact-integer replay)

| Window | Score | Final BTC | Worst DD | Trades |
|---|---|---|---|---|
| Practice 1–4 Dec | 1.0232 | 1.0417 | 1.78% | 8 |
| Holdout 15–18 Nov | 0.9969 | 1.0003 | 0.34% | 2 |
| OOS 18–21 Nov | 0.9947 | 0.9974 | 0.26% | 2 |
| OOS 24–27 Nov | 0.9992 | 1.0121 | 1.27% | 4 |
| OOS 27–30 Nov | 0.9958 | 0.9987 | 0.29% | 2 |

Worst window 0.9947; runtime ~0.07 s per 864-line window (limit
300 s); deterministic across runs; exits cleanly with no stderr.

## Files

- `main.py` — the bot (Python 3.13, stdlib only)
- `STRATEGY.md` — how it decides, parameters, why
- `LICENSE` — MIT
