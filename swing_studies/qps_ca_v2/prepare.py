"""python prepare.py INPUT_DIR SCRATCH_DIR CATALOG_CSV. Use the original archive set and pinned catalogue."""
import io,runpy,sys,tarfile
from pathlib import Path
import pandas as pd

here=Path(__file__).resolve().parent
inputs,scratch,catalog=map(Path,sys.argv[1:4])
scratch.mkdir(exist_ok=True,parents=True)
sys.argv=["fresh_replay.py",str(inputs),str(scratch)]
g=runpy.run_path(str(here.parent/"fresh_period/fresh_replay.py"))
g["a"].to_pickle(scratch/"bars.pkl")
sys.argv=["audit.py",str(scratch/"bars.pkl"),str(catalog),str(inputs/"historical_membership/output/pit_nifty_500.csv")]
runpy.run_path(str(here/"audit.py"))
gaps=pd.read_csv(here/"gap_audit.csv")
actions=pd.read_csv(here/"actions_v2.csv")
keys=set(gaps.loc[gaps.sessions_between.gt(1),"security"]) | set(actions.loc[actions.continuity.eq("no comparable open"),"security"])
pieces=[]
for y in range(2015,2020):
    with tarfile.open(inputs/f"fresh_years/{y}.tar.bz2","r|bz2") as archive:
        for entry in archive:
            if not entry.name.lower().endswith(".csv"):continue
            frame=pd.read_csv(io.BytesIO(archive.extractfile(entry).read()),encoding="latin1",usecols=["SYMBOL","ISIN","SERIES","TIMESTAMP","CLOSE","PREVCLOSE","OPEN"])
            pieces.append(frame[frame.ISIN.str[:9].isin(keys)])
z=pd.concat(pieces)
z["date"]=pd.to_datetime(z.TIMESTAMP,format="mixed",dayfirst=True)
z.to_pickle(scratch/"all_series.pkl")
