"""python fetch_inputs.py INPUT_DIR. Uses the pinned relative paths and SHA-256s from the study."""
import hashlib
import shutil
import sys
from pathlib import Path
from urllib.request import urlopen
import pandas as pd

source = Path(__file__).resolve().parents[1]/"fresh_period"
root = Path(sys.argv[1])
for row in pd.read_csv(source/"fresh_sources.csv").itertuples():
    target = root/row.input_path
    target.parent.mkdir(exist_ok=True,parents=True)
    if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest()==row.sha256:
        continue
    pending=target.with_suffix(target.suffix+".part")
    if row.source.startswith("https://"):
        with urlopen(row.source,timeout=60) as stream, pending.open("wb") as output:
            shutil.copyfileobj(stream,output)
    else:
        shutil.copyfile(source/row.input_path,pending)
    if hashlib.sha256(pending.read_bytes()).hexdigest()!=row.sha256:
        raise ValueError(f"Input digest mismatch: {target}")
    pending.replace(target)
