"""python baseline.py INPUT_DIR OUTPUT_DIR (existing directory for replay audits and results)."""
import runpy
from pathlib import Path
import numpy as np
import pandas as pd

data = runpy.run_path(str(Path(__file__).resolve().parents[1]/"fresh_period"/"fresh_replay.py"),init_globals=globals().get("replay_settings",{}))
c,o,h,lo,f,dates,mask,out = (data[k] for k in ("c","o","h","lo","f","dates","mask","out"))
low = lo*f
ema = c.ewm(span=20,adjust=False).mean()
sma50 = c.rolling(50).mean()
sma200 = c.rolling(200).mean()
pivot = low.shift(3)
confirmed = pivot.where(np.logical_and.reduce([pivot < low.shift(k) for k in (0,1,2,4,5,6)])).ffill()
turn = data["grid"]("TOTTRDVAL").shift().rolling(20).median()
# Use only the previous month-end roster and subsequently identified dated changes.
# Never backfill an unmatched event with the current month's ending roster.
mask = mask.copy()
for month, group in pd.Series(dates,index=dates).groupby(dates.to_period("M")):
    active = data["months"][str(month-1)].copy()
    changes = data["events"][data["events"].day.dt.to_period("M")==month].sort_values("day").to_dict("records")
    for date in group:
        while changes and changes[0]["day"]<=date:
            event=changes.pop(0)
            if pd.notna(event["security"]):
                if "Inclusion" in event["Description"]: active.add(event["security"])
                else: active.discard(event["security"])
        mask.loc[date]=c.columns.isin(active)
missing=(mask & c.isna()).stack()
missing[missing].rename("missing_EQ_bar").to_csv(out/"qps_missing.csv")
for row in data["actions_applied"].dropna(subset=["security"]).itertuples():
    if pd.isna(row.share_factor):
        mask.loc[row.date:,row.security]=False
signal = (mask & (turn>=1e8) & (c.rolling(252).count()==252) &
          (c>sma50) & (sma50>sma200) & (sma200>sma200.shift(20)) &
          (low.shift()<=ema.shift()) & (c.shift()>confirmed.shift()) &
          (c>ema) & (c>h.shift()) & (c>confirmed))
names = data["symbols"].to_numpy()
price,opening,high,lows,factors,marks,floors,turnover,signals = [x.to_numpy() for x in
    [c,o,h,low,f,c.ffill(),confirmed,turn,signal]]
start = dates.searchsorted("2016-01-01")
def fee(value, sell, stress):
    exchange_sebi = value*(.0000307+.000001)
    return stress*(value*.001 + exchange_sebi*1.18 + (15.34 if sell else value*.00015))

records=[]
for stress in (1,2):
    slip=.001*stress
    cash=1e6
    held={}
    trades=[]
    curve=[]
    for i in range(start,len(dates)):
        d=dates[i]
        def exit_trade(j,level,reason):
            global cash
            t=held.pop(j)
            proceeds=t["units"]*level*(1-slip)
            net=proceeds-fee(proceeds,True,stress)-t["spent"]
            cash+=t["spent"]+net
            trades.append(dict(symbol=t["symbol"],entry=dates[t["day"]],exit=d,
                  shares=t["shares"],entry_raw=t["raw"],initial_stop=t["initial_stop"],
                  exit_raw=level*(1-slip)/factors[i,j],risk=t["risk"],pnl=net,
                  R=net/t["risk"],sessions=i-t["day"]+1,reason=reason))
        for j,t in list(held.items()):
            if np.isfinite(floors[i-1,j]):
                t["stop"]=max(t["stop"],floors[i-1,j])
            if opening[i,j]<=t["stop"]:
                exit_trade(j,opening[i,j],"gap")
        eq=cash+sum(t["units"]*(opening[i,j] if np.isfinite(opening[i,j]) else marks[i-1,j]) for j,t in held.items())
        heat=sum(max(0,t["units"]*(t["entry"]-t["stop"])) for t in held.values())
        for j in sorted(np.flatnonzero(signals[i-1]),key=lambda j:names[i-1,j]):
            if len(held)>=10: break
            if j in held or not np.isfinite(opening[i,j]): continue
            buy=opening[i,j]*(1+slip)
            stop=floors[i-1,j]*.999
            if not 0<buy-stop<=.08*buy or opening[i,j]<=stop: continue
            factor=factors[i,j]
            raw=buy/factor
            risk_per=(buy-stop)/factor
            size=int(np.floor(min(.01*eq/risk_per,max(0,.05*eq-heat)/risk_per,
                    .1*eq/raw,.001*turnover[i-1,j]/raw,cash/(raw+fee(raw,False,stress)))))
            if size<=0: continue
            cost=size*raw+fee(size*raw,False,stress)
            cash-=cost
            risk=size*risk_per
            heat+=risk
            held[j]=dict(units=size/factor,stop=stop,entry=buy,risk=risk,day=i,spent=cost,
                         symbol=names[i-1,j],shares=size,raw=raw,initial_stop=stop/factor)
        for j,t in list(held.items()):
            if lows[i,j]<=t["stop"]:
                exit_trade(j,t["stop"],"stop")
        stale=[j for j in held if not np.isfinite(price[i,j])]
        assert not stale, ("Held security needs suspension/action review",d,stale)
        # Pre-scheduled liquidation at final session close, including slippage and sell costs.
        if i==len(dates)-1:
            for j in list(held): exit_trade(j,price[i,j],"period end")
        value=sum(t["units"]*marks[i,j] for j,t in held.items())
        curve.append((d,cash+value,value/(cash+value)))
        assert cash>=-1e-6 and heat<=.05*eq+1e-6 or (not any(t["day"]==i for t in held.values()) and cash>=-1e-6)
    t=pd.DataFrame(trades)
    e=pd.DataFrame(curve,columns=["date","equity","exposure"]).set_index("date")
    t.to_csv(out/f"qps_trades_{stress}.csv",index=False)
    e.to_csv(out/f"qps_equity_{stress}.csv")
    assert np.isclose(t.pnl.sum(),e.equity.iloc[-1]-1e6)
    dd=1-e.equity/e.equity.cummax()
    days=(e.index[-1]-e.index[0]).days
    cagr=(e.equity.iloc[-1]/1e6)**(365.25/days)-1
    def longest(flags):
        return int(flags.groupby((~flags).cumsum()).sum().max())
    wins=t.pnl>0
    records.append(dict(cost_case=stress,trades=len(t),CAGR=100*cagr,DD=100*dd.max(),
        underwater_sessions=longest(dd>0),Calmar=cagr/dd.max(),PF=t.loc[wins,"pnl"].sum()/-t.loc[~wins,"pnl"].sum(),
        win_pct=100*wins.mean(),avg_win_R=t.loc[wins,"R"].mean(),avg_loss_R=t.loc[~wins,"R"].mean(),
        expectancy_R=t.R.mean(),hold_sessions=t.sessions.mean(),exposure_pct=100*e.exposure.mean(),
        loss_streak=longest(t.pnl<0),ending_equity=e.equity.iloc[-1]))
result=pd.DataFrame(records)
result.to_csv(out/"qps_results.csv",index=False)
print(result.round(4).to_string(index=False))
