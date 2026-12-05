# Fixed research interpretations: strategies 061–120

Version: research-061-120-v1.0. Numeric definitions below were written before examining strategy performance. They are **new, explicit research interpretations of the source titles**, not verbatim implementations of underspecified PDF cards or proven trading rules.

## Shared meaning and execution boundary

All inputs are chronological daily split-consistent OHLCV and turnover. Signals become known after the signal day's close. This module does not execute orders, size positions, enforce the universe/liquidity filter, or set stops/exits. The caller's common buy-stop above the signal-day high on a subsequent session is an **execution override**, including for titles whose literal interpretation would enter differently. Results must be labeled accordingly.

`prior N high/low` means the maximum high/minimum low of the N completed bars **excluding today**. A crossing above a varying level means today's close is above today's level and yesterday's close was at/below yesterday's corresponding level, unless explicitly stated otherwise. A rising 50-day SMA means it exceeds its value ten sessions ago. ATR20 is the simple 20-session mean of true range. Relative volume is today's volume divided by the mean of the **prior** 20 sessions. RSI uses exponentially smoothed gains/losses with alpha 1/N and at least N observations; it is not claimed to match every chart vendor's initial Wilder seeding. Bollinger bands use a 20-session population standard deviation.

A strict pivot has two lower highs on each side for a high, or two higher lows on each side for a low. It is available only two bars after the pivot. Weekly pivots consequently require two subsequent completed weekly bars. `latest/previous pivot` always means already confirmed pivots. A higher low exceeds the preceding confirmed low by 1%, and its original pivot date is within 15 daily sessions when used by daily rules.

Weekly bars are labeled Friday. They are exposed only at/after that Friday label; a Friday holiday conservatively delays exposure until the next supplied daily bar. Monthly bars are exposed only at/after their calendar month-end label. An incomplete final week/month is never projected backward. Calendar-day windows used for weekly setup ages are stated explicitly below.

The optional benchmark is a **price index**, not a total-return index. Its own observations generate its moving averages and events before exact-date alignment with the stock. There is no backward extrapolation before benchmark coverage and no filling of absent daily benchmark values. Root's observed benchmark coverage is 2024-10-07 through 2026-12-04; benchmark-dependent strategies therefore have shorter usable histories and additional warm-up. This affects comparability with other strategies.

## Implemented definitions

| ID | Fixed causal definition |
|---|---|
| 061 | Stock/benchmark closing-price ratio makes a high above its prior 55 observations on at least one of the latest 10 sessions; stock close crosses above its prior 20-session high. Requires benchmark. |
| 066 | Optional `rs_rank` is explicitly a 0–1 point-in-time cross-sectional percentile. Rank is at least 0.80 and has gained at least 0.20 over 20 sessions; confirmed higher low; close above prior 5-session high. Unavailable rank means blocked. Caller must document rank universe and lookback. |
| 074 | **Price-only gap variant.** An opening gap of at least +2% versus previous close ends with a close below its open. Within the following 1–10 sessions, close crosses back above the most recent such gap day's high and closes above its own open. No earnings/news filter. |
| 075 | **Price-only gap variant.** Opening gap at most −3%, relative volume at least 1.5, close in the upper third of the gap day's range. On one of the following 1–5 sessions, close rises above that day's high, with yesterday's close at/below the same level, and closes above open. “Exhaustion” is a hypothesis, not a verified classification. |
| 076 | **Price-only gap variant.** Opening gap at least +1%, opening price above prior 40-session high, bullish gap candle. Two or three sessions afterward, the latest three lows stay at least 98% of the gap-day low; close exceeds both the gap-day close and yesterday's high. |
| 077 | **Price-only gap variant.** Opening gap +1% to +4%, with previous close above its EMA20 and in a rising SMA50 trend. Within 1–5 later sessions, close first reclaims that gap-day high and low is no lower than 98% of yesterday's low. Common execution/holding rules replace any otherwise unspecified original exit window. |
| 081 | Close above SMA200 and SMA50 above SMA200; yesterday's RSI2 below 10, today's RSI2 above 20, and bullish close above open. |
| 082 | Yesterday closed below yesterday's lower Bollinger band; today closes above today's lower band and above SMA200. |
| 083 | Three preceding sessions closed lower than their respective preceding closes; today's low is within 3% above the prior 60-session low; close is at least 97% of that support and above both open and previous close. |
| 084 | Intraday low undercuts the prior 20-session low; close reclaims that level and lies in the upper 40% of today's range. |
| 085 | Capitulation proxy: close-to-close loss at least 6%, true range at least twice preceding ATR20, and relative volume at least 2. Between 3 and 20 sessions later, two confirmed lows formed on/after that event show a higher low, and close exceeds prior 5-session high. |
| 086 | Previous session is bearish, loses at least 3% close-to-close, and has true range at least 1.5 times its preceding ATR20. Today's bullish close exceeds the midpoint of that previous candle's **open/close body**. |
| 088 | Today's low reaches at least two preceding ATR20 below preceding EMA20; bullish close; EMA20 above SMA50 and SMA50 rising over ten sessions. |
| 089 | Two confirmed lows 10–60 sessions apart; newer low is below the earlier low but no more than 5% lower. RSI14 at the newer low exceeds RSI14 at the earlier low by at least five points. Close rises above the maximum high between the two lows, with yesterday's close at/below that same neckline. |
| 090 | Benchmark five-session return is at most −5% on at least one of the latest ten sessions. Stock's latest five lows stay above 97% of the minimum of the 20 sessions preceding those five; stock close crosses above prior 5-session high. Requires benchmark. |
| 091 | Major-low anchor is a newly confirmed strict pivot low that, on its original date, was at/below the prior 60-session low. Once this anchor is known and unchanged from yesterday, close crosses above its daily AVWAP proxy, 3–60 sessions from the original anchor date. |
| 093 | Anchor to a close crossing above prior 60-session high on relative volume at least 1.5. Between 2 and 20 later sessions, a previous high since the anchor has exceeded the anchor close by 5%; today's low is between 97% and 101% of AVWAP, and close exceeds AVWAP and yesterday's high. |
| 094 | Anchor to a session losing at least 6%, with relative volume at least 2 and true range at least 1.5 times preceding ATR20. Between 2 and 30 sessions after the anchor, close crosses above AVWAP; the anchor must be unchanged from yesterday. |
| 095 | Major-high anchor is a newly confirmed strict pivot high that, on its original date, was at/above the prior 60-session high. With that anchor already known and unchanged from yesterday, close crosses above AVWAP 3–90 sessions from the original anchor. |
| 101 | A completed weekly close crossed above the prior 12 completed weekly highs. Between 1 and 28 calendar days after that weekly close, the previous three daily highs decrease, the previous close is 0–8% below the close four sessions ago, and today's close exceeds prior 3-session high. |
| 102 | Two already confirmed weekly lows show a rise of more than 1%; daily close crosses above prior 5-session high. |
| 103 | A completed monthly close crossed above the preceding six monthly highs. A weekly retest 7–90 calendar days after that monthly label has its low between 97% and 103% of the breakout level and closes above both that level and the week's open. Signal only on the first daily observation carrying that completed weekly retest. |
| 104 | Between 1 and 7 calendar days after a completed weekly 12-week range breakout, daily close exceeds yesterday's high and the prior weekly breakout level. |
| 105 | Completed weekly low touches 95–102% of the preceding 26-week low, and closes above that support and its weekly open. Within the following 1–14 calendar days, a daily low undercuts its prior 5-session low and closes back above it. |
| 106 | Latest completed weekly close remains above its preceding 12-week high. Daily low is within ±2% of EMA20, close remains above the latest known weekly breakout level, and close exceeds yesterday's high. |
| 107 | Completed weekly candle makes a lower low than the preceding week and closes above that week's high and its own open. Within 1–7 subsequent calendar days, daily close exceeds previous daily high and its own open. |
| 108 | Two confirmed weekly high pivots are rising. The preceding ten daily bars span at most 8% from lowest low to highest high; daily close crosses above that 10-day high and is above the latest known weekly pivot high. |
| 109 | Completed weekly close exceeds the prior 13 weekly closing prices, while the preceding weekly close is below the close four weeks earlier. Signal only at the first daily observation carrying that completed weekly bar. |
| 110 | Latest completed monthly close is above its six-month SMA, and that SMA exceeds its value two months earlier. Daily low undercuts prior 10-session low, then closes above that level, EMA20, and its own open. |
| 112 | Benchmark drawdown from its trailing 63-session closing peak reached at least 8% within the last 20 sessions; benchmark crosses above SMA20. In the event session or following nine benchmark observations, the stock has a shallower current 63-session closing drawdown than the benchmark and crosses above its prior 10-session high. |
| 113 | Benchmark crossed above SMA50 within the latest ten observations. Stock has a confirmed higher low whose newer pivot formed on/after the latest index reclaim, with the preceding pivot before that reclaim; stock crosses above prior 5-session high. |
| 115 | Benchmark 20-session population standard deviation of daily returns is at/below the 25th percentile of the preceding 126 such volatilities. Stock true range is at least 1.5 times preceding ATR20, relative volume at least 1.2, and close crosses above prior 20-session high. |
| 116 | Benchmark loses at least 2% in one session while its 20-session return volatility is at/above the prior 126-volatility 75th percentile. On that session or either of the next two benchmark observations, stock undercuts prior 20-session low and closes above that level and its own open. |
| 120 | Benchmark close crosses above its prior 60 **closing** prices; intraday index highs are unavailable. Take only the first stock close crossing its prior 20-session high during the following 1–10 stock sessions after that index event. A later index-breakout event resets eligibility. |

## AVWAP approximation

For 091/093/094/095, the daily proxy is `sum(((high+low+close)/3) * volume) / sum(volume)` from the anchor through today. It is not true trade-price VWAP or volume-at-price analysis. A pivot anchor can refer to a previously observed day, but the series is unavailable until confirmation; earlier signals are never retroactively created. A new anchor replaces the preceding one only when its new condition becomes knowable. Reclaim rules require the anchor to be unchanged from yesterday, preventing a changed anchor itself from masquerading as a crossover.

## Blocked definitions

The function returns `None`, not fabricated signals or zero-return test results, for:

- 062–065, 067–070, 087, 114, 119: required historical sector/constituent or dedicated benchmark inputs unavailable. For 068 this conservatively includes the required small-cap benchmark and point-in-time leader universe.
- 071–073, 078–080, 092: timestamped earnings, announcements, order wins, bulk deals, or earnings anchor data unavailable.
- 096: IPO listing identity/date and listing-session coverage unverified.
- 097–100: intraday volume-at-price data unavailable.
- 111 and 118: historical breadth/advance-decline series with a usable historical universe unavailable.
- 117: matched equal-weight and cap-weight historical benchmark series unavailable.
- 061, 090, 112, 113, 115, 116, 120 when no benchmark was supplied.
- 066 when no valid 0–1 `rs_rank` was supplied.

With benchmark and rank supplied, this file has 34 supported research interpretations and 26 blocked original IDs. Unsupported data must not be silently replaced with sector membership or event labels known only today. Similar signals can overlap; they are hypotheses to compare, not independent sources of evidence.
