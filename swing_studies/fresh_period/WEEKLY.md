# Weekly EMA5/SMA50 on historical Nifty 500 members

The seven portfolios use the same 1,234 sessions, ₹10 lakh starting capital, historical rosters, adjusted share prices, ten-position limit, alphabetical priority and ₹10 crore turnover screen as the [daily comparison](README.md). A completed weekly B opens the position next session, independent of breadth. A weekly S exits at the next open. Gap stops fill at the open and intraday stops fill at the stop level. A position opened that morning can stop out the same day.

| Stop | Re-entry after stop | Base CAGR | Base max DD | Stress CAGR | Stress max DD | Re-entry fills per cost case |
|---|---|---:|---:|---:|---:|---:|
| None, hold to S | None | 7.95% | 19.86% | 7.30% | 20.51% | 0 |
| B candle low | None | −0.14% | 31.26% | −1.01% | 32.60% | 0 |
| B candle low | Daily B | −0.14% | 31.26% | −1.01% | 32.60% | 0 |
| B candle low | 20-day breakout | 1.12% | 31.51% | −0.02% | 33.17% | 10 |
| Weekly swing low | None | 6.73% | 20.52% | 5.93% | 21.17% | 0 |
| Weekly swing low | Daily B | 6.73% | 20.52% | 5.93% | 21.17% | 0 |
| Weekly swing low | 20-day breakout | 6.73% | 20.52% | 5.93% | 21.17% | 0 |

Base costs 0.25% per side and stress costs 0.50% per side. CAGR and closing-equity drawdown cover 1 January 2015 to 31 December 2019. Weekly indicator warm-up is inside that window. The first entry was 21 December 2015. The hold portfolio made 68 entries and 58 signal exits, with ten open holdings marked at year-end. Returns omit dividends and terminal liquidation charges. The same [historical coverage limitations](README.md#historical-coverage) apply.

## Re-entry rules

The candle stop begins at the weekly B candle low. On re-entry it resets to the daily signal candle low. The swing stop uses the most recent weekly low confirmed by two higher lows on either side, available by the signal close. Stops are fixed between entry and exit. An entry requires a valid stop below the opening price when a stop is used.

Only a stopped-out name may retry, and only while its weekly B remains active. A weekly S cancels eligibility and a new weekly B starts a fresh cycle. The daily B repeats the original bullish EMA5/SMA50 crossover and high filter. A breakout requires a close newly above the prior 20-session high. Re-entry requires both the liquidity screen and good breadth at the signal close. Good breadth means more than 50% of historical members with valid 50-day averages close above those averages, and more members make fresh 20-day highs than lows. Signals compete for cash and slots at the following open.

[Portfolio results and counts of unfilled re-entry signals](weekly_results.csv) · [Equity curves](weekly_equity.csv) · [Fill ledger](weekly_fills.csv.gz) · [Daily breadth](weekly_breadth.csv) · [Simulator](weekly.py)

To reproduce, use the input paths in fresh_sources.csv and run the following from this directory with an existing output directory.

```sh
python weekly.py INPUT_DIR OUTPUT_DIR
```

## Two slots reserved for re-entry

Fresh weekly B positions can occupy eight slots. Re-entry positions may use any free slot up to ten total. Re-entries have priority over fresh entries at the same open. Per-position sizing stays at 10%. Cash remains pooled. Run the same command with the additional flag `--reserve-two`.

| Stop and trigger | Weekly B fills | Retry fills base / stress | Base CAGR | Base max DD | Stress CAGR | Stress max DD |
|---|---:|---:|---:|---:|---:|---:|
| Hold to weekly S, original ten slots | 68 | 0 / 0 | 7.95% | 19.86% | 7.30% | 20.51% |
| Hold to weekly S, eight fresh slots | 53 | 0 / 0 | 7.41% | 18.30% | 6.92% | 18.88% |
| Candle stop only | 90 | 0 / 0 | 0.62% | 30.00% | −0.24% | 31.51% |
| Candle stop + daily B | 90 | 11 / 11 | 1.31% | 30.38% | 0.37% | 31.89% |
| Candle stop + breakout | 100 | 26 / 24 | −0.26% | 35.49% | −1.34% | 37.33% |
| Swing stop only | 65 | 0 / 0 | 5.28% | 24.32% | 4.70% | 25.41% |
| Swing stop + daily B | 65 | 1 / 1 | 5.39% | 24.64% | 4.81% | 25.76% |
| Swing stop + breakout | 65 | 1 / 1 | 5.39% | 24.64% | 4.81% | 25.76% |

Both swing-stop triggers filled AXISBANK on 2 November 2017. The sample gives only one independent observation for comparing those triggers. The candle-stop daily B filled 11 of 16 qualifying signals per cost case. Three were blocked by slot capacity and two by insufficient cash to buy one share.

[Comparison with unreserved portfolios](reserved_comparison.csv) · [All metrics and blocked fills](reserved_results.csv) · [Daily equity](reserved_equity.csv) · [Fills](reserved_fills.csv.gz)
