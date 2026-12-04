# BTC Ledger bot: broad-surge rider with a trailing stop and a safety trade.
#
# Idea (see STRATEGY.md for the full reasoning): most 3-day windows of
# ETH/SOL/RAY quoted in BTC are flat chop, and a 0.3% fee per side eats any
# strategy that trades often. The only moves worth paying for are broad
# surges -- all three alts rising against BTC together, like the last 12
# hours of the practice window (+4-5% per asset). So this bot sits in BTC
# until at least two of the three assets are up more than 1.5% over the
# last 12 candles (3 hours), buys 70% of total holdings in the strongest
# one, rides it with a 1.5% trailing stop, and gets out when the 6-candle
# return turns below -0.8%. It never re-buys an asset for 12 steps after
# an exit, stops opening new positions after step 272, and sells
# everything at step 280 so it never holds into the final chop. If no
# surge ever comes, one small 20% trade at step 200 guarantees the entry
# still counts as a trader (at least one filled trade is required) -- but
# never into a freefalling asset: the safety trade waits while the best
# asset is down more than 1% over 12 candles, and fires regardless from
# step 260 so the guard can never cost the entry its eligibility.
#
# Protocol (agent-fun/btc-ledger/v1): one JSON line in per candle, one
# JSON line out before the next line is read. Prices are integer strings
# in pBTC (10^-12 BTC) per whole unit. Decisions are buy/sell/hold with a
# whole percent 20-100 of total holdings. Anything unparseable is a hold.
# No randomness, no network, no clock: the same input always gives the
# same output. Standard library only.
#
# Ledger mirror: the bot tracks its own BTC balance, positions and pending
# orders with the house's exact integer math, so it knows when a buy
# would be rejected (spend over cash) and never issues one. A pending
# order fills at the next candle's open only when the next line for that
# asset closes exactly 15 minutes later; otherwise it never filled.

import json
import sys

STEP_MS = 15 * 60 * 1000
START_PBTC = 1_000_000_000_000
FEE_NUM = 9970
FEE_DEN = 10000
SCALE = 10 ** 12

# Strategy parameters (tuned on the practice window + 3 out-of-sample
# windows, validated on a 4th holdout window; see STRATEGY.md).
LOOKBACK = 12          # candles (3h) for the surge return
ENTRY = 0.015          # 12-candle return that counts as a surge
MIN_CONFIRM = 2        # of the 3 assets must be surging
BUY_PCT = 70           # % of total holdings bought in the strongest asset
TRAIL = 0.015          # trailing stop below the high since entry
EXIT_RET = -0.008      # 6-candle return that ends a ride
SHORT_N = 6            # candles for the short-trend filter
SHORT_MIN = 0.002      # short return must exceed this to buy
COOLDOWN = 12          # steps with no re-buy of an asset after an exit
NO_BUY_AFTER = 272     # step after which no new position is opened
FORCE_SELL_AT = 280    # step at which every position is sold
SAFETY_STEP = 200      # step of the guaranteed-eligibility trade
SAFETY_PCT = 20        # size of that trade
SAFETY_MIN_RET = -0.010  # never buy the safety trade into a best asset
                         # falling faster than this over 12 candles...
SAFETY_FORCE_STEP = 260  # ...but from here it fires regardless, so the
                         # guard can never cost the entry its eligibility
WARMUP = 12            # closes needed before any decision
ASSETS = ("ETH", "SOL", "RAY")

HOLD = {"action": "hold"}


def value_pbtc(qty, price):
    """BTC value of qty (1e-12 units) at price pBTC/unit, floored."""
    return (qty * price) // SCALE


class Bot:
    def __init__(self):
        self.balance = START_PBTC
        self.pos = {}        # asset -> qty in 1e-12 units
        self.latest = {}     # asset -> latest close (int pBTC)
        self.pending = {}    # asset -> ("buy", spend, t) | ("sell", qty, t)
        self.closes = {a: [] for a in ASSETS}
        self.high = {a: None for a in ASSETS}   # high close since entry
        self.cool_until = {a: -1 for a in ASSETS}
        self.step = 0
        self.last_t = None
        self.safety_done = False

    # -- ledger ---------------------------------------------------------
    def total_holdings(self):
        total = self.balance
        for asset, qty in self.pos.items():
            total += value_pbtc(qty, self.latest[asset])
        return total

    def pending_buy_spend(self):
        return sum(v[1] for v in self.pending.values() if v[0] == "buy")

    def resolve_pending(self, asset, t, open_px):
        """Apply the fill of the order decided on this asset's previous
        line, which fills at this candle's open -- but only if this line
        closes exactly one step after the decision line."""
        order = self.pending.pop(asset, None)
        if order is None or t != order[2] + STEP_MS:
            return
        if order[0] == "buy":
            qty = (order[1] * FEE_NUM // FEE_DEN) * SCALE // open_px
            if qty:
                self.balance -= order[1]
                self.pos[asset] = self.pos.get(asset, 0) + qty
        else:
            proceeds = value_pbtc(order[1], open_px) * FEE_NUM // FEE_DEN
            self.balance += proceeds
            self.pos[asset] = self.pos.get(asset, 0) - order[1]
            if self.pos[asset] <= 0:
                self.pos.pop(asset, None)

    def buy(self, asset, pct, t):
        spend = self.total_holdings() * pct // 100
        if spend <= 0 or spend > self.balance - self.pending_buy_spend():
            return None
        self.pending[asset] = ("buy", spend, t)
        return {"action": "buy", "pct": pct}

    def sell(self, asset, pct, t):
        qty = self.pos.get(asset, 0)
        if qty <= 0:
            return None
        amount = (self.total_holdings() * pct // 100) * SCALE // self.latest[asset]
        qty = min(amount, qty)
        if qty == 0:
            return None
        self.pending[asset] = ("sell", qty, t)
        return {"action": "sell", "pct": pct}

    # -- decisions ------------------------------------------------------
    def decide(self, line):
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset, t = c.get("asset"), c.get("t")
        open_s, close_s = c.get("open"), c.get("close")
        if asset not in ASSETS or type(t) is not int:
            return HOLD
        if not (isinstance(open_s, str) and open_s.isascii() and open_s.isdigit()
                and isinstance(close_s, str) and close_s.isascii()
                and close_s.isdigit()):
            return HOLD
        if len(open_s) > 20 or len(close_s) > 20:
            return HOLD
        open_px, close_px = int(open_s), int(close_s)

        if self.last_t is None or t != self.last_t:
            self.step += 1
            self.last_t = t
        self.resolve_pending(asset, t, open_px)
        self.latest[asset] = close_px
        closes = self.closes[asset]
        closes.append(close_px)

        held = self.pos.get(asset, 0) > 0
        if held:
            if self.high[asset] is None or close_px > self.high[asset]:
                self.high[asset] = close_px
        else:
            self.high[asset] = None

        if len(closes) < WARMUP or len(closes) <= LOOKBACK:
            return HOLD

        # Forced exit near the end: sell everything, do not hold into the
        # final chop and the forced liquidation at the latest close.
        if self.step >= FORCE_SELL_AT and held:
            return self.sell(asset, 100, t) or HOLD

        # 12-candle returns for all three assets (current line included).
        rets = {}
        for a in ASSETS:
            cl = self.closes[a]
            rets[a] = cl[-1] / cl[-1 - LOOKBACK] - 1.0 if len(cl) > LOOKBACK else 0.0
        n_confirm = sum(1 for v in rets.values() if v > ENTRY)
        short_ret = (closes[-1] / closes[-1 - SHORT_N] - 1.0
                     if len(closes) > SHORT_N else 0.0)

        if not held:
            if self.step > NO_BUY_AFTER:
                return HOLD
            if self.step <= self.cool_until[asset]:
                return HOLD
            if (n_confirm >= MIN_CONFIRM and rets[asset] > ENTRY
                    and rets[asset] == max(rets.values())
                    and short_ret > SHORT_MIN):
                order = self.buy(asset, BUY_PCT, t)
                if order is not None:
                    self.high[asset] = close_px
                    return order
            # Safety trade: one small trade so a flat window still has a
            # filled trade and stays prize-eligible. It does not buy into
            # a freefalling best asset (12-candle return under
            # SAFETY_MIN_RET): it waits for a later step, but from
            # SAFETY_FORCE_STEP on it fires regardless, so the guard can
            # never cost the entry its eligibility.
            if not self.safety_done and self.step >= SAFETY_STEP:
                best = max(rets, key=rets.get)
                if (asset == best
                        and (rets[best] > SAFETY_MIN_RET
                             or self.step >= SAFETY_FORCE_STEP)):
                    order = self.buy(asset, SAFETY_PCT, t)
                    if order is not None:
                        self.safety_done = True
                        self.high[asset] = close_px
                        return order
            return HOLD

        # Held: ride while the short trend holds and the price stays
        # within the trailing stop of its high since entry.
        if ((self.high[asset] is not None
                and close_px < self.high[asset] * (1 - TRAIL))
                or short_ret < EXIT_RET):
            self.cool_until[asset] = self.step + COOLDOWN
            return self.sell(asset, 100, t) or HOLD
        return HOLD


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
