"""Usage: python reproduce.py Workspace.zip . Requires pandas and numpy."""
from pathlib import Path
import sys, zipfile, hashlib, json, io, gzip
import pandas as pd
import numpy as np

z = zipfile.ZipFile(sys.argv[1])
out = Path(sys.argv[2] if len(sys.argv)>2 else "study")
out.mkdir(exist_ok=True, parents=True)
prefix = "nse_backtest_lab/"
def raw(name):
    return z.read(prefix+name)
def csv(name):
    return pd.read_csv(io.BytesIO(raw(name)), compression="gzip" if name.endswith(".gz") else None)
def save(df, name):
    df.to_csv(out/name,index=False)
def digest(b):
    return hashlib.sha256(b).hexdigest()
config = dict(start="2021-12-06",end="2026-12-04",evaluation_start="2025-01-01",capital=1000000,risk_fraction=.0025,base_fee_slip_bps=[15,10],stress_fee_slip_bps=[30,20],mode="source-exact; partial setup audit only",python=sys.version,pandas=pd.__version__,numpy=np.__version__,script_sha256=digest(Path(__file__).read_bytes()))
(out/"config.json").write_text(json.dumps(config,indent=2))
save(pd.DataFrame([(n,digest(z.read(n))) for n in z.namelist() if not n.endswith("/")],columns=["archive_path","sha256"]),"input_hashes.csv")
cards=json.loads(raw("strategy_registry.json"))["strategies"]
roster=csv("data/nifty500_constituents.csv")
dates=csv("data/official_index_sessions.csv").date
a=csv("data/full_coverage/Nifty500_Archive_Rows_With_Identity_Status.csv.gz")
assert len(cards)==len(set(s["strategy_id"] for s in cards))==120
assert roster.Symbol.nunique()==roster["ISIN Code"].nunique()==500
assert dates.nunique()==len(dates)==1241 and set(dates)==set(a.date)
assert not any(s["ready_for_verbatim_implementation"] for s in cards)
cols=["source_setup_text","source_entry_text","source_risk_exit_sizing_text","source_universe_preconditions_text"]
fingerprints=[digest(json.dumps([s[k] for k in cols]).encode()) for s in cards]
x=a.query("series=='EQ' and identity_status=='CURRENT_TICKER_AND_ISIN_AGREE'").copy()
keys=["source_symbol","date"]
bad=(x.low>x[["open","close","high"]].min(axis=1))|(x.high<x[["open","close","low"]].max(axis=1))|(x.low<=0)|(x.volume<=0)|(x.turnover<=0)|x.duplicated(keys,keep=False)|x[["open","high","low","close","turnover","volume"]].isna().any(axis=1)
save(x[bad],"bar_exceptions.csv.gz")
x=x[~bad]
names=[n[len(prefix):] for n in z.namelist() if n.startswith(prefix+"data/delivery_daily/") and n.endswith(".csv.gz")]
pieces=[csv(n) for n in names]
extra=Path(__file__).with_name("additional_delivery.zip")
if extra.exists():
    with zipfile.ZipFile(extra) as ez:
        for n in ez.namelist():
            if n.endswith(".csv.gz") and "data/delivery_daily/"+n not in names:
                pieces.append(pd.read_csv(io.BytesIO(ez.read(n)),compression="gzip"))
    config["additional_delivery_sha256"]=digest(extra.read_bytes())
    (out/"config.json").write_text(json.dumps(config,indent=2))
d=pd.concat(pieces,ignore_index=True).query("series=='EQ'").copy()
d=d[~d.duplicated(keys,keep=False)]
t=x.merge(d,on=keys,suffixes=("","_del"))
for c in ["delivery_quantity","delivery_percentage"]:
    t[c]=pd.to_numeric(t[c],errors="coerce")
t=t[(t.close==t.close_del)&(t.volume==t.volume_del)&t.delivery_quantity.between(0,t.volume)&t.delivery_percentage.between(0,100)&((100*t.delivery_quantity/t.volume-t.delivery_percentage).abs()<=.011)].copy()
t["session"]=t.date.map(dict(zip(dates,range(len(dates)))))
t=t.sort_values(keys)
g=t.groupby("source_symbol")
ok=(t.session-g.session.shift(20)==20)
trigger=pd.Series(True,index=t.index)
for col in ["turnover","delivery_quantity","delivery_percentage"]:
    median=g[col].transform(lambda s:s.shift().rolling(20).median())
    if col=="turnover": ok &= median>=1e8
    else: trigger &= t[col]>1.25*median
t["setup_hit"]=trigger
t=t[ok]
save(t[keys+["delivery_quantity","delivery_percentage","setup_hit"]],"delivery_setup_evaluations.csv.gz")
counts=t.groupby("source_symbol").setup_hit.agg(["size","sum"])
catalog=[]; pairs=[]
for s,h in zip(cards,fingerprints):
    sid=s["strategy_id"]
    partial=sid in ("023","024")
    catalog.append(dict(strategy_id=sid,name=s["name"],source_page=s["source_page"],status="setup_only" if partial else "blocked",stocks_setup_evaluated=len(counts) if partial else 0,stocks_full_rule_evaluated=0,setup_hits=int(t.setup_hit.sum()) if partial else None,rule_text_hash=h,source_gap=s["specification_gap_or_conflict"],execution_gaps=" | ".join(s["common_execution_gaps"]),required_inputs=" | ".join(s["required_data"]),portfolio_runs=0))
    for symbol in roster.Symbol:
        ev,hits=counts.loc[symbol] if partial and symbol in counts.index else (0,None)
        pairs.append([sid,symbol,None,0,int(ev),hits,None,None,"setup_only" if ev else ("no_valid_delivery_window" if partial else "blocked_source_rule")])
save(pd.DataFrame(catalog),"leaderboard.csv")
save(pd.DataFrame(pairs,columns=["strategy_id","symbol","eligible_full_rule_sessions","evaluated_full_rule_sessions","evaluated_setup_sessions","setup_hits","complete_signals","filled_trades","status"]),"coverage.csv.gz")
b=csv("data/nifty500_official_benchmark.csv").sort_values("date")
assert set(b.date)==set(dates) and len(b)==len(dates)
b["return"]=b.close.pct_change()
save((b.groupby(b.date.str[:4])["return"].apply(lambda r:(1+r.dropna()).prod()-1)).rename("price_return_fraction").reset_index(),"benchmark_annual.csv")
for n in z.namelist():
    if n.startswith(prefix+"data/full_coverage/") and n.endswith((".csv",".json")): (out/Path(n).name).write_bytes(z.read(n))
print(dict(raw_rows=len(a),bad_eq_rows=int(bad.sum()),delivery_files=len(pieces),evaluated=len(t),stocks=len(counts),hits=int(t.setup_hit.sum()),distinct_texts=len(set(fingerprints))))
