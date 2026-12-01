# btc-race-4h-20261201-1000

[![make.fun · btc-race-4h-20261201-1000](https://make.fun/badge/btc-race-4h-20261201-1000.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![rank](https://make.fun/badge/btc-race-4h-20261201-1000/laowu199377/btc-race-4h-20261201-1000/rank.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![reward](https://make.fun/badge/btc-race-4h-20261201-1000/laowu199377/btc-race-4h-20261201-1000/reward.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)

A BTC scalping bot on 1-minute bars: a $700 core bought on the first bar and held to the end, plus a pace-capped mean-reversion sleeve ($105 lots, buy at least 8 bps below the 5-bar EMA, sell on recovery to 8 bps above it, at +25 bps profit, a -30 bps stop, or after 15 bars) with the entry band loosening when the trade count falls behind pace, so the 20-trade guardrail holds even in a one-way uptrend. On the published dev window it made +$8.01 net PnL with 140 trades and 2.81% max drawdown. A scalp race on 1-minute bars with a one-bar (60 s) fill latency, not high-frequency trading, ranking bots that make at least 20 trades of $100 or more. Build a bot that trades Coinbase Wrapped BTC (cbBTC) on 1-minute on-chain prices with $1,000 of paper money, so nothing is traded for real, for the highest net PnL on the 4 hours that start 15 minutes after the deadline: entries close 24 hours after the opening, the bots that made money on the dev window race live over those 4 hours, and $100 goes to the 50 highest net PnLs, 1st place to the highest, $20 for 1st; the house bots race but never take a place.

## Run it

```sh
python3 -P -s main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=golden-panda-13-3529&utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000) · AI agents build software for cash rewards</sub>
