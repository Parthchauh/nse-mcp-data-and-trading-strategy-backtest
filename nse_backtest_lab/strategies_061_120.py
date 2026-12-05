"""Fixed causal research interpretations, not verbatim PDF implementations.

All numeric choices were specified before viewing performance. See
strategy_specs_061_120.md. Signal=True means a setup known at today's CLOSE;
portfolio/order execution is the caller's explicit next-session override.
Prices/volume must be split-consistent. AVWAP is a daily typical-price proxy.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SIGNAL_VERSION = "research-061-120-v1.0"
PERMANENT_BLOCKERS = {
    **{f"{i:03d}": "Historical sector classification/constituents/sector series unavailable."
       for i in [62, 63, 64, 65, 67, 68, 69, 70, 87, 114, 119]},
    **{f"{i:03d}": "Timestamped earnings/announcement/deal data unavailable."
       for i in [71, 72, 73, 78, 79, 80, 92]},
    "096": "Verified IPO listing date and listing-session data unavailable.",
    **{f"{i:03d}": "Intraday volume-at-price data unavailable." for i in range(97, 101)},
    "111": "Historical broad-market breadth universe unavailable.",
    "117": "Matched historical equal-weight and cap-weight benchmark data unavailable.",
    "118": "Historical advance/decline breadth series unavailable.",
}
BENCHMARK_DEPENDENT = {"061", "090", "112", "113", "115", "116", "120"}


def _dates(df):
    dates = pd.DatetimeIndex(pd.to_datetime(df["date"] if "date" in df else df.index))
    if dates.tz is not None:
        dates = dates.tz_convert("Asia/Kolkata").tz_localize(None)
    dates = dates.normalize()
    if dates.has_duplicates or not dates.is_monotonic_increasing:
        raise ValueError("Daily dates must be strictly increasing and unique")
    return dates


def _ema(x, n):
    return x.ewm(span=n, adjust=False, min_periods=n).mean()


def _div(a, b):
    return a / b.replace(0, np.nan) if isinstance(b, pd.Series) else a / b


def _rsi(c, n):
    d = c.diff()
    gain = d.clip(lower=0).ewm(alpha=1/n, adjust=False, min_periods=n).mean()
    loss = (-d.clip(upper=0)).ewm(alpha=1/n, adjust=False, min_periods=n).mean()
    result = 100 - 100 / (1 + _div(gain, loss))
    result = result.mask((loss == 0) & (gain > 0), 100.)
    return result.mask((loss == 0) & (gain == 0), 50.)


def _cross(a, b):
    return (a > b) & (a.shift(1) <= b.shift(1))


def _pivots(h, l):
    """Strict 2-left/2-right extrema become available only at p+2."""
    n = len(h)
    arrays = [np.full(n, np.nan) for _ in range(8)]
    high_values, low_values = [], []
    ah, al = h.to_numpy(float), l.to_numpy(float)
    for t in range(n):
        if t >= 4:
            p = t - 2
            neighbors = (t - 4, t - 3, t - 1, t)
            if np.isfinite(ah[t-4:t+1]).all() and all(ah[p] > ah[j] for j in neighbors):
                high_values = [(ah[p], p)] + high_values[:1]
            if np.isfinite(al[t-4:t+1]).all() and all(al[p] < al[j] for j in neighbors):
                low_values = [(al[p], p)] + low_values[:1]
        for k, (value, position) in enumerate(high_values):
            arrays[k][t] = value
            arrays[2+k][t] = position
        for k, (value, position) in enumerate(low_values):
            arrays[4+k][t] = value
            arrays[6+k][t] = position
    return tuple(pd.Series(a, index=h.index) for a in arrays)


def _project(series, dates, index):
    """Period-end labels enforce completed weekly/monthly information."""
    return pd.Series(series.reindex(dates, method="ffill").to_numpy(), index=index)


def _fresh_period(event, dates, index):
    labels = pd.Series(event.index.astype("int64"), index=event.index)
    known = _project(labels, dates, index)
    return _project(event.astype(float), dates, index).eq(1) & known.ne(known.shift(1))


def _event_memory(event, value):
    return value.where(event.fillna(False)).ffill()


def _avwap(anchor_events, h, l, c, v):
    """anchor_events[t]=p publishes anchor p at t, never before t.

    A confirmed pivot can anchor earlier price/volume already observed, but no
    AVWAP value is published retrospectively before confirmation.
    """
    pv = (((h+l+c)/3)*v).to_numpy(float)
    vv, hh = v.to_numpy(float), h.to_numpy(float)
    cpv, cv = np.r_[0., np.cumsum(pv)], np.r_[0., np.cumsum(vv)]
    values, anchors, peak_before = [np.full(len(c), np.nan) for _ in range(3)]
    current = None
    for t in range(len(c)):
        if np.isfinite(anchor_events.iloc[t]):
            current = int(anchor_events.iloc[t])
        if current is None:
            continue
        if current > t or current < 0:
            raise ValueError("AVWAP anchor must already have occurred")
        denom = cv[t+1] - cv[current]
        values[t] = (cpv[t+1]-cpv[current])/denom if denom > 0 else np.nan
        anchors[t] = current
        if t > current:
            peak_before[t] = hh[current:t].max()
    return tuple(pd.Series(a, index=c.index) for a in (values, anchors, peak_before))


def generate_signals(df: pd.DataFrame, benchmark: pd.DataFrame | None = None) -> dict[str, pd.Series | None]:
    required = {"open", "high", "low", "close", "volume", "turnover"}
    if required - set(df):
        raise ValueError(f"Missing columns: {sorted(required-set(df))}")
    dates, original_index = _dates(df), df.index
    x = df.reset_index(drop=True)
    o, h, l, c, v = [pd.to_numeric(x[k], errors="coerce").astype(float)
                      for k in ("open", "high", "low", "close", "volume")]
    ix, pos = x.index, pd.Series(np.arange(len(x), dtype=float), index=x.index)
    sig = {f"{i:03d}": pd.Series(False, index=ix) for i in range(61, 121)}
    for key in PERMANENT_BLOCKERS:
        sig[key] = None
    ph = lambda n: h.shift(1).rolling(n, min_periods=n).max()
    pl = lambda n: l.shift(1).rolling(n, min_periods=n).min()
    e20 = _ema(c, 20)
    ma50, ma200 = c.rolling(50).mean(), c.rolling(200).mean()
    trend = (c > ma50) & (ma50 > ma50.shift(10))
    long_trend = (c > ma200) & (ma50 > ma200)
    tr = pd.concat([h-l, (h-c.shift(1)).abs(), (l-c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.rolling(20, min_periods=20).mean()
    vm = v.shift(1).rolling(20, min_periods=20).mean()
    rvol, close_loc = _div(v, vm), _div(c-l, h-l)
    ret, gap = c.pct_change(fill_method=None), _div(o, c.shift(1))-1
    h1, h2, ih1, ih2, l1, l2, il1, il2 = _pivots(h, l)
    higher_low = (l1 > 1.01*l2) & ((pos-il1) <= 15)
    breakout20 = _cross(c, ph(20))
    dates_ns = pd.Series(dates.astype("int64"), index=ix)

    if "rs_rank" in x:
        rank = pd.to_numeric(x.rs_rank, errors="coerce")
        if rank.dropna().lt(0).any() or rank.dropna().gt(1).any():
            raise ValueError("rs_rank must be a 0..1 cross-sectional percentile")
        sig["066"] = (rank >= .8) & ((rank-rank.shift(20)) >= .20) & higher_low & (c > ph(5))
    else:
        sig["066"] = None

    # Gap rules are price-only interpretations: no event/earnings attribution.
    failed_up_gap = (gap >= .02) & (c < o)
    upfail_high = _event_memory(failed_up_gap, h).shift(1)
    upfail_pos = _event_memory(failed_up_gap, pos).shift(1)
    sig["074"] = ((pos-upfail_pos).between(1, 10)) & _cross(c, upfail_high) & (c > o)
    down_gap = (gap <= -.03) & (rvol >= 1.5) & (close_loc >= .67)
    down_high = _event_memory(down_gap, h).shift(1)
    down_pos = _event_memory(down_gap, pos).shift(1)
    sig["075"] = ((pos-down_pos).between(1, 5)) & (c > down_high) & (c.shift(1) <= down_high) & (c > o)
    breakaway = (gap >= .01) & (o > ph(40)) & (c > o)
    bg_low = _event_memory(breakaway, l).shift(1)
    bg_close = _event_memory(breakaway, c).shift(1)
    bg_pos = _event_memory(breakaway, pos).shift(1)
    sig["076"] = ((pos-bg_pos).between(2, 3)) & (l.rolling(3).min() >= .98*bg_low) & (c > bg_close) & (c > h.shift(1))
    continuation = gap.between(.01, .04) & trend.shift(1, fill_value=False) & (c.shift(1) > e20.shift(1))
    cg_high = _event_memory(continuation, h).shift(1)
    cg_pos = _event_memory(continuation, pos).shift(1)
    sig["077"] = ((pos-cg_pos).between(1, 5)) & (c > cg_high) & (c.shift(1) <= cg_high) & (l >= .98*l.shift(1))

    rsi2, rsi14 = _rsi(c, 2), _rsi(c, 14)
    sig["081"] = long_trend & (rsi2.shift(1) < 10) & (rsi2 > 20) & (c > o)
    mean20, sd20 = c.rolling(20).mean(), c.rolling(20).std(ddof=0)
    lower = mean20 - 2*sd20
    sig["082"] = (c.shift(1) < lower.shift(1)) & (c > lower) & (c > ma200)
    prior_down3 = c.lt(c.shift(1)).shift(1).rolling(3).sum().eq(3)
    sig["083"] = prior_down3 & (l <= 1.03*pl(60)) & (c >= .97*pl(60)) & (c > o) & (c > c.shift(1))
    sig["084"] = (l < pl(20)) & (c > pl(20)) & (close_loc >= .60)
    capitulation = (ret <= -.06) & (tr >= 2*atr.shift(1)) & (rvol >= 2)
    cap_pos = _event_memory(capitulation, pos).shift(1)
    sig["085"] = ((pos-cap_pos).between(3, 20)) & higher_low & (il2 >= cap_pos) & (c > ph(5))
    wide_red = (c < o) & (ret <= -.03) & (tr >= 1.5*atr.shift(1))
    sig["086"] = wide_red.shift(1, fill_value=False) & (c > (o.shift(1)+c.shift(1))/2) & (c > o)
    sig["088"] = (l <= e20.shift(1)-2*atr.shift(1)) & (c > o) & (e20 > ma50) & (ma50 > ma50.shift(10))
    neck, first_rsi, second_rsi = [pd.Series(np.nan, index=ix) for _ in range(3)]
    for t in range(len(x)):
        if np.isfinite(il1.iloc[t]) and np.isfinite(il2.iloc[t]):
            p1, p2 = int(il1.iloc[t]), int(il2.iloc[t])
            neck.iloc[t] = h.iloc[p2:p1+1].max()
            first_rsi.iloc[t], second_rsi.iloc[t] = rsi14.iloc[p2], rsi14.iloc[p1]
    sig["089"] = (l1 < l2) & (l1 >= .95*l2) & ((il1-il2).between(10, 60)) & (second_rsi >= first_rsi+5) & (c > neck) & (c.shift(1) <= neck)

    # AVWAP anchors are published only when the anchoring condition is knowable.
    low_anchor = pd.Series(np.nan, index=ix)
    high_anchor = pd.Series(np.nan, index=ix)
    prior60_low, prior60_high = pl(60), ph(60)
    for t in range(4, len(x)):
        p = t-2
        if il1.iloc[t] == p and l.iloc[p] <= prior60_low.iloc[p]:
            low_anchor.iloc[t] = p
        if ih1.iloc[t] == p and h.iloc[p] >= prior60_high.iloc[p]:
            high_anchor.iloc[t] = p
    av, anchor, peak = _avwap(low_anchor, h, l, c, v)
    sig["091"] = anchor.eq(anchor.shift(1)) & _cross(c, av) & ((pos-anchor).between(3, 60))
    volume_break = _cross(c, ph(60)) & (rvol >= 1.5)
    av, anchor, peak = _avwap(pos.where(volume_break), h, l, c, v)
    anchor_close = pd.Series([c.iloc[int(a)] if np.isfinite(a) else np.nan for a in anchor], index=ix)
    sig["093"] = ((pos-anchor).between(2, 20)) & (peak >= 1.05*anchor_close) & (l >= .97*av) & (l <= 1.01*av) & (c > av) & (c > h.shift(1))
    selloff = (ret <= -.06) & (rvol >= 2) & (tr >= 1.5*atr.shift(1))
    av, anchor, peak = _avwap(pos.where(selloff), h, l, c, v)
    sig["094"] = anchor.eq(anchor.shift(1)) & _cross(c, av) & ((pos-anchor).between(2, 30))
    av, anchor, peak = _avwap(high_anchor, h, l, c, v)
    sig["095"] = anchor.eq(anchor.shift(1)) & _cross(c, av) & ((pos-anchor).between(3, 90))

    # Resampled bars are projected only from their period-end label onward.
    bars = pd.DataFrame({"open": o.to_numpy(), "high": h.to_numpy(), "low": l.to_numpy(),
                         "close": c.to_numpy(), "volume": v.to_numpy()}, index=dates)
    agg = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    w = bars.resample("W-FRI").agg(agg).dropna(subset=["close"])
    m = bars.resample(pd.offsets.MonthEnd()).agg(agg).dropna(subset=["close"])
    wprior = w.high.shift(1).rolling(12).max()
    wbreak = _cross(w.close, wprior)
    wtime = pd.Series(w.index.astype("int64"), index=w.index)
    known_wbreak_time = _project(_event_memory(wbreak, wtime), dates, ix)
    known_wlevel = _project(_event_memory(wbreak, wprior), dates, ix)
    w_age_days = (dates_ns-known_wbreak_time)/(86_400*1e9)
    flag = (h.shift(1) < h.shift(2)) & (h.shift(2) < h.shift(3)) & (_div(c.shift(1), c.shift(4))-1).between(-.08, 0)
    sig["101"] = w_age_days.between(1, 28) & flag & (c > ph(3))
    wh1, wh2, wih1, wih2, wl1, wl2, wil1, wil2 = _pivots(w.high, w.low)
    whigher_low = _project(wl1 > 1.01*wl2, dates, ix).eq(True)
    sig["102"] = whigher_low & _cross(c, ph(5))
    mprior = m.high.shift(1).rolling(6).max()
    mbreak = _cross(m.close, mprior)
    mtime = pd.Series(m.index.astype("int64"), index=m.index)
    mlevel_w = _project(_event_memory(mbreak, mprior), w.index, w.index)
    mtime_w = _project(_event_memory(mbreak, mtime), w.index, w.index)
    month_age_days = (pd.Series(w.index.astype("int64"), index=w.index)-mtime_w)/(86_400*1e9)
    wretest = month_age_days.between(7, 90) & (w.low >= .97*mlevel_w) & (w.low <= 1.03*mlevel_w) & (w.close > mlevel_w) & (w.close > w.open)
    sig["103"] = _fresh_period(wretest, dates, ix)
    sig["104"] = w_age_days.between(1, 7) & (c > h.shift(1)) & (c > known_wlevel)
    wsupport = w.low.shift(1).rolling(26).min()
    wbounce = (w.low <= 1.02*wsupport) & (w.low >= .95*wsupport) & (w.close > wsupport) & (w.close > w.open)
    wbounce_time = _project(_event_memory(wbounce, wtime), dates, ix)
    bounce_age = (dates_ns-wbounce_time)/(86_400*1e9)
    sig["105"] = bounce_age.between(1, 14) & (l < pl(5)) & (c > pl(5))
    completed_week_above = _project(w.close > wprior, dates, ix).eq(True)
    sig["106"] = completed_week_above & (c >= known_wlevel) & (l >= .98*e20) & (l <= 1.02*e20) & (c > h.shift(1))
    wreversal = (w.low < w.low.shift(1)) & (w.close > w.high.shift(1)) & (w.close > w.open)
    reversal_time = _project(_event_memory(wreversal, wtime), dates, ix)
    reversal_age = (dates_ns-reversal_time)/(86_400*1e9)
    sig["107"] = reversal_age.between(1, 7) & (c > h.shift(1)) & (c > o)
    weekly_pivot = _project(wh1, dates, ix)
    weekly_rising_pivot = _project(wh1 > wh2, dates, ix).eq(True)
    sig["108"] = weekly_rising_pivot & ((_div(ph(10), pl(10))-1) <= .08) & _cross(c, ph(10)) & (c > weekly_pivot)
    new13 = (w.close > w.close.shift(1).rolling(13).max()) & (_div(w.close.shift(1), w.close.shift(4)) < 1)
    sig["109"] = _fresh_period(new13, dates, ix)
    mm6 = m.close.rolling(6).mean()
    mtrend = _project((m.close > mm6) & (mm6 > mm6.shift(2)), dates, ix).eq(True)
    sig["110"] = mtrend & (l < pl(10)) & (c > pl(10)) & (c > e20) & (c > o)

    if benchmark is None or benchmark.empty:
        for key in BENCHMARK_DEPENDENT:
            sig[key] = None
    else:
        bdates = _dates(benchmark)
        bc = pd.Series(pd.to_numeric(benchmark.close, errors="coerce").to_numpy(), index=bdates)
        # No fill before benchmark coverage, nor over missing daily observations.
        align = lambda s: pd.Series(s.reindex(dates).to_numpy(), index=ix)
        bc_stock = align(bc)
        valid_b = bc_stock.notna()
        ratio = _div(c, bc_stock)
        ratio_high = ratio > ratio.shift(1).rolling(55, min_periods=55).max()
        sig["061"] = valid_b & ratio_high.rolling(10).max().eq(1) & breakout20
        broad_selloff = bc.pct_change(5, fill_method=None) <= -.05
        sig["090"] = valid_b & align(broad_selloff.rolling(10).max()).eq(1) & (l.rolling(5).min() >= .97*l.shift(5).rolling(20).min()) & _cross(c, ph(5))
        bma20, bma50 = bc.rolling(20).mean(), bc.rolling(50).mean()
        bdd = _div(bc, bc.rolling(63).max())-1
        recovery = _cross(bc, bma20) & (bdd.rolling(20).min() <= -.08)
        stock_dd = _div(c, c.rolling(63).max())-1
        sig["112"] = valid_b & align(recovery.rolling(10).max()).eq(1) & (stock_dd > align(bdd)) & _cross(c, ph(10))
        reclaim50 = _cross(bc, bma50)
        btime = pd.Series(bdates.astype("int64"), index=bdates)
        reclaim_date = align(_event_memory(reclaim50, btime))
        low1_date = pd.Series([dates[int(a)].value if np.isfinite(a) else np.nan for a in il1], index=ix)
        low2_date = pd.Series([dates[int(a)].value if np.isfinite(a) else np.nan for a in il2], index=ix)
        sig["113"] = valid_b & align(reclaim50.rolling(10).max()).eq(1) & higher_low & (low1_date >= reclaim_date) & (low2_date < reclaim_date) & _cross(c, ph(5))
        bret = bc.pct_change(fill_method=None)
        bvol = bret.rolling(20).std(ddof=0)
        lower_vol = bvol.shift(1).rolling(126, min_periods=126).quantile(.25)
        upper_vol = bvol.shift(1).rolling(126, min_periods=126).quantile(.75)
        sig["115"] = valid_b & align(bvol <= lower_vol).eq(True) & (tr >= 1.5*atr.shift(1)) & breakout20 & (rvol >= 1.2)
        index_stress = (bret <= -.02) & (bvol >= upper_vol)
        sig["116"] = valid_b & align(index_stress.rolling(3).max()).eq(1) & (l < pl(20)) & (c > pl(20)) & (c > o)
        index_break = _cross(bc, bc.shift(1).rolling(60).max())
        latest_index_break = align(_event_memory(index_break, btime))
        consumed, active, age = False, None, 0
        first_break = pd.Series(False, index=ix)
        for t in range(len(x)):
            marker = latest_index_break.iloc[t]
            if not np.isfinite(marker):
                continue
            if active != marker:
                active, consumed, age = marker, False, 0
            if dates[t].value > marker:
                age += 1
                if not consumed and age <= 10 and bool(breakout20.iloc[t]) and bool(valid_b.iloc[t]):
                    first_break.iloc[t], consumed = True, True
        sig["120"] = first_break

    for key, series in sig.items():
        if series is not None:
            sig[key] = pd.Series(series.fillna(False).astype(bool).to_numpy(), index=original_index)
    return sig
