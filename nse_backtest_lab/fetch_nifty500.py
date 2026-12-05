"""Download the official current Nifty 500 roster through NSE's read-only MCP."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from fetch_history import START, END, fetch_symbol
from mcp_client import DATA

ROSTER_SOURCE = "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv"


def atomic_json(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roster", type=Path, default=DATA / "nifty500_constituents.csv")
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    args = parser.parse_args()

    roster = pd.read_csv(args.roster, dtype=str, keep_default_na=False)
    for column in ("Symbol", "ISIN Code"):
        if len(roster) != 500 or roster[column].nunique() != 500 or (roster[column] == "").any():
            raise ValueError(f"Expected 500 unique official constituents in {column}")
    if not roster.Symbol.map(lambda value: re.fullmatch(r"[A-Z0-9&._-]+", value) is not None).all():
        raise ValueError("Unexpected symbol characters")
    # Interleave sectors via a fixed permutation so a partial run spans industries.
    symbols = roster.sample(frac=1, random_state=42).Symbol.tolist()
    output = DATA / "nifty500"
    output.mkdir(exist_ok=True)
    manifest_path = output / "download_manifest.json"
    manifest = {
        "snapshot_type": "current_constituents_snapshot",
        "source": ROSTER_SOURCE,
        "roster_sha256": hashlib.sha256(args.roster.read_bytes()).hexdigest(),
        "start": START, "end": END, "requested_symbols": 500, "symbols": {},
    }
    if manifest_path.exists():
        previous = json.loads(manifest_path.read_text())
        for key in ("roster_sha256", "start", "end"):
            if previous[key] != manifest[key]:
                raise ValueError(f"Resume configuration differs for {key}")
        manifest["symbols"] = previous["symbols"]
    atomic_json(manifest_path, manifest)

    def collect(symbol):
        try:
            return fetch_symbol(symbol, output=output)
        except Exception as exc:
            return {"symbol": symbol, "fatal_error": f"{type(exc).__name__}: {exc}"}

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending = {}
        for symbol in symbols:
            old = manifest["symbols"].get(symbol, {})
            if old.get("rows", 0) > 0 and (output / f"{symbol}_raw.csv.gz").is_file():
                continue
            pending[pool.submit(collect, symbol)] = symbol
        from concurrent.futures import as_completed
        for future in as_completed(pending):
            symbol = pending[future]
            result = future.result()
            manifest["symbols"][symbol] = result
            manifest["updated_utc"] = datetime.now(timezone.utc).isoformat()
            atomic_json(manifest_path, manifest)
            print(f"Processed {len(manifest['symbols'])}/500 {symbol}: "
                  f"{result.get('rows', 0)} rows {result.get('fatal_error', '')}", flush=True)


if __name__ == "__main__":
    main()
