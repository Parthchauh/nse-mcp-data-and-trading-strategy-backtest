"""Reproduce the five-year current-roster research-variant portfolio study."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine import BacktestConfig, run_backtest
from run_research import normalize_features
from strategies_001_060 import generate_signals as first
from strategies_061_120 import generate_signals as second, PERMANENT_BLOCKERS
from strategies_001_060 import PERMANENT_BLOCKERS as FIRST_BLOCKERS

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
AUDIT = DATA / "full_coverage"
OUT = ROOT.parent / "variant_study"
COSTS = {"base": (15, 10), "stress": (30, 20)}
IDS = [f"{i:03d}" for i in range(1, 121)]


def load_inputs():
    roster = pd.read_csv(DATA / "nifty500_constituents.csv")
    calendar = pd.DatetimeIndex(pd.read_csv(DATA / "official_index_sessions.csv").date)
    benchmark = pd.read_csv(DATA / "nifty500_official_benchmark.csv", parse_dates=["date"])
    assert len(roster) == roster.Symbol.nunique() == 500
    assert len(calendar) == calendar.nunique() == 1241
    assert benchmark.date.is_unique and set(benchmark.date) == set(calendar)
    bars = pd.read_csv(AUDIT / "Nifty500_Archive_Rows_With_Identity_Status.csv.gz", parse_dates=["date"])
    bars = bars.query("identity_status == 'CURRENT_TICKER_AND_ISIN_AGREE' and series == 'EQ'").rename(
        columns={"source_symbol": "instrument"})
    status = pd.read_csv(AUDIT / "Corporate_Action_Status.csv").set_index("instrument").status
    actions = pd.read_csv(AUDIT / "Actions_Parsed_Review_Required.csv", parse_dates=["date"])
    approved = set(status[status.eq("PARSED")].index)
    duplicate_actions = set(actions.loc[actions.duplicated(["instrument", "date"], False), "instrument"])
    approved -= duplicate_actions
    coverage = []
    kept = []
    for name in roster.Symbol:
        stock = bars[bars.instrument.eq(name)].sort_values("date")
        reason = ""
        if name not in approved:
            reason = "Corporate action review or duplicate action outstanding"
        elif stock.empty:
            reason = "No EQ history matching current symbol and ISIN"
        elif stock.date.duplicated().any():
            reason = "Duplicate EQ date"
        elif not (stock.low.gt(0) & stock.low.le(stock[["open", "close"]].min(axis=1)) &
                  stock.high.ge(stock[["open", "close"]].max(axis=1)) & stock.volume.gt(0) &
                  stock.turnover.gt(0)).all():
            reason = "Invalid price or volume observations"
        elif not stock.date.iloc[-1] == calendar[-1] or len(calendar[calendar >= stock.date.iloc[0]]) != len(stock):
            reason = "Internal or terminal EQ gap; identity or tradability review needed"
        if not reason:
            kept.append(stock)
        coverage.append(dict(instrument=name, archived_eq_rows=len(stock), first=stock.date.min(), last=stock.date.max(),
                             status="included" if not reason else "excluded", reason=reason))
    inventory = pd.DataFrame(coverage)
    prices = pd.concat(kept, ignore_index=True)
    columns = ["instrument", "date", "open", "high", "low", "close", "volume", "turnover"]
    return prices[columns], actions[actions.instrument.isin(prices.instrument.unique())], calendar, benchmark, inventory


def delivery_rows(prices):
    files = sorted((DATA / "delivery_daily").glob("*.csv.gz"))
    rows = pd.concat((pd.read_csv(p) for p in files), ignore_index=True)
    rows = rows[rows.series.eq("EQ")].rename(columns={"source_symbol": "instrument"})
    rows["date"] = pd.to_datetime(rows.date)
    keys = ["instrument", "date"]
    rows = rows[~rows.duplicated(keys, False)]
    fields = ["delivery_quantity", "delivery_percentage"]
    for field in fields + ["close", "volume"]:
        rows[field] = pd.to_numeric(rows[field], errors="coerce")
    joined = prices.merge(rows[keys + fields + ["close", "volume"]], on=keys, how="left", suffixes=("", "_delivery"))
    valid = (joined.close.eq(joined.close_delivery) & joined.volume.eq(joined.volume_delivery) &
             joined.delivery_quantity.between(0, joined.volume) & joined.delivery_percentage.between(0, 100) &
             (joined.delivery_quantity / joined.volume * 100 - joined.delivery_percentage).abs().le(.011))
    joined.loc[~valid, fields] = np.nan
    return joined[keys + fields]


def make_plans(prices, actions, benchmark, inventory):
    enriched = prices.merge(delivery_rows(prices), on=["instrument", "date"], validate="one_to_one")
    features = pd.concat([normalize_features(s, actions) for _, s in enriched.groupby("instrument")], ignore_index=True)
    features["momentum60"] = features.groupby("instrument").close.pct_change(60, fill_method=None)
    features["rs_rank"] = features.groupby("date").momentum60.rank(pct=True)
    plans = {sid: [] for sid in IDS}
    coverage = []
    supported = set()
    for name, stock in features.groupby("instrument"):
        stock = stock.reset_index(drop=True)
        standard = first(stock, benchmark) | second(stock, benchmark)
        trigger = stock.high * 1.001
        atr = pd.concat([stock.high-stock.low, (stock.high-stock.close.shift()).abs(),
                         (stock.low-stock.close.shift()).abs()], axis=1).max(axis=1).rolling(20).mean()
        stop = pd.concat([stock.low*.999, trigger-1.5*atr], axis=1).max(axis=1)
        base = (stock.index >= 260) & stock.turnover.shift().rolling(20).median().ge(1e8) & stop.gt(0) & stop.lt(trigger)
        delivery_ready = stock[["delivery_quantity", "delivery_percentage"]].notna().all(axis=1).rolling(21).sum().eq(21)
        for sid, mask in standard.items():
            if mask is None:
                continue
            supported.add(sid)
            eligible = base & delivery_ready if sid in {"023", "024"} else base
            chosen = mask & eligible
            coverage.append((sid, name, int(eligible.sum()), int(chosen.sum())))
            if chosen.any():
                plans[sid].append(pd.DataFrame(dict(instrument=name, date=stock.date[chosen], entry_type="buy_stop",
                    trigger=(trigger*stock.action_factor)[chosen], stop=(stop*stock.action_factor)[chosen],
                    rank=stock.momentum60[chosen].fillna(0), strategy_id=sid, valid_for=3,
                    max_holding_sessions=20, target_r=2.0)))
    frame = pd.DataFrame(coverage, columns=["strategy_id", "instrument", "eligible_sessions", "signals"])
    full = pd.MultiIndex.from_product([IDS, inventory.instrument], names=["strategy_id", "instrument"]).to_frame(index=False)
    full.merge(frame, how="left").merge(inventory[["instrument", "status", "reason"]], on="instrument").to_csv(
        OUT / "coverage.csv.gz", index=False)
    return {sid: pd.concat(plans[sid], ignore_index=True) if plans[sid] else pd.DataFrame(columns=["instrument", "date", "stop"])
            for sid in supported}


def init_worker(prices, actions, calendar):
    global BARS, ACTIONS, CALENDAR
    BARS, ACTIONS, CALENDAR = prices, actions, calendar


def simulate(task):
    sid, case, orders = task
    fee, slip = COSTS[case]
    cfg = BacktestConfig(risk_fraction=.0025, fee_bps_per_side=fee, slippage_bps_per_side=slip,
                         fractional_action_policy="cash_in_lieu_at_open")
    selected = set(orders.instrument)
    # Include a calendar carrier with a full history to retain all cash-only dates.
    bars = BARS[BARS.instrument.isin(selected | {BARS.instrument.iloc[0]})]
    bars = pd.concat([bars, BARS[BARS.date.isin(CALENDAR[[0, -1]])]]).drop_duplicates(["instrument", "date"])
    result = run_backtest(bars, orders, cfg, sessions=CALENDAR, actions=ACTIONS[ACTIONS.instrument.isin(selected)])
    curve = result.equity
    trades = result.trades
    assert len(curve) == len(CALENDAR)
    assert np.allclose(curve.equity, curve.cash + curve.market_value + curve.dividend_receivables)
    r = trades.r_net if len(trades) else pd.Series(dtype=float)
    if len(trades):
        assert np.allclose(r, trades.pnl_net / trades.risk_cash_at_entry)
    wins, losses = r[r.gt(0)], r[r.lt(0)]
    curve["drawdown_pct"] = (1-curve.equity / curve.equity.cummax().clip(lower=cfg.initial_cash))*100
    exposure = curve.market_value / curve.equity
    years = (CALENDAR[-1]-CALENDAR[0]).days/365.25
    folder = OUT / case / sid
    folder.mkdir(parents=True, exist_ok=True)
    for name, table in [("equity", curve), ("trades", trades), ("orders", result.orders),
                        ("open_positions", result.open_positions)]:
        table.to_csv(folder / f"{name}.csv.gz", index=False)
    summary = dict(strategy_id=sid, case=case, status="simulated", signals=len(orders),
        closed_trades=len(trades), stocks_traded=result.orders.loc[result.orders.status.eq("filled"), "instrument"].nunique()
        if len(result.orders) else 0, wins=len(wins), losses=len(losses),
        max_drawdown_pct=curve.drawdown_pct.max(), net_expectancy_r=r.mean(),
        reward_to_risk=wins.mean()/-losses.mean() if len(wins) and len(losses) else np.nan,
        cagr_pct=((curve.equity.iloc[-1]/cfg.initial_cash)**(1/years)-1)*100,
        avg_exposure_pct=exposure.mean()*100, final_equity=curve.equity.iloc[-1],
        ambiguity_count=result.summary["ambiguous_closed_trades"], stale_sessions=result.summary["stale_valuation_sessions"])
    (folder / "summary.json").write_text(json.dumps({k: None if pd.isna(v) else v for k,v in summary.items()}, indent=2, default=str))
    print(case, sid, len(trades), flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    bars, actions, calendar, benchmark, inventory = load_inputs()
    inventory.to_csv(OUT / "universe.csv", index=False)
    plans = make_plans(bars, actions, benchmark, inventory)
    print(f"Included {bars.instrument.nunique()} securities and generated {len(plans)} variants", flush=True)
    config = asdict(BacktestConfig(risk_fraction=.0025, fractional_action_policy="cash_in_lieu_at_open"))
    code = [Path(__file__), ROOT / "run_research.py", ROOT / "engine.py", *ROOT.glob("strategies_*.py")]
    inputs = [DATA / "nifty500_constituents.csv", DATA / "official_index_sessions.csv",
              DATA / "nifty500_official_benchmark.csv", ROOT / "strategy_registry.json",
              *AUDIT.glob("*.csv*"), *sorted((DATA / "delivery_daily").glob("*.csv.gz"))]
    (OUT / "run_config.json").write_text(json.dumps(dict(config=config, costs_bps_per_side=COSTS,
        price_rows=len(bars), dates=[str(calendar[0].date()), str(calendar[-1].date())],
        included_stocks=bars.instrument.nunique(), supported=sorted(plans), pandas=pd.__version__,
        inputs_and_code_sha256={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in code+inputs}),
        indent=2))
    tasks = [(sid, case, plans[sid]) for sid in sorted(plans) for case in COSTS]
    with ProcessPoolExecutor(args.workers, initializer=init_worker, initargs=(bars, actions, calendar)) as executor:
        rows = list(executor.map(simulate, tasks))
    score = pd.DataFrame(rows)
    reg = pd.DataFrame(json.loads((ROOT / "strategy_registry.json").read_text(encoding="utf-8"))["strategies"])
    score = score.merge(reg[["strategy_id", "name"]], on="strategy_id")
    score.to_csv(OUT / "portfolio_metrics.csv", index=False)
    build_rank(score, reg, plans)


def build_rank(score, reg, plans):
    ranks = []
    for case, group in score.groupby("case"):
        qualified = group.dropna(subset=["reward_to_risk", "net_expectancy_r"]).copy()
        fields = ["max_drawdown_pct", "net_expectancy_r", "reward_to_risk"]
        for field, ascending in zip(fields, [True, False, False]):
            qualified[field + "_rank"] = qualified[field].rank(method="min", ascending=ascending)
        rank_columns = [field + "_rank" for field in fields]
        duplicate = qualified.strategy_id.eq("024") if "023" in qualified.strategy_id.values else pd.Series(False, index=qualified.index)
        canonical = qualified[~duplicate].copy()
        for field, ascending in zip(fields, [True, False, False]):
            canonical[field + "_rank"] = canonical[field].rank(method="min", ascending=ascending)
        canonical["average_rank"] = canonical[rank_columns].mean(axis=1)
        canonical["balanced_rank"] = canonical.average_rank.rank(method="min")
        ranks.append(canonical.sort_values(["average_rank", "strategy_id"]))
    pd.concat(ranks).to_csv(OUT / "rankings.csv", index=False)
    reasons = FIRST_BLOCKERS | PERMANENT_BLOCKERS
    reasons["117"] = "Matched benchmarks are archived; no executable variant signal is implemented"
    reg = reg[["strategy_id", "name"]].copy()
    reg["status"] = reg.strategy_id.map(lambda sid: "simulated" if sid in plans else "blocked")
    reg["reason"] = reg.strategy_id.map(lambda sid: "" if sid in plans else reasons.get(sid, "Required data or variant logic unavailable"))
    reg["equivalent_strategy"] = reg.strategy_id.map({"024": "023"})
    reg.merge(score[score.case.eq("base")].drop(columns=["case", "status", "name"]), how="left").to_csv(
        OUT / "strategy_status.csv", index=False)


if __name__ == "__main__":
    main()

