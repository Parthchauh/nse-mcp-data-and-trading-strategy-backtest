"""python audit.py BARS_PICKLE CATALOG_CSV. Uses only 2015-19 input events."""
import sys,re
from pathlib import Path
import numpy as np
import pandas as pd
from actions import combine_legs,parent_legs
dest=Path(__file__).parent
a=pd.read_pickle(sys.argv[1]).sort_values(["security","date"])
c=pd.read_csv(sys.argv[2],low_memory=False)
c=c[c.Ex_Date.between("2015-01-01","2019-12-31")].copy()
roster=pd.read_csv(sys.argv[3],usecols=["year_month","isin"])
roster=roster[roster.year_month.between("2014-12","2019-12")]
ids=set(a.security)|set(roster["isin"].str[:9].dropna())
aliases=a.groupby("SYMBOL").security.agg(set)
old=pd.read_csv(dest.parent/"fresh_period"/"fresh_actions_audit.csv")
events={}
for r in c.itertuples():
    key=str(r.ISIN)[:9]
    if key not in ids:
        options=aliases.get(r.Symbol,set())
        if len(options)!=1:continue
        key=next(iter(options))
    events.setdefault((key,r.Ex_Date),[]).append((r.Symbol,str(r.Purpose),r.Action_Type))
for r in old.itertuples():
    bucket=events.setdefault((r.security,r.date),[])
    if not any(x[1].lower().strip()==r.subject.lower().strip() for x in bucket):
        bucket.append((r.symbol,r.subject,"legacy"))
a["prior_close"]=a.groupby("security").CLOSE.shift()
a["prior_date"]=a.groupby("security").date.shift()
a["raw_gap"]=a.OPEN/a.prior_close-1
idx=a.set_index(["security","date"])
rows=[]
for (key,ds),group in sorted(events.items()):
    date=pd.Timestamp(ds); terms=" | ".join(dict.fromkeys(x[1] for x in group))
    split,bonus=set(),set()
    for _,purpose,_ in group:
        s,b=parent_legs(purpose)
        if s!=1:split.add(s)
        if b!=1:bonus.add(b)
    if len(split)>1 or len(bonus)>1:raise ValueError((group,split,bonus))
    factor=combine_legs(split=next(iter(split),1.),bonus=next(iter(bonus),1.)-1).parent
    types="|".join(sorted({x[2] for x in group}))
    special=bool(re.search(r"right[s ]|merger|scheme|sheme|arrang|debenture|capital reduc|distribution of|de-merg",terms,re.I))
    status="entitlement review" if special else "parent shares adjusted" if factor!=1 else "no parent share adjustment"
    gap=np.nan
    if (key,date) in idx.index:gap=idx.loc[(key,date),"raw_gap"]
    adjusted=(1+gap)*factor-1
    rows.append([key,ds,group[0][0],types,terms,factor,status,gap,adjusted,("no comparable open" if pd.isna(gap) else "review" if abs(adjusted)>.25 or special else "within tolerance")])
table=pd.DataFrame(rows,columns="security date symbol types disclosure parent_factor treatment raw_gap adjusted_parent_gap continuity".split())
# Cross-check exceptional rights jumps against issuer-confirmed subscription terms.
for symbol,date,rights,price,source in [
    ("IDEA","2019-03-29",87/38,12.50,"https://www.myvi.in/content/dam/microsite/pdfs/stock-exchange-submission/FY2018-19/Media-Release-Rights-Issue-20.03.2019.pdf"),
    ("BHARTIARTL","2019-04-23",19/67,220.,"https://www.airtel.in/airtel-annual-report-2018-19/pdf/Boards-Report.pdf")]:
    match=(table.symbol==symbol)&(table.date==date)
    assert match.sum()==1
    table.loc[match,["rights_per_old_share","subscription_INR","terms_source"]]=[rights,price,source]
table.to_csv(dest/"actions_v2.csv",index=False)
d=sorted(a.date.unique());session=pd.Series(range(len(d)),index=d)
open_paise=(a.OPEN*100).round()
prior_paise=(a.prior_close*100).round()
g=a[(open_paise-prior_paise).abs()*4>prior_paise].copy()
g["sessions_between"]=g.date.map(session)-g.prior_date.map(session)
g["date"]=g.date.dt.strftime("%Y-%m-%d")
g=g.merge(table,on=["security","date"],how="left",suffixes=("","_event"))
def classify(r):
    if r.parent_factor>1 and abs(r.adjusted_parent_gap)<=.25:return "corporate action","apply documented parent factor"
    if r.treatment=="entitlement review":return "corporate action","separate entitlement review"
    if r.sessions_between>1:return "nonconsecutive observations","retain prices; exclude from overnight counts"
    if r.SYMBOL in ("RASOYPR","VIVIDHA") and r.OPEN<=.5 and np.isclose(r.PREVCLOSE,r.prior_close):return "real gap","verified adjacent low-priced EQ prints"
    if r.SYMBOL=="INGERRAND" and "div" in str(r.disclosure).lower():return "corporate action","cash dividend excluded by price-only rules"
    return "unresolved","do not infer a split or label genuine from price alone"
g[["classification","fix"]]=[classify(r) for r in g.itertuples()]
g[["date","security","SYMBOL","prior_date","sessions_between","prior_close","PREVCLOSE","OPEN","raw_gap","parent_factor","adjusted_parent_gap","disclosure","classification","fix"]].to_csv(dest/"gap_audit.csv",index=False)
print(table.treatment.value_counts(),g.classification.value_counts())
