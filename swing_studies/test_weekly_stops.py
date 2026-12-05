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
rows=[]; ledger=[]; curves={}
for mode,level in [("weekly S only",wl),("B candle low",wl),("confirmed swing low",pivot)]:
    levels=level.reindex(dates).shift().to_numpy()
    for fee in (.0025,.005):
        cash=1e6; q=np.zeros(len(raw.columns)); stop=np.full(len(q),np.nan)
        cost=np.zeros(len(q)); eq=[]; exposure=[]; reasons=[]
        for i,date in enumerate(dates):
            opening=opens[i]
            def close_positions(mask,prices,reason):
                global cash
                for j in np.flatnonzero(mask):
                    proceeds=q[j]*prices[j]*(1-fee)
                    cash+=proceeds; reasons.append(reason)
                    ledger.append((mode,fee,date,u_name[j],reason,proceeds-cost[j]))
                    q[j]=0; stop[j]=np.nan
            u_name=raw.columns
            gap=(q>0)&(opening<=stop)
            close_positions(gap,opening,"gap stop")
            close_positions((q>0)&exit_signal[i],opening,"weekly S")
            equity=cash+np.nansum(q*opening)
            for j in np.flatnonzero(entry[i]&(q==0)&np.isfinite(opening)):
                if (q>0).sum()>=10: break
                if mode!="weekly S only" and not (0<levels[i,j]<opening[j]): continue
                price=opening[j]*factors[i,j]
                shares=np.floor(min(cash/(1+fee),.1*equity)/price)
                if shares>0:
                    q[j]=shares*factors[i,j]; cost[j]=shares*price*(1+fee); cash-=cost[j]
                    if mode!="weekly S only": stop[j]=levels[i,j]
            close_positions((q>0)&(lows[i]<=stop),stop,"intraday stop")
            value=np.nansum(q*closes[i]); eq.append(cash+value); exposure.append(value/eq[-1])
        yrs=(dates[-1]-dates[0]).days/365.25
        eq=np.array(eq); curves[f"{mode}_{fee}"]=eq
        rows.append([mode,fee,len(reasons),reasons.count("weekly S"),100*((eq[-1]/1e6)**(1/yrs)-1),100*(1-eq/np.maximum.accumulate(eq)).max(),100*np.mean(exposure)])
r=pd.DataFrame(rows,columns=["exit","cost_per_side","closed","weekly_S_exits","CAGR_pct","max_DD_pct","avg_exposure_pct"])
r.to_csv(out/"weekly_stop_results.csv",index=False)
pd.DataFrame(curves,index=dates).to_csv(out/"weekly_stop_equity.csv")
pd.DataFrame(ledger,columns=["exit_model","cost","exit_date","symbol","reason","net_pnl"]).to_csv(out/"weekly_stop_trades.csv",index=False)
print(r.to_string(index=False))
