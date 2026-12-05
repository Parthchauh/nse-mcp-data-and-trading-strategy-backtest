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
pct=(c>avg).sum(axis=1)/avg.count(axis=1)
hi=h.shift().rolling(20).max(); lo=l.shift().rolling(20).min()
net=(h>hi).sum(axis=1)-(l<lo).sum(axis=1)
gate=(pct>.5)&(net>0)
pd.DataFrame(dict(share_above_50=pct,net_new_20_session_extremes=net,gate=gate)).to_csv(out/"breadth_daily.csv")
liquid=grid("turnover").shift().rolling(20).median()>=1e8
arrays=[v.to_numpy() for v in (o,c,factor)]
results=[]; curves={}
for tf in ("daily","weekly"):
    op,cl,high=o,c,h
    if tf=="weekly":
        wk=dates.to_period("W-FRI")
        op=o.groupby(wk).first(); cl=c.groupby(wk).last(); high=h.groupby(wk).max()
        for frame in (op,cl,high): frame.index=dates.to_series().groupby(wk).last().to_numpy()
    ema=cl.ewm(span=5,adjust=False).mean(); sma=cl.rolling(50).mean()
    buy=(ema>sma)&(ema.shift()<=sma.shift())&(high>sma)
    sell=(ema<sma)&(ema.shift()>=sma.shift())&(op>cl)
    exits=sell.reindex(dates,fill_value=False).shift(1,fill_value=False).to_numpy()
    for filter_on in (False,True):
        entries=(buy.reindex(dates,fill_value=False)&liquid).mul(gate if filter_on else pd.Series(True,index=dates),axis=0).shift(1,fill_value=False).to_numpy()
        for fee in (.0025,.005):
            cash=1e6; q=np.zeros(len(raw.columns)); curve=[]; exposure=[]; closed=0
            for i,day in enumerate(dates):
                opening,closing,f= [v[i] for v in arrays]
                sells=(q>0)&exits[i]&np.isfinite(opening)
                cash+=np.sum(q[sells]*opening[sells])*(1-fee); closed+=int(sells.sum()); q[sells]=0
                equity=cash+np.nansum(q*opening)
                for j in np.flatnonzero(entries[i]&(q==0)&np.isfinite(opening)):
                    if (q>0).sum()>=10: break
                    price=opening[j]*f[j]
                    shares=np.floor(min(cash/(1+fee),.1*equity)/price)
                    if shares>0:
                        q[j]=shares*f[j]; cash-=shares*price*(1+fee)
                value=np.nansum(q*closing); curve.append(cash+value); exposure.append(value/curve[-1])
            eq=np.array(curve); yrs=(dates[-1]-dates[0]).days/365.25
            results.append([tf,filter_on,fee,closed,100*((eq[-1]/1e6)**(1/yrs)-1),100*(1-eq/np.maximum.accumulate(eq)).max(),100*np.mean(exposure)])
            curves[f"{tf}_{filter_on}_{fee}"]=eq
pd.DataFrame(curves,index=dates).to_csv(out/"breadth_equity.csv")
r=pd.DataFrame(results,columns=["timeframe","breadth","cost_per_side","closed","cagr_pct","drawdown_pct","avg_exposure_pct"])
r.to_csv(out/"breadth_results.csv",index=False); print(r.round(2).to_string(index=False))
