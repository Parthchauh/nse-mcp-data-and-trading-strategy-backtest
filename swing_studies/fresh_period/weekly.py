"""Run python weekly.py INPUT_DIR EXISTING_OUTPUT_DIR using the fresh_period input manifest."""
import runpy
import sys
from pathlib import Path
import numpy as np
import pandas as pd

reserved = sys.argv[3:] == ["--reserve-two"]
if sys.argv[3:] and not reserved:
    raise SystemExit("Optional flag: --reserve-two")
prefix = "reserved" if reserved else "weekly"
data = runpy.run_path(str(Path(__file__).with_name("fresh_replay.py")))
dates, keys, out = (data[k] for k in ("dates", "keys", "out"))
c, o, h, raw_low, factors, mask, sma = (data[k] for k in ("c","o","h","lo","f","mask","sma"))
low = raw_low * factors
week = dates.to_period("W-FRI")
ends = dates.to_series().groupby(week).last().to_numpy()
def weekly(frame, method):
    result = frame.groupby(week).agg(method)
    result.index = ends
    return result

wc, wo, wh, wl = [weekly(frame, method) for frame, method in
                   [(c,"last"), (o,"first"), (h,"max"), (low,"min")]]
we = wc.ewm(span=5, adjust=False).mean()
ws = wc.rolling(50).mean()
b = ((we>ws) & (we.shift()<=ws.shift()) & (wh>ws)).reindex(dates,fill_value=False)
s = ((we<ws) & (we.shift()>=ws.shift()) & (wo>wc)).reindex(dates,fill_value=False)
pivot = wl.shift(2)
pivot = pivot.where((pivot<wl)&(pivot<wl.shift())&(pivot<wl.shift(3))&(pivot<wl.shift(4))).ffill()
liquid = data["grid"]("TOTTRDVAL").shift().rolling(20).median() >= 1e8
top = h.shift().rolling(20).max()
bottom = low.shift().rolling(20).min()
eligible = mask & sma.notna() & c.notna()
participation = ((c>sma)&eligible).sum(axis=1) / eligible.sum(axis=1)
highs = ((h>top)&mask).sum(axis=1)
lows = ((low<bottom)&mask).sum(axis=1)
good = (participation>.5)&(highs>lows)
pd.DataFrame(dict(eligible=eligible.sum(axis=1),above50=participation,highs=highs,lows=lows,good=good)).to_csv(out/f"{prefix}_breadth.csv")
def next_open(frame):
    return frame.shift(1,fill_value=False).to_numpy()
initial = next_open(b & mask & liquid)
reset, sell = next_open(b), next_open(s)
daily = (data["ema"]>sma)&(data["ema"].shift()<=sma.shift())&(h>sma)
breakout = (c>top)&(c.shift()<=top.shift())
retry = {name:next_open(signal & mask & liquid & good.to_numpy()[:,None])
         for name,signal in [("daily B",daily),("breakout",breakout)]}
weekly_low = wl.reindex(dates).shift().to_numpy()
swing = pivot.reindex(dates).ffill().shift().to_numpy()
daily_low = low.shift().to_numpy()
opening, closing, marks, factor, ref = (data[k] for k in ("opening","closing","marks","factors","ref"))
lo = low.to_numpy()
curves, fills, summaries = {}, [], []
for stop_kind, trigger in [("hold","none")] + [(k,t) for k in ("candle","swing") for t in ("none","daily B","breakout")]:
    for fee in (.0025,.005):
        cash = 1e6
        q = np.zeros(len(keys))
        retry_position = np.zeros(len(keys), dtype=bool)
        stop = np.full(len(keys),np.nan)
        waiting = np.zeros(len(keys),dtype=bool)
        curve, exposure = [], []
        nretry = nstop = stale = eligible_retry = unavailable_open = full = invalid = no_cash = 0
        label = f"{stop_kind}/{trigger}/{fee}"
        for i,date in enumerate(dates):
            po = opening[i]
            if date == pd.Timestamp("2019-01-07"):
                src,dst = (keys.get_loc(k) for k in ("INE688I01","INE092T01"))
                if q[src]:
                    assert not q[dst], "Merged positions require a lot-specific stop"
                    conversion = factor[i,src]*13.9/factor[i,dst]
                    q[dst],stop[dst] = q[src]*conversion,stop[src]/conversion
                    retry_position[dst] = retry_position[src]
                    q[src],stop[src] = 0,np.nan
                    fills.append((label,date,keys[dst],"IDFCBANK","merger",q[dst]*factor[i,dst],np.nan))
                waiting[src] = False
            waiting[reset[i]|sell[i]] = False
            again = waiting & retry[trigger][i] if trigger!="none" else np.zeros_like(waiting)
            eligible_retry += int(again.sum())
            unavailable_open += int((again & ~np.isfinite(po)).sum())
            gap = (q>0)&(po<=stop)
            for j in np.flatnonzero((q>0)&np.isfinite(po)&(gap|sell[i])):
                cash += q[j]*po[j]*(1-fee)
                fills.append((label,date,keys[j],ref[i,j],"gap stop" if gap[j] else "weekly S",q[j]*factor[i,j],po[j]/factor[i,j]))
                q[j],stop[j] = 0,np.nan
                waiting[j] = gap[j] and not sell[i,j]
                nstop += int(gap[j])
            mark = marks[i-1] if i else po
            account = cash+np.nansum(q*np.where(np.isfinite(po),po,mark))
            candidates = np.flatnonzero((initial[i]|again)&(q==0)&np.isfinite(po))
            for j in sorted(candidates,key=lambda j:(reserved and not again[j],ref[i,j])):
                if np.count_nonzero(q)>=10:
                    full += int(again[j])
                    continue
                if reserved and not again[j] and np.count_nonzero((q>0)&~retry_position)>=8:
                    continue
                floor = swing[i,j] if stop_kind=="swing" else (daily_low[i,j] if again[j] else weekly_low[i,j])
                if stop_kind!="hold" and not 0<floor<po[j]:
                    invalid += int(again[j])
                    continue
                price = po[j]/factor[i,j]
                shares = np.floor(min(.1*account,cash/(1+fee))/price)
                if shares<=0:
                    no_cash += int(again[j])
                    continue
                retry_position[j] = again[j]
                q[j] = shares/factor[i,j]
                cash -= shares*price*(1+fee)
                stop[j] = np.nan if stop_kind=="hold" else floor
                waiting[j] = False
                nretry += int(again[j])
                fills.append((label,date,keys[j],ref[i,j],trigger if again[j] else "weekly B",shares,price))
            for j in np.flatnonzero((q>0)&(lo[i]<=stop)):
                cash += q[j]*stop[j]*(1-fee)
                fills.append((label,date,keys[j],ref[i,j],"intraday stop",q[j]*factor[i,j],stop[j]/factor[i,j]))
                q[j],stop[j],waiting[j] = 0,np.nan,True
                nstop += 1
            stale += int(((q>0)&~np.isfinite(closing[i])).any())
            value = np.nansum(q*marks[i])
            curve.append(cash+value)
            exposure.append(value/curve[-1])
            assert not reserved or np.count_nonzero((q>0)&~retry_position)<=8
            assert cash>=-1e-6 and np.count_nonzero(q)<=10
        assert eligible_retry == nretry + unavailable_open + full + invalid + no_cash
        eq = np.array(curve)
        curves[label] = eq
        summaries.append([label,100*((eq[-1]/1e6)**(365.25/(dates[-1]-dates[0]).days)-1),100*(1-eq/np.maximum.accumulate(eq)).max(),nretry,nstop,100*np.mean(exposure),stale,int(((q>0)&~np.isfinite(closing[-1])).sum()),eligible_retry,unavailable_open,full,invalid,no_cash])
pd.DataFrame(curves,index=dates).to_csv(out/f"{prefix}_equity.csv")
pd.DataFrame(fills,columns=["portfolio","date","security","ticker","event","shares","raw_price"]).to_csv(out/f"{prefix}_fills.csv.gz",index=False)
results=pd.DataFrame(summaries,columns=["portfolio","CAGR_pct","max_DD_pct","reentries","stopouts","exposure_pct","stale_sessions","terminal_stale","eligible_retry","missing_open","full_slots","invalid_stop","cash_below_one_share"])
results.to_csv(out/f"{prefix}_results.csv",index=False)
print(results.round(2).to_string(index=False))
