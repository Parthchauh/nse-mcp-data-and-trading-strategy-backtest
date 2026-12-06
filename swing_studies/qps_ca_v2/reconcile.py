"""python reconcile.py ACTION_BARS_PICKLE ALL_SERIES_PICKLE"""
from pathlib import Path
import sys
import numpy as np
import pandas as pd

here=Path(__file__).resolve().parent
v=here/"results"
old=here.parent/"qps_phase1"
prior=here.parent/"qps_phase2"
bars=pd.read_pickle(sys.argv[1]).sort_values(["security","date"])
bars["previous_close"]=bars.groupby("security").CLOSE.shift()
days=sorted(bars.date.unique())
seq={day:i for i,day in enumerate(days)}
bars=bars.set_index(["security","date"])
register=pd.read_csv(here/"actions_v2.csv",parse_dates=["date"])
assert not register.duplicated(["security","date"]).any()
assert register.parent_factor.gt(0).all()
series=pd.read_pickle(sys.argv[2])
series=series[series.SERIES.isin(["EQ","BE","BZ"])].copy()
series["security"]=series.ISIN.str[:9]
series=series.sort_values(["security","date"])
series["prior_date"]=series.groupby("security").date.shift()
series["prior"]=series.groupby("security").CLOSE.shift()
quotes=series.set_index(["security","date"])
audit=[]
for event in register.itertuples():
    key=event.security,event.date
    if key in bars.index and pd.notna(bars.loc[key,"previous_close"]):
        before=bars.loc[key,"previous_close"];opening=bars.loc[key,"OPEN"];source="archived EQ"
    elif key in quotes.index and isinstance(quotes.loc[key],pd.Series):
        quote=quotes.loc[key];before=quote.prior;opening=quote.OPEN;source=quote.SERIES
    else:
        before=opening=np.nan;source="missing"
    ret=opening*event.parent_factor/before-1
    status="not observable" if pd.isna(ret) else "entitlement terms required" if event.treatment=="entitlement review" else "disclosed special dividend" if event.symbol=="INGERRAND" and abs(ret)>.25 else "pass" if abs(ret)<=.25 else "observed one-tick change" if event.symbol=="RASOYPR" and np.isclose(abs(opening-before),.05) else "investigate"
    if pd.notna(event.rights_per_old_share) and np.isfinite(before):
        from actions import combine_legs
        terms=combine_legs(split=event.parent_factor,rights=event.rights_per_old_share,subscription=event.subscription_INR)
        ret=opening/terms.reference(before)-1
        status="verified rights reference" if abs(ret)<=.25 else "investigate"
    audit.append((key[0],key[1],event.symbol,source,before,opening,event.parent_factor,ret,status))
pd.DataFrame(audit,columns=["security","date","symbol","series","prior","open","parent_factor","residual","status"]).to_csv(here/"continuity_checks.csv",index=False)
rows=[];gap_rows=[]; bridges=[]; metrics=[]
for case in (1,2):
    for version,base,diagnostic in [("old",old,prior),("v2",v,v)]:
        trades=pd.read_csv(diagnostic/f"trade_diagnostics_{case}.csv",parse_dates=["entry","exit"])
        old_reg=pd.read_csv(here.parent/"fresh_period/fresh_actions_audit.csv",parse_dates=["date"]).rename(columns={"share_factor":"parent_factor"})
        reg=register if version=="v2" else old_reg
        for t in trades.itertuples():
            events=reg[(reg.security==t.key)&(reg.date>t.entry)&(reg.date<=t.exit)]
            exit_shares=t.shares*events.parent_factor.prod()
            buy=t.shares*t.entry_raw;sell=exit_shares*t.exit_raw
            charges=case*((buy+sell)*(.001+.0000317*1.18)+buy*.00015+15.34)
            np.testing.assert_allclose(sell-buy-charges,t.pnl,atol=1.e-6)
            if version=="v2":
                assert not events.treatment.eq("entitlement review").any(),(case,t.symbol,t.entry)
                if not events[events.parent_factor!=1].empty:
                    rows.append((case,t.symbol,t.entry,t.exit,t.shares,exit_shares,events.parent_factor.prod(),exit_shares%1,sell-buy-charges,t.pnl))
            if t.reason!="gap":continue
            bar=bars.loc[(t.key,t.exit)]
            exfactor=reg[(reg.security==t.key)&(reg.date==t.exit)].parent_factor.prod()
            overnight_R=exit_shares*(bar.OPEN-bar.previous_close/exfactor)/t.risk
            if abs(t.R)>3 or abs(overnight_R)>3:
                label="unadjusted corporate action" if t.symbol=="BAJFINANCE" and version=="old" else "real gap"
                gap_rows.append((version,case,t.symbol,t.exit,bar.previous_close,bar.OPEN,t.R,overnight_R,label,"use 10x combined factor" if label!="real gap" else "retain actual opening print"))
        metric=pd.read_csv(base/"qps_results.csv").query("cost_case==@case").iloc[0].to_dict()
        fr=pd.read_csv(diagnostic/f"friction_{case}.csv")
        metric.update(gross_R=(fr.pre_friction_pnl/trades.risk).mean(),friction_R=(fr.implementation_cost/trades.risk).mean())
        metrics.append(dict(version=version,**metric))
    t1=pd.read_csv(old/f"qps_trades_{case}.csv");t2=pd.read_csv(v/f"qps_trades_{case}.csv")
    m=t1.merge(t2,on=["symbol","entry"],how="outer",suffixes=("_old","_new"),indicator=True)
    m["delta_INR"]=m.pnl_new.fillna(0)-m.pnl_old.fillna(0)
    m["cost_case"]=case
    bridges.append(m)
pd.DataFrame(rows,columns=["case","symbol","entry","exit","entry_shares","exit_shares","share_factor","fraction","recomputed_pnl","ledger_pnl"]).to_csv(here/"share_checks.csv",index=False)
pd.DataFrame(gap_rows,columns=["version","case","symbol","date","prior_close","open","trade_R","overnight_R","classification","fix"]).to_csv(here/"gap_exits.csv",index=False)
pd.concat(bridges).to_csv(here/"trade_changes.csv",index=False)
m=pd.DataFrame(metrics).set_index(["version","cost_case"])
m=pd.concat([m,pd.concat({"delta":m.loc["v2"]-m.loc["old"]},names=["version"])])
m.to_csv(here/"comparison.csv")
print(m[["gross_R","friction_R","CAGR","DD"]].round(4))
print(pd.Series([x[-1] for x in audit]).value_counts())

# Carry intervening disclosures for multi-session comparisons. The EQ returns across
# interruptions are not overnight returns even if an action occurred during the break.
g=pd.read_csv(here/"gap_audit.csv",parse_dates=["prior_date","date"])
for i,row in g[g.sessions_between.gt(1)].iterrows():
    intervening=register[(register.security==row.security)&(register.date>row.prior_date)&(register.date<=row.date)]
    g.loc[i,"intervening_disclosures"]=" | ".join(intervening.disclosure)
    if len(intervening[intervening.treatment.ne("no parent share adjustment")]):
        g.loc[i,"fix"]="EQ interruption with intervening action; use dated action and require consecutive EQ history"
    else:
        g.loc[i,"fix"]="EQ interruption; exchange comparison close is recorded separately"
g.to_csv(here/"gap_audit.csv",index=False)
original=bars.reset_index()
paise=(original.OPEN*100).round()
official=(original.PREVCLOSE*100).round()
extra=original[(paise-official).abs()*4>official].merge(g[["security","date","classification"]],how="left",on=["security","date"])
first=original.groupby("security").date.min()
unknown=extra.classification.isna()
assert (extra.loc[unknown,"date"]==extra.loc[unknown,"security"].map(first)).all()
extra.loc[unknown,"classification"]="first EQ print vs reference; not an overnight return"
extra[["security","date","SYMBOL","PREVCLOSE","OPEN","classification"]].to_csv(here/"exchange_reference_gaps.csv",index=False)
