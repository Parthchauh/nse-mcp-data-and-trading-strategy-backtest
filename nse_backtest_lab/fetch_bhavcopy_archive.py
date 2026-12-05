"""Collect official NSE cash-market daily file rows for a frozen roster."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from time import sleep
from zipfile import BadZipFile, ZipFile

import urllib.error
import urllib.request
import pandas as pd

BASE = "https://nsearchives.nseindia.com"
CUTOVER = date(2024, 7, 8)
SCHEMAS = {
    "legacy": dict(zip(
        ("SYMBOL", "SERIES", "ISIN", "OPEN", "HIGH", "LOW", "CLOSE",
         "TOTTRDQTY", "TOTTRDVAL", "TIMESTAMP"),
        ("source_symbol", "series", "isin", "open", "high", "low", "close",
         "volume", "turnover", "date"),
    )),
    "udiff": dict(zip(
        ("TckrSymb", "SctySrs", "ISIN", "OpnPric", "HghPric", "LwPric", "ClsPric",
         "TtlTradgVol", "TtlTrfVal", "TradDt"),
        ("source_symbol", "series", "isin", "open", "high", "low", "close",
         "volume", "turnover", "date"),
    )),
}


def source_for(day):
    if day < CUTOVER:
        year, month = day.strftime("%Y"), day.strftime("%b").upper()
        name = day.strftime("cm%d%b%Y").upper().removeprefix("CM")
        return f"{BASE}/content/historical/EQUITIES/{year}/{month}/cm{name}bhav.csv.zip", "legacy"
    return f"{BASE}/content/cm/BhavCopy_NSE_CM_0_0_0_{day:%Y%m%d}_F_0000.csv.zip", "udiff"


def decode(payload, schema, day):
    mapping = SCHEMAS[schema]
    with ZipFile(BytesIO(payload)) as archive:
        candidates = [p for p in archive.infolist() if not p.is_dir() and p.filename.lower().endswith(".csv")]
        if len(candidates) != 1 or candidates[0].file_size > 100_000_000:
            raise ValueError("Unexpected official archive layout")
        with archive.open(candidates[0]) as stream:
            frame = pd.read_csv(stream, dtype=str, keep_default_na=False,
                                usecols=lambda name: name.strip() in mapping)
    frame.columns = frame.columns.str.strip()
    frame = frame.rename(columns=mapping)
    if set(frame.columns) != set(mapping.values()) or frame.empty:
        raise ValueError("Unexpected official Bhavcopy columns or empty CSV")
    actual = pd.to_datetime(frame.date, format="mixed", errors="raise").dt.date
    if not actual.eq(day).all():
        raise ValueError("Bhavcopy trading date differs from requested date")
    frame["date"] = day.isoformat()
    return frame


def download(day, universe, output):
    url, schema = source_for(day)
    receipt_file = output / f"{day}.json"
    rows_file = output / f"{day}.csv.gz"
    if receipt_file.exists() and rows_file.exists():
        receipt = json.loads(receipt_file.read_text())
        if receipt["url"] == url and receipt["roster_sha256"] == universe["hash"]:
            return receipt
    request = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/zip,*/*"}
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=18) as response:
                payload = response.read()
            break
        except urllib.error.HTTPError as exc:
            if exc.code not in {429, 500, 502, 503, 504} or attempt == 2:
                raise
            retry = exc.headers.get("Retry-After", "")
            sleep(min(30, float(retry)) if retry.isdigit() else 2 ** (attempt + 1))
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise
            sleep(2 ** (attempt + 1))
    frame = decode(payload, schema, day)
    # Preserve the two matching routes so historical symbols and ISIN changes
    # can be audited without treating them as proof of instrument continuity.
    selected = frame[frame["isin"].isin(universe["isin"]) | frame.source_symbol.isin(universe["symbols"])]
    temp = rows_file.with_suffix(".tmp")
    selected.to_csv(temp, index=False, compression="gzip")
    temp.replace(rows_file)
    receipt = {
        "date": day.isoformat(), "url": url, "format": schema, "digest": sha256(payload).hexdigest(),
        "roster_sha256": universe["hash"], "source_rows": len(frame), "matching_rows": len(selected),
    }
    temp_receipt = receipt_file.with_suffix(".tmp")
    temp_receipt.write_text(json.dumps(receipt) + "\n")
    temp_receipt.replace(receipt_file)
    return receipt


def main(args):
    roster = pd.read_csv(args.roster, dtype=str, keep_default_na=False)
    if len(roster) != 500 or roster.Symbol.nunique() != 500 or roster["ISIN Code"].nunique() != 500:
        raise ValueError("Need the verified 500-symbol roster")
    universe = {"symbols": set(roster.Symbol), "isin": set(roster["ISIN Code"]),
                "hash": sha256(args.roster.read_bytes()).hexdigest()}
    dates = sorted(set(pd.to_datetime(pd.read_csv(args.sessions).date, errors="raise").dt.date))
    args.output.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(download, day, universe, args.output): day for day in dates}
        failures = {}
        for done in as_completed(futures):
            day = futures[done]
            try:
                receipt = done.result()
                print(day, receipt["matching_rows"], "rows", flush=True)
            except (OSError, ValueError, KeyError, BadZipFile) as exc:
                failures[day.isoformat()] = f"{type(exc).__name__}: {exc}"
                print(day, failures[day.isoformat()], flush=True)
    (args.output / f"{args.sessions.stem}_failures.json").write_text(json.dumps(failures, indent=2) + "\n")
    print(f"Available session files: {len(dates) - len(failures)}/{len(dates)}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("roster", "sessions", "output"):
        parser.add_argument(f"--{field}", type=Path, required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=4)
    main(parser.parse_args())
