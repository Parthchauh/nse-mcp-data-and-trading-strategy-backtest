"""Stage current-roster archive rows and identify symbol/ISIN review items."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd


def main(args):
    roster = pd.read_csv(args.roster, dtype=str, keep_default_na=False)
    calendar = pd.read_csv(args.sessions, dtype=str, keep_default_na=False)
    dates = [day for day in calendar.date if (args.archive / f"{day}.json").is_file()
             and (args.archive / f"{day}.csv.gz").is_file()]
    if not dates:
        raise ValueError("No complete daily files")
    frames = [pd.read_csv(args.archive / f"{day}.csv.gz", dtype=str, keep_default_na=False)
              for day in dates]
    archive = pd.concat(frames, ignore_index=True).drop_duplicates()
    # Lookup by current ISIN independently of current ticker. A match by one is
    # evidence to review, while agreeing matches identify a security directly.
    by_isin = archive["isin"].map(roster.set_index("ISIN Code")["Symbol"])
    by_symbol = archive.source_symbol.where(archive.source_symbol.isin(roster.Symbol))
    both = by_isin.notna() & by_symbol.notna()
    categories = pd.Series("UNMATCHED", index=archive.index)
    categories.loc[by_isin.notna() & by_symbol.isna()] = "HISTORICAL_TICKER_REVIEW"
    categories.loc[by_isin.isna() & by_symbol.notna()] = "HISTORICAL_ISIN_OR_SECONDARY_SECURITY_REVIEW"
    categories.loc[both & by_isin.eq(by_symbol)] = "CURRENT_TICKER_AND_ISIN_AGREE"
    categories.loc[both & by_isin.ne(by_symbol)] = "CONFLICTING_CURRENT_TICKER_AND_ISIN"
    archive["roster_ticker_by_isin"] = by_isin
    archive["roster_ticker_by_symbol"] = by_symbol
    archive["identity_status"] = categories
    args.output.mkdir(parents=True, exist_ok=True)
    counts = {"required_sessions": len(calendar), "files": len(dates),
              "archive_rows": len(archive), "identity_counts": categories.value_counts().to_dict()}
    archive.to_csv(args.output / "Nifty500_Archive_Rows_With_Identity_Status.csv.gz", index=False)
    (args.output / "Nifty500_Archive_Identity_Summary.json").write_text(json.dumps(counts, indent=2))
    boundary = (archive[archive.identity_status.ne("CURRENT_TICKER_AND_ISIN_AGREE")]
                .groupby(["source_symbol", "isin", "series", "identity_status"], dropna=False).date
                .agg(first_observed="min", last_observed="max", observations="count").reset_index())
    boundary.to_csv(args.output / "Nifty500_Identity_Review.csv", index=False)
    print(json.dumps(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("roster", "sessions", "archive", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    main(parser.parse_args())
