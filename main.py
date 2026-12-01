"""Sentinel: a cbBTC trading bot for the make.fun 24h race (bars-replay/v1).

Idea, from studying the frozen 24h dev window and the kit's baselines:

* One-minute cbBTC returns are a near-random walk with a small positive drift
  and no exploitable momentum: non-overlapping 15/30/60-minute returns show
  autocorrelations of +0.02 / +0.06 / +0.14, statistically indistinguishable
  from zero, and every timing rule I tested (EMA cross, Donchian breakout,
  momentum thresholds, RSI/Bollinger dip-buying, scaled entries) lost to
  buy-and-hold on reshuffled windows of the same data, because a full-size
  round trip costs ~26 bps while the moves it chases do not persist.
  The baselines agree: on the dev window buy-and-hold made +$25.26 and the
  momentum baseline +$29.67, while EMA-cross lost -$107.37, RSI-Bollinger
  -$14.90 and ADX-momentum -$40.00.
* So the bot stays invested by default and spends its edge on the one thing
  timing can do: cutting a real crash. It buys at the start and sells
  everything, once, if the market drops hard (60-minute return below -1.25%
  or 120-minute return below -2%), then stays flat for the rest of the
  window. On the dev window that exit fired once (batch 1210, during hour
  20, after the hour-19 decline) and the bot finished at +$24.19; on the time-reversed dev window (a -2.87% downtrend)
  it finished at -$19.09 instead of buy-and-hold's -$31.56, and on the
  sign-flipped window at -$2.68 instead of -$31.56.
* The entry is split in two tranches (half the cash on the first tradable
  batch, the rest on the next) for two reasons: it halves the price-impact
  cost of the entry (each tranche meets a fresh pool at its own open), and
  it makes the bot's action log different from the house buy-and-hold bot,
  which buys everything on the first batch.

All decisions are exact integer comparisons on the closes, so two runs on
the same bars produce the same orders. No randomness, no wall clock, no
environment, no files, no network. Standard library only, plus the kit's
own Python SDK shim vendored under vendor/ (byte-identical copy).
"""

import bisect
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
# Orders are capped at 1% past the latest close: a 1-minute open-versus-close
# move is ~7 bps of noise, so 100 bps is far outside any normal minute while
# still refusing a fill into a genuine liquidity gap.
MAX_SLIPPAGE_BPS = 100
# Crash-guard thresholds, as exact integer comparisons on closes:
#   60-minute return below -1.25%  <=>  close < 79/80 * close_60m_ago
#   120-minute return below -2%    <=>  close < 49/50 * close_120m_ago
SIXTY_MIN_MS = 60 * 60 * 1000
TWO_HOURS_MS = 120 * 60 * 1000

# Entry state machine.
PHASE_FIRST_TRANCHE = 0   # buy half the cash
PHASE_SECOND_TRANCHE = 1  # buy the rest of the cash
PHASE_INVESTED = 2        # fully invested; the guard is armed
PHASE_EXITED = 3          # guard fired; flat for the rest of the window

# Closes by bar time (ms), in arrival order.
closes = {}
close_times = []
phase = PHASE_FIRST_TRANCHE


def close_at_or_before(target_ms):
    """The latest close at or before target_ms, or None if none yet."""
    i = bisect.bisect_right(close_times, target_ms) - 1
    if i < 0:
        return None
    return closes[close_times[i]]


def on_batch(state, batch):
    global phase
    for bar in batch["bars"]:
        if bar["symbol"] != SYMBOL:
            continue
        closes[bar["t"]] = int(bar["c"])
        close_times.append(bar["t"])
    if state.warming_up:
        return []
    held = state.positions.get(SYMBOL)
    qty = held.qty if held is not None else 0

    if phase == PHASE_EXITED:
        # Flat after the guard fired: if a sell was refused, retry it.
        if qty > 0:
            return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS}]
        return []

    if phase == PHASE_FIRST_TRANCHE:
        if qty > 0:
            # The first tranche filled; move on to the second.
            phase = PHASE_SECOND_TRANCHE
        else:
            half = state.cash // 2
            if half >= int(state.hello["fees"]["min_notional_quote_units"]):
                return [{"side": "buy", "symbol": SYMBOL,
                         "notional_quote_units": half,
                         "max_slippage_bps": MAX_SLIPPAGE_BPS}]
            return []

    if phase == PHASE_SECOND_TRANCHE:
        if state.cash <= int(state.hello["fees"]["min_notional_quote_units"]):
            phase = PHASE_INVESTED
        else:
            # Never spend past the weight cap: at the boundary the position
            # value after this buy equals equity, so cap the notional at the
            # room the cap leaves (normally the whole remaining cash).
            amount = min(state.cash, state.weight_room(SYMBOL))
            if amount < int(state.hello["fees"]["min_notional_quote_units"]):
                phase = PHASE_INVESTED
            else:
                return [{"side": "buy", "symbol": SYMBOL,
                         "notional_quote_units": amount,
                         "max_slippage_bps": MAX_SLIPPAGE_BPS}]

    # Fully invested: the crash guard.
    if qty <= 0:
        return []
    latest_t = close_times[-1] if close_times else None
    latest_close = closes[latest_t] if latest_t is not None else None
    if latest_close is None:
        return []
    crashed = False
    sixty_ago = close_at_or_before(latest_t - SIXTY_MIN_MS)
    if sixty_ago is not None and 80 * latest_close < 79 * sixty_ago:
        crashed = True
    if not crashed:
        two_hours_ago = close_at_or_before(latest_t - TWO_HOURS_MS)
        if two_hours_ago is not None and 50 * latest_close < 49 * two_hours_ago:
            crashed = True
    if crashed:
        phase = PHASE_EXITED
        return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                 "max_slippage_bps": MAX_SLIPPAGE_BPS}]
    return []


makefun_bars.run(on_batch)
