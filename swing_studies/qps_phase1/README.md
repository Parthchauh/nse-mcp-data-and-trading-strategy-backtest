# QPS single-entry development baseline

The account starts with ₹10 lakh on 1 January 2016. Daily NSE EQ bhavcopies for 2015 supply warm-up. Development ends on 31 December 2019. These years have appeared in earlier project research. No validation or final holdout was scored in this phase.

## Reproduce

Use Python with NumPy and pandas 2.x. Create an output directory, then run these commands from this folder. The shared loader also writes the earlier study's daily replay and data audits into the output directory.

```sh
python fetch_inputs.py INPUT_DIR
python baseline.py INPUT_DIR OUTPUT_DIR
```

The reconstructed universe starts each month with the previous month-end roster. Identifiable additions/removals apply on their effective dates. Unresolved changes wait for the next month-end reconciliation. This procedure avoids using the ending roster early within the month. The retrospective roster itself and identifier mapping remain imperfect. The source is the [historical reconstruction](https://github.com/prathmeshgupta/nifty-pit-universe) and the [checked input manifest](../fresh_period/fresh_sources.csv).

## Execution specification

- Require 252 consecutive observed closes. Median traded value on 20 sessions preceding the signal must be at least ₹10 crore. The previous session's low touches or falls below EMA20 and its close is above the latest confirmed pivot then available. On the signal day require close above EMA20, prior high, confirmed pivot and SMA50, with SMA50 above SMA200 and SMA200 above its value 20 sessions earlier.
- Confirm a low after three strictly higher lows on either side. The initial stop is 0.1% below the latest confirmed pivot. Skip if the slipped entry is more than 8% above the stop measured as a percentage of entry, the opening is at/below the stop, or the opening quote is missing.
- Buy at the next open plus 10 bp base slippage. Each full-size entry takes the minimum of 1% equity risk, remaining 5% portfolio heat, 10% equity notional, 0.1% of median traded value and available cash including charges. Round down to whole shares. Initial R is shares × distance from slipped entry to initial stop. Equity is opening marked equity after gap exits. Ties use alphabetical historical ticker. Limit ten holdings. No index or breadth gate and no adds.
- From the following open, raise the stop to the latest confirmed pivot if higher. First execute gap exits at the open, then new entries, then intraday stop touches. Intraday sale proceeds are unavailable for morning entries. Apply adverse slippage to every sale. Liquidate remaining holdings at the scheduled final close. No profit target. A stop is a trigger and the model permits losses beyond 1R.
- Base assumes zero delivery brokerage, STT 0.1% both sides, exchange 0.00307%, SEBI 0.0001%, GST 18% of exchange/SEBI, stamp 0.015% on buys and ₹15.34 DP per sell. Stress doubles every charge and slippage. These are uniform delivery-cost assumptions, including for entry-day stop-outs. They do not reproduce individual historical contract notes. [Broker charge schedule](https://zerodha.com/charges/).
- OHLC signals use split/bonus-adjusted series. Fills, cash and share rounding use raw prices. Membership and missing EQ prints are audited. A missing bar resets the 252-session history requirement. BRITANNIA is ineligible for entry from its unresolved 2019 bonus-debenture event. The run asserts that each surviving holding has a closing print. Historical circuit queues, surveillance lists, dividends, idle-cash yield, personal taxes and broker-specific fill delays are outside the model. Liquidation at the daily stop/open assumes the order can fill.

## Interpretation

Win rate, expectancy and mean R outcomes use realized P&L after costs. Profit factor is gross rupee profits divided by absolute gross rupee losses after trading costs. Exposure is the mean invested fraction at the close. Drawdown uses closing marked equity, and duration counts consecutive sessions below the running high. Holding periods include entry and exit sessions. Loss streaks use engine exit order for same-day ties.

[Full metrics](qps_results.csv) · [Base trades](qps_trades_1.csv) · [Stress trades](qps_trades_2.csv) · [Base equity](qps_equity_1.csv) · [Stress equity](qps_equity_2.csv) · [Missing member bars](qps_missing.csv)

The Nifty 500 price index rose from 6,723.10 at the first open to 9,872.55 at the last close for 46.85% cumulative and 10.09% annualized before implementation costs. This excludes dividends. [Archived index series](https://raw.githubusercontent.com/Prabhat-Tomar/Nifty-500-analysis/main/NIFTY_500-18-06-2005-to-18-06-2026.csv)
