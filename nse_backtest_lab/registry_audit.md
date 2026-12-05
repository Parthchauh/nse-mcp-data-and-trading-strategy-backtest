# Source audit: 120 NSE swing strategy hypotheses

## What was created

- `strategy_registry.json`: all 120 source cards, copied setup/entry/risk/universe paragraphs, per-card specification issues, required-data list, and source provenance.
- `strategy_registry.csv`: the same 120 strategy rows for spreadsheet review. UTF-8 BOM is included for common spreadsheet applications.
- This audit describes the source document. It contains **no backtest executions or performance results**.

Every row is `NOT_RUN`, `ready_for_verbatim_implementation=false`, and `backtest_results=null` (blank in CSV). Data status is `NOT_VERIFIED_BY_REGISTRY`; this means this audit did not certify a dataset, not that every dataset is unavailable.

## Counts and source provenance

| Item | Count |
|---|---:|
| Source PDF pages | 128 |
| Strategy cards | 120 |
| Families | 12 |
| Cards containing a named-condition placeholder | 77 |
| Direct verified name/rule conflicts | 3 |
| Clearer but incomplete partial-rule cards | 7 |
| Other cards requiring definitions | 110 |
| Backtests executed by this registry task | 0 |

Source PDF: `5_6095790763306656193.pdf`. SHA-256: `5d723a16b1238aaa6f90df7019db1222a1aceb16de331b3c62b01b9a316b6df3`. Every strategy card is on PDF page `ID + 7`. The front-page research status and all 120 cards identify the strategies as untested. Copied paragraphs preserve wording while normalizing PDF line-wrap whitespace.

## Twelve families

| IDs | Source family | Count |
|---|---|---:|
| 001-010 | VCP and base structure | 10 |
| 011-020 | Near-breakout and level execution | 10 |
| 021-030 | Volume and delivery | 10 |
| 031-040 | EMA and moving-average transitions | 10 |
| 041-050 | Pullback continuation | 10 |
| 051-060 | Volatility expansion | 10 |
| 061-070 | Relative strength and sector rotation | 10 |
| 071-080 | Gaps, results, and disclosures | 10 |
| 081-090 | Mean reversion and failed moves | 10 |
| 091-100 | Anchored VWAP and auction reference levels | 10 |
| 101-110 | Multi-timeframe structure | 10 |
| 111-120 | Market breadth and regime-dependent setups | 10 |

## Fifteen actionable findings

1. **120 names are not 120 fully specified algorithms.** Seventy-seven setup paragraphs direct the reader to operationalize the named condition. Record the exact mathematical interpretation and a version ID before testing.
2. **ID010, page17, has a direct mismatch.** Its title calls for a failed base breakdown and range reclaim, but the setup supplies an inside-day condition.
3. **ID034, page41, has a direct mismatch.** Its title calls for a 10/20/50 EMA stack and shallow reset, but its setup repeats ID032's 20/50 crossover.
4. **ID055, page62, has a direct mismatch.** Bollinger-inside-Keltner squeeze is assigned an inside-day rule, with no Keltner or squeeze release definition.
5. **IDs023/024 duplicate delivery tests despite different names.** ID024's named turnover expansion is absent. IDs052/053/058 likewise need distinct daily/nested/weekly definitions rather than the common one-day inside rule.
6. **Fix the common execution model.** A 2-20-session or 2-10-session exit range is not a time-exit algorithm. Define stops, order expiry/invalidation, trailing updates, trigger versus fill price, gap behaviour and same-day ambiguity before executing any strategy.
7. **The compact catalogue labels 86 cards daily OHLCV, 30 daily plus PIT/event/sector, and 4 intraday volume-at-price.** These labels understate some actual requirements; they are retained as source labels, not dataset certifications.
8. **All cards have universe/liquidity requirements.** The source asks for liquid main-board equities, prior-20 median actual traded value at least INR10 crore, and PIT Nifty500 when evidenced. Historical universe choice, instrument lifecycle and corporate-action policy must be recorded. Today's constituents are not historical constituents.
9. **IDs023/024 need delivery history, not volume alone.** Turnover-based rules need actual exchange traded value or a clearly labelled approximation. Close times volume does not recover actual traded value.
10. **Sector, relative-strength and breadth tests need historical reference data.** IDs061-070 and 111-120 particularly depend on historical sectors/constituents/benchmark series. ID050 needs relative-strength and market-dip data; ID087 requires a sector comparison; ID090 needs a broad-market sell-off definition.
11. **Events need an availability timestamp.** IDs071-080 and ID092 require event-aware data under the source rules. ID072 additionally needs a defined, historically available earnings-surprise reference. A publication date alone cannot establish what was known before an order.
12. **Daily AVWAP in IDs091-096 is a declared proxy.** It uses cumulative typical-price times volume from a causally known anchor. IDs091/095 need confirmation delays for swing anchors, ID092 earnings timestamps, and ID096 listing history. It must not be described as exact trade-based VWAP.
13. **IDs097-100 cannot be recovered faithfully from daily OHLCV.** They need traded volume at price or verified intraday trade data and fully defined profile bins/value areas/nodes. Minute OHLCV alone still requires an explicit approximation to traded volume at price.
14. **Use only completed higher-timeframe bars and causal pivots.** Weekly/monthly strategies and IPO anchors need correct session alignment. A pivot confirmed several sessions later becomes actionable on confirmation, not on the earlier pivot date.
15. **Separate source IDs from implementation variants and audit trade overlap.** A pragmatic new rule can be tested as a labelled operationalized variant without claiming an exact source implementation. Similar names with identical trades do not establish 120 independent strategies; none of this registry's blank results is a performance estimate.

## Suggested implementation order

For an initial engine correctness batch, the more explicit partial-rule cards are 031 (9/21 crossover), 036 (200DMA reclaim), 051 (NR7) and 052 (inside day), after resolving their remaining choices. A broader first batch can use 021, 031, 035, 043, 051, 052, 084 and 109 as **documented operationalized variants**. These selections reflect data and implementation manageability, not evidence of profitability.

The user's pullback preference can be covered next by 015, 033 and 042 after causal first-pullback and higher-low definitions are specified. Keep full-source readiness separate from whether an independently specified variant can run on the available dataset.

## Validation performed on the registry

Verified 120 unique sequential IDs, exact source-page mapping, 12 families of 10 cards each, 77 normalized named-condition placeholders, complete copied sections for every card, consistent NOT_RUN status, JSON/CSV row parity and absence of numeric performance results. The source's hypothetical price examples are not historical evidence and are deliberately not entered as backtest outcomes.
