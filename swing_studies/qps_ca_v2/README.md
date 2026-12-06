# Step 2.5 · Corporate-action replay

The unchanged QPS daily rules were replayed on 2016–2019, with 2015 used for warm-up. Version `qps-ca-v2.0.0-rc1` freezes the parent-share correction and its evidence. Final entitlement sign-off remains open. The original Phase 1 and Phase 2 exports remain available at their original commits.

## Audit register

[Actions and original disclosures](actions_v2.csv) · [Ex-date checks](continuity_checks.csv) · [Every flagged close-to-open move](gap_audit.csv) · [Exchange previous-close cross-check](exchange_reference_gaps.csv) · [Extreme gap exits](gap_exits.csv) · [Held share reconciliations](share_checks.csv)

The event unit is a security and ex-date. The table combines historical catalogue rows and the legacy action audit, retaining distinct disclosed purposes. Ex-date cash-vector mechanics distinguish automatic parent shares, the cost of exercising rights, unexercised rights and value distributed in child securities. The production replay consumes the parent-share factor. There are no same-day bonus/rights or split/demerger combinations identified in the input register. Those two cases have synthetic unit tests. They have no historical execution evidence in this sample.

The table distinguishes non-share notices, parent-share changes and entitlements requiring separate treatment. A disclosure labelled as a scheme does not, by itself, supply a child valuation. An ex-date check compares the adjusted open with the previous close and reports a residual. The 25% alert catches gross failures; passing this threshold alone does not prove the source ratio. Actual prices can move on an ex-date. Secondary-series checks use archived BE/BZ data to investigate missing EQ observations. Those bars are never used to open a strategy position.

### Compound share corrections

| Security | Ex-date | New shares per old share | Post-adjustment opening move |
|---|---|---:|---:|
| BAJFINANCE | 2016-09-08 | 10 | +1.28% |
| AVANTIFEED | 2018-06-26 | 3 | +3.24% |
| SECURKLOUD | 2016-10-10 | 8/3 | +3.07% |
| TECHM | 2015-03-19 | 4 | −0.73% |
| VEEDOL | 2016-03-16 | 4 | −0.48% |
| MINDACORP | 2015-01-05 | 10 | +4.97% (BE) |

BAJFINANCE base owned 11 original shares, equivalent to 110 after the action. The old September 8 artificial stop booked −₹60,283. The corrected position exited on September 29 for +₹29,654. Later available slots, cash and whole-share sizes changed. [NSE event circular](https://nsearchives.nseindia.com/content/circulars/FAOP33107.pdf)

## Portfolio difference and diagnostics

[Every requested metric and delta](comparison.csv) · [Trade-by-trade P&L bridge](trade_changes.csv) · [Corrected base ledger](results/qps_trades_1.csv) · [Corrected stress ledger](results/qps_trades_2.csv)

[Holding, volume, sector, size, regime and entry-quality changes](cohorts_changes.csv) · [Excursion and concentration changes](summary_changes.csv) · [R distribution](R_histogram_changes.csv) · [Drawdown clusters](drawdowns_changes.csv) · [Calendar years](years_changes.csv). Daily equity curves, subgroup contributions, trade-level MAE/MFE bounds and implementation drag are in [results](results).

Holding duration, friction and the 2018–2019 drawdown remain material. The 184 base trades closed in five sessions or less all lost money. Trades held at least 21 sessions averaged +1.778R. Signal-day RVOL at or below 0.75 averaged −0.175R across 149 trades. The 0.75–1.0, 1.0–1.5 and above-1.5 groups averaged +0.146R, −0.042R and +0.010R. The original +1R-before-stop count fell from 61–69 to 58–66 of 362 stopped losers. Base gap-exit P&L improved from −₹110,210 to −₹52,869. BIOCON closed a large winning trade at a gap exit, while its overnight movement was only −0.31R.

The base ledger retains 533 original symbol/entry-date pairs. Their P&L improved by ₹77,273. Removing eight old entries reduced P&L by ₹35,880 relative to the old portfolio; nine new entries added ₹15,270. Together these explain the ₹56,663 increase in ending equity. The stress bridge retains 521 pairs (+₹84,916), removes eleven (−₹36,468), and adds sixteen (−₹5,141).

## Remaining limits of the reference

- The underlying baseline specifies split/bonus-adjusted indicators and excludes dividends. The special-action rows require independent rights pricing or child-security/settlement evidence to certify economic continuity. Neither replay carried a position from before through an ex-date labelled for special entitlement review. Historical indicators can still span those dates.
- GAIL base and ITC stress include one third and one half of a bonus share, respectively, at the modeled sale price. Those fractions cannot be delivered on exchange. The actual cash-in-lieu settlement dates and prices have not been verified. GAIL's March 9, 2017 stop also fell on the ex-date; the simulator makes the bonus entitlement immediately liquid. This requires a separately dated allotment/tradability entry to verify cash available for subsequent buys.
- Reconciliation checks initial whole shares, share multipliers and net rupee P&L against the exported ledgers. The fractional cases remain explicit in share_checks.csv. Historical equity and returns below are conditional on this modeling. No Phase 3 lever was run.

## Reproduce

Use the existing Phase 1 input directory, NumPy and pandas. The archived supplementary catalogue is Git blob `00f25d49ce182c3a3cfa8acb427677f20ec25003` for `data/CORPORATE_ACTIONS/corporate_actions.csv` in [the source repository](https://github.com/aswinv90/indian-market-historical-data). Restrict events and prices to the study window. Classifications are only as complete as the source archives and security mappings.

```sh
python test_actions.py
python prepare.py INPUT_DIR SCRATCH_DIR CATALOG_CSV
python replay.py INPUT_DIR results
python reconcile.py SCRATCH_DIR/bars.pkl SCRATCH_DIR/all_series.pkl
python compare_tables.py
```

Historical simulations only. No later-period performance was examined.

The final catalogue contains 4,675 security/ex-date records. Of the 213 consecutive-session EQ gaps strictly greater than 25%, 164 coincide with identified actions and 49 are verified adjacent low-priced prints. A further 60 comparisons skip at least one EQ session. Seventeen first-observation opens differ from the exchange reference by more than 25%; that reference is not an observed prior EQ close. Strict cutoffs use integer paise.

Among the 4,675 continuity checks, 4,591 fall within the parent-share tolerance, two have separate issuer-verified rights reference prices, one is an extraordinary dividend, one is a genuine one-tick move, 70 require further entitlement pricing, and ten have no comparable print. IDEA and BHARTIARTL use documented subscription prices for their theoretical ex-rights checks. Those checks do not award free parent shares. The replay keeps the original price-only indicator convention.

Two historical details changed direction: the base 2–4% stop bucket shifted from +0.037R to −0.044R, and the above-1.5 RVOL bucket shifted from −0.005R to +0.010R. The latter is close to zero in both versions. The 2016 drawdown now peaks on September 28, bottoms December 28 at 20.40%, and recovers on September 12, 2017. The deeper 2018–2019 episode persists.
