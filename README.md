[![make.fun · btc-race-24h-20261130-0200](https://make.fun/badge/btc-race-24h-20261130-0200.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![rank](https://make.fun/badge/btc-race-24h-20261130-0200/sanschiko3-dotcom/btc-race-24h-20261130-0200-v2/rank.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![reward](https://make.fun/badge/btc-race-24h-20261130-0200/sanschiko3-dotcom/btc-race-24h-20261130-0200-v2/reward.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)

# BTC trading bot — two long-only sleeves

Sleeve A starts with $600 and commits its full sleeve cash after 30-bar momentum rises above +30 bps; it sells below -30 bps. Sleeve B starts with $400 and buys half its available cash when the close is above EMA(60) and the highest close in the last 10 bars is at least 15 bps above the current close. Sleeve B exits at +80 bps take-profit or -40 bps stop-loss from entry; these wider exits reduce round-trip fees. Each sleeve waits 10 bars after a sell fill before buying again, which helps avoid rebuying into the same slide. The minimum buy is $100, maximum slippage is 100 bps, and all calculations use deterministic integer math.

## Measured (dev replay, official grade-local)

Net PnL: **+11.754374 USDC** (return +1.175%)  
Trades: **24**  
Win rate: **50%**  
Maximum drawdown: **0.723%**  
Fees: **3.53162 USDC** (net PnL at 2x fees still +8.207605 USDC)  
Rejected orders: **0**

Guardrails met (≥1 trade, max drawdown ≤25%). L1 regrade reproduced byte for byte (deterministic). Per-hour equity PnLs from the official grader (USDC): 0.00, 0.00, 0.00, 0.00, -1.40, -0.59, +0.38, +2.17, +0.19, -0.56, -3.30, 0.00, 0.00, +3.29, -3.20, +4.97, +5.34, -1.87, +0.15, -0.41, +8.90, -2.31, 0.00, 0.00.

Variant note: v1 (sleeve B TP +40 / SL -20, no cooldown) graded +6.987021 USDC on the same official grader with 40 trades. Widening sleeve B's exits to TP +80 / SL -40 and adding a 10-bar post-sell cooldown per sleeve raised dev PnL to +11.754374 USDC with 24 trades and lower drawdown (0.723% vs 0.788%). Wider still (TP +100 / SL -50) fell back to +8.260, and a 15-bar cooldown fell to +7.895, so +80/-40 with cooldown 10 is the measured peak, not an open-ended widening. Narrow momentum (±20 bps) was disastrous (-18.607) and is not used.

## Run it

\`python3 main.py\`
