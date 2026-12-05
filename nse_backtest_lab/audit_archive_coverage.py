"""Audit archive coverage for every official constituent without inventing bars."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("roster", "sessions", "archive", "actions", "indices", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument('--benchmark', type=Path)
    args = parser.parse_args()
    roster = pd.read_csv(args.roster, dtype=str, keep_default_na=False)
    if len(roster) != 500 or roster.Symbol.nunique() != 500:
        raise ValueError("Expected 500 official roster entries")
    sessions = pd.read_csv(args.sessions, dtype={"date": str}).date.tolist()
    dates = [day for day in sessions if (args.archive / f"{day}.json").is_file()
             and (args.archive / f"{day}.csv.gz").is_file()]
    index_dates = [day for day in sessions if (args.indices / f"{day}.sha256").is_file()
                   and (args.indices / f"{day}.csv").is_file()]
    args.output.mkdir(parents=True, exist_ok=True)
    if not dates:
        raise ValueError("No completed daily archive files")
    frame = pd.concat((pd.read_csv(args.archive / f"{day}.csv.gz", dtype=str,
                                   keep_default_na=False) for day in dates), ignore_index=True)
    groups = frame.groupby("source_symbol")
    by_isin = frame.groupby("isin")
    records = []
    for symbol, series, isin in roster[["Symbol", "Series", "ISIN Code"]].itertuples(index=False, name=None):
        named = groups.get_group(symbol) if symbol in groups.groups else frame.iloc[0:0]
        identified = by_isin.get_group(isin) if isin in by_isin.groups else frame.iloc[0:0]
        actions_file = args.actions / f"{symbol}.json"
        actions = json.loads(actions_file.read_text()) if actions_file.is_file() else None
        eq = named[named.series.eq("EQ")]
        action_rows = actions.get("actions", []) if actions else []
        action_status = (
            "PENDING" if actions is None else
            "ERROR" if actions.get("error") else
            "NEEDS_REVIEW" if actions.get("warning") or any(
                x.get("actionType") not in {"DIVIDEND", "SPLIT", "BONUS"} for x in action_rows
            ) else "RESPONSE_SAVED"
        )
        records.append({
            "symbol": symbol, "current_series": series, "current_isin": isin,
            "archive_source_rows_for_symbol": len(named),
            "observed_days_eq": eq.date.nunique(),
            "observed_days_any_series": named.date.nunique(),
            "days_matching_current_isin": identified.date.nunique(),
            "first_observed_day": named.date.min() if len(named) else "",
            "last_observed_day": named.date.max() if len(named) else "",
            "source_series": "|".join(sorted(set(named.series))),
            "source_isins_for_symbol": "|".join(sorted(set(named["isin"]) - {""})),
            "archive_symbols_for_current_isin": "|".join(sorted(set(identified.source_symbol))),
            "actions_status": action_status, "action_rows": len(action_rows),
        })
    coverage = pd.DataFrame(records)
    coverage.to_csv(args.output / "Nifty500_Data_Coverage.csv", index=False)
    benchmark_dates = set()
    if args.benchmark:
        benchmark = pd.read_csv(args.benchmark, dtype={"date":str})
        benchmark_dates = set(benchmark.loc[pd.to_numeric(benchmark.close, errors="coerce").notna(), "date"])
    report = {
        "equity_files_retrieved": len(dates), "equity_files_requested": len(sessions),
        "daily_index_files_retrieved": len(index_dates),
        "benchmark_sessions_matched": len(set(sessions) & benchmark_dates),
        "archive_filtered_rows": len(frame),
        "roster_symbols_observed": int(coverage.observed_days_any_series.gt(0).sum()),
        "roster_symbols_observed_eq": int(coverage.observed_days_eq.gt(0).sum()),
        "corporate_actions_status_counts": coverage.actions_status.value_counts().to_dict(),
        "first_completed_equity_file": min(dates), "last_completed_equity_file": max(dates),
        "files_missing": sorted(set(sessions) - set(dates)),
    }
    (args.output / "Nifty500_Data_Coverage.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: v for k,v in report.items() if k != "files_missing"}))


if __name__ == "__main__":
    main()
