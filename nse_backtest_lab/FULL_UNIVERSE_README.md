# Nifty 500 full-universe backtest

## Study definition

Use the frozen official current Nifty 500 snapshot with 500 unique symbols and
ISINs. It includes 495 EQ, three RR and two BE constituents at the snapshot
date. Track all 500 in the input coverage report. Only run EQ strategies on
sessions approved by their own instrument and liquidity rules. Current
membership applied backward is a survivorship-biased exploratory universe.

The requested data period is 2021-12-06 through 2026-12-04. The published
Nifty 500 price index includes 1,241 dates. All 534 overlapping closing prices
matched the Bhavcopy MCP benchmark. Seven sessions missing from the original
MCP stock-calendar reference were verified with official daily cash-market files. The equal-weight benchmark has 1,241
matching closing dates. NSE Indices lists its launch as 2024-05-31, so earlier
observations are back-calculated.

Price rows come from the official per-session Bhavcopy archives. The legacy
format switches to UDiFF on 2024-07-08. Keep the exchange symbol, original series,
ISIN and file SHA-256 for each session. Archive filtering keeps candidate rows
matched by current symbol or ISIN, so overlapping rights, buyback and other
series are intentionally visible before review. Open positions can use
reviewed mark-only rows after a series change. Such rows never permit fills.

Use the NSE MCP corporate-action tools and reconcile unsupported events,
missing lookups, symbol changes, listing dates and suspensions with effective
dated exchange records. Do not bridge symbol or ISIN changes by price similarity.
Missing prices must remain missing. An unresolved action prevents a verified
full-universe run. Daily archive coverage can be complete while individual
histories are legitimately shorter due to later listing.

## Ranking design

Keep strategy code frozen before inspecting the full-universe runs. Use
2025-01-01 through 2026-12-04 as a retrospective holdout, with earlier history
available for feature warm-up. This is not a blind study because an earlier
pilot used some of those years. Each strategy gets shared portfolio cash and
the same predeclared fill, liquidity, sizing and cost model.

Evaluate 0.25% of beginning-of-session portfolio equity as planned risk per
trade for this study, equivalent to ₹2,500 initial planned risk per ₹10 lakh.
Risk at entry is not a loss limit if a trade gaps through its stop. The
10% drawdown cap, 100 closed trades, at least 10 wins and 10 losses, positive
net CAGR and positive net expectancy before and after stress are research
gates. The base case assumes 15 basis points of fees and 10 of slippage per
side. The stress case doubles both. These are modeled costs.

- Max drawdown measures the largest peak-to-trough equity decline.
- Realized reward-to-risk divides average net winning trade in R by the
  absolute average net losing trade in R.
- Net expectancy averages each closed trade's net P&L divided by its initial
  cash risk. Wins, losses and flat trades all contribute.
- The scorecard includes cumulative return, CAGR, Calmar ratio, profit factor,
  win rate and stress-case metrics. The shortlist reports strategies that pass
  every gate and remain competitive across drawdown, expectancy, realized
  reward-to-risk and CAGR. A small drawdown alone cannot qualify a strategy.

The 120-strategy registry remains the source of strategy names. The work
checkpoint adds three updates. Verified index and listing references are now
available. Delivery strategies 023 and 024 use the same explicit setup in the
source, so both run once the delivery archive passes price and volume checks
and the shortlist counts them as a single edge. Listing data alone does not
resolve the IPO first-base rules. Strategies requiring intraday volume-at-price, timestamped
earnings or qualifying historical market data need those verified datasets
and precise entry/exit rules before they can join the comparison.

## Reproduction after source and event validation

Run the archive collector with the official calendar and constituent file.
A completed daily session with a matching source receipt is reused on reruns.

```bash
python fetch_bhavcopy_archive.py --roster data/nifty500_constituents.csv --sessions data/official_index_sessions.csv --output data/bhavcopy_daily --workers 6
python fetch_corporate_actions.py --roster data/nifty500_constituents.csv --output data/roster_actions
python audit_archive_coverage.py --roster data/nifty500_constituents.csv --sessions data/official_index_sessions.csv --archive data/bhavcopy_daily --actions data/roster_actions --indices data/index_daily --benchmark data/nifty500_official_benchmark.csv --output data/full_coverage
python audit_corporate_actions.py --roster data/nifty500_constituents.csv --sessions data/official_index_sessions.csv --actions data/roster_actions --output data/full_coverage
```

A reviewed security identity file needs instrument, source_symbol, isin,
series, effective_from, effective_to, can_trade and evidence_reference.
Do not create a positive identity assertion from the unreviewed coverage report.
The standard runner also expects a verified action table and listing/delisting
boundary evidence with the fields documented in README.md.

```bash
python compile_nifty500_inputs.py --roster data/nifty500_constituents.csv --sessions data/official_index_sessions.csv --archive data/bhavcopy_daily --identity verified_identity.csv --output data/verified_bars.csv.gz
python run_research.py --bars data/verified_bars.csv.gz --universe data/nifty500_constituents.csv --universe-mode current_snapshot --actions verified_actions.csv --sessions data/official_index_sessions.csv --coverage verified_boundaries.csv --benchmark data/nifty500_official_benchmark.csv --start 2025-01-01 --end 2026-12-04 --risk-fraction 0.0025 --allow-non-eq-marks --fee-bps 15 --slippage-bps 10 --output results/holdout_base
python run_research.py --bars data/verified_bars.csv.gz --universe data/nifty500_constituents.csv --universe-mode current_snapshot --actions verified_actions.csv --sessions data/official_index_sessions.csv --coverage verified_boundaries.csv --benchmark data/nifty500_official_benchmark.csv --start 2025-01-01 --end 2026-12-04 --risk-fraction 0.0025 --allow-non-eq-marks --fee-bps 30 --slippage-bps 20 --output results/holdout_stress
python rank_nifty500.py --base results/holdout_base --stress results/holdout_stress --output results/ranking
```
