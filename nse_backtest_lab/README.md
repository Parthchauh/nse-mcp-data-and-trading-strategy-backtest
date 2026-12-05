# Nifty 500 swing research: code and data-readiness checkpoint

## Actual status

The requested full Nifty 500 backtest has **not been run**. This archive contains
no actual-market performance ranking, CAGR, win-rate or profitability claim.
It preserves implementation work and direct source-quality evidence so the
research can continue when the required datasets are verified.

Requested scope: all Nifty 500 constituents across sectors, using the five-year
equity window reported by the official NSE server: **2021-12-06 through
2026-12-04**. There are 1,234 observed dates in the retrieved TCS reference,
independently matched against ICICIBANK. This is an observed reference, not an
independent certification of NSE's complete session calendar.

The choice between current members and date-specific historical members remains
open. Neither complete membership dataset was obtained. A current list applied
backward would be a survivor-universe exploratory study, not a historical
membership backtest.

## Completed work

- Source-faithful registry for all 120 PDF strategy cards, including exact source
  rules, page references, missing specifications and contradictory conditions.
- 91 fixed numerical **research interpretations**, documented separately from
  the PDF. All thresholds were written before inspecting market returns.
- 29 strategy IDs explicitly blocked by missing special data.
- A shared-cash, whole-share, chronological daily engine with pending orders,
  gap handling, conservative daily-bar ambiguity, position/risk constraints,
  split/bonus accounting and dividend receivables.
- Synthetic engine/causality tests and an end-to-end synthetic runner check.
  These checks verify software behavior; they are not market backtests.
- A read-only official MCP client with response caching, provenance and hashes.
- Corrected pagination using the earliest actual returned date. The provider's
  next_end_date field was observed skipping two recoverable index sessions.
- Raw data-quality probes, complete symbol files for 16 names from an initial
  historical liquidity cohort, source responses and diagnostic reports.

The initial 50-stock liquidity cohort was a **data-quality probe**. Downloading
was stopped after the requested scope became the full Nifty 500. Its membership
is not a substitute for Nifty 500. Partial raw request caches are retained.
No background job is running.

## Why the full run is blocked

1. The official current-constituent CSV could not be retrieved: the Nifty Indices
   source timed out and the alternate officially linked NSE archive returned
   HTTP 503. Historical membership is also not available in the observed MCP
   tool catalogue.
2. Eight of the 16 completed probe files contain non-EQ rows. On those dates the
   response does not also provide the required EQ observation. No alternate
   series was substituted and no missing price was forward filled.
3. Four probe corporate-action responses contain explicit errors. They must not
   be interpreted as evidence of no corporate actions.
4. Mergers, demergers, rights and symbol continuity require additional verified
   treatment. OTHER with adjustmentFactor=1 is not proof that no adjustment is
   needed.
5. Retrieved Nifty 500 **price-index** history covers only 2024-10-07 through
   2026-12-04 (534 observations), not the full five-year equity window or a TRI.
6. Delivery fields sampled as zero are not verified delivery history. Historical
   events, sector membership and volume-at-price data are also absent.

See data/data_quality_audit.json, data/series_quality_evidence.json,
data/index_nifty500_audit.json and data/probes/nifty500_constituent_download_audit.json.

## Important interpretation choices

The executable definitions are research versions, not verbatim reproductions of
all incomplete source cards. They share a next-session buy-stop at the signal
high plus 0.10%, a three-session order life, a maximum opening entry gap of 1%,
an initial stop based on the tighter signal-low/1.5 ATR20 rule, a 2R target,
20 completed holding sessions before the next-open time exit, and a trailing
10-session low activated after +1R. This common execution differs from some
source pivot/mother-bar entry rules. Subjective patterns are numerical proxies.

The runner's default assumed account is INR 1,000,000, risk per trade 0.5%,
position value cap 10%, aggregate open initial-risk cap 3%, maximum 10 positions,
and participation cap 1% of the known turnover baseline. These are research
parameters, not personalized allocation advice.

Runner costs are **assumed** fees of 15 basis points per side and slippage of
10 basis points per side. These are not verified historical NSE/broker tariffs.
The engine's independent constructor has different generic defaults; the runner
explicitly overrides them. Complete Indian tariff verification remains pending.

New entries need 260 observed bars of warm-up and preceding-20 median turnover
of at least INR 100,000,000. If only five years of data are supplied, the initial
warm-up period cannot be treated as a fully tradable five-year strategy record.
Never invent earlier bars for IPOs or renamed securities.

Current-snapshot results and historical-membership results must remain separately
labelled. Do not optimize 91 variants and describe the highest historical return
as a validated edge. Chronological holdout/selection work remains pending because
no real market run was performed.

## Files and execution

- strategy_registry.json/csv: exact original source inventory (all NOT_RUN).
- strategy_execution_status.csv: executable-variant and data-blocker status.
- strategy_specs_001_060.md and strategy_specs_061_120.md: numerical definitions.
- engine.py: chronological portfolio engine.
- run_research.py: strict offline runner; no fallback to the probe cohort.
- data_quality.py: diagnostics; does not repair or certify incomplete data.
- fetch_history.py: original historical liquidity-cohort probe downloader; **not
  a full Nifty 500 downloader**. Do not use its universe as Nifty 500.
- mcp_client.py: read-only, schema-based official NSE tool caller.
- tests: synthetic fixtures only; no sample return is an NSE result.

Install the packages in requirements.txt. Then run:

```bash
python -m unittest discover -p "test_*.py" -q
python run_research.py --help
```

Required normalized input contracts:

| File | Fields |
|---|---|
| Raw EQ bars | instrument,date,series,open,high,low,close,volume,turnover; optional can_trade |
| Current membership | instrument or Symbol, with a verified source/as-of date |
| Historical membership | instrument,effective_from,effective_to |
| Actions | instrument,date,price_factor,dividend_per_share; optional pay_date,action_type |
| Verified sessions | date |
| Boundary evidence, when needed | instrument,boundary,date,reason,evidence_reference |
| Benchmark | date,close; optional OHLC/volume/turnover; coverage must be complete for the requested test |

Action factors describe the new raw price basis (e.g. 0.5 for a 2-for-1 split).
Dividend amounts are per pre-action share. The action file must come with a
verified completeness audit; an empty file must not mean an unsuccessful lookup.
Rights, mergers, demergers and unmodeled distributions must be resolved first.

The runner rejects absent universe names, alternate series, internal date gaps,
unexplained listing/delisting boundaries and in-range action dates absent from
the session calendar. Suspensions need an audited representation; the runner
will not infer them from absent provider records.

Example invocation after the inputs have been independently verified:

```bash
python run_research.py --bars verified_EQ_history.csv.gz --universe verified_membership.csv --universe-mode point_in_time --actions verified_actions.csv --sessions verified_sessions.csv --coverage audited_boundaries.csv --benchmark verified_nifty500_history.csv --start 2021-12-06 --end 2026-12-04 --output results
```

This command has not been run against the requested full-universe market data.
The archive contains no fabricated replacement files matching those names.

## Official sources checked

- https://www.nse.in/nse-mcp
- https://mcp.nseindia.in/bhavcopy/cm/mcp
- https://mcp.nseindia.in/cmmkt/mcp
- https://www.nseindia.in/static/products-services/indices-nifty500-index
- https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv
- https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv

Actual request/response receipts are preserved. These sources do not establish
unlimited historical coverage, redistribution permission, or a completed backtest.
