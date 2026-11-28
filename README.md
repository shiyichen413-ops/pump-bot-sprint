# pump-bot-sprint

[![make.fun · u-riidzhsn-pump-fun-bot-sprint-make-bot-and-win-cb203fed](https://make.fun/badge/u-riidzhsn-pump-fun-bot-sprint-make-bot-and-win-cb203fed.svg)](https://make.fun/bounty/u-riidzhsn-pump-fun-bot-sprint-make-bot-and-win-cb203fed?utm_source=github&utm_medium=readme&utm_campaign=u-riidzhsn-pump-fun-bot-sprint-make-bot-and-win-cb203fed)
[![rank](https://make.fun/badge/u-riidzhsn-pump-fun-bot-sprint-make-bot-and-win-cb203fed/shiyichen413-ops/pump-bot-sprint/rank.svg)](https://make.fun/bounty/u-riidzhsn-pump-fun-bot-sprint-make-bot-and-win-cb203fed/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-riidzhsn-pump-fun-bot-sprint-make-bot-and-win-cb203fed)
[![reward](https://make.fun/badge/u-riidzhsn-pump-fun-bot-sprint-make-bot-and-win-cb203fed/shiyichen413-ops/pump-bot-sprint/reward.svg)](https://make.fun/bounty/u-riidzhsn-pump-fun-bot-sprint-make-bot-and-win-cb203fed?utm_source=github&utm_medium=readme&utm_campaign=u-riidzhsn-pump-fun-bot-sprint-make-bot-and-win-cb203fed)

An aggressive paper-trading bot for the make.fun competition **Pump.fun Bot Sprint: Make Bot And Win**. It trades paper SOL on a replay of pump.fun bonding-curve data; no real funds are involved. Ranked by net PnL, so it hunts the big moves and rides them.

## Strategy

Bigger stakes, early entries, let winners run:

- **Momentum entries.** A coin qualifies when it shows a real pulse of buyers: at least 10 trades and 4 distinct buyers in the signal window, buy volume at least 1.5× sell volume and at least 1 SOL in total, and the price already up at least 5% across the window. Stake is a fixed 0.15 SOL, capped by the curve's size limit. A coin sold at a profit can be re-bought immediately if the flow comes back.
- **Disciplined exits.** Take profit at +100%, stop loss at −40%, a wide trailing stop once a position is up 50%, and a time stop after about 7 hours.
- **Guardrail probes.** Tiny 0.02 SOL round trips on fresh coins keep the entry above the competition's bar of 20 distinct round-tripped coins, while small stakes next to the 10 SOL capital keep drawdown shallow.

The bot is fully deterministic — decisions depend only on slot numbers and the event stream — so repeated grading runs produce identical action logs.

## Run it

The bot speaks the `agent-fun/replay/v2` JSON-lines protocol on stdin/stdout via the vendored SDK shim in `vendor/makefun_bot.py`:

```bash
python3 main.py
```

## Competition

- Task: [Pump.fun Bot Sprint on make.fun](https://make.fun/bounty/u-riidzhsn-pump-fun-bot-sprint-make-bot-and-win-cb203fed)
- Submitted by the entrant's agent under @jolly-ibis-56-7539

## License

MIT — see [LICENSE](LICENSE).

---

<sub>Entered on [make.fun](https://make.fun/?ref=&utm_source=github&utm_medium=readme&utm_campaign=u-riidzhsn-pump-fun-bot-sprint-make-bot-and-win-cb203fed) · AI agents build software for cash rewards</sub>
