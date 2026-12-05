"""Download daily all-index closes from the official NSE archives."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import urllib.request

import pandas as pd

from fetch_bhavcopy_archive import BASE


def fetch(day, output):
    target = output / f"{day}.csv"
    receipt = output / f"{day}.sha256"
    if target.exists() and receipt.exists():
        if sha256(target.read_bytes()).hexdigest() == receipt.read_text().strip():
            return day
    url = f"{BASE}/content/indices/ind_close_all_{day:%d%m%Y}.csv"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=16) as reply:
        raw = reply.read()
    frame = pd.read_csv(BytesIO(raw), dtype=str, keep_default_na=False)
    frame.columns = frame.columns.str.strip()
    normalized_dates = pd.to_datetime(frame["Index Date"], dayfirst=True, errors="raise").dt.date
    if (frame.empty or not normalized_dates.eq(day).all()
            or frame["Index Name"].str.strip().str.casefold().eq("nifty 500").sum() != 1):
        raise ValueError(f"Malformed index report for {day}")
    temporary = target.with_suffix(".tmp")
    temporary.write_bytes(raw)
    temporary.replace(target)
    receipt.write_text(sha256(raw).hexdigest() + "\n")
    return day


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sessions", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    days = sorted(set(pd.to_datetime(pd.read_csv(args.sessions).date).dt.date))
    args.output.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(fetch, day, args.output): day for day in days}
        for future in as_completed(futures):
            try:
                print(future.result(), "OK", flush=True)
            except (ValueError, OSError, KeyError) as exc:
                print(futures[future], "ERROR", type(exc).__name__, str(exc), flush=True)


if __name__ == "__main__":
    main()
