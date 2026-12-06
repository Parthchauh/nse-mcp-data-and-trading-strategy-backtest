# Daily EMA5/SMA50 on historical Nifty 500 members

[Weekly B/S, both stops and breadth-filtered re-entry](WEEKLY.md)

1 January 2015 through 31 December 2019 · 1,234 sessions · ₹10 lakh starting cash

| Portfolio | Cost per side | CAGR | Max drawdown | Completed exits | Adds |
|---|---:|---:|---:|---:|---:|
| Original | 25 bp | −5.49% | 35.27% | 337 | 0 |
| Original | 50 bp | −8.22% | 43.30% | 337 | 0 |
| Add to winners | 25 bp | −6.00% | 37.09% | 327 | 67 |
| Add to winners | 50 bp | −8.32% | 43.80% | 327 | 67 |

The original base portfolio ended at ₹7.54 lakh. Its only positive calendar year was 2017 (+20.93%). Independently shuffling the order of competing daily buys 1,000 times gave median CAGR of −9.41% base and −12.33% stress. Every shuffled portfolio lost money. The alphabetical control matched the main simulator in each cost case.

[Portfolio results](fresh_results.csv) · [Daily equity](fresh_equity.csv) · [Calendar years](fresh_annual.csv) · [Signal fills](fresh_fills.csv) · [Allocation trials](fresh_allocation.csv)

## Trading rules

Buy when EMA5 crosses above SMA50 and the daily high exceeds SMA50. Sell when EMA5 crosses below SMA50 on a red candle. Both are one-bar events. Execute at the next available session's open only if an opening print exists that session. RSI alerts do not close positions. The original daily comparison has no breadth gate, stop, or weekly signal. Membership at signal close and the prior 20-session median traded value of at least ₹10 crore filter new entries. Up to ten holdings, each initially sized to 10% of portfolio equity, with alphabetical priority for competing buys. Available cash limits orders. Positions remain eligible to sell after index removal.

The separate pullback variant permits one add after 30 sessions when the daily low touches EMA10, the previous and current closes exceed their respective EMA10, and the signal close and execution open exceed the initial buy price. Add up to 5% of equity, capped at 15% total at the fill. Sell the whole position on S.

## Historical coverage

The universe uses reconstructed month-end holdings and dated changes. Months with one documented change date use the month-end roster from that date. This uses retrospective information and leaves uncertainty about exact daily eligibility. Reconstructed rosters range from 498 to 504, with 483–500 same-day EQ prices. Of 679 change records, 69 lacked unambiguous name matches. Eight month-ends disagreed with their reference roster before the monthly reset. Missing marks were carried on 97 sessions per main portfolio. The test starts indicator warm-up in January 2015 and marks remaining positions at the final close. Returns exclude dividends, interest on cash, and terminal liquidation costs. Split and bonus coverage depends on the archived action feed. The CAPF merger uses 13.9 IDFC Bank shares per CAPF share, including modeled fractional entitlement. The Britannia bonus debenture has no modeled distribution.

[Daily coverage](fresh_coverage.csv) · [Membership reconciliation](fresh_membership_audit.csv) · [Event mapping](fresh_membership_events.csv) · [Corporate actions](fresh_actions_audit.csv) · [Large held-position moves](fresh_large_moves.csv)

## Reproduce

Install Python with pandas 2.x, NumPy and Numba. Populate an input directory using the paths, source URLs and SHA-256 digests in [the manifest](fresh_sources.csv). Copy the included index_events.csv into that directory. Create an empty output directory and run the command below from this study directory. It runs the main portfolios first, then checks both controls and computes all allocation trials.

```sh
python fresh_allocation.py INPUT_DIR OUTPUT_DIR
```

Annual returns in the CSV are decimals. CAGR and drawdown in the results files are percentage points. Equity is in rupees. Curve columns encode the add flag and one-way cost fraction.
