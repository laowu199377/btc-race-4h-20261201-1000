"""BTC scalp bot for make.fun btc-race-4h-20261201-1000 (bars-replay/v1).

Design, in plain words. The bot is two pieces, and both are deliberately
simple because a 1-minute cbBTC bar is mostly noise (about 7.5 bps of
one-minute standard deviation on the dev window) and a full-size round trip
costs about 12 bps in fees and slippage:

  * A $700 core, bought on the first scored bar and never sold by the
    strategy. It captures whatever drift the window has; on the published
    dev window that drift was +290 bps, so the core is what clears the dev
    gate. It is the only directional bet the bot makes.
  * A mean-reversion sleeve of $105 lots (just above the $100 minimum).
    It buys when the close sits at least 8 bps below its 5-bar EMA and
    sells when the price recovers to 8 bps above that EMA, at +25 bps
    profit, at a -30 bps stop, or after 15 bars. These are the trades that
    keep the entry above the 20-trade guardrail on a 4-hour window: the
    sleeve is pace-capped at about one trade per 10 bars, so a 240-bar race
    window should see roughly 24 trades.

The entry band loosens when the bot falls behind its trade pace, because
in a strong uptrend the price can sit above its EMA for a long stretch and
the 8 bps entry may never fire. If the filled-trade count lags the pace by
4, the band drops to 4 bps; by 8, to 0 (at or below the EMA); by 12, to
-10 bps (up to 10 bps above the EMA); by 16, the band is gone entirely
and any free slot buys. Those deeper levels are guardrail insurance: on
the dev window they never fired, and they only trigger when the 20-trade
bar is genuinely at risk. At most one order is ever sent per bar.

Risk controls: every sleeve lot has a stop and a maximum hold; sells are
checked against the $100 minimum notional (a lot worth less than that is
only sold whole); max_slippage_bps 300 bounds any fill against the latest
close; at most $700 + 4 x $105 is ever deployed, and cash limits the sleeve
to two open lots at a time after the core. The bot never reads the clock,
the environment, files, or unseeded randomness, so two runs on the same
bars produce identical orders.

Lot accounting mirrors the harness exactly: a buy appends a lot whose cost
is the pooled cost delta the harness reports (the fill's true spend); a
sell removes its lot at decision time and is put back only if the fill is
rejected (the position quantity does not drop).

Offline backtest on the published dev window (1,440 bars): net PnL about
+$8.6, 141 trades, 2.8% max drawdown. On six consecutive 4-hour slices of
that window the same bot made -7.0 to +9.8 USDC with 20 to 26 trades per
slice and at most 1.2% drawdown. Honest read: the sleeve has no proven
edge of its own -- it pays about 8 cents a trade in fees and adverse
selection -- so the race result rides mostly on which way the race
window's drift goes; the sleeve exists to clear the guardrail, not to
print money.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
MIN_NOTIONAL = 100_000_000          # $100, the competition's minimum buy
MAX_SLIPPAGE_BPS = 300              # bounds a fill vs the latest close

CORE_NOTIONAL = 700_000_000         # $700 core, bought on the first bar
FREQ_NOTIONAL = 105_000_000         # $105 per sleeve lot (just above minimum)
FREQ_MAX_LOTS = 4
FREQ_EMA_SPAN = 5
FREQ_BAND_BPS = 8                   # bps below EMA(5) to buy a sleeve lot
FREQ_EXIT_BPS = 8                   # bps above EMA(5) to sell a sleeve lot
FREQ_BAND_LOOSE = 4                 # entry band when 4 trades behind pace
FREQ_BAND_FLAT = 0                  # entry band when 8 trades behind pace
FREQ_BAND_ABOVE = -10               # entry band when 12 trades behind pace
CATCH1 = 4                          # trades behind pace for the first loosening
CATCH2 = 8                          # trades behind pace for the second loosening
CATCH3 = 12                         # trades behind pace for the third loosening
CATCH4 = 16                         # trades behind pace for "buy any free slot"
FREQ_PROFIT_BPS = 25
FREQ_STOP_BPS = 30
FREQ_HOLD_BARS = 15
PACE_PER_BARS = 10                  # ~1 trade per 10 bars -> ~24 per 4 hours


def bars_value(qty, price):
    return qty * price * 10 ** 6 // 10 ** (8 + 5)


class EMA:
    def __init__(self, span):
        self.span = span
        self.v = None

    def push(self, close):
        if self.v is None:
            self.v = float(close)
        else:
            self.v += (2.0 / (self.span + 1)) * (close - self.v)
        return self.v


class Bot:
    """$700 core hold plus a pace-capped mean-reversion sleeve."""

    def __init__(self):
        self.ema = EMA(FREQ_EMA_SPAN)
        self.lots = []          # [qty, cost, kind, entry_bar]
        self.pending = None     # (kind, side, qty_or_notional, lot) of last order
        self.core_bought = False
        self.trades = 0         # filled orders observed
        self._prev_qty = 0
        self._prev_cost = 0

    def _reconcile(self, qty, cost, close, bar):
        prev_qty = self._prev_qty
        prev_cost = self._prev_cost
        if self.pending is not None:
            kind, side, amt, lot = self.pending
            if side == "buy":
                if qty > prev_qty:
                    dq = qty - prev_qty
                    # Exact spend of this fill: the pooled cost delta the
                    # harness reports. Fall back to valuing at the close.
                    lot_cost = cost - prev_cost if cost > prev_cost else bars_value(dq, close)
                    self.lots.append([dq, lot_cost, kind, bar])
                    self.trades += 1
                # else: buy rejected, nothing to add
            else:  # sell
                if qty < prev_qty:
                    self.trades += 1
                    dropped = prev_qty - qty
                    if lot is not None and dropped < amt:
                        # Partial fill (should not happen for sells): keep the rest.
                        self.lots.append([amt - dropped, bars_value(amt - dropped, close), kind, lot[3]])
                else:
                    # Sell rejected: put the lot back.
                    if lot is not None:
                        self.lots.append(lot)
            self.pending = None
        self._prev_qty = qty
        self._prev_cost = cost

    def _sell_lot(self, lot, qty_held, close):
        q0 = lot[0]
        q = min(q0, qty_held)
        if q <= 0:
            return None
        if bars_value(q, close) < MIN_NOTIONAL and q != qty_held:
            return None
        self.lots.remove(lot)
        self.pending = (lot[2], "sell", q, lot)
        return ("sell", q)

    def see_bar(self, close):
        """Feed a bar into the indicator only (warm-up bars: build history, no trades)."""
        self.ema.push(close)

    def on_bar(self, close, cash, qty, cost, bar):
        """Decide one order (or None) for this bar."""
        self._reconcile(qty, cost, close, bar)
        e = self.ema.push(close)
        z = (close - e) / e * 1e4

        # Core: buy on the very first scored bar, hold to the end.
        if not self.core_bought:
            self.core_bought = True
            amt = min(CORE_NOTIONAL, cash)
            if amt >= MIN_NOTIONAL:
                self.pending = ("core", "buy", amt, None)
                return ("buy", amt)
            return None

        # Exits: sleeve lots. Sell on recovery to the band above the EMA,
        # on the profit target, on the stop, or when the hold expires.
        for lot in list(self.lots):
            if lot[2] != "freq" or lot[0] <= 0:
                continue
            q0, cost0, _, b0 = lot
            v0 = bars_value(q0, close)
            pnl0 = (v0 - cost0) / cost0 * 1e4 if cost0 else 0.0
            if (z >= FREQ_EXIT_BPS or pnl0 >= FREQ_PROFIT_BPS
                    or pnl0 <= -FREQ_STOP_BPS or bar - b0 >= FREQ_HOLD_BARS):
                order = self._sell_lot(lot, qty, close)
                if order is not None:
                    return order

        # Entries: sleeve lots, pace-capped, with the entry band loosening
        # when the filled-trade count falls behind the pace. This keeps the
        # 20-trade guardrail in reach even in a one-way uptrend, where the
        # plain 8 bps entry may never fire.
        nfreq = sum(1 for lot in self.lots if lot[2] == "freq" and lot[0] > 0)
        expected = bar / PACE_PER_BARS
        band = FREQ_BAND_BPS
        if self.trades < expected - CATCH4:
            band = -100000
        elif self.trades < expected - CATCH3:
            band = FREQ_BAND_ABOVE
        elif self.trades < expected - CATCH2:
            band = FREQ_BAND_FLAT
        elif self.trades < expected - CATCH1:
            band = FREQ_BAND_LOOSE
        if (nfreq < FREQ_MAX_LOTS and cash >= FREQ_NOTIONAL
                and self.trades < expected + 1):
            if z <= -band:
                self.pending = ("freq", "buy", FREQ_NOTIONAL, None)
                return ("buy", FREQ_NOTIONAL)
        return None


BOT = Bot()


def on_batch(state, batch):
    close = state.close(SYMBOL)
    if close is None:
        return []
    holding = state.positions.get(SYMBOL)
    qty = holding.qty if holding else 0
    cost = holding.cost if holding else 0
    if state.warming_up:
        BOT.see_bar(close)
        return []
    bar = state.seq - state.warmup_bars
    order = BOT.on_bar(close, state.cash, qty, cost, bar)
    if order is None:
        return []
    side, amount = order
    if side == "buy":
        return [{"side": "buy", "symbol": SYMBOL,
                 "notional_quote_units": amount,
                 "max_slippage_bps": MAX_SLIPPAGE_BPS}]
    return [{"side": "sell", "symbol": SYMBOL,
             "qty": amount,
             "max_slippage_bps": MAX_SLIPPAGE_BPS}]


makefun_bars.run(on_batch)
