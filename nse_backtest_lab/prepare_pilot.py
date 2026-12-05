"""Prepare a real-data pipeline pilot from current constituents with complete EQ rows."""
import json
import re
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent / "data"
OUT = DATA / "pilot"
OUT.mkdir(exist_ok=True)
roster = pd.read_csv(DATA / "nifty500_constituents.csv")
sessions = pd.read_csv(DATA / "reference_calendar.csv", usecols=["date"])
audit = json.loads((DATA / "data_quality_audit.json").read_text())["symbols"]
frames, actions, included = [], [], []
for symbol, quality in sorted(audit.items()):
    if symbol not in set(roster.Symbol) or quality["errors"] or quality["actions_error"]:
        continue
    if quality["eq_normal_market_rows"] != len(sessions) or quality["raw_rows"] != len(sessions):
        continue
    bars = pd.read_csv(DATA / "symbols" / f"{symbol}_raw.csv.gz")
    if bars.date.tolist() != sessions.date.tolist() or not bars.series.eq("EQ").all():
        continue
    records = json.loads((DATA / "symbols" / f"{symbol}_actions.json").read_text())
    if records.get("warning") or records.get("count") != len(records.get("actions", [])):
        continue
    parsed = []
    for event in records["actions"]:
        kind = event["actionType"]
        if kind not in {"DIVIDEND", "SPLIT", "BONUS"} or event["exDate"] not in set(sessions.date):
            break
        amounts = re.findall(r"\b(?:rs\.?|re\.?)\s*([0-9]+(?:\.[0-9]+)?)", event["purpose"], re.IGNORECASE)
        if kind == "DIVIDEND" and not amounts:
            break
        parsed.append({"instrument": symbol, "date": event["exDate"], "action_type": kind,
                       "price_factor": event["adjustmentFactor"],
                       "dividend_per_share": sum(map(float, amounts)) if kind == "DIVIDEND" else 0})
    else:
        frames.append(bars.rename(columns={"symbol": "instrument", "totalTradedValue": "turnover"}))
        actions.extend(parsed)
        included.append(symbol)
assert len(included) >= 3
columns = ["instrument", "date", "series", "open", "high", "low", "close", "volume", "turnover"]
pd.concat(frames)[columns].to_csv(OUT / "prices.csv.gz", index=False)
events = pd.DataFrame(actions)
grouped = events.groupby(["instrument", "date"], as_index=False).agg(
    price_factor=("price_factor", "prod"),
    dividend_per_share=("dividend_per_share", "sum"),
    action_type=("action_type", "first"),
)
grouped.to_csv(OUT / "actions.csv", index=False)
roster[roster.Symbol.isin(included)].to_csv(OUT / "universe.csv", index=False)
sessions.to_csv(OUT / "sessions.csv", index=False)
print("Current constituents with complete archived probe data:", ", ".join(included))
print("Observed sessions:", len(sessions), "equity bars:", len(sessions) * len(included))
