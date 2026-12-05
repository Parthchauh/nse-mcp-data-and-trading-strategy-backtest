"""Collect reported NSE delivery quantity and percentage by cash-market session."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import urllib.request

import pandas as pd

from fetch_bhavcopy_archive import BASE

COLUMNS = {
    "SYMBOL": "source_symbol", "SERIES": "series", "DATE1": "date",
    "CLOSE_PRICE": "close", "TTL_TRD_QNTY": "volume",
    "DELIV_QTY": "delivery_quantity", "DELIV_PER": "delivery_percentage",
}


def fetch(day, symbols, output):
    path = output / f"{day}.csv.gz"
    receipt = output / f"{day}.json"
    if path.exists() and receipt.exists():
        return json.loads(receipt.read_text())["rows"]
    url = f"{BASE}/products/content/sec_bhavdata_full_{day:%d%m%Y}.csv"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as response:
        body = response.read()
    frame = pd.read_csv(BytesIO(body), dtype=str, keep_default_na=False,
                        skipinitialspace=True, usecols=lambda name: name.strip() in COLUMNS)
    frame = frame.rename(columns=COLUMNS)
    if set(frame.columns) != set(COLUMNS.values()) or frame.empty:
        raise ValueError("Malformed public delivery report")
    dates = pd.to_datetime(frame.date.str.strip(), format="%d-%b-%Y", errors="raise").dt.date
    if not dates.eq(day).all():
        raise ValueError("Delivery date differs from requested session")
    rows = frame[frame.source_symbol.isin(symbols)].copy()
    rows["date"] = day.isoformat()
    tmp = path.with_suffix(".tmp")
    rows.to_csv(tmp, index=False, compression="gzip")
    tmp.replace(path)
    receipt.write_text(json.dumps({"url": url, "sha256": sha256(body).hexdigest(),
                                   "rows": len(rows)}) + "\n")
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("roster", "sessions", "symbol-changes", "output"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    symbols = set(pd.read_csv(args.roster).Symbol)
    aliases = pd.read_csv(args.symbol_changes)
    symbols.update(aliases["OLD SYMBOL"].str.strip())
    days = sorted(set(pd.to_datetime(pd.read_csv(args.sessions).date).dt.date), reverse=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = {pool.submit(fetch, day, symbols, args.output): day for day in days}
        for job in as_completed(jobs):
            day = jobs[job]
            try:
                print(day, job.result(), "rows", flush=True)
            except (OSError, ValueError, KeyError) as error:
                print(day, type(error).__name__, str(error), flush=True)


if __name__ == "__main__":
    main()
