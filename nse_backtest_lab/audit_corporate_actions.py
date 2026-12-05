"""Audit NSE MCP corporate actions and surface unresolved portfolio events."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re

import pandas as pd

CASH_TEXT = re.compile(
    r"(?:\b(?:rs|re)\.?|₹)\s*[-:]?\s*(\d+(?:\.\d+)?)\s*(?:/[-–])?\s*per\s+(?:equity\s+)?sh",
    re.IGNORECASE,
)
CALENDAR_ONLY = {
    "annual general meeting", "agm", "extraordinary general meeting", "egm",
    "extra ordinary general meeting", "extra-ordinary general meeting",
    "buyback", "buy back",
}


def read_events(instrument, payload, sessions):
    if payload.get("error") or payload.get("warning"):
        return [], ["Provider error or warning"]
    actions = payload.get("actions")
    if not isinstance(actions, list) or payload.get("count") != len(actions):
        return [], ["Action response count/schema mismatch"]
    rows, review = [], []
    seen = set()
    for item in actions:
        kind = item.get("actionType")
        day = item.get("exDate", "")
        purpose = str(item.get("purpose", "")).strip()
        label = f"{day} {kind} {purpose}"
        key = (day, kind, purpose.casefold())
        if key in seen:
            review.append(f"Duplicate action: {label}")
            continue
        seen.add(key)
        if kind == "OTHER" and purpose.casefold() in CALENDAR_ONLY:
            continue
        if day not in sessions:
            review.append(f"Action date needs reconciliation: {label}")
            continue
        try:
            factor = float(item.get("adjustmentFactor"))
        except (TypeError, ValueError):
            factor = float("nan")
        payout = 0.0
        if kind == "DIVIDEND":
            amounts = CASH_TEXT.findall(purpose)
            if not amounts or factor != 1 or re.search(r"rights|demerger|merger|split|bonus", purpose, flags=re.I):
                review.append(f"Dividend terms need review: {label}")
                continue
            payout = sum(float(amount) for amount in amounts)
        elif kind in {"SPLIT", "BONUS"}:
            if not math.isfinite(factor) or not 0 < factor < 1:
                review.append(f"Invalid adjustment factor: {label}")
                continue
        else:
            review.append(f"Unsupported event: {label}")
            continue
        rows.append({"instrument": instrument, "date": day, "price_factor": factor,
                     "dividend_per_share": payout, "pay_date": item.get("payDate", ""),
                     "action_type": kind})
    consolidated = []
    by_date = {}
    for row in rows:
        by_date.setdefault(row["date"], []).append(row)
    for day, events in by_date.items():
        if len(events) == 1:
            consolidated.append(events[0])
        elif all(e["action_type"] in {"SPLIT", "BONUS"} for e in events) and len({e["action_type"] for e in events}) == len(events):
            consolidated.append(events[0] | {"price_factor": math.prod(e["price_factor"] for e in events)})
        else:
            review.append(f"Multiple same-day actions need cash basis/payment review: {day}")
    return consolidated, review


def main(args):
    roster = pd.read_csv(args.roster, dtype=str)
    sessions = set(pd.read_csv(args.sessions, dtype=str).date)
    args.output.mkdir(parents=True, exist_ok=True)
    issues, actions, status = [], [], []
    for sym in roster.Symbol:
        path = args.actions / f"{sym}.json"
        if not path.is_file():
            status.append({"instrument": sym, "status": "REQUEST_PENDING"})
            continue
        payload = json.loads(path.read_text())
        rows, problems = read_events(sym, payload, sessions)
        actions.extend(rows)
        issues.extend({"instrument": sym, "issue": issue} for issue in problems)
        status.append({"instrument": sym, "status": "REVIEW_REQUIRED" if problems else "PARSED",
                       "parsed_action_rows": len(rows)})
    pd.DataFrame(status).to_csv(args.output / "Corporate_Action_Status.csv", index=False)
    pd.DataFrame(issues, columns=["instrument", "issue"]).to_csv(
        args.output / "Corporate_Action_Review.csv", index=False)
    pd.DataFrame(actions, columns=["instrument", "date", "price_factor", "dividend_per_share",
                                   "pay_date", "action_type"]).to_csv(
        args.output / "Actions_Parsed_Review_Required.csv", index=False)
    print(pd.DataFrame(status).status.value_counts().to_dict(), f"{len(actions)} parsed events")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("roster", "sessions", "actions", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    main(parser.parse_args())
