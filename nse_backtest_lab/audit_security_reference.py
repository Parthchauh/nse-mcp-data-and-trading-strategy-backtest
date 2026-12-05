"""Cross-check listing dates and historical aliases against official NSE files."""
import argparse
from pathlib import Path

import pandas as pd


def read(path):
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    frame.columns = frame.columns.str.strip()
    for col in frame:
        frame[col] = frame[col].str.strip()
    return frame


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("roster", "equity-list", "reit-list", "symbol-changes", "output"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    args = parser.parse_args()
    roster = read(args.roster)
    listings = pd.concat([read(args.equity_list), read(args.reit_list)], ignore_index=True)
    listings = listings[["SYMBOL", "SERIES", "ISIN NUMBER", "DATE OF LISTING"]]
    listings = listings.drop_duplicates()
    listings["date_of_listing"] = pd.to_datetime(
        listings["DATE OF LISTING"], dayfirst=True, format="mixed", errors="coerce"
    ).dt.strftime("%Y-%m-%d")
    verified = roster.merge(listings, how="left", left_on=["Symbol", "ISIN Code"],
                            right_on=["SYMBOL", "ISIN NUMBER"])
    verified["listing_status"] = verified.date_of_listing.notna().map(
        {True: "OFFICIAL_CURRENT_SYMBOL_AND_ISIN_MATCH", False: "REQUIRES_IDENTITY_REVIEW"}
    )
    args.output.mkdir(parents=True, exist_ok=True)
    verified[["Symbol", "ISIN Code", "Series", "SERIES", "date_of_listing", "listing_status"]].to_csv(
        args.output / "Official_Listing_Crosscheck.csv", index=False
    )
    changes = read(args.symbol_changes)
    changes["effective_date"] = pd.to_datetime(
        changes["EFFECTIVE DATE"], dayfirst=True, format="mixed", errors="coerce"
    ).dt.strftime("%Y-%m-%d")
    relevant = changes[changes["NEW SYMBOL"].isin(roster.Symbol)
                       & changes.effective_date.between("2021-12-06", "2026-12-04")]
    relevant.to_csv(args.output / "Official_Symbol_Change_References.csv", index=False)
    print(verified.listing_status.value_counts().to_dict(), f"{len(relevant)} official direct alias changes")


if __name__ == "__main__":
    main()
