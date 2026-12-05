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

liquid=grid("turnover").shift().rolling(20).median()>=1e8
arrays=[v.to_numpy() for v in (o,c,factor)]
results=[]; curves={}
ema=c.ewm(span=5,adjust=False).mean()
buy=(ema>avg)&(ema.shift()<=avg.shift())&(h>avg)&liquid
sell=(ema<avg)&(ema.shift()>=avg.shift())&(o>c)
e10=c.ewm(span=10,adjust=False).mean()
pull=(l<=e10)&(c>e10)&(c.shift()>e10.shift())&liquid
for adds in [False,True]:
    for fee in [.0025,.005]:
        cash=1e6; q=np.zeros(c.shape[1]); price0=q.copy(); age=q.copy(); used=q.astype(bool)
        eq=[]; count=0
        for i in range(len(dates)):
            op,cl,f=[v[i] for v in arrays]
            if i:
                sells=(q>0)&sell.iloc[i-1].to_numpy()&np.isfinite(op)
                cash+=np.sum(q[sells]*op[sells])*(1-fee); q[sells]=0
                equity=cash+np.nansum(q*op)
                if adds:
                    ready=(q>0)&(~used)&(i-1-age>=30)&pull.iloc[i-1].to_numpy()&(arrays[1][i-1]>price0)&(op>price0)
                    for j in np.flatnonzero(ready):
                        budget=min(.05*equity,.15*equity-q[j]*op[j],cash/(1+fee))
                        shares=np.floor(budget/(op[j]*f[j]))
                        if shares>0:
                            q[j]+=shares*f[j];cash-=shares*f[j]*op[j]*(1+fee);used[j]=True;count+=1
                for j in np.flatnonzero(buy.iloc[i-1].to_numpy()&(q==0)&np.isfinite(op)):
                    if (q>0).sum()>=10: break
                    shares=np.floor(min(cash/(1+fee),.1*equity)/(op[j]*f[j]))
                    if shares>0:
                        q[j]=shares*f[j];cash-=q[j]*op[j]*(1+fee);price0[j]=op[j];age[j]=i;used[j]=False
            eq.append(cash+np.nansum(q*cl))
        yrs=(dates[-1]-dates[0]).days/365.25
        results.append([adds,fee,count,100*((eq[-1]/1e6)**(1/yrs)-1),100*(1-eq/np.maximum.accumulate(eq)).max()])
r=pd.DataFrame(results,columns=["add","cost_per_side","adds","CAGR_pct","max_DD_pct"])
r.to_csv(out/"add_to_winners_snapshot.csv",index=False);print(r)
