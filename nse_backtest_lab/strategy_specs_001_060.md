# Strategies 001-060: fixed numerical research interpretations

Version: `research-001-060-v1.0`. Implementation: `strategies_001_060.py`.

These definitions were fixed before inspecting market backtest performance. They operationalize incomplete source hypotheses; they are not claims that the PDF contained these exact rules, that the algorithms reproduce a human chart reader, or that any strategy is profitable. There is no optimization or parameter search in this module.

## Interface and boundaries

`generate_signals(df, benchmark=None)` returns a dictionary with string keys `001` through `060`. A supported value is a Boolean pandas Series preserving the caller's index. A blocked value is `None`, never a zero-trade performance result.

Input rows must be chronologically ordered and uniquely dated. Columns are `date`, `open`, `high`, `low`, `close`, `volume`, `turnover`; a DatetimeIndex may substitute for `date`. OHLCV must have a consistent corporate-action policy. Turnover means actual traded value, not a close-times-volume substitute in market data. The benchmark needs `date` and `close` and is joined on exact dates without silently filling missing sessions.

The module generates end-of-day **setup signals only**. The caller owns historical-universe selection, the prior-20 median turnover >= INR100,000,000 gate, data-integrity checks, cash, risk, position limits, corporate-action execution accounting, costs and trade simulation.

For comparability, the planned research execution is a next-eligible-session buy-stop above the signal day's high by 0.10%, with the engine's published gap/cap/expiry/stop rules. This is an explicit shared-execution variant. In particular it does not reproduce original same-session gap-open entries or mother-bar/weekly-bar trigger orders. IDs052/053/058 therefore identify the pattern, while the common entry uses the signal day's high. Do not describe results from that execution as exact source-card backtests.

**Blocked IDs:** 009 requires genuine listing/IPO history; the first row of a downloaded window is not an IPO date. 023 and 024 require historical delivery quantity/percentage. 050 is additionally blocked when no benchmark close series is supplied. With a benchmark, this module supplies 57 signal definitions.

## Conventions

- All calculations at row `t` use information through the completed row `t` only. A signal is actionable later.
- `PH(n)`/`PL(n)` mean the highest high / lowest low of the **preceding** n sessions, excluding today.
- SMA uses a full rolling window. EMA uses pandas `ewm(span=n, adjust=False, min_periods=n)`. An EMA starts from the first available close; this finite-history initialization is part of this research definition.
- `trend` means close > SMA50 and SMA50 > its value 10 sessions earlier.
- True range is max(high-low, abs(high-previous close), abs(low-previous close)). ATR20 is a 20-session simple mean of true range. `ATRn=ATR20/close`.
- `RVOL` is today's volume divided by the mean of the previous 20 volumes. Close location is `(close-low)/(high-low)`; a zero-range bar cannot satisfy a threshold requiring a finite location.
- RSI14 uses exponentially smoothed gains/losses with alpha=1/14, `adjust=False`, and at least 14 differences. Zero loss with positive gain gives 100; both zero gives 50. This is a specified finite-history smoothing convention.
- A confirmed swing high is strictly higher than the two bars on each side; a confirmed swing low is strictly lower. A pivot at position `p` becomes known at **p+2**. No earlier signal receives that pivot. `h1/l1` denote the latest known high/low pivot; `h2/l2` the preceding ones, with their original positions stored separately.
- Weekly bars use `W-FRI`; their values become available on or after the Friday label only. When Friday is a holiday this intentionally delays use until the following observed session rather than assuming the holiday calendar. An event from a weekly bar is emitted only on its first available daily row. Monthly prior-high comparisons use the actual previous calendar month's completed bars.
- Rolling quantiles use a full 252 observations. Where yesterday's volatility is compared with its historical distribution, that distribution ends the session before yesterday.
- Division by zero/missing warm-up produces no signal. Final OHLC/volume/turnover validity checks reject nonpositive prices, impossible OHLC ordering, negative volume and negative turnover.

## Per-strategy fixed setup definitions

The implementation is authoritative for strict versus inclusive comparisons; this table records all substantive parameters and research choices.

| ID | Numerical interpretation |
|---|---|
| 001 | **Two-contraction VCP approximation.** Require confirmed pivots in the order old high, old low, new high, new low. Old contraction depth >=5%; new depth >0 and <=60% of old depth. The old high is 30-120 sessions ago and latest low <=15 sessions ago. Close is 92%-102% of the larger peak, close>SMA50>SMA150, and close rises today. This is a numerical approximation, not visual VCP equivalence. |
| 002 | ID001 plus current five-session mean volume <=65% of the 20-session mean immediately preceding those five sessions. |
| 003 | ID001's underlying contraction/setup conditions, plus completed 12-week high/low range <=35%, completed weekly close above its SMA30, and today's first close above PH(10). |
| 004 | Two confirmed lows separated by 10-60 sessions; latest low is 1%-8% above previous low. Neckline is maximum observed high between those lows. Close crosses above that neckline and is above SMA50. |
| 005 | **Cup/handle approximation.** Left rim=max high t-79..t-40; cup bottom=min low t-39..t-10; right rim=max high t-19..t-5. Cup depth is 10%-35%; right rim is 90%-110% of left rim. Prior-five-session low is above the midpoint from cup bottom to lower rim, prior-five range <=12%, and close first exceeds PH(5). These overlapping windows are fixed pattern proxies. |
| 006 | Close t-20 / close t-60 >=1.20, preceding 20-session high/low range <=15%, today's close >PH(20), and trend. |
| 007 | Close t-10 / close t-50 >=1.80; preceding 10-session high/low range is 5%-25%; close>PH(10); RVOL>=1.2. |
| 008 | Latest two confirmed peaks differ by <=3% of the older peak; latest confirmed low >=102% of previous low and <=20 sessions old; close>PH(30); RVOL>=1.0. |
| 009 | **Blocked.** Actual IPO/listing date and first-base eligibility history are unavailable to this interface. |
| 010 | **Corrects source title/rule conflict.** Today's low undercuts PL(60), close reclaims PL(60), close>open, and preceding 60-session high/low range <=35%. This explicitly tests a failed downside break, replacing the source's erroneous inside-day rule. |
| 011 | Latest confirmed low >=101% of previous low and <=10 sessions old; close is 94%-99.5% of PH(30), close>yesterday's high, and trend. Strict upper bound keeps the setup beneath resistance. |
| 012 | Prior-ten-session high/low range <=6%; close is 97%-100% of PH(252); close rises today. The pattern signal precedes the common future stop entry. |
| 013 | A first close above PH(20) occurred 2-15 sessions ago. Its fixed prior-high pivot is recorded. Yesterday closed below that pivot; today closes above it; PL(5)>=95% of the recorded pivot. Continuation state excludes today's newly identified breakout. |
| 014 | First close above PH(40), RVOL>=1.2, close location>=0.6, and prior-20-session high/low range<=15%. |
| 015 | Track a first close above PH(20) and its fixed breakout level. During the following 20 sessions, emit the first qualifying retest: low=97%-102% of level, close>level and close>open. Cancel if close falls below 95% of level or 20 sessions elapse. New highs do not continuously reset an active retest setup. |
| 016 | Completed weekly close first exceeds maximum high of its preceding 12 completed weeks. Emit once when that week becomes available; require daily close>EMA20. |
| 017 | A recorded PH(20) breakout candle is 2-5 sessions old. Prior-two highs <=101% of breakout candle's high and prior-two lows >= its low. Today's close crosses above that candle's high. |
| 018 | Within the prior 15 sessions there was a close above PH(10) while PH(10)<98% of PH(60). Today closes above PH(60), and prior-60 range<=30%. This is a defined transition from an inner level to the outer base. |
| 019 | Close crosses above the actual completed prior calendar month's high; prior-ten-session high/low range<=10%. |
| 020 | Latest two confirmed highs descend and are 5-60 sessions apart; newest is <=30 sessions old. Extend the straight line through them forward. Close crosses above that line and is above SMA50. Previous close is compared with the same currently known line one session earlier. |
| 021 | Close>PH(20), RVOL>=1.5, and trend. |
| 022 | Actual turnover >=2 times previous-20 mean turnover, close location>=0.8, close>PH(10). |
| 023 | **Blocked.** Historical deliverable quantities/percentages are required; volume is not substituted. |
| 024 | **Blocked.** Delivery inputs unavailable and source duplicates ID023 rather than defining named turnover expansion; no performance is produced. |
| 025 | Close>EMA20>EMA50; previous-three mean volume <=70% of the preceding older-20 mean; yesterday close<close four sessions ago; close>PH(3); RVOL>=1.3; PL(3)>=90% of PH(10). |
| 026 | At least three of previous ten sessions had volume>=1.5 times their own prior-20 means and positive close-to-close change. Today close>PH(20). |
| 027 | OBV is cumulative sign(close change)*volume. In one of previous five sessions OBV exceeded its prior-20 maximum while price did not exceed PH(20). Today's close>PH(20). This requires OBV leadership before the price break. |
| 028 | A/D is cumulative volume*(2*close-high-low)/(high-low), with zero contribution on zero-range bars. Latest confirmed price low is <99% of preceding low, but A/D at that actual pivot is higher than at preceding pivot. Latest low<=15 sessions old; close>PH(5). |
| 029 | Low<=102% of PL(20), close>open, lower wick>=60% of total range, close location>=0.7, RVOL>=2. |
| 030 | ID015 retest state, but initial breakout requires RVOL>=2, and retest volume<=80% of breakout-day volume and below its previous-20 volume mean. |
| 031 | EMA9 crosses above EMA21; previous-five maximum absolute EMA spread / EMA21 <1.5%; EMA50>EMA50 ten sessions ago. |
| 032 | EMA20 crosses above EMA50 after EMA20 was strictly below EMA50 for every preceding 20 sessions. |
| 033 | After EMA20/EMA50 bullish crossover, wait for an earlier completed session with close>=102% of EMA20. Within 30 sessions of crossover emit first reversal with low=98%-101% of current EMA20, close>EMA20 and close>open. Cancel when close<EMA50. Separation and pullback cannot first occur on the same session. |
| 034 | **Corrects source title/rule conflict.** EMA10>EMA20>EMA50; EMA50 rises over ten sessions; RSI14=45-60 and its previous-five minimum<=50; close is 100%-105% of EMA20 and exceeds yesterday's high. This tests a stacked trend with a shallow reset, not the source's duplicated 20/50 crossover. |
| 035 | SMA50 rises over ten sessions; yesterday close below its SMA50; today close above SMA50; today's low>=95% of SMA50. |
| 036 | At least 20 of previous 30 closes were below their SMA200; today close crosses above SMA200. |
| 037 | SMA50 minus its ten-session-old value crossed from nonpositive to positive within last five sessions; remains positive; close>PH(5). |
| 038 | EMA5/10/20/50 ribbon width=(max-min)/EMA50. Previous-five maximum width<=3%; width increases today; EMA5>10>20>50; close>PH(10). |
| 039 | A gap day opens above 100.5% of previous EMA20/50/200 maximum, with previous max/min<=1.03 and all three EMAs initialized. Emit on the third session including gap day when all three lows>=gap-day low, close>gap-day EMA-cluster top, and close>open. |
| 040 | Completed weekly SMA10 exceeds its value two weeks earlier. Yesterday low<=102% of then-known weekly SMA10; today low>=97% of currently known SMA10, close>=that level and close>yesterday high. |
| 041 | Close t-5 / close t-25 >=1.12. Yesterday close is 90%-97% of high t-5; today close>yesterday high and >EMA20. Fixed windows are an approximation to the first impulse retracement, not full path segmentation. |
| 042 | Confirmed pivots occur old high, old low, new high, new low; newer high is lower, newer low>101% of previous low. Old-high to new-low span is 5-20 sessions; new low<=7 sessions old; close>PH(3) and trend. This is a causal two-leg/higher-low proxy. |
| 043 | Close t-4 / close t-24 >=1.12. Yesterday close<close t-4; preceding-three high-low width / close t-4<=8%; preceding-three mean volume<=80% of older preceding-20 mean; close>PH(3) and >EMA20. This fixes the named 3-5-session range at three sessions. |
| 044 | Close t-10 / close t-30>=1.12; latest confirmed highs and lows both descend; high-pivot separation=3-15 sessions; close crosses above the line through confirmed highs and is above EMA50. |
| 045 | Support=max high t-59..t-20, fixed before the recent pullback. Close t-5 / close t-25>=1.12; low=98%-102% of support; close>support and >open; trend. |
| 046 | Qualifying impulse candle has range>=1.5 previous ATR20, close>open, close location>=0.8, RVOL>=1.5. Record its midpoint. Three to fifteen sessions later, low=98%-102% of midpoint and close>midpoint and >open. Only prior impulse events can supply the anchor. |
| 047 | Trend, yesterday close=90%-97% of PH(10), outside day high>previous high and low<previous low, close>open and >previous high, low>=SMA50. |
| 048 | Close t-10 / close t-30>=1.12; prior-ten high/low range<=8%; close>=97% of PH(20) and >PH(5). |
| 049 | Record completed 12-week breakout level from ID016. In a later session within 42 calendar days of its Friday label, low=98%-102% of level, close>level and >open and >EMA20. Same-label session is excluded. |
| 050 | **Requires benchmark.** Stock 63-session return minus benchmark 63-session return >=5 percentage points. Benchmark five-session return<=-2%. Stock last-five low>=minimum low of the 20 sessions preceding those five; close>yesterday high and >SMA50. |
| 051 | Today's high-low range<=minimum of preceding six ranges (ties allowed); close>EMA50. |
| 052 | Strict inside day high<previous high and low>previous low; close>EMA50 and EMA50 rises over ten sessions. Common execution uses signal-day high, not mother-bar high. |
| 053 | Two consecutive strict inside days, producing two nested ranges; close>EMA50. This is distinct from the source's duplicated single inside-day test. Common execution uses signal-day high. |
| 054 | Bollinger uses SMA20 and 2 population standard deviations. Bandwidth=4*std/SMA20. Yesterday bandwidth<=10th percentile of the prior 252 bandwidths ending two sessions ago. Today close>upper band and bandwidth expands. |
| 055 | **Corrects source title/rule conflict.** Yesterday both Bollinger bands lay strictly inside Keltner EMA20 +/-1.5 ATR20. Today that squeeze is released, close>upper Bollinger band and >EMA20. |
| 056 | Close>PH(20); yesterday's 20-session population standard deviation of daily simple returns<=20th percentile of its prior 252 observations ending two sessions ago. |
| 057 | Yesterday ATR20/close<=20th percentile of prior 252 normalized ATRs ending two sessions ago; today's true range>=1.5 previous ATR20, close>open and >PH(5). |
| 058 | Completed weekly high<previous weekly high and weekly low>previous weekly low. Emit on first available daily row and require close>EMA50. This corrects the source timeframe ambiguity; common execution uses the signal day's daily high. |
| 059 | Prior-ten high/low range<=8%; yesterday normalized ATR<=its historical 20th percentile as in ID057; today's open>PH(10) and close>=open. This is an end-of-day confirmed gap-and-hold proxy, not a retrospective fill at today's opening gap. |
| 060 | All previous five daily ranges / same-day closes<=2.5%; today's close-to-close gain>=3%; close>PH(10); RVOL>=1.5. |

## Validation and limits

The module was compiled and checked on seeded synthetic OHLCV, without inspecting real market outcomes. Six prefix/future-append checks compared all supported output histories before and after additional future bars were present. They passed, including weekly/monthly processing and delayed pivots. Custom caller-index preservation and explicit blockers were checked. There is no fabricated performance result in these checks.

A numerical definition can be causal yet still have little economic value, few trades, or execution limitations. The source supplied no validated profitability evidence. Report each numerical variant's own trades and counts, record the actual dataset coverage, and keep unverified corporate-action or fill assumptions visible. Avoid replacing blocked strategies with daily-data lookalikes or interpreting no signal as evidence of failure.
