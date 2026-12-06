# Nifty 500 swing research

[Fresh five-year test of the daily EMA5/SMA50 strategy with historical membership, 2015–2019](swing_studies/fresh_period/README.md)

**Five years of NSE cash-equity data · 6 Dec 2021 to 4 Dec 2026**

| Snapshot securities | Admitted to simulation | Variants simulated | Variants blocked | Cost cases |
| ---: | ---: | ---: | ---: | ---: |
| 500 | 432 | 93 | 27 | 2 |

[Rankings](variant_study/rankings.csv) · [All 120 strategies](variant_study/strategy_status.csv) · [Portfolio metrics](variant_study/portfolio_metrics.csv) · [Universe audit](variant_study/universe.csv) · [Run configuration](variant_study/run_config.json)

> **Scope.** The 500 names come from a current snapshot applied backward. The portfolio uses 432 names with admissible data. Corporate-action review excluded 42 names and unresolved EQ gaps excluded 26. This universe has survivorship and availability bias.

## Portfolio leaderboard

The combined ranking equally weights lower maximum drawdown, higher mean net R, and higher realized reward-to-risk. Each cost case is ranked independently. Reward-to-risk divides mean winning net R by the absolute mean losing net R. A rank requires at least one winner and one loser in that cost case. IDs 023 and 024 are simulated and counted once in the ranking.

| Base rank | Strategy | Trades base / stress | Max drawdown base / stress | Net expectancy base / stress | Reward-to-risk base / stress | Base CAGR | Base exposure |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 007 High-tight flag after a rapid advance | 7 / 7 | 0.87% / 0.93% | +0.270R / +0.188R | 1.98 / 1.75 | 0.09% | 0.19% |
| 2 | 116 High-volatility market sell-off followed by a stock-specific failed breakdown | 108 / 106 | 5.65% / 5.88% | +0.405R / +0.353R | 1.69 / 1.42 | 2.15% | 3.54% |
| 3 | 001 Multi-leg VCP with successively smaller pullbacks | 10 / 10 | 0.91% / 1.03% | +0.655R / +0.522R | 1.64 / 1.37 | 0.28% | 0.32% |
| 4 | 110 Daily range reclaim with a fully completed monthly trend filter | 559 / 556 | 13.71% / 21.94% | -0.030R / -0.157R | 1.71 / 1.46 | -0.80% | 19.15% |
| 5 | 076 Breakaway gap out of a multiweek base with a post-gap hold | 178 / 176 | 5.08% / 9.13% | -0.075R / -0.214R | 1.71 / 1.43 | -0.59% | 5.10% |
| 6 | 047 Shallow pullback followed by a bullish outside day | 725 / 715 | 17.29% / 26.03% | -0.007R / -0.117R | 1.70 / 1.52 | -0.44% | 21.77% |
| 7 | 003 VCP within a larger weekly base, using the inner pivot | 3 / 3 | 0.37% / 0.42% | +0.841R / +0.694R | 1.61 / 1.32 | 0.11% | 0.07% |
| 8 | 029 Heavy-volume support rejection with next-session confirmation | 139 / 136 | 3.75% / 4.71% | +0.230R / +0.122R | 1.61 / 1.43 | 1.53% | 5.79% |
| 9 | 086 Wide-range down bar followed by a reclaim of its midpoint | 693 / 686 | 22.77% / 33.41% | -0.016R / -0.138R | 1.67 / 1.49 | -0.56% | 20.28% |
| 10 | 002 VCP with dry-up in the final contraction | 4 / 4 | 0.27% / 0.32% | +0.335R / +0.184R | 1.60 / 1.30 | 0.03% | 0.04% |

- **Base costs.** lowest drawdown 002, highest expectancy 003, highest reward-to-risk 007.
- **Stress costs.** lowest drawdown 002, highest expectancy 003, highest reward-to-risk 007.

**Cost and sample check.** 86 unique variants had at least 100 closed trades, 10 winners and 10 losers under both cost assumptions. 2 of those had positive expectancy and positive CAGR in both runs.

- **116 High-volatility market sell-off followed by a stock-specific failed breakdown.** Stress case closed 106 trades with +1.86% CAGR, +0.353R per trade and 5.88% maximum drawdown.
- **029 Heavy-volume support rejection with next-session confirmation.** Stress case closed 136 trades with +0.79% CAGR, +0.122R per trade and 4.71% maximum drawdown.

![Base-case equity and drawdown for the top three variants](variant_study/leaders.png)

## Blocked variants

- **118** · Historical advance/decline breadth series unavailable.
- **111** · Historical broad-market breadth universe unavailable.
- **062, 063, 064, 065, 067, 068, 069, 070, 087, 114, 119** · Historical sector classification/constituents/sector series unavailable.
- **009** · IPO listing date and first-base eligibility history not supplied.
- **097, 098, 099, 100** · Intraday volume-at-price data unavailable.
- **117** · Matched benchmarks are archived; no executable variant signal is implemented
- **071, 072, 073, 078, 079, 080, 092** · Timestamped earnings/announcement/deal data unavailable.
- **096** · Verified IPO listing date and listing-session data unavailable.

## What the simulation measures

- Each strategy starts with INR 10 lakh of shared cash. It risks 0.25% of prior marked equity per entry and uses the engine's position, liquidity, cash and risk limits.
- Base costs are 15 bps fees plus 10 bps slippage per side. Stress costs are 30 plus 20 bps per side. These are research assumptions.
- The common variant execution uses a next-session-or-later buy stop above signal-day high, at most three sessions to fill, a 2R target, and a 20-session holding rule. The first 260 observed bars provide warm-up only.
- The coverage table counts sessions passing the common eligibility gate. Each variant then applies its own indicator history and signal requirements. The stock record can begin after an identity change or IPO.
- Raw prices drive fills. Split and bonus factors normalize features and adjust positions. Declared numeric dividends with unavailable payment dates remain receivables. Daily OHLC fills use stop-first precedence, with uncertain fills tagged. Historical price-band, suspension and order-book data are incomplete.
- Drawdown uses marked daily equity. Ending positions are marked to market. Expectancy uses closed trades and their planned initial monetary risk. This is an in-sample historical comparison of existing numerical variants.
- The rankings include thin samples. Check the closed-trade count, cost sensitivity, and exposure before interpreting a high rank as evidence of an edge.

## Reproduce

```powershell
cd nse_backtest_lab
python -m pip install -r requirements.txt matplotlib
python -m unittest discover -q
python run_variant_study.py --workers 4
python publish_variant_study.py
```

| Path | Contents |
| --- | --- |
| [nse_backtest_lab/](nse_backtest_lab/) | Strategy code, portfolio engine, tests and NSE archives |
| [variant_study/](variant_study/) | Run manifests, rankings, coverage, equity curves, trades and order logs |
| [results/](results/) | Earlier source-card audit and delivery setup checks |
| [source/](source/) | Original workspace archive and research inputs |

## Follow-up swing backtests

| Experiment | Results |
| --- | --- |
| Daily and weekly EMA5/SMA50 with market breadth | [Base and stress returns](swing_studies/breadth_results.csv) |
| Weekly protective stops | [Stop comparisons](swing_studies/weekly_stop_results.csv) |
| Daily B re-entry after a weekly stop | [Re-entry results](swing_studies/reentry_results.csv) |
| 20-day breakout re-entry | [Breakout comparisons](swing_studies/breakout_reentry_results.csv) |
| Volatility expansion, trend pullback and oversold rebound | [Quant strategy comparisons](swing_studies/quant_method_results.csv) |
| Adding to profitable positions after 30 sessions | [Sizing comparison](swing_studies/add_to_winners_snapshot.csv) |

[Backtest code, equity curves, available trade logs, Pine indicators and example chart](swing_studies/)

These experiments use the same 432-stock historical snapshot. The original daily crossover returned 30.62% annualized with a 22.61% maximum drawdown at base costs. Validation on a fresh period with effective-dated Nifty 500 membership is still outstanding.
