from pathlib import Path
import sys
import numpy as np
import pandas as pd
repo=Path(sys.argv[1]); out=Path(__file__).parent
data=repo/"nse_backtest_lab/data/full_coverage"
u=pd.read_csv(repo/"variant_study/universe.csv").query("status=='included'").instrument
a=pd.read_csv(data/"Nifty500_Archive_Rows_With_Identity_Status.csv.gz",parse_dates=["date"]).query("identity_status=='CURRENT_TICKER_AND_ISIN_AGREE' and series=='EQ' and source_symbol in @u")
def grid(field): return a.pivot(index="date",columns="source_symbol",values=field).sort_index()
raw=grid("close"); dates=raw.index
events=pd.read_csv(data/"Actions_Parsed_Review_Required.csv",parse_dates=["date"]).query("instrument in @u")
factor=events.pivot(index="date",columns="instrument",values="price_factor").reindex_like(raw).fillna(1).cumprod()
c=raw/factor; o=grid("open")/factor; h=grid("high")/factor; l=grid("low")/factor
avg=c.rolling(50).mean()
wk=dates.to_period("W-FRI")
ends=dates.to_series().groupby(wk).last().to_numpy()
def weekly(frame, method):
    result=getattr(frame.groupby(wk),method)()
    result.index=ends
    return result
wc=weekly(c,"last"); wo=weekly(o,"first"); wh=weekly(h,"max"); wl=weekly(l,"min")
ema=wc.ewm(span=5,adjust=False).mean(); sma=wc.rolling(50).mean()
buy=(ema>sma)&(ema.shift()<=sma.shift())&(wh>sma)
sell=(ema<sma)&(ema.shift()>=sma.shift())&(wo>wc)
candidate=wl.shift(2)
pivot=candidate.where((candidate<wl)&(candidate<wl.shift())&(candidate<wl.shift(3))&(candidate<wl.shift(4))).ffill()
liquid=grid("turnover").shift().rolling(20).median()>=1e8
entry=(buy.reindex(dates,fill_value=False)&liquid).shift(1,fill_value=False).to_numpy()
exit_signal=sell.reindex(dates,fill_value=False).shift(1,fill_value=False).to_numpy()
opens=o.to_numpy(); lows=l.to_numpy(); closes=c.to_numpy(); factors=factor.to_numpy()
# The signal date is always the last completed bar before the entry open.
breadth = ((c > avg).sum(axis=1) / avg.count(axis=1) > .5) & (
    (h > h.shift().rolling(20).max()).sum(axis=1) >
    (l < l.shift().rolling(20).min()).sum(axis=1))
daily_ema = c.ewm(span=5, adjust=False).mean()
daily_b = (daily_ema > avg) & (daily_ema.shift() <= avg.shift()) & (h > avg)
daily_retry = (daily_b & liquid).mul(breadth, axis=0).shift(1, fill_value=False).to_numpy()
weekly_reset = buy.reindex(dates, fill_value=False).shift(1, fill_value=False).to_numpy()
weekly_low = wl.reindex(dates).shift().to_numpy()
weekly_swing = pivot.reindex(dates).ffill().shift().to_numpy()
daily_low = l.shift().to_numpy()
channel_high = h.shift().rolling(20).max()
channel_low = l.shift().rolling(10).min()
breakout = (c > channel_high) & (c.shift() <= channel_high.shift())
break_entries = (breakout & liquid).shift(1, fill_value=False).to_numpy()
break_filtered = (breakout & liquid).mul(breadth, axis=0).shift(1, fill_value=False).to_numpy()
channel_exit = (c < channel_low).shift(1, fill_value=False).to_numpy()
symbols = raw.columns.to_numpy()
summaries, fills, curves = [], [], {}
for mode in ["Weekly S", "Candle", "Candle + retry", "Swing", "Swing + retry", "Candle + breakout", "Swing + breakout"]:
    channel = mode.startswith("Channel")
    candle = mode.startswith("Candle")
    protective = candle or mode.startswith("Swing")
    retry = mode.endswith(("retry", "breakout"))
    retry_signal = break_filtered if mode.endswith("breakout") else daily_retry
    initial = (break_filtered if mode.endswith("breadth") else break_entries) if channel else entry
    sell_next = channel_exit if channel else exit_signal
    for fee in (.0025, .005):
        cash = 1_000_000.
        qty = np.zeros(len(symbols))
        stop = np.full(len(symbols), np.nan)
        waiting = np.zeros(len(symbols), dtype=bool)
        equity, exposures = [], []
        closed = retries = 0
        for i, date in enumerate(dates):
            opening = opens[i]
            waiting[weekly_reset[i] | exit_signal[i]] = False
            # Freeze retry eligibility before today's gaps. A stop at today's
            # open cannot act on a B that occurred yesterday while still held.
            retry_now = waiting & retry_signal[i] & retry
            gap = (qty > 0) & (opening <= stop)
            for j in np.flatnonzero(gap | ((qty > 0) & sell_next[i])):
                cash += qty[j] * opening[j] * (1-fee)
                fills.append((mode,fee,date,symbols[j],"gap stop" if gap[j] else "signal exit",opening[j]*factors[i,j]))
                qty[j] = 0
                stop[j] = np.nan
                waiting[j] = gap[j] and not exit_signal[i,j]
                closed += 1
            account = cash + np.nansum(qty*opening)
            for j in np.flatnonzero((initial[i] | retry_now) & (qty==0) & np.isfinite(opening)):
                if np.count_nonzero(qty) >= 10: break
                again = retry_now[j] and not initial[i,j]
                floor = (daily_low[i,j] if again else weekly_low[i,j]) if candle else weekly_swing[i,j]
                if protective and not (0 < floor < opening[j]): continue
                price = opening[j]*factors[i,j]
                shares = np.floor(min(.1*account,cash/(1+fee))/price)
                if shares <= 0: continue
                qty[j] = shares*factors[i,j]
                cash -= shares*price*(1+fee)
                stop[j] = floor if protective else np.nan
                waiting[j] = False
                retries += int(again)
                fills.append((mode,fee,date,symbols[j],("breakout re-entry" if mode.endswith("breakout") else "daily B re-entry") if again else "entry",price))
            for j in np.flatnonzero((qty > 0) & (lows[i] <= stop)):
                cash += qty[j]*stop[j]*(1-fee)
                fills.append((mode,fee,date,symbols[j],"intraday stop",stop[j]*factors[i,j]))
                qty[j] = 0
                stop[j] = np.nan
                waiting[j] = True
                closed += 1
            value = np.nansum(qty*closes[i])
            equity.append(cash+value)
            exposures.append(value/equity[-1])
        eq=np.array(equity)
        yrs=(dates[-1]-dates[0]).days/365.25
        summaries.append((mode,fee,closed,retries,100*((eq[-1]/1e6)**(1/yrs)-1),
                          100*(1-eq/np.maximum.accumulate(eq)).max(),100*np.mean(exposures)))
        curves[f"{mode}_{fee}"]=eq
r=pd.DataFrame(summaries,columns=["system","cost_per_side","closed","reentries","CAGR_pct","max_DD_pct","exposure_pct"])
r.to_csv(out/"breakout_reentry_results.csv",index=False)
pd.DataFrame(curves,index=dates).to_csv(out/"breakout_reentry_equity.csv")
pd.DataFrame(fills,columns=["system","cost","date","symbol","event","raw_price"]).to_csv(out/"breakout_reentry_events.csv.gz",index=False)
print(r.to_string(index=False))

