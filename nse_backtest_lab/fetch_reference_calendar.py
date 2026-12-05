"""Download a TCS-observation reference calendar, not an official exchange calendar.

Uses the same read-only, verbatim response cache as the main downloader.  A
reference date is present only if an actual TCS daily record was returned.
Missing observations are never filled with weekdays or inferred holiday dates.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta

import pandas as pd

from mcp_client import DATA, call_tool

START = "2021-12-06"
END = "2026-12-04"


def main():
    actions = call_tool("get_corporate_actions", {
        "symbol": "TCS", "fromDate": START, "toDate": END})
    (DATA / "reference_tcs_actions.json").write_text(json.dumps(actions, indent=2))
    rows, windows = [], []
    end = date.fromisoformat(END)
    for number in range(30):
        if end < date.fromisoformat(START):
            break
        args = {"symbol": "TCS", "months": 3, "endDate": end.isoformat()}
        result = call_tool("get_stock_history", args)
        new = result.get("data", []) if isinstance(result, dict) else []
        window = {"request": args, "rows": len(new),
                  "provider_from": result.get("from_date"),
                  "provider_to": result.get("to_date"),
                  "provider_next_end_date": result.get("next_end_date"),
                  "error": result.get("error"), "warning": result.get("warning")}
        windows.append(window)
        if not new:
            raise RuntimeError("Empty TCS reference window: " + json.dumps(window))
        rows.extend(new)
        actual_start = min(date.fromisoformat(row["date"]) for row in new)
        next_end = actual_start - timedelta(days=1)
        if next_end >= end:
            raise RuntimeError("Non-decreasing reference pagination")
        window["actual_next_end_date"] = next_end.isoformat()
        end = next_end
        print(f"TCS_REFERENCE {number + 1}: {len(rows)} rows, oldest {actual_start}",
              flush=True)
        (DATA / "reference_calendar_progress.json").write_text(
            json.dumps({"windows": windows, "rows": len(rows)}, indent=2))
    frame = pd.DataFrame(rows)
    frame = frame[frame["date"].between(START, END)].copy()
    frame.to_csv(DATA / "reference_tcs_raw.csv.gz", index=False, compression="gzip")
    keys = ["date", "series"]
    distinct = frame.drop_duplicates()
    conflicting = distinct[distinct.duplicated(keys, keep=False)]
    if not conflicting.empty:
        conflicting.to_csv(DATA / "reference_tcs_conflicts.csv", index=False)
        raise RuntimeError("Conflicting TCS reference observations require review")
    observed = distinct.drop_duplicates(keys).sort_values("date")
    calendar = observed.groupby("date", as_index=False)["series"].agg(
        lambda values: ",".join(sorted(set(values))))
    calendar = calendar.rename(columns={"series": "reference_series"})
    calendar["reference_symbol"] = "TCS"
    calendar = calendar[["date", "reference_symbol", "reference_series"]]
    path = DATA / "reference_calendar.csv"
    calendar.to_csv(path, index=False)
    audit = {
        "source": "https://mcp.nseindia.in/bhavcopy/cm/mcp",
        "tool": "get_stock_history", "reference_symbol": "TCS",
        "requested_start": START, "requested_end": END,
        "observed_start": observed["date"].min(), "observed_end": observed["date"].max(),
        "observed_dates": len(calendar), "raw_rows": len(frame),
        "duplicate_rows_removed": len(frame) - len(observed),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "actions_error": actions.get("error"),
        "actions_warning": actions.get("warning"),
        "windows": windows,
        "limitations": [
            "TCS observed trading dates, not an independently verified NSE session calendar.",
            "Any returned TCS series may establish a reference date; non-EQ prices are not approved for equity execution.",
            "A date absent for another symbol may reflect listing, suspension, or missing source data.",
            "No holidays, weekdays, or missing bars were synthesized.",
        ],
    }
    (DATA / "reference_calendar_audit.json").write_text(json.dumps(audit, indent=2))
    print("TCS_REFERENCE_FINISHED", len(calendar), observed["date"].min(),
          observed["date"].max(), flush=True)


if __name__ == "__main__":
    main()
