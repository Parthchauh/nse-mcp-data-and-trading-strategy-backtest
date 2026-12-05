"""Causal signal invariants; deterministic synthetic input, no market performance.

Run: python -m unittest test_strategies_001_060 -v
"""
import unittest
import warnings

import numpy as np
import pandas as pd

from strategies_001_060 import generate_signals, _pivots


def synthetic_frames(n=720):
    rng = np.random.default_rng(517)
    dates = pd.bdate_range('2020-01-01', periods=n)
    close = 100 * np.exp(np.cumsum(rng.normal(.0006, .018, n)))
    opening = close * np.exp(rng.normal(0, .004, n))
    high = np.maximum(opening, close) * (1 + rng.uniform(.001, .025, n))
    low = np.minimum(opening, close) * (1 - rng.uniform(.001, .025, n))
    volume = rng.integers(100_000, 2_000_000, n)
    stock = pd.DataFrame({'date': dates, 'open': opening, 'high': high,
                          'low': low, 'close': close, 'volume': volume,
                          'turnover': volume * close})
    benchmark = pd.DataFrame({'date': dates,
        'close': 1000 * np.exp(np.cumsum(rng.normal(.0003, .012, n)))})
    return stock, benchmark


class TestFirstStrategyGroup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stock, cls.benchmark = synthetic_frames()
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', FutureWarning)
            cls.full = generate_signals(cls.stock, cls.benchmark)

    def generate(self, stock, benchmark=None):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', FutureWarning)
            return generate_signals(stock, benchmark)

    def test_future_append_does_not_change_any_previous_signal(self):
        # Several week/month boundaries and warm-up lengths are exercised.
        for cut in (333, 499, 500, 501, 617, 699):
            prefix = self.generate(self.stock.iloc[:cut], self.benchmark.iloc[:cut])
            for strategy_id, full in self.full.items():
                with self.subTest(cut=cut, strategy_id=strategy_id):
                    if full is None:
                        self.assertIsNone(prefix[strategy_id])
                    else:
                        pd.testing.assert_series_equal(full.iloc[:cut],
                                                       prefix[strategy_id], check_names=False)

    def test_confirmed_pivot_publishes_only_after_two_right_bars(self):
        high = pd.Series([1., 2., 5., 4., 3., 2.])
        low = pd.Series([.1, .2, 1., .4, .3, .2])
        high_values, high_positions, _, _ = _pivots(high, low)
        self.assertTrue(high_values[0].iloc[:4].isna().all())
        self.assertEqual(high_values[0].iloc[4], 5.)
        self.assertEqual(high_positions[0].iloc[4], 2.)
        # A later high blocks an unconfirmed candidate rather than publishing it early.
        altered = high.copy(); altered.iloc[4] = 6.
        altered_values, _, _, _ = _pivots(altered, low)
        self.assertTrue(altered_values[0].iloc[:5].isna().all())

    def test_unavailable_data_is_blocked_not_zero_performance(self):
        self.assertEqual(set(self.full), {f'{i:03d}' for i in range(1, 61)})
        self.assertEqual({k for k, v in self.full.items() if v is None},
                         {'009', '023', '024'})
        without_benchmark = self.generate(self.stock)
        self.assertIsNone(without_benchmark['050'])

    def test_original_caller_index_is_preserved(self):
        custom = self.stock.copy()
        custom.index = pd.Index(np.arange(len(custom)) * 7 + 13, name='custom')
        for strategy_id, signal in self.generate(custom, self.benchmark).items():
            if signal is not None:
                with self.subTest(strategy_id=strategy_id):
                    self.assertTrue(signal.index.equals(custom.index))
                    self.assertEqual(signal.dtype, bool)

    def test_empty_and_short_histories_do_not_invent_warmup_data(self):
        for n in (0, 1, 4, 20):
            result = self.generate(self.stock.iloc[:n], self.benchmark.iloc[:n])
            for signal in result.values():
                if signal is not None:
                    self.assertEqual(len(signal), n)
                    self.assertFalse(signal.isna().any())


if __name__ == '__main__':
    unittest.main()
