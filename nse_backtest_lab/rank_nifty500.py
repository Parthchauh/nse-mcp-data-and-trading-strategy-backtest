"""Rank comparable full-current-universe holdout runs by net return and risk."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


def read_run(folder: Path):
    manifest = json.loads((folder / "run_manifest.json").read_text())
    coverage = pd.read_csv(folder / "input_coverage.csv")
    if (manifest["arguments"]["universe_mode"] != "current_snapshot"
            or coverage.instrument.nunique() != 500 or len(coverage) != 500
            or not coverage.missing_internal_sessions.eq(0).all()):
        raise ValueError(f"{folder}: requires a full, validated 500-constituent snapshot run")
    summary = pd.read_csv(folder / "strategy_results.csv", dtype={"strategy_id": str})
    if len(summary) != 120 or summary.strategy_id.nunique() != 120:
        raise ValueError(f"{folder}: missing strategy registry entries")
    return manifest, coverage, summary.set_index("strategy_id")


def verify_match(base, stress, base_coverage, stress_coverage):
    for key in ("start", "end"):
        if base["arguments"][key] != stress["arguments"][key]:
            raise ValueError("Base and stress run windows differ")
    if not base_coverage.equals(stress_coverage):
        raise ValueError("Base and stress universe coverage differs")
    sha_base = {Path(key).name: value for key, value in base["input_sha256"].items()}
    sha_stress = {Path(key).name: value for key, value in stress["input_sha256"].items()}
    if sha_base != sha_stress or base["code_sha256"] != stress["code_sha256"]:
        raise ValueError("Base and stress runs need the same input data and code")
    config_base = dict(base["configuration"])
    config_stress = dict(stress["configuration"])
    columns = ("fee_bps_per_side", "slippage_bps_per_side")
    costs_base = [config_base.pop(k) for k in columns]
    costs_stress = [config_stress.pop(k) for k in columns]
    if (config_base != config_stress or any(b > s for b, s in zip(costs_base, costs_stress))
            or sum(costs_stress) <= sum(costs_base)):
        raise ValueError("Stress test must increase execution costs only")


def trade_statistics(folder, strategy_id, closed_trades):
    if not int(closed_trades):
        return None, None, None, 0, 0
    trades = pd.read_csv(folder / strategy_id / "trades.csv")
    r = trades["r_net"].astype(float)
    if len(r) != int(closed_trades) or not np.isfinite(r).all():
        raise ValueError(f"{folder}: inconsistent trade log for {strategy_id}")
    wins, losses = r[r.gt(0)], r[r.lt(0)]
    win_r = float(wins.mean()) if len(wins) else None
    loss_r = float(-losses.mean()) if len(losses) else None
    payoff = win_r / loss_r if win_r is not None and loss_r else None
    return win_r, loss_r, payoff, len(wins), len(losses)


def pareto_front(frame):
    """A strategy dominates only when it matches or improves every objective."""
    if frame.empty:
        return frame
    objectives = np.column_stack([
        -frame.drawdown_pct.to_numpy(), frame.expectancy_r.to_numpy(),
        frame.realized_rr.to_numpy(), frame.cagr_pct.to_numpy(),
    ])
    front = [
        not ((objectives >= candidate).all(axis=1) & (objectives > candidate).any(axis=1)).any()
        for candidate in objectives
    ]
    return frame.loc[front]


def run(args):
    base, base_coverage, regular = read_run(args.base)
    stress, stress_coverage, expensive = read_run(args.stress)
    verify_match(base, stress, base_coverage, stress_coverage)
    if set(regular.index) != set(expensive.index):
        raise ValueError("Different strategy registries")
    records = []
    for sid, row in regular.iterrows():
        alternative = expensive.loc[sid]
        record = {"strategy_id": sid, "name": row["name"], "status": row.status}
        if row.status != "RESEARCH_VARIANT_SIMULATED" or alternative.status != row.status:
            records.append(record | {"shortlist_reason": "Needs usable base and stress runs"})
            continue
        if row.study_start != alternative.study_start or row.study_end != alternative.study_end:
            raise ValueError(f"Mismatched result windows for {sid}")
        win_r, loss_r, payoff, wins, losses = trade_statistics(args.base, sid, row.closed_trades)
        dd = abs(float(row.max_drawdown_pct))
        criteria = {
            "drawdown above cap": dd > args.max_drawdown_pct,
            "stress drawdown above cap": abs(alternative.max_drawdown_pct) > args.max_drawdown_pct,
            "insufficient closed trades": row.closed_trades < args.min_trades,
            "insufficient wins or losses for payoff estimate": min(wins, losses) < args.min_directional_trades,
            "baseline expectancy missing or nonpositive": not row.mean_net_r > 0,
            "stress expectancy missing or nonpositive": not alternative.mean_net_r > 0,
            "stress CAGR missing or nonpositive": not alternative.cagr_pct > 0,
            "baseline CAGR missing or nonpositive": not row.cagr_pct > 0,
        }
        reasons = [key for key, failed in criteria.items() if failed]
        records.append(record | {
            "start": row.study_start, "end": row.study_end,
            "closed_trades": int(row.closed_trades), "drawdown_pct": dd,
            "return_pct": row.return_pct, "cagr_pct": row.cagr_pct,
            "calmar": row.cagr_pct / dd if dd > 0 else None,
            "profit_factor": row.profit_factor, "win_rate_pct": row.win_rate_pct,
            "expectancy_r": row.mean_net_r, "avg_win_r": win_r, "avg_loss_r": loss_r,
            "realized_rr": payoff, "stress_drawdown_pct": abs(alternative.max_drawdown_pct),
            "stress_expectancy_r": alternative.mean_net_r, "stress_cagr_pct": alternative.cagr_pct,
            "shortlist_reason": " | ".join(reasons) if reasons else "PASS",
        })
    result = pd.DataFrame(records)
    shortlisted = result.loc[result.shortlist_reason.eq("PASS")]
    # The source cards for 023 and 024 are exact duplicates.
    if "023" in set(shortlisted.strategy_id):
        shortlisted = shortlisted.loc[shortlisted.strategy_id.ne("024")]
    shortlist = pareto_front(shortlisted)
    if not shortlist.empty:
        shortlist = shortlist.sort_values(["drawdown_pct", "expectancy_r", "realized_rr", "cagr_pct"],
                                          ascending=[True, False, False, False])
    args.output.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.output / "Nifty500_Strategy_Scorecard.csv", index=False)
    shortlist.to_csv(args.output / "Nifty500_Low_Drawdown_Shortlist.csv", index=False)
    print(f"{len(shortlist)} strategies on the Pareto shortlist from {len(result)} registry entries.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("base", "stress", "output"):
        parser.add_argument(f"--{field}", required=True, type=Path)
    parser.add_argument("--max-drawdown-pct", type=float, default=10)
    parser.add_argument("--min-trades", type=int, default=100)
    parser.add_argument("--min-directional-trades", type=int, default=10)
    options = parser.parse_args()
    if (not 0 < options.max_drawdown_pct <= 100 or options.min_trades < 1
            or options.min_directional_trades < 1):
        parser.error("Thresholds must be positive and drawdown cannot exceed 100 percent")
    run(options)
