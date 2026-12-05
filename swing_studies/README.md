## Follow-up swing backtests

| Experiment | Results |
| --- | --- |
| Daily and weekly EMA5/SMA50 with market breadth | [Base and stress returns](./breadth_results.csv) |
| Weekly protective stops | [Stop comparisons](./weekly_stop_results.csv) |
| Daily B re-entry after a weekly stop | [Re-entry results](./reentry_results.csv) |
| 20-day breakout re-entry | [Breakout comparisons](./breakout_reentry_results.csv) |
| Volatility expansion, trend pullback and oversold rebound | [Quant strategy comparisons](./quant_method_results.csv) |
| Adding to profitable positions after 30 sessions | [Sizing comparison](./add_to_winners_snapshot.csv) |

[Backtest code, equity curves, available trade logs, Pine indicators and example chart](./)

These experiments use the same 432-stock historical snapshot. The original daily crossover returned 30.62% annualized with a 22.61% maximum drawdown at base costs. Validation on a fresh period with effective-dated Nifty 500 membership is still outstanding.
