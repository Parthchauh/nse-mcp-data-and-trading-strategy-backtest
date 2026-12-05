"""Synthetic causality fixtures; no historical performance calibration."""
import unittest
import numpy as np
import pandas as pd

from strategies_061_120 import generate_signals, _pivots, _avwap


def fixture(n=900):
    rng = np.random.default_rng(42017)
    close = 100*np.exp(np.cumsum(rng.normal(.0004, .022, n)))
    opening = np.r_[close[0], close[:-1]] * np.exp(rng.normal(0, .008, n))
    high = np.maximum(close, opening)*(1+rng.uniform(.001, .025, n))
    low = np.minimum(close, opening)*(1-rng.uniform(.001, .025, n))
    volume = rng.integers(50_000, 1_000_000, n).astype(float)
    return pd.DataFrame(dict(date=pd.bdate_range("2018-01-01", periods=n), open=opening,
        high=high, low=low, close=close, volume=volume, turnover=close*volume,
        rs_rank=np.clip(.6+np.cumsum(rng.normal(0, .02, n)), 0, 1)))


class CausalStrategyTests(unittest.TestCase):
    def test_appending_future_bars_cannot_change_prior_signals(self):
        frame = fixture()
        benchmark = pd.DataFrame({"date": frame.date, "close": 20_000*np.exp(np.cumsum(np.random.default_rng(13).normal(.0003, .012, len(frame))))})
        full = generate_signals(frame, benchmark)
        for cutoff in (403, 511, 677):
            prefix = generate_signals(frame.iloc[:cutoff], benchmark.iloc[:cutoff])
            for key, value in prefix.items():
                if value is None:
                    self.assertIsNone(full[key])
                else:
                    pd.testing.assert_series_equal(value, full[key].iloc[:cutoff], obj=key)

    def test_missing_special_inputs_block_instead_of_fabricating(self):
        frame = fixture(300).drop(columns="rs_rank")
        signals = generate_signals(frame)
        self.assertEqual(set(signals), {f"{i:03d}" for i in range(61, 121)})
        for key in ("061", "066", "071", "090", "092", "096", "097", "111", "112", "117", "120"):
            self.assertIsNone(signals[key])
        for value in signals.values():
            if value is not None:
                self.assertEqual(value.dtype, bool)
                self.assertEqual(len(value), len(frame))

    def test_pivot_not_published_before_two_right_bars(self):
        high = pd.Series([3., 4., 8., 5., 4., 6.])
        low = pd.Series([2., 3., 1., 3., 2., 4.])
        pivots = _pivots(high, low)
        self.assertTrue(np.isnan(pivots[0].iloc[3]))
        self.assertEqual(pivots[0].iloc[4], 8.)
        self.assertEqual(pivots[2].iloc[4], 2.)

    def test_avwap_pivot_anchor_not_retroactively_published(self):
        h = pd.Series([12., 11., 10., 11., 12.])
        l = h-2
        c, v = h-1, pd.Series([10.]*5)
        events = pd.Series([np.nan, np.nan, np.nan, np.nan, 2.])
        avwap, anchors, peak = _avwap(events, h, l, c, v)
        self.assertTrue(avwap.iloc[:4].isna().all())
        self.assertEqual(anchors.iloc[4], 2.)
        self.assertEqual(avwap.iloc[4], 10.)

    def test_benchmark_not_extrapolated_before_coverage(self):
        frame = fixture(400)
        benchmark = pd.DataFrame({"date": frame.date.iloc[250:], "close": frame.close.iloc[250:]*100})
        signals = generate_signals(frame, benchmark)
        for key in ("061", "090", "112", "113", "115", "116", "120"):
            self.assertFalse(signals[key].iloc[:250].any())


if __name__ == "__main__":
    unittest.main(verbosity=2)
