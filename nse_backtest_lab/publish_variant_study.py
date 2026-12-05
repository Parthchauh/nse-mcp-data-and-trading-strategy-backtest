"""Publish the archived variant results as a navigable repository README."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "variant_study"


def read(name):
    return pd.read_csv(STUDY / name, dtype={"strategy_id": str})


def read_csv(path):
    try:
        return pd.read_csv(path)
    except pd.errors.EmptyDataError:
        return pd.DataFrame()


def main():
    score = read("portfolio_metrics.csv")
    statuses = read("strategy_status.csv")
    ranks = read("rankings.csv")
    universe = read("universe.csv")
    base = ranks[ranks.case.eq("base")]
    stress = ranks[ranks.case.eq("stress")]
    assert len(statuses) == statuses.strategy_id.nunique() == 120
    assert len(read("coverage.csv.gz")) == 60000
    assert len(score) == 2 * statuses.status.eq("simulated").sum()
    for case in ("base", "stress"):
        a = read_csv(STUDY / case / "023" / "equity.csv.gz")
        b = read_csv(STUDY / case / "024" / "equity.csv.gz")
        pd.testing.assert_frame_equal(a, b)
    for row in score.itertuples():
        folder = STUDY / row.case / row.strategy_id
        equity = read_csv(folder / "equity.csv.gz")
        trades = read_csv(folder / "trades.csv.gz")
        positions = read_csv(folder / "open_positions.csv.gz")
        net = trades.pnl_net.sum() if len(trades) else 0
        if len(positions):
            net += equity.market_value.iloc[-1] + (
                -positions.entry_price*positions.qty - positions.entry_fee +
                positions.dividend_accrual + positions.action_realized_pnl).sum()
        assert np.isclose(equity.equity.iloc[-1], 1_000_000+net)
        dd = (1-equity.equity/equity.equity.cummax().clip(lower=1e6)).max()*100
        assert np.isclose(row.max_drawdown_pct, dd)
        if len(trades):
            assert np.isclose(row.net_expectancy_r, (trades.pnl_net/trades.risk_cash_at_entry).mean())
    stress_map = score[score.case.eq("stress")].set_index("strategy_id")
    leaders = base.head(10)
    sample_screen = base[base.closed_trades.ge(100) & base.wins.ge(10) & base.losses.ge(10)].copy()
    stress_sample = stress_map.closed_trades.ge(100) & stress_map.wins.ge(10) & stress_map.losses.ge(10)
    sample_screen = sample_screen[sample_screen.strategy_id.map(stress_sample)]
    positive = sample_screen[sample_screen.net_expectancy_r.gt(0) & sample_screen.cagr_pct.gt(0) &
                             sample_screen.strategy_id.map(stress_map.net_expectancy_r.gt(0) &
                                                           stress_map.cagr_pct.gt(0))]
    fig, axes = plt.subplots(2, 1, figsize=(12, 7), sharex=True, layout="constrained")
    fig.patch.set_facecolor("#f4f7fb")
    palette = ["#075985", "#a21caf", "#047857"]
    for color, row in zip(palette, leaders.itertuples()):
        curve = pd.read_csv(STUDY / "base" / row.strategy_id / "equity.csv.gz", parse_dates=["date"])
        label = f"{row.strategy_id} {row.name}"
        axes[0].plot(curve.date, curve.equity/10000, label=label, color=color, lw=1.7)
        axes[1].plot(curve.date, -curve.drawdown_pct, color=color, lw=1.45)
    axes[0].set_title("The three highest combined ranks · base costs", loc="left", fontweight="bold")
    axes[0].set_ylabel("Equity (INR lakh)")
    axes[1].set_ylabel("Drawdown (%)")
    axes[0].legend(loc="upper left", frameon=False, fontsize=9)
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", alpha=.2)
    fig.savefig(STUDY / "leaders.png", dpi=140)
    plt.close(fig)
    summary = [
        "# Nifty 500 swing research",
        "",
        "**Five years of NSE cash-equity data · 6 Dec 2021 to 4 Dec 2026**",
        "",
        "| Snapshot securities | Admitted to simulation | Variants simulated | Variants blocked | Cost cases |",
        "| ---: | ---: | ---: | ---: | ---: |",
        f"| 500 | {universe.status.eq('included').sum()} | {statuses.status.eq('simulated').sum()} | {statuses.status.eq('blocked').sum()} | 2 |",
        "",
        "[Rankings](variant_study/rankings.csv) · [All 120 strategies](variant_study/strategy_status.csv) · [Portfolio metrics](variant_study/portfolio_metrics.csv) · [Universe audit](variant_study/universe.csv) · [Run configuration](variant_study/run_config.json)",
        "",
        "> **Scope.** The 500 names come from a current snapshot applied backward. The portfolio uses 432 names with admissible data. Corporate-action review excluded 42 names and unresolved EQ gaps excluded 26. This universe has survivorship and availability bias.",
        "",
        "## Portfolio leaderboard",
        "",
        "The combined ranking equally weights lower maximum drawdown, higher mean net R, and higher realized reward-to-risk. Each cost case is ranked independently. Reward-to-risk divides mean winning net R by the absolute mean losing net R. A rank requires at least one winner and one loser in that cost case. IDs 023 and 024 are simulated and counted once in the ranking.",
        "",
        "| Base rank | Strategy | Trades base / stress | Max drawdown base / stress | Net expectancy base / stress | Reward-to-risk base / stress | Base CAGR | Base exposure |",
        "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in leaders.itertuples():
        s = stress_map.loc[row.strategy_id]
        summary.append(f"| {row.balanced_rank:.0f} | {row.strategy_id} {row.name} | {row.closed_trades:,} / {s.closed_trades:,} | "
                       f"{row.max_drawdown_pct:.2f}% / {s.max_drawdown_pct:.2f}% | "
                       f"{row.net_expectancy_r:+.3f}R / {s.net_expectancy_r:+.3f}R | "
                       f"{row.reward_to_risk:.2f} / {s.reward_to_risk:.2f} | {row.cagr_pct:.2f}% | {row.avg_exposure_pct:.2f}% |")
    leaders_text = []
    for case, ranked in [("Base", base), ("Stress", stress)]:
        leaders_text.append(f"- **{case} costs.** " + ", ".join(
            f"{label} {ranked.sort_values(field, ascending=ascending).iloc[0].strategy_id}"
            for label, field, ascending in [("lowest drawdown", "max_drawdown_pct", True),
            ("highest expectancy", "net_expectancy_r", False), ("highest reward-to-risk", "reward_to_risk", False)]) + ".")
    summary += ["", *leaders_text, "",
                f"**Cost and sample check.** {len(sample_screen)} unique variants had at least 100 closed trades, "
                f"10 winners and 10 losers under both cost assumptions. {len(positive)} of those had positive "
                "expectancy and positive CAGR in both runs.", ""]
    for row in positive.itertuples():
        s = stress_map.loc[row.strategy_id]
        summary.append(f"- **{row.strategy_id} {row.name}.** Stress case closed {s.closed_trades} trades "
                       f"with {s.cagr_pct:+.2f}% CAGR, {s.net_expectancy_r:+.3f}R per trade and "
                       f"{s.max_drawdown_pct:.2f}% maximum drawdown.")
    summary += ["",
                "![Base-case equity and drawdown for the top three variants](variant_study/leaders.png)",
                "", "## Blocked variants", ""]
    for reason, group in statuses[statuses.status.eq("blocked")].groupby("reason"):
        summary.append(f"- **{', '.join(group.strategy_id)}** · {reason}")
    summary += ["", "## What the simulation measures", "",
        "- Each strategy starts with INR 10 lakh of shared cash. It risks 0.25% of prior marked equity per entry and uses the engine's position, liquidity, cash and risk limits.",
        "- Base costs are 15 bps fees plus 10 bps slippage per side. Stress costs are 30 plus 20 bps per side. These are research assumptions.",
        "- The common variant execution uses a next-session-or-later buy stop above signal-day high, at most three sessions to fill, a 2R target, and a 20-session holding rule. The first 260 observed bars provide warm-up only.",
        "- The coverage table counts sessions passing the common eligibility gate. Each variant then applies its own indicator history and signal requirements. The stock record can begin after an identity change or IPO.",
        "- Raw prices drive fills. Split and bonus factors normalize features and adjust positions. Declared numeric dividends with unavailable payment dates remain receivables. Daily OHLC fills use stop-first precedence, with uncertain fills tagged. Historical price-band, suspension and order-book data are incomplete.",
        "- Drawdown uses marked daily equity. Ending positions are marked to market. Expectancy uses closed trades and their planned initial monetary risk. This is an in-sample historical comparison of existing numerical variants.",
        "- The rankings include thin samples. Check the closed-trade count, cost sensitivity, and exposure before interpreting a high rank as evidence of an edge.",
        "", "## Reproduce", "", "```powershell", "cd nse_backtest_lab",
        "python -m pip install -r requirements.txt matplotlib", "python -m unittest discover -q",
        "python run_variant_study.py --workers 4", "python publish_variant_study.py", "```", "",
        "| Path | Contents |", "| --- | --- |",
        "| [nse_backtest_lab/](nse_backtest_lab/) | Strategy code, portfolio engine, tests and NSE archives |",
        "| [variant_study/](variant_study/) | Run manifests, rankings, coverage, equity curves, trades and order logs |",
        "| [results/](results/) | Earlier source-card audit and delivery setup checks |",
        "| [source/](source/) | Original workspace archive and research inputs |", ""]
    (ROOT / "README.md").write_text("\n".join(summary), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
