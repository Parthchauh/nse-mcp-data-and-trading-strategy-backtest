"""Usage: python fresh_replay.py INPUT_DIR OUTPUT_DIR; see fresh_sources.csv for inputs."""
import io,sys,tarfile,re,hashlib,json
from pathlib import Path
import numpy as np
import pandas as pd
w,out=map(Path,sys.argv[1:3])
p=w/"historical_membership"
snap=pd.read_csv(p/"output/pit_nifty_500.csv")
snap=snap[snap.year_month.between("2014-12","2019-12")].copy()
# Group ordinary shares by issuer and instrument type, preserving historical symbols per bar.
snap["security"]=snap["isin"].str[:9]

def clean(s): return re.sub("[^A-Z0-9]","",re.sub(r"\b(LIMITED|LTD)\b","",str(s).upper()))
lookup={}
for n,k in zip(snap.company_name,snap.security): lookup.setdefault(clean(n),set()).add(k)
master=pd.read_csv(p/"data/EQUITY_L.csv")
master.columns=master.columns.str.strip()
by_symbol=dict(zip(master.SYMBOL,master["ISIN NUMBER"].str[:9]))
for row in master.to_dict("records"):
    lookup.setdefault(clean(row["NAME OF COMPANY"]),set()).add(row["ISIN NUMBER"][:9])
for row in pd.read_csv(p/"data/namechange.csv").to_dict("records"):
    k=by_symbol.get(row["SYMBOL"])
    if k: lookup.setdefault(clean(row["OLD NAME OF THE COMPANY"]),set()).add(k)
# Some source snapshots use IN9 (segregated-line) identifiers. Use the
# ordinary-share key only with an independent same-name master match.
remap={}
for row in snap.itertuples(index=False):
    k=row.security
    std="INE"+k[3:]
    if k.startswith("IN9") and std in lookup.get(clean(row.company_name),set()):
        remap[k]=std
snap["security"]=snap.security.replace(remap)
for n,ks in lookup.items():lookup[n]={remap.get(k,k) for k in ks}
months={m:set(g.security) for m,g in snap.groupby("year_month")}
events=pd.read_csv(w/"index_events.csv")
def eventdate(s):
    return pd.to_datetime(s,dayfirst=not str(s)[:4].isdigit())
events["day"]=events["Event Date"].map(eventdate)
events=events[events.day.between("2015-01-01","2019-12-31")].copy()
events["security"]=[next(iter(x)) if len(x)==1 else None for x in (lookup.get(clean(n),set()) for n in events["Scrip Name"])]
events.to_csv(out/"fresh_membership_events.csv",index=False)
ids=set.union(*months.values())
frames=[]
for year in range(2015,2020):
    with tarfile.open(w/f"fresh_years/{year}.tar.bz2",mode="r|bz2") as archive:
        for member in archive:
            if not member.name.lower().endswith(".csv"):continue
            frame=pd.read_csv(io.BytesIO(archive.extractfile(member).read()),encoding="latin1",keep_default_na=False)
            frame.columns=frame.columns.str.strip()
            frame["security"]=frame.ISIN.str[:9]
            frames.append(frame[frame.security.isin(ids)&frame.SERIES.eq("EQ")].copy())
a=pd.concat(frames,ignore_index=True)
a["date"]=pd.to_datetime(a.TIMESTAMP,format="mixed",dayfirst=True)
a=a.sort_values(["date","SYMBOL"])
dupes=a.duplicated(["date","security"],False)
a[dupes].to_csv(out/"fresh_identity_collisions.csv",index=False)
a=a[~dupes].copy()
for col in ["OPEN","HIGH","LOW","CLOSE","TOTTRDVAL"]:a[col]=pd.to_numeric(a[col],errors="raise")
assert (a.OPEN>0).all() and (a.LOW<=a.CLOSE).all()
def grid(col):return a.pivot(index="date",columns="security",values=col)
raw=grid("CLOSE"); op=grid("OPEN"); hi=grid("HIGH"); lo=grid("LOW"); symbols=grid("SYMBOL")
dates=raw.index; keys=raw.columns
mask=pd.DataFrame(False,index=dates,columns=keys)
member_counts={}
recon=[]
for m,days in pd.Series(dates,index=dates).groupby(dates.to_period("M")):
    active=months[str(m-1)].copy()
    ev=events[events.day.dt.to_period("M")==m].sort_values("day").to_dict("records")
    change_dates={e["day"] for e in ev}
    for day in days:
        while ev and ev[0]["day"]<=day:
            e=ev.pop(0); k=e["security"]
            if k:
                if "Inclusion" in e["Description"]:active.add(k)
                else:active.discard(k)
        # When the month has a single documented change date, anchor the
        # transition to the month-end reconstruction on that date.
        if len(change_dates)==1 and day>=min(change_dates):active=months[str(m)].copy()
        member_counts[day]=len(active)
        mask.loc[day]=keys.isin(active)
    recon.append([str(m),len(active^months[str(m)])])
pd.DataFrame(recon,columns=["month","month_end_disagreement"]).to_csv(out/"fresh_membership_audit.csv",index=False)
if "action_register" in globals():
    reg=pd.read_csv(action_register,parse_dates=["date"])
    f=pd.DataFrame(1.,index=dates,columns=keys)
    for r in reg.itertuples():
        if r.security in keys and r.parent_factor!=1:
            apply_date=dates.searchsorted(r.date)
            if apply_date<len(dates):
                f.loc[dates[apply_date],r.security]*=r.parent_factor
    actions_applied=reg.rename(columns={"disclosure":"subject","parent_factor":"share_factor"}).copy()
    # Preserve the original strategy's documented unresolved-debenture entry exclusion.
    blocked=(actions_applied.symbol=="BRITANNIA") & (actions_applied.date=="2019-08-22")
    actions_applied.loc[blocked,"share_factor"]=np.nan
    alog=actions_applied
else:
    actions=pd.read_csv(w/"fresh_actions.csv")
    actions=actions[actions.exdate.between("2015-01-01","2019-12-31")].copy()
    f=pd.DataFrame(1.,index=dates,columns=keys); alog=[]
    hist={s:set(g.security) for s,g in a.groupby("SYMBOL")}
    for row in actions.itertuples():
        day=pd.Timestamp(row.exdate); names=hist.get(row.symbol,set())
        if not names and by_symbol.get(row.symbol) in keys:names={by_symbol[row.symbol]}
        if len(names)!=1 or day not in dates:continue
        k=next(iter(names)); desc=row.subject.lower()
        if pd.isna(raw.loc[day,k]):continue
        ratio=re.search(r'bonus[^:]{0,40}?(\d+)\s*:\s*(\d+)',desc)
        nums=re.findall(r'(?:rs\.?|re\.?|inr)\s*(\d+(?:\.\d+)?)',desc)
        if ratio: factor=1+int(ratio[1])/int(ratio[2])
        elif len(nums)>=2 and "bonus" not in desc:factor=float(nums[0])/float(nums[1])
        else:factor=np.nan
        alog.append([day,k,row.symbol,row.subject,factor])
        if np.isfinite(factor) and factor>0:f.loc[day,k]*=factor
    actions_applied=pd.DataFrame(alog,columns=["date","security","symbol","subject","share_factor"])
actions_applied.to_csv(out/"fresh_actions_audit.csv",index=False)
f=f.cumprod(); c=raw*f; o=op*f; h=hi*f
ema=c.ewm(span=5,adjust=False).mean(); sma=c.rolling(50).mean()
buy=((ema>sma)&(ema.shift()<=sma.shift())&(h>sma)&mask&(grid("TOTTRDVAL").shift().rolling(20).median()>=1e8)).shift(1,fill_value=False)
sell=((ema<sma)&(ema.shift()>=sma.shift())&(o>c)).shift(1,fill_value=False)
e10=c.ewm(span=10,adjust=False).mean()
pull=((lo*f<=e10)&(c>e10)&(c.shift()>e10.shift())&mask&(grid("TOTTRDVAL").shift().rolling(20).median()>=1e8)).shift(1,fill_value=False)
ref=symbols.shift().fillna("").to_numpy(); opening=o.to_numpy(); closing=c.to_numpy()
factors=f.to_numpy(); marks=c.ffill().to_numpy(); buys=buy.to_numpy(); sells=sell.to_numpy(); pulls=pull.to_numpy()
summ=[]; led=[]; curves={}; anomalies=[]
for adds in [False,True]:
 for fee in [.0025,.005]:
    cash=1e6; q=np.zeros(len(keys)); entry=q.copy(); age=q.copy(); used=q.astype(bool); curve=[]; exposure=[]; exits=0; nadd=0; stale=0
    for i,d in enumerate(dates):
        po=opening[i]; mark=marks[i-1] if i else po
        if d==pd.Timestamp("2019-01-07"):
            src=keys.get_loc("INE688I01"); dst=keys.get_loc("INE092T01")
            if q[src]>0:
                shares=q[src]*factors[i,src]*13.9
                q[dst]+=shares/factors[i,dst];q[src]=0
                entry[dst]=entry[src]/13.9*factors[i,src]/factors[i,dst]
                age[dst]=age[src];used[dst]=True
                led.append([adds,fee,d,keys[dst],"IDFCBANK","merger 13.9:1",po[dst]/factors[i,dst]])
        for j in np.flatnonzero((q>0)&sells[i]&np.isfinite(po)):
            cash+=q[j]*po[j]*(1-fee); q[j]=0; exits+=1;led.append([adds,fee,d,keys[j],ref[i,j],"sell",po[j]/factors[i,j]])
        equity=cash+np.nansum(q*np.where(np.isfinite(po),po,mark))
        if adds and i:
            ready=(q>0)&~used&(i-1-age>=30)&pulls[i]&(closing[i-1]>entry)&(po>entry)
            for j in sorted(np.flatnonzero(ready),key=lambda j:ref[i,j]):
                price=po[j]/factors[i,j];shares=np.floor(min(.05*equity,.15*equity-q[j]*po[j],cash/(1+fee))/price)
                if shares>0:
                    q[j]+=shares/factors[i,j];cash-=shares*price*(1+fee);used[j]=True;nadd+=1;led.append([adds,fee,d,keys[j],ref[i,j],"add",price])
        for j in sorted(np.flatnonzero(buys[i]&(q==0)&np.isfinite(po)),key=lambda j:ref[i,j]):
            if (q>0).sum()>=10:break
            price=po[j]/factors[i,j];shares=np.floor(min(.1*equity,cash/(1+fee))/price)
            if shares>0:
                q[j]=shares/factors[i,j];cash-=shares*price*(1+fee);age[j]=i;entry[j]=po[j];used[j]=False;led.append([adds,fee,d,keys[j],ref[i,j],"buy",price])
        stale+=int(((q>0)&~np.isfinite(closing[i])).any())
        if i:
            abnormal=(q>0)&(np.abs(closing[i]/marks[i-1]-1)>.3)
            for j in np.flatnonzero(abnormal):anomalies.append([adds,fee,d,keys[j],ref[i,j],closing[i,j]/marks[i-1,j]-1])
        value=np.nansum(q*marks[i]);curve.append(cash+value);exposure.append(value/curve[-1])
    eq=np.array(curve);years=(dates[-1]-dates[0]).days/365.25
    summ.append([adds,fee,exits,nadd,100*((eq[-1]/1e6)**(1/years)-1),100*(1-eq/np.maximum.accumulate(eq)).max(),100*np.mean(exposure),stale,np.sum((q>0)&~np.isfinite(closing[-1]))])
    curves[f"{adds}_{fee}"]=eq
r=pd.DataFrame(summ,columns=["add","fee","exits","adds","CAGR","DD","exposure","stale_sessions","terminal_stale"])
r.to_csv(out/"fresh_results.csv",index=False);pd.DataFrame(curves,index=dates).to_csv(out/"fresh_equity.csv")
pd.DataFrame(led,columns=["add","fee","date","key","symbol","event","price"]).to_csv(out/"fresh_fills.csv",index=False)
pd.DataFrame(anomalies,columns=["add","fee","date","key","symbol","return"]).to_csv(out/"fresh_large_moves.csv",index=False)
pd.DataFrame({"members":pd.Series(member_counts),"keys_with_some_prices":mask.sum(axis=1),"EQ_prices":(mask&raw.notna()).sum(axis=1)}).to_csv(out/"fresh_coverage.csv")
eqf=pd.DataFrame(curves,index=dates)
annual=eqf.groupby(eqf.index.year).last()
(annual/annual.shift().fillna(1e6)-1).to_csv(out/"fresh_annual.csv")
print(r.to_string(index=False));print(len(dates),len(ids),len(events),events.security.isna().sum(),len(alog),actions_applied.share_factor.isna().sum(),sum(n for _,n in recon),len(anomalies))

