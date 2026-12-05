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
pd.DataFrame(dict(share_above_50=pct,net_new_20_session_extremes=net,gate=gate)).to_csv(out/"quant_gate.csv")
liquid=grid("turnover").shift().rolling(20).median()>=1e8
arrays=[v.to_numpy() for v in (o,c,factor)]
results=[]; curves={}
mid=c.ewm(span=20,adjust=False).mean()
prev=c.shift()
tr=np.maximum(h-l,np.maximum((h-prev).abs(),(l-prev).abs()))
atr=tr.rolling(20).mean()
upper=mid+2*atr
trend=c.rolling(100).mean()
fast=c.ewm(span=10,adjust=False).mean()
slow=c.ewm(span=30,adjust=False).mean()
ret=c.pct_change(5,fill_method=None)
z=(c-c.rolling(20).mean())/c.rolling(20).std(ddof=0)
systems=[
 ("Volatility expansion",(c>upper)&(prev<=upper.shift())&(c>trend),c<mid),
 ("Trend pullback",(fast>slow)&(c>trend)&(prev<fast.shift())&(c>fast)&(l.shift()<=slow.shift()),c<slow),
 ("Oversold rebound",(c>trend)&(z< -1.5)&(ret<0),c>=mid)]
for name,b,s in systems:
    for gated in [False,True]:
        buys=(b&liquid).mul(gate if gated else pd.Series(True,index=dates),axis=0).shift(1,fill_value=False).to_numpy()
        sells=s.shift(1,fill_value=False).to_numpy()
        initial_stop=(c-2*atr).shift().to_numpy()
        for fee in [.0025,.005]:
            cash=1e6; q=np.zeros(len(raw.columns)); stops=np.full(len(q),np.nan)
            eq=[]; exp=[]; closed=0
            for i,day in enumerate(dates):
                op,cl,f=[v[i] for v in arrays]
                exit_mask=(q>0)&((op<=stops)|sells[i])
                cash+=np.nansum(q[exit_mask]*op[exit_mask])*(1-fee)
                closed+=int(exit_mask.sum()); q[exit_mask]=0
                value=cash+np.nansum(q*op)
                for j in np.flatnonzero(buys[i]&(q==0)&np.isfinite(op)):
                    if (q>0).sum()>=10: break
                    price=op[j]*f[j]; risk=(op[j]-initial_stop[i,j])*f[j]
                    if not 0<risk<price: continue
                    n=np.floor(min(cash/(price*(1+fee)),.1*value/price,.005*value/risk))
                    if n>0:
                        q[j]=n*f[j]; stops[j]=initial_stop[i,j]; cash-=n*price*(1+fee)
                hit=(q>0)&(l.iloc[i].to_numpy()<=stops)
                cash+=np.nansum(q[hit]*stops[hit])*(1-fee);q[hit]=0;closed+=int(hit.sum())
                mv=np.nansum(q*cl);eq.append(cash+mv);exp.append(mv/eq[-1])
            y=(dates[-1]-dates[0]).days/365.25
            results.append([name,gated,fee,closed,100*((eq[-1]/1e6)**(1/y)-1),100*(1-np.array(eq)/np.maximum.accumulate(eq)).max(),100*np.mean(exp)])
            curves[f"{name}_{gated}_{fee}"]=eq
r=pd.DataFrame(results,columns=["method","breadth","cost","closed","CAGR_pct","max_DD_pct","exposure_pct"])
r.to_csv(out/"quant_method_results.csv",index=False)
pd.DataFrame(curves,index=dates).to_csv(out/"quant_method_equity.csv")
print(r.to_string(index=False))
