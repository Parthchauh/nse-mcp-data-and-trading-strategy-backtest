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
