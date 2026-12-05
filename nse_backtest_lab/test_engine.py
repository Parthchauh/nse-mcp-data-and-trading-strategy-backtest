"""Synthetic correctness fixtures. These are NOT NSE data or strategy results."""

from dataclasses import replace
import unittest

import pandas as pd

from engine import BacktestConfig, run_backtest, validate_bars


def bars(prices, symbol="A", start="2020-01-01"):
    dates = pd.bdate_range(start, periods=len(prices))
    return pd.DataFrame([
        dict(instrument=symbol, date=d, open=o, high=h, low=l, close=c,
             volume=100_000, turnover=10_000_000)
        for d, (o, h, l, c) in zip(dates, prices)
    ])


def config(**kwargs):
    baseline = BacktestConfig(initial_cash=10_000, risk_fraction=.10,
        max_position_fraction=1., max_portfolio_risk_fraction=1.,
        max_positions=10, participation_fraction=1., liquidity_lookback=1,
        max_gap_fraction=1., max_stop_fraction=.50, fee_bps_per_side=0.,
        slippage_bps_per_side=0., trailing_lookback=0)
    return replace(baseline, **kwargs)


def signal(frame, index=0, **kwargs):
    row = dict(instrument=frame.instrument.iloc[index], date=frame.date.iloc[index],
               entry_type="next_open", stop=90., target_r=0.)
    row.update(kwargs)
    return pd.DataFrame([row])


class EngineTests(unittest.TestCase):
    def test_eod_signal_does_not_fill_same_session(self):
        frame = bars([(100, 150, 50, 100), (101, 103, 99, 102)])
        result = run_backtest(frame, signal(frame), config())
        fills = result.orders[result.orders.status.eq("filled")]
        self.assertEqual(len(fills), 1)
        self.assertEqual(fills.date.iloc[0], frame.date.iloc[1])
        self.assertEqual(fills.price.iloc[0], 101.)

    def test_gap_below_stop_executes_at_open(self):
        frame = bars([(100, 101, 99, 100), (100, 104, 97, 102), (80, 85, 75, 82)])
        result = run_backtest(frame, signal(frame, stop=95.), config())
        self.assertEqual(result.trades.exit_price.iloc[0], 80.)
        self.assertEqual(result.trades.exit_reason.iloc[0], "gap_stop")

    def test_stop_and_target_same_bar_is_stop_first(self):
        frame = bars([(100, 101, 99, 100), (100, 112, 94, 105)])
        result = run_backtest(frame, signal(frame, stop=95., target_r=2.), config())
        self.assertEqual(result.trades.exit_price.iloc[0], 95.)
        self.assertTrue(result.trades.ambiguous_fill.iloc[0])

    def test_intraday_stop_entry_ambiguous_low_is_flagged(self):
        frame = bars([(100, 101, 98, 100), (100, 106, 94, 104)])
        result = run_backtest(frame, signal(frame, stop=95., entry_type="buy_stop",
                                           trigger=105., target_r=0.), config())
        self.assertEqual(result.trades.entry_price.iloc[0], 105.)
        self.assertEqual(result.summary["ambiguous_closed_trades"], 1)

    def test_gap_above_entry_cap_cancels(self):
        frame = bars([(100, 101, 99, 100), (110, 112, 108, 111)])
        result = run_backtest(frame, signal(frame, entry_type="buy_stop", trigger=102.),
                              config(max_gap_fraction=.01))
        self.assertEqual(result.summary["closed_trades"], 0)
        self.assertEqual(result.summary["open_positions"], 0)
        self.assertIn("opening_gap_above_cap", result.orders.reason.dropna().tolist())

    def test_buy_stop_expires_after_declared_sessions(self):
        frame = bars([(100, 101, 99, 100), (100, 101, 99, 100),
                      (100, 101, 99, 100), (100, 110, 99, 108)])
        result = run_backtest(frame, signal(frame, entry_type="buy_stop", trigger=105.,
                                           valid_for=2), config())
        self.assertEqual(result.summary["open_positions"], 0)
        self.assertEqual(result.orders[result.orders.status.eq("expired")].date.iloc[0], frame.date.iloc[2])

    def test_shared_cash_and_fees_limit_whole_shares(self):
        a = bars([(100, 101, 99, 100), (100, 101, 99, 100)])
        b = bars([(100, 101, 99, 100), (100, 101, 99, 100)], symbol="B")
        result = run_backtest(pd.concat([a, b]), pd.concat([signal(a), signal(b)]),
                              config(fee_bps_per_side=10., fixed_fee_per_order=5.))
        fills = result.orders[result.orders.status.eq("filled")]
        self.assertEqual(len(fills), 1)
        self.assertEqual(int(fills.qty.iloc[0]), 99)
        self.assertTrue((result.equity.cash >= 0).all())
        self.assertEqual(fills.instrument.iloc[0], "A")

    def test_intraday_exit_does_not_finance_another_entry(self):
        a = bars([(100, 101, 99, 100), (100, 101, 99, 100), (100, 112, 99, 110)])
        b = bars([(100, 101, 99, 100), (100, 101, 99, 100), (100, 110, 99, 106)], symbol="B")
        plans = pd.concat([signal(a, stop=95., target_r=2.),
                           signal(b, index=1, stop=95., entry_type="buy_stop", trigger=105.)])
        result = run_backtest(pd.concat([a, b]), plans, config())
        fills = result.orders[result.orders.status.eq("filled")]
        self.assertEqual(fills.instrument.tolist(), ["A"])
        self.assertEqual(result.trades.exit_reason.tolist(), ["target"])

    def test_future_intraday_high_cannot_change_an_open_entry(self):
        a = bars([(100, 101, 99, 100), (100, 110, 99, 108)])
        b = bars([(100, 101, 99, 100), (100, 101, 99, 100)], symbol="B")
        plans = pd.concat([signal(a, stop=95., entry_type="buy_stop", trigger=105., rank=10),
                           signal(b, stop=95., rank=0)])
        first = run_backtest(pd.concat([a, b]), plans, config())
        a.loc[1, "high"] = 108.
        a.loc[1, "close"] = 101.
        a.loc[1, "high"] = 102.
        second = run_backtest(pd.concat([a, b]), plans, config())
        for result in (first, second):
            fills = result.orders[result.orders.status.eq("filled")]
            self.assertEqual(fills.instrument.tolist(), ["B"])

    def test_untriggered_order_reserves_cash_before_other_intraday_orders(self):
        a = bars([(100, 101, 99, 100), (100, 101, 99, 100)])
        b = bars([(100, 101, 99, 100), (100, 110, 99, 108)], symbol="B")
        plans = pd.concat([signal(a, stop=95., entry_type="buy_stop", trigger=105., rank=10),
                           signal(b, stop=95., entry_type="buy_stop", trigger=105., rank=0)])
        result = run_backtest(pd.concat([a, b]), plans, config())
        self.assertEqual(len(result.orders[result.orders.status.eq("filled")]), 0)
        self.assertEqual(result.orders[result.orders.status.eq("reserved_unfilled")].instrument.tolist(), ["A"])

    def test_trailing_stop_applies_after_completed_bar(self):
        frame = bars([(100, 101, 99, 100), (100, 111, 98, 108), (99, 102, 97, 100)])
        result = run_backtest(frame, signal(frame), config(trailing_lookback=1))
        self.assertEqual(result.trades.exit_date.iloc[0], frame.date.iloc[2])
        self.assertEqual(result.trades.exit_price.iloc[0], 98.)
        updates = result.orders[result.orders.status.eq("trailing_stop_updated")]
        self.assertEqual(updates.date.iloc[0], frame.date.iloc[1])

    def test_missing_or_untradable_bar_does_not_create_fill(self):
        frame = bars([(100, 101, 99, 100), (100, 120, 80, 100), (101, 103, 99, 102)])
        frame["can_trade"] = [True, False, True]
        result = run_backtest(frame, signal(frame, entry_type="buy_stop", trigger=101., valid_for=3), config())
        fills = result.orders[result.orders.status.eq("filled")]
        self.assertEqual(fills.date.iloc[0], frame.date.iloc[2])

    def test_future_change_does_not_change_earlier_orders(self):
        frame = bars([(100, 101, 99, 100), (100, 104, 98, 102), (102, 104, 99, 103)])
        first = run_backtest(frame, signal(frame), config())
        changed = frame.copy()
        changed.loc[2, ["open", "high", "low", "close"]] = [200, 250, 150, 220]
        second = run_backtest(changed, signal(changed), config())
        cutoff = frame.date.iloc[1]
        cols = ["date", "order_id", "instrument", "status"]
        pd.testing.assert_frame_equal(first.orders.loc[first.orders.date <= cutoff, cols].reset_index(drop=True),
                                      second.orders.loc[second.orders.date <= cutoff, cols].reset_index(drop=True))
        pd.testing.assert_frame_equal(first.equity[first.equity.date <= cutoff], second.equity[second.equity.date <= cutoff])

    def test_time_exit_waits_for_next_open(self):
        frame = bars([(100, 101, 99, 100), (100, 102, 99, 101), (101, 103, 100, 102), (103, 105, 101, 104)])
        result = run_backtest(frame, signal(frame, max_holding_sessions=2), config())
        self.assertEqual(result.trades.exit_date.iloc[0], frame.date.iloc[3])
        self.assertEqual(result.trades.exit_price.iloc[0], 103.)
        self.assertEqual(result.trades.exit_reason.iloc[0], "time_exit")

    def test_no_signals_returns_cash_and_no_fake_performance(self):
        frame = bars([(100, 101, 99, 100), (100, 110, 90, 105)])
        result = run_backtest(frame, pd.DataFrame(), config())
        self.assertEqual(result.summary["final_equity"], 10_000.)
        self.assertEqual(result.summary["closed_trades"], 0)
        self.assertIsNone(result.summary["win_rate_pct"])

    def test_invalid_data_rejected(self):
        frame = bars([(100, 101, 99, 100)])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            validate_bars(pd.concat([frame, frame]))
        frame.loc[0, "high"] = 98
        with self.assertRaisesRegex(ValueError, "High"):
            validate_bars(frame)

    def test_split_preserves_wealth_and_adjusts_stops_and_whole_shares(self):
        frame = bars([(100, 101, 99, 100), (100, 101, 99, 100), (50, 51, 49, 50)])
        acts = pd.DataFrame([dict(instrument="A", date=frame.date.iloc[2], price_factor=.5)])
        result = run_backtest(frame, signal(frame, stop=95.), config(), actions=acts)
        self.assertEqual(result.summary["closed_trades"], 0)
        self.assertEqual(result.open_positions.qty.iloc[0], 200)
        self.assertEqual(result.open_positions.stop.iloc[0], 47.5)
        self.assertEqual(result.summary["final_equity"], 10_000.)

    def test_split_adjusts_pending_trigger_before_exdate_trade(self):
        frame = bars([(100, 101, 99, 100), (100, 101, 99, 100), (50, 52, 49, 51)])
        acts = pd.DataFrame([dict(instrument="A", date=frame.date.iloc[2], price_factor=.5)])
        result = run_backtest(frame, signal(frame, entry_type="buy_stop", trigger=102., stop=95.),
                              config(), actions=acts)
        fills = result.orders[result.orders.status.eq("filled")]
        self.assertEqual(fills.price.iloc[0], 51.)
        self.assertEqual(result.open_positions.initial_stop.iloc[0], 47.5)

    def test_dividend_accrues_without_premature_spendable_cash(self):
        frame = bars([(100, 101, 99, 100), (100, 101, 99, 100),
                      (98, 99, 97, 98), (98, 99, 97, 98)])
        acts = pd.DataFrame([dict(instrument="A", date=frame.date.iloc[2],
                                 dividend_per_share=2., pay_date=frame.date.iloc[3])])
        result = run_backtest(frame, signal(frame), config(), actions=acts)
        self.assertEqual(result.equity.cash.iloc[2], 0.)
        self.assertEqual(result.equity.dividend_receivables.iloc[2], 200.)
        self.assertEqual(result.equity.cash.iloc[3], 200.)
        self.assertEqual(result.equity.dividend_receivables.iloc[3], 0.)
        self.assertEqual(result.summary["final_equity"], 10_000.)

    def test_fractional_bonus_requires_explicit_approximation(self):
        frame = bars([(100, 101, 99, 100), (100, 101, 99, 100),
                      (200 / 3, 67, 66, 200 / 3)])
        acts = pd.DataFrame([dict(instrument="A", date=frame.date.iloc[2], price_factor=2 / 3)])
        with self.assertRaisesRegex(ValueError, "Fractional entitlement"):
            run_backtest(frame, signal(frame), config(initial_cash=9_900), actions=acts)
        result = run_backtest(frame, signal(frame),
            config(initial_cash=9_900, fractional_action_policy="cash_in_lieu_at_open"), actions=acts)
        self.assertEqual(result.open_positions.qty.iloc[0], 148)
        self.assertEqual(result.summary["fractional_cash_in_lieu_approximations"], 1)
        self.assertAlmostEqual(result.summary["final_equity"], 9_900.)


if __name__ == "__main__":
    unittest.main(verbosity=2)
