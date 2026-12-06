"""Run diagnose.py INPUT_DIR SCRATCH_DIR. The replay must match both published ledgers."""
import runpy
from pathlib import Path
import numpy as np
import pandas as pd

inputs=Path(__file__).resolve().parent
dest=Path(globals().get("diagnostic_dir",inputs))
base=Path(globals().get("ledger_dir",inputs.parent/"qps_phase1"))
g=globals().get("replay") or runpy.run_path(str(base/"baseline.py"))
data=g["data"]
dates,c,h,low,mask=g["dates"],g["c"],g["h"],g["low"],g["mask"]
b=pd.read_csv(inputs/"benchmark.csv",index_col="date",parse_dates=True).Close
a50,a200=b.rolling(50).mean(),b.rolling(200).mean()
reg=pd.Series(np.where(b>a50,"above50","below50"),index=b.index)+"/"+np.where(b>a200,"above200","below200")
reg=reg.where(a200.notna()).reindex(dates).ffill()
rs=c.pct_change(126,fill_method=None) # Common index denominator for cross-sectional ranking.
rs=(1+rs).div(b.pct_change(126,fill_method=None).add(1).reindex(dates),axis=0).where(mask).rank(axis=1,pct=True)*100
tr=np.maximum(h-low,np.maximum((h-c.shift()).abs(),(low-c.shift()).abs()))
atr=tr.rolling(14).mean()
volume=data["grid"]("TOTTRDQTY")/g["f"]
rv=volume/volume.shift().rolling(20).mean()
depth=1-low.shift()/h.shift(2).rolling(20).max()
snap=data["snap"].copy()
snap["available"]=pd.to_datetime(snap.pit_available_date)
sector=snap.sort_values("available").groupby("security")
caps=pd.read_csv(inputs/"bands.csv",parse_dates=["available"])
dates2=dates[dates.year>=2016]
all_stats=[]; clusters=[]; annual=[]; summary=[]; histogram=[]
def bucket(value,edges):
    return pd.cut(value,edges,include_lowest=True).astype(str)
for case in (1,2):
    name=f"qps_trades_{case}.csv"
    t=pd.read_csv(base/name,parse_dates=["entry","exit"])
    pd.testing.assert_frame_equal(pd.read_csv(base/name),pd.read_csv(g["out"]/name))
    e=pd.read_csv(base/f"qps_equity_{case}.csv",index_col="date",parse_dates=True)
    pd.testing.assert_frame_equal(e,pd.read_csv(g["out"]/f"qps_equity_{case}.csv",index_col="date",parse_dates=True))
    effect=pd.DataFrame(0.,index=dates2,columns=t.index)
    overnight=pd.Series(0.,index=dates2)
    positions=pd.Series(0,index=dates2)
    more=[]
    for n,z in t.iterrows():
        i,k=dates.get_loc(z.entry),dates.get_loc(z.exit)
        (j,)=np.flatnonzero(g["names"][i-1]==z.symbol)
        key=c.columns[j]
        f0=g["factors"][i,j]; units=z.shares/f0
        buy=z.entry_raw*f0; sell=z.exit_raw*g["factors"][k,j]
        unitR=z.risk/units
        path=g["price"][i:k+1,j]
        vals=units*(path-buy)-g["fee"](z.shares*z.entry_raw,False,case)
        vals[-1]=z.pnl
        effect.loc[z.entry:z.exit,n]=np.diff(np.r_[0,vals])
        positions.loc[z.entry:z.exit]+=1
        if z.reason=="gap": positions.loc[z.exit]-=1
        for day in range(i+1,k+1):
            overnight.loc[dates[day]]+=units*(g["opening"][day,j]-g["price"][day-1,j])
        if z.reason=="gap":
            overnight.loc[z.exit]+=units*(sell-g["opening"][k,j])-g["fee"](units*sell,True,case)
        prehigh=list(g["high"][i:k,j]); prelow=list(g["lows"][i:k,j])
        guaranteed=max([buy,sell,g["opening"][k,j]]+prehigh)
        possible=max(guaranteed,g["high"][k,j]) if z.reason!="gap" else guaranteed
        if z.reason=="period end": guaranteed=possible;prelow.append(g["lows"][k,j])
        adverse=min([buy,sell,g["opening"][k,j]]+prelow)
        industry="Unknown"
        if key in sector.groups:
            prior=sector.get_group(key).query("available<=@z.entry")
            if len(prior):industry=prior.iloc[-1].industry
        available=caps[caps.available<=z.entry]
        latest=available[available.available==available.available.max()]
        bands=latest.loc[latest.security.eq(key),"band"]
        band=bands.iloc[0] if len(bands) else "Unknown"
        more.append([key,industry,band,reg.iloc[i-1],rs.iat[i-1,j],(buy-g["ema"].iat[i-1,j])/atr.iat[i-1,j],rv.iat[i-1,j],100*depth.iat[i-1,j],100*unitR/buy,(guaranteed-buy)/unitR,(possible-buy)/unitR,(adverse-buy)/unitR,(guaranteed-sell)/unitR,(possible-sell)/unitR])
    features=["key","industry","band","regime","rs","extension_ATR","RVOL","pullback_pct","stop_pct","MFE_min_R","MFE_max_R","MAE_R","giveback_min_R","giveback_max_R"]
    t=t.join(pd.DataFrame(more,columns=features))
    open_equity=e.equity.shift().fillna(1e6)+overnight
    t["risk_pct"]=t.risk/t.entry.map(open_equity)*100
    capshares=np.floor(.1*t.entry.map(open_equity)/t.entry_raw)
    t["at_notional_cap"]=t.shares==capshares
    t["entry_year"]=t.entry.dt.year
    t["hold"]=pd.cut(t.sessions,[0,5,10,20,np.inf],labels=["1-5","6-10","11-20","21+"])
    for field,edges in {"rs":[-np.inf,70,80,90,np.inf],"extension_ATR":[-np.inf,0,1,2,np.inf],"RVOL":[-np.inf,.75,1,1.5,np.inf],"pullback_pct":[-np.inf,5,10,15,np.inf],"stop_pct":[0,2,4,6,8.000001]}.items():
        t[field+"_bucket"]=bucket(t[field],edges)
    t.to_csv(dest/f"trade_diagnostics_{case}.csv",index=False)
    buy=t.shares*t.entry_raw
    spent=buy*(1+case*(.001+.0000317*1.18+.00015))
    sells=(spent+t.pnl+15.34*case)/(1-case*(.001+.0000317*1.18))
    gross=sells/(1-.001*case)-buy/(1+.001*case)
    t.assign(pre_friction_pnl=gross,implementation_cost=gross-t.pnl)[["symbol","entry","exit","pre_friction_pnl","implementation_cost","pnl"]].to_csv(dest/f"friction_{case}.csv",index=False)
    np.testing.assert_allclose(effect.sum(axis=1),e.equity.diff().fillna(e.equity.iloc[0]-1e6),atol=1e-6)
    contrib={}
    for field in ["entry_year","regime","industry","band","hold"]+[s+"_bucket" for s in ("rs","extension_ATR","RVOL","pullback_pct","stop_pct")]:
        for label,z in t.groupby(field,observed=True,dropna=False):
            all_stats.append([case,field,label,len(z),100*(z.R>0).mean(),z.R.mean(),z.pnl.sum(),z.loc[z.pnl>0,"pnl"].sum()/max(1e-9,-z.loc[z.pnl<0,"pnl"].sum())])
            if field in ("regime","band","industry","entry_year"):contrib[f"{field}/{label}"]=effect[z.index].sum(axis=1).cumsum()
    pd.DataFrame(contrib).to_csv(dest/f"equity_contributions_{case}.csv")
    hist=pd.cut(t.R,[-np.inf,-2,-1,0,1,2,3,5,np.inf],right=True).value_counts(sort=False)
    histogram.extend([[case,str(k),v] for k,v in hist.items()])
    dd=1-e.equity/e.equity.cummax()
    groups=(dd==0).cumsum()
    episodes=[]
    for _,v in dd[dd>0].groupby(groups):
        first=v.index[0]; peak=e.index[e.index.get_loc(first)-1]; trough=v.idxmax()
        end=v.index[-1]; recovered=e.index[e.index.get_loc(end)+1] if end<e.index[-1] else pd.NaT
        ix=e.loc[first:trough].index
        stops=t[t.exit.isin(ix)&t.reason.isin(["stop","gap"])]
        states=reg.loc[ix].value_counts()
        episodes.append([case,peak,trough,recovered,dd[trough]*100,len(v),positions[ix].mean(),positions[ix].max(),len(stops),sum(stops.reason=="gap"),reg[peak],reg[trough],states.to_dict(),100*(b.asof(trough)/b.asof(peak)-1),e.equity[trough]-e.equity[peak]])
    clusters.extend(sorted(episodes,key=lambda r:-r[4])[:5])
    for yr,v in e.groupby(e.index.year):
        prior=e.equity.shift().fillna(1e6)[v.index[0]]
        annual.append([case,yr,100*(v.equity.iloc[-1]/prior-1),100*(1-v.equity/np.maximum(prior,v.equity.cummax())).max(),100*v.exposure.mean()])
    lose=t[(t.R<0)&(t.reason!="period end")];win=t[t.R>0]
    summary.append([case,len(lose),sum(lose.MFE_min_R>=1),sum(lose.MFE_max_R>=1),win.giveback_min_R.mean(),win.giveback_max_R.mean(),win.MFE_min_R.mean(),t.risk_pct.median(),t.at_notional_cap.sum(),t[t.reason=="gap"].pnl.sum(),sum(t.reason=="gap"),t.nsmallest(29,"R").R.mean()])
for name,rows,cols in [
    ("cohorts",all_stats,"case dimension bucket trades win_pct expectancy_R net_INR PF"),
    ("drawdowns",clusters,"case peak trough recovery depth_pct underwater_sessions mean_positions max_positions stop_exits gap_exits peak_state trough_state state_counts index_return_pct equity_change"),
    ("years",annual,"case year return_pct max_DD_pct exposure_pct"),
    ("R_histogram",histogram,"case R_range trades"),
    ("summary",summary,"case stopped_losers reached_1R_certain reached_1R_possible winner_giveback_min_R winner_giveback_max_R winner_MFE_min_R median_risk_pct at_notional_cap gap_net_INR gap_exits worst29_mean_R")]:
    pd.DataFrame(rows,columns=cols.split()).to_csv(dest/(name+".csv"),index=False)
