"""Read-only quality diagnostics for the downloaded NSE daily records.

Diagnostics identify evidence requiring review; they do not repair prices,
infer symbol histories, replace missing values, or certify exchange coverage.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd


def audit_frame(frame, actions=None, reference_dates=None):
    report = {"raw_rows": len(frame), "errors": [], "review": []}
    required = ["date", "series", "open", "high", "low", "close", "volume"]
    missing = [name for name in required if name not in frame]
    if missing:
        report["errors"].append({"missing_columns": missing})
        return report
    work = frame.copy()
    parsed = pd.to_datetime(work["date"], errors="coerce")
    report["invalid_date_rows"] = int(parsed.isna().sum())
    work["date"] = parsed.dt.strftime("%Y-%m-%d")
    keys = [name for name in ("symbol", "date", "series", "mktType") if name in work]
    report["exact_duplicate_rows"] = int(work.duplicated().sum())
    distinct = work.drop_duplicates()
    conflicts = distinct[distinct.duplicated(keys, keep=False)]
    report["conflicting_rows"] = int(len(conflicts))
    report["conflicting_keys"] = conflicts[keys].drop_duplicates().to_dict("records")
    report["series_counts"] = {"MISSING" if pd.isna(k) else str(k): int(v)
                               for k,v in work["series"].value_counts(dropna=False).items()}
    if "mktType" in work:
        report["market_type_counts"] = {"MISSING" if pd.isna(k) else str(k): int(v)
                                        for k,v in work["mktType"].value_counts(dropna=False).items()}
    eq = distinct[distinct["series"].eq("EQ")].copy()
    if "mktType" in eq:
        eq = eq[eq["mktType"].eq("N")].copy()
    report["eq_normal_market_rows"] = len(eq)
    if eq.empty:
        report["errors"].append("No EQ normal-market rows")
        return report
    for col in ["open", "high", "low", "close", "volume",
                "totalTradedValue", "deliveryQty"]:
        if col in eq:
            eq[col] = pd.to_numeric(eq[col], errors="coerce")
    eq = eq.sort_values("date")
    bad_numeric = ~np.isfinite(eq[["open", "high", "low", "close", "volume"]]).all(axis=1)
    bad_ohlc = ((eq[["open", "high", "low", "close"]] <= 0).any(axis=1) |
                (eq["low"] > eq[["open", "close"]].min(axis=1)) |
                (eq["high"] < eq[["open", "close"]].max(axis=1)) |
                (eq["low"] > eq["high"]))
    report["invalid_numeric_dates"] = eq.loc[bad_numeric, "date"].tolist()
    report["invalid_ohlc_dates"] = eq.loc[bad_ohlc, "date"].tolist()
    report["negative_volume_dates"] = eq.loc[eq["volume"] < 0, "date"].tolist()
    report["zero_volume_dates"] = eq.loc[eq["volume"] == 0, "date"].tolist()
    report["turnover_present"] = "totalTradedValue" in eq
    if "totalTradedValue" in eq:
        report["nonpositive_or_missing_turnover_dates"] = eq.loc[
            eq["totalTradedValue"].isna() | (eq["totalTradedValue"] <= 0), "date"].tolist()
    report["delivery_present"] = "deliveryQty" in eq
    if "deliveryQty" in eq:
        nonnull = eq["deliveryQty"].dropna()
        report["delivery_zero_fraction"] = float((nonnull == 0).mean()) if len(nonnull) else None
        report["invalid_delivery_dates"] = eq.loc[
            (eq["deliveryQty"] < 0) | (eq["deliveryQty"] > eq["volume"]), "date"].tolist()
        if len(nonnull) and (nonnull == 0).all():
            report["review"].append("All reported delivery quantities are zero; unavailable/placeholder data is possible. Do not use as verified delivery history.")
    dates = sorted(eq["date"].dropna().unique())
    if not dates:
        report["errors"].append("No parseable EQ observation dates")
        return report
    report.update({"first_date": dates[0], "last_date": dates[-1], "unique_dates": len(dates)})
    if reference_dates is not None:
        reference = {str(d)[:10] for d in reference_dates}
        observed = set(dates)
        report["missing_reference_dates_within_observed_span"] = sorted(
            d for d in reference - observed if dates[0] <= d <= dates[-1])
        report["reference_dates_before_first_observation"] = sorted(d for d in reference if d < dates[0])
        report["reference_dates_after_last_observation"] = sorted(d for d in reference if d > dates[-1])
        report["dates_absent_from_reference"] = sorted(observed - reference)
    actions = actions or {}
    report["actions_error"] = actions.get("error")
    report["actions_warning"] = actions.get("warning")
    events = actions.get("actions", [])
    report["actions_count"] = len(events)
    report["other_actions_requiring_interpretation"] = [a for a in events if a.get("actionType") == "OTHER"]
    bad_factors = []
    for action in events:
        try:
            factor = float(action.get("adjustmentFactor"))
            if not math.isfinite(factor) or factor <= 0:
                bad_factors.append(action)
            elif action.get("actionType") in {"SPLIT", "BONUS"} and factor == 1:
                bad_factors.append(action)
        except (ValueError, TypeError):
            bad_factors.append(action)
    report["unusable_adjustment_factors"] = bad_factors
    simple = eq.drop_duplicates("date").copy()
    simple["raw_close_change"] = simple["close"].pct_change(fill_method=None)
    event_map = {}
    for action in events:
        event_map.setdefault(action.get("exDate"), []).append(action)
    report["large_raw_price_moves_for_review"] = [
        {"date": row.date, "raw_return": float(row.raw_close_change),
         "same_date_actions": event_map.get(row.date, [])}
        for row in simple.loc[simple["raw_close_change"].abs() > 0.20,
                             ["date", "raw_close_change"]].itertuples(index=False)
    ]
    return report


def audit_directory(data_dir, reference_path=None):
    data_dir = Path(data_dir)
    reference = None
    if reference_path and Path(reference_path).exists():
        reference = pd.read_csv(reference_path)["date"].astype(str).tolist()
    result = {"reference_calendar": str(reference_path) if reference is not None else None,
              "limitations": "Observed-reference comparison is not certification of exchange calendar completeness. Symbol aliases, mergers, and delistings are never inferred or stitched.",
              "symbols": {}}
    for path in sorted((data_dir / "symbols").glob("*_raw.csv.gz")):
        symbol = path.name.removesuffix("_raw.csv.gz")
        try:
            actions_path = path.with_name(f"{symbol}_actions.json")
            actions = json.loads(actions_path.read_text()) if actions_path.exists() else {"error": "Actions file absent"}
            result["symbols"][symbol] = audit_frame(pd.read_csv(path), actions, reference)
        except Exception as exc:
            result["symbols"][symbol] = {"read_error": type(exc).__name__ + ": " + str(exc)}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    default_data = Path(__file__).resolve().parent / "data"
    parser.add_argument("--data-dir", type=Path, default=default_data)
    parser.add_argument("--reference", type=Path, default=default_data / "reference_calendar.csv")
    parser.add_argument("--output", type=Path, default=default_data / "data_quality_audit.json")
    args = parser.parse_args()
    audit = audit_directory(args.data_dir, args.reference)
    args.output.write_text(json.dumps(audit, indent=2, allow_nan=False))
    print(f"Audited {len(audit['symbols'])} completed symbol files; output: {args.output}")
