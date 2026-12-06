"""Run alongside fresh_replay.py using the same two command-line arguments."""
import runpy
from pathlib import Path
import numpy as np
import pandas as pd
from numba import njit
g=runpy.run_path(str(Path(__file__).with_name("fresh_replay.py")))
dates=g["dates"]; keys=g["keys"]; out=g["out"]
buy=g["buys"]; ref=g["ref"]
daily=[np.array(sorted(np.flatnonzero(row),key=lambda j:ref[i,j]),dtype=np.int64) for i,row in enumerate(buy)]
offsets=np.r_[0,np.cumsum([len(row) for row in daily])]
pool=np.concatenate(daily)
@njit
def simulate(seed,fee,op,cl,f,marks,sell,offs,pool,merger_day,src,dst):
    np.random.seed(max(0,seed))
    q=np.zeros(op.shape[1]);held=np.full(10,-1);cash=1e6;peak=cash;dd=0.
    for i in range(len(op)):
        if i==merger_day and q[src]>0:
            q[dst]+=q[src]*f[i,src]*13.9/f[i,dst];q[src]=0
            slot=np.where(held==src)[0][0]
            held[slot]=-1 if dst in held else dst
        for k,j in enumerate(held):
            if j>=0 and sell[i,j] and np.isfinite(op[i,j]):
                cash+=q[j]*op[i,j]*(1-fee);held[k]=-1;q[j]=0
        eq=cash
        for j in held:
            if j>=0:eq+=q[j]*(op[i,j] if np.isfinite(op[i,j]) else marks[i-1,j])
        names=pool[offs[i]:offs[i+1]].copy()
        if seed>=0:np.random.shuffle(names)
        for j in names:
            if q[j]>0 or not np.isfinite(op[i,j]):continue
            free=np.where(held<0)[0]
            if not len(free):break
            price=op[i,j]/f[i,j];n=np.floor(min(.1*eq,cash/(1+fee))/price)
            if n>0:
                held[free[0]]=j;q[j]=n/f[i,j];cash-=n*price*(1+fee)
        end=cash
        for j in held:
            if j>=0:end+=q[j]*marks[i,j]
        peak=max(peak,end);dd=max(dd,1-end/peak)
    return end,100*dd
args=[np.ascontiguousarray(g[k]) for k in ("opening","closing","factors","marks","sells")]
args += [offsets,pool,dates.get_loc("2019-01-07"),keys.get_loc("INE688I01"),keys.get_loc("INE092T01")]
rows=[]
for fee in [.0025,.005]:
    for seed in range(-1,1000):
        equity,dd=simulate(seed,fee,*args);rate=100*((equity/1e6)**(365.25/(dates[-1]-dates[0]).days)-1)
        if seed==-1:
            base=g["r"].query("add == False and fee == @fee").iloc[0]
            np.testing.assert_allclose([rate,dd],[base.CAGR,base.DD],atol=1e-6)
        rows.append([fee,seed,rate,dd])
r=pd.DataFrame(rows,columns=["fee","seed","CAGR","DD"])
r.to_csv(out/"fresh_allocation.csv",index=False)
print(r[r.seed>=0].groupby("fee")[["CAGR","DD"]].quantile([.1,.5,.9]))
