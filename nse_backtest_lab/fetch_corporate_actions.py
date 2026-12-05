"""Collect corporate actions from NSE MCP for the frozen official roster."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path

import pandas as pd

from fetch_history import START, END
from mcp_client import call_tool


def retrieve(symbol, destination):
    path = destination / f"{symbol}.json"
    if path.exists():
        data = json.loads(path.read_text())
        if not data.get("error"):
            return data
    try:
        arguments = {"symbol": symbol, "fromDate": START, "toDate": END}
        data = call_tool("get_corporate_actions", arguments, force=path.exists())
        if not isinstance(data, dict) or ("actions" not in data and "error" not in data):
            data = {"error": "Unexpected NSE response", "symbol": symbol}
    except Exception as error:
        data = {"error": f"{type(error).__name__}: {error}", "symbol": symbol}
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2))
    temporary.replace(path)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roster", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = pd.read_csv(args.roster, dtype=str, keep_default_na=False)
    if len(rows) != 500 or rows.Symbol.nunique() != 500:
        raise ValueError("Expected a validated 500-symbol official roster")
    args.output.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(retrieve, symbol, args.output): symbol for symbol in rows.Symbol}
        for future in as_completed(futures):
            data = future.result()
            print(futures[future], data.get("error") or f"{len(data['actions'])} actions", flush=True)


if __name__ == "__main__":
    main()
