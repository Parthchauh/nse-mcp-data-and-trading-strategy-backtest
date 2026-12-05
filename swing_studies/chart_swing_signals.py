"""Chart recorded swing orders and fills for any simulated strategy and NSE symbol."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("strategy", type=lambda value: value.zfill(3))
    parser.add_argument("symbol", type=str.upper)
    parser.add_argument("--case", choices=["base", "stress"], default="base")
    parser.add_argument("--start", default="2021-12-06")
    parser.add_argument("--end", default="2026-12-04")
    parser.add_argument("--output", type=Path, default=Path("swing_signals.png"))
    args = parser.parse_args()
    study = args.repo / "variant_study"
    status = pd.read_csv(study / "strategy_status.csv", dtype={"strategy_id": str}).set_index("strategy_id")
    if args.strategy not in status.index:
        parser.error("Unknown strategy ID")
    strategy = status.loc[args.strategy]
    if strategy.status != "simulated":
        parser.error(f"{args.strategy} blocked. {strategy.reason}")
    stocks = pd.read_csv(study / "universe.csv").set_index("instrument")
    if args.symbol not in stocks.index or stocks.loc[args.symbol, "status"] != "included":
        parser.error("Symbol did not enter the portfolio simulation. See universe.csv.")
    source = args.repo / "nse_backtest_lab/data/full_coverage/Nifty500_Archive_Rows_With_Identity_Status.csv.gz"
    prices = pd.read_csv(source, usecols=["source_symbol", "series", "identity_status", "date", "close"], parse_dates=["date"])
    prices = prices.loc[prices.source_symbol.eq(args.symbol) & prices.series.eq("EQ") &
                        prices.identity_status.eq("CURRENT_TICKER_AND_ISIN_AGREE") &
                        prices.date.between(args.start, args.end)].sort_values("date")
    if prices.empty:
        parser.error("No matching price bars for the requested period")
    log = study / args.case / args.strategy / "orders.csv.gz"
    try:
        orders = pd.read_csv(log, parse_dates=["date"])
        orders = orders[orders.instrument.eq(args.symbol) & orders.date.between(args.start, args.end)]
    except pd.errors.EmptyDataError:
        orders = pd.DataFrame(columns=["date", "status", "price"])
    fig, ax = plt.subplots(figsize=(13, 6), layout="constrained")
    ax.plot(prices.date, prices.close, color="#475569", lw=1, label="Raw NSE close")
    for state, marker, color, label in [
        ("accepted", "o", "#b45309", "Accepted setup"), ("filled", "^", "#047857", "Buy fill"),
        ("exit", "v", "#b91c1c", "Sell fill")]:
        events = orders[orders.status.eq(state)]
        if events.empty:
            continue
        values = events.date.map(prices.set_index("date").close) if state == "accepted" else events.price
        ax.scatter(events.date, values, marker=marker, color=color, s=45, zorder=3, label=label)
    ax.set_title(f"{args.symbol}  /  {args.strategy} {strategy['name']}  /  {args.case} costs", loc="left")
    ax.set_ylabel("Price (INR)")
    ax.grid(axis="y", alpha=.2)
    ax.legend(frameon=False)
    fig.savefig(args.output, dpi=140)


if __name__ == "__main__":
    main()
