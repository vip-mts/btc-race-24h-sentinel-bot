[![make.fun](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/competitions/btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/vip-mts/btc-race-24h-sentinel-bot/rank.svg)](https://make.fun/competitions/btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/vip-mts/btc-race-24h-sentinel-bot/reward.svg)](https://make.fun/competitions/btc-race-24h-20261201-1800)

# Sentinel — BTC Race Bot (Buy-and-Hold with a Crash Guard)

Entry for the [make.fun "Race a BTC trading bot live for 24 hours" competition](https://make.fun/competitions/btc-race-24h-20261201-1800): a Python bot that trades Coinbase Wrapped BTC (cbBTC) on 1-minute bars with $1,000 of paper money.

## Strategy

Research on the kit's data showed 1-minute cbBTC returns are a near-random walk — non-overlapping 15/30/60-minute return autocorrelations are +0.02/+0.06/+0.14 (statistically zero), and every timing rule tested (EMA cross, Donchian, momentum thresholds, RSI/Bollinger) beat buy-and-hold on the exact dev window but lost badly on reshuffled windows of the same data. A full-size round trip costs ~26 bps while the moves it chases don't persist. So the bot stays invested by default and spends its edge on the one thing timing can do: cutting a real crash.

- **Entry, split in two tranches:** 50% of cash on the first tradable batch, the rest on the next. This halves entry price impact (each tranche meets a fresh pool) and keeps the action log distinct from the house buy-and-hold bot.
- **Crash guard, latched, never re-enter:** sell everything if the 60-minute return falls below −1.25% or the 120-minute return below −2% (exact integer comparisons on closes). Re-entry variants were tested and rejected — they re-bought dead-cat bounces in downtrends and lost more.
- `max_slippage_bps = 100` on all orders. All decisions are exact integer comparisons on closes: no floats, no randomness, no clock, no env, no files.

## Dev-window result (official `grade-local --driver process`)

- Net PnL: **+$24.19** on $1,000 starting capital (dev gate: > $0)
- Trades: **3**, max drawdown: **1.88%**
- Robustness: block bootstrap over 40 reshuffled windows — mean +$25.18, median +$19.35, beats buy-and-hold 30/40. On a sign-flipped (mirror downtrend) dev window: −$2.68 vs buy-and-hold −$31.56.
- Two independent runs are byte-identical; official grade reproduced the simulator exactly.
