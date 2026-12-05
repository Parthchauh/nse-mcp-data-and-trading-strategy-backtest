"""Fixed, causal research interpretations of PDF strategies 001-060.

These are newly specified numerical hypotheses, not claims of exact visual-pattern
recognition or verbatim implementations of incomplete source cards. See the
companion strategy_specs_001_060.md. No performance data was used to set rules.

API: generate_signals(df, benchmark=None) -> dict[str, pd.Series | None].
Inputs are chronological daily split-consistent OHLCV plus actual turnover.
Output Series retain df.index. None means blocked by required input data.
Execution, liquidity/universe, costs and portfolio constraints belong to the caller.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SIGNAL_VERSION = "research-001-060-v1.0"
PERMANENT_BLOCKERS = {
    "009": "IPO listing date and first-base eligibility history not supplied.",
    "023": "Historical deliverable quantity and delivery percentage not supplied.",
    "024": "Historical deliverable quantity and delivery percentage not supplied.",
}


def _dates(df: pd.DataFrame) -> pd.DatetimeIndex:
    d = pd.DatetimeIndex(pd.to_datetime(df["date"] if "date" in df else df.index))
    if d.tz is not None:
        d = d.tz_convert("Asia/Kolkata").tz_localize(None)
    d = d.normalize()
    if not d.is_monotonic_increasing or d.has_duplicates:
        raise ValueError("Daily input dates must be strictly increasing and unique")
    return d


def _ema(x: pd.Series, n: int) -> pd.Series:
    return x.ewm(span=n, adjust=False, min_periods=n).mean()


def _div(a, b):
    if isinstance(b, pd.Series):
        return a / b.replace(0, np.nan)
    return a / b


def _rsi(c: pd.Series, n: int) -> pd.Series:
    delta = c.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/n, adjust=False, min_periods=n).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/n, adjust=False, min_periods=n).mean()
    result = 100 - 100 / (1 + _div(gain, loss))
    result = result.mask((loss == 0) & (gain > 0), 100.)
    return result.mask((loss == 0) & (gain == 0), 50.)


def _cross(a: pd.Series, b: pd.Series) -> pd.Series:
    return (a > b) & (a.shift(1) <= b.shift(1))


def _pivots(h: pd.Series, l: pd.Series):
    """Three latest strict 2-left/2-right pivots, only published on t+2.

    Values and original pivot positions are returned at the confirmation date.
    A later observation never modifies a pivot that was previously published.
    """
    n = len(h)
    hv = np.full((3, n), np.nan); hi = np.full((3, n), np.nan)
    lv = np.full((3, n), np.nan); li = np.full((3, n), np.nan)
    ah = h.to_numpy(float); al = l.to_numpy(float)
    hs = []; ls = []
    for t in range(n):
        if t >= 4:
            p = t - 2
            hh = ah[t-4:t+1]; ll = al[t-4:t+1]
            if np.isfinite(hh).all() and all(ah[p] > ah[j] for j in (t-4,t-3,t-1,t)):
                hs.insert(0, (ah[p], p)); hs = hs[:3]
            if np.isfinite(ll).all() and all(al[p] < al[j] for j in (t-4,t-3,t-1,t)):
                ls.insert(0, (al[p], p)); ls = ls[:3]
        for k, (v, p) in enumerate(hs): hv[k,t] = v; hi[k,t] = p
        for k, (v, p) in enumerate(ls): lv[k,t] = v; li[k,t] = p
    make = lambda a: [pd.Series(v, index=h.index) for v in a]
    return make(hv), make(hi), make(lv), make(li)


def _known_event(event, value):
    """Latest event's value, excluding today's event for continuation setups."""
    return value.where(event.fillna(False)).ffill().shift(1)


def _project_weekly(series: pd.Series, dates: pd.DatetimeIndex, index):
    # W-FRI values are available at or after their Friday period label only.
    # A Friday holiday therefore causes conservative Monday availability.
    return pd.Series(series.reindex(dates, method="ffill").to_numpy(), index=index)


def _weekly_event(event: pd.Series, dates: pd.DatetimeIndex, index):
    values = _project_weekly(event.astype(float), dates, index).eq(1)
    labels = pd.Series(event.index.astype("int64"), index=event.index)
    known = _project_weekly(labels, dates, index)
    return values & known.ne(known.shift(1))


def _first_retest(breakout, level, o, l, c, v, vmean, *, low_volume=False):
    """First qualifying retest within 20 sessions; state uses only past data."""
    result = pd.Series(False, index=c.index)
    active = None
    for i in range(len(c)):
        fired = False
        if active is not None:
            start, pivot, breakout_volume = active
            if i-start > 20 or c.iloc[i] < .95*pivot:
                active = None
            elif i > start:
                touched = .97*pivot <= l.iloc[i] <= 1.02*pivot
                reversal = c.iloc[i] > pivot and c.iloc[i] > o.iloc[i]
                volume_ok = (not low_volume) or (v.iloc[i] <= .8*breakout_volume and v.iloc[i] < vmean.iloc[i])
                if touched and reversal and volume_ok:
                    result.iloc[i] = True; active = None; fired = True
        if not fired and active is None and bool(breakout.iloc[i]):
            active = (i, float(level.iloc[i]), float(v.iloc[i]))
    return result


def generate_signals(df: pd.DataFrame, benchmark: pd.DataFrame | None = None):
    required = {"open", "high", "low", "close", "volume", "turnover"}
    absent = required - set(df.columns)
    if absent:
        raise ValueError(f"Missing columns: {sorted(absent)}")
    dates = _dates(df)
    original_index = df.index
    x = df.reset_index(drop=True)
    o,h,l,c,v,tv = [pd.to_numeric(x[k], errors="coerce").astype(float) for k in ("open","high","low","close","volume","turnover")]
    ix = x.index
    pos = pd.Series(np.arange(len(x), dtype=float), index=ix)
    sig = {f"{i:03d}": pd.Series(False, index=ix) for i in range(1,61)}
    for key in PERMANENT_BLOCKERS: sig[key] = None
    priorh = lambda n: h.shift(1).rolling(n, min_periods=n).max()
    priorl = lambda n: l.shift(1).rolling(n, min_periods=n).min()
    e5,e9,e10,e20,e21,e50 = [_ema(c,n) for n in (5,9,10,20,21,50)]
    ma50=c.rolling(50).mean(); ma150=c.rolling(150).mean(); ma200=c.rolling(200).mean()
    span=h-l; close_loc=_div(c-l,span)
    tr=pd.concat([span,(h-c.shift(1)).abs(),(l-c.shift(1)).abs()],axis=1).max(axis=1)
    atr=tr.rolling(20, min_periods=20).mean(); atrn=_div(atr,c)
    vm=v.shift(1).rolling(20).mean(); rvol=_div(v,vm)
    trend=(c>ma50)&(ma50>ma50.shift(10))
    hv,hi,lv,li=_pivots(h,l)
    h1,h2,h3=hv; ih1,ih2,ih3=hi
    l1,l2,l3=lv; il1,il2,il3=li
    # Two complete, ordered peak/trough contractions; all extrema are confirmed.
    ordered=(ih2<il2)&(il2<ih1)&(ih1<il1)
    old_depth=_div(h2-l2,h2); new_depth=_div(h1-l1,h1)
    pivot=pd.concat([h1,h2],axis=1).max(axis=1)
    vcp=(ordered & (old_depth>=.05) & (new_depth>0) & (new_depth<=.60*old_depth)
         & ((pos-ih2)>=30) & ((pos-ih2)<=120) & ((pos-il1)<=15)
         & (c>=.92*pivot) & (c<=1.02*pivot) & (c>ma50) & (ma50>ma150))
    sig["001"]=vcp & (c>c.shift(1))
    sig["002"]=sig["001"] & (v.rolling(5).mean()<=.65*v.shift(5).rolling(20).mean())
    bars=pd.DataFrame({"open":o.to_numpy(),"high":h.to_numpy(),"low":l.to_numpy(),"close":c.to_numpy(),"volume":v.to_numpy()},index=dates)
    w=bars.resample("W-FRI").agg({"open":"first","high":"max","low":"min","close":"last","volume":"sum"}).dropna(subset=["close"])
    wwidth=_div(w.high.rolling(12).max(),w.low.rolling(12).min())-1
    wbase=_project_weekly((wwidth<=.35)&(w.close>w.close.rolling(30).mean()),dates,ix).fillna(False).astype(bool)
    sig["003"]=vcp & wbase & (c>priorh(10)) & (c.shift(1)<=priorh(10).shift(1))
    neckline=pd.Series(np.nan,index=ix)
    for i in range(len(x)):
        if np.isfinite(il2.iloc[i]) and np.isfinite(il1.iloc[i]):
            a,b=int(il2.iloc[i]),int(il1.iloc[i])
            if a<b: neckline.iloc[i]=h.iloc[a:b+1].max()
    sig["004"]=(l1>=1.01*l2)&(l1<=1.08*l2)&((il1-il2)>=10)&((il1-il2)<=60)&(c>neckline)&(c.shift(1)<=neckline)&(c>ma50)
    left=h.shift(40).rolling(40).max(); bottom=l.shift(10).rolling(30).min(); right=h.shift(5).rolling(15).max()
    depth=1-_div(bottom,left); rim=pd.concat([left,right],axis=1).min(axis=1)
    sig["005"]=(depth>=.10)&(depth<=.35)&(right>=.9*left)&(right<=1.1*left)&(priorl(5)>bottom+.5*(rim-bottom))&((_div(priorh(5),priorl(5))-1)<=.12)&(c>priorh(5))&(c.shift(1)<=priorh(5).shift(1))
    sig["006"]=(_div(c.shift(20),c.shift(60))>=1.20)&((_div(priorh(20),priorl(20))-1)<=.15)&(c>priorh(20))&trend
    sig["007"]=(_div(c.shift(10),c.shift(50))>=1.80)&((_div(priorh(10),priorl(10))-1).between(.05,.25))&(c>priorh(10))&(rvol>=1.2)
    sig["008"]=(_div((h1-h2).abs(),h2)<=.03)&(l1>=1.02*l2)&((pos-il1)<=20)&(c>priorh(30))&(rvol>=1.0)
    # 009 blocked: recent data's first row must never be mistaken for IPO date.
    sig["010"]=(l<priorl(60))&(c>priorl(60))&(c>o)&((_div(priorh(60),priorl(60))-1)<=.35)
    p30=priorh(30)
    sig["011"]=(l1>=1.01*l2)&((pos-il1)<=10)&(c>=.94*p30)&(c<.995*p30)&(c>h.shift(1))&trend
    sig["012"]=((_div(priorh(10),priorl(10))-1)<=.06)&(c>=.97*priorh(252))&(c<=priorh(252))&(c>c.shift(1))
    breakout=(c>priorh(20))&(c.shift(1)<=priorh(20).shift(1))
    lastlevel=_known_event(breakout,priorh(20)); lastpos=_known_event(breakout,pos)
    sig["013"]=((pos-lastpos).between(2,15))&(c.shift(1)<lastlevel)&(c>lastlevel)&(priorl(5)>=.95*lastlevel)
    sig["014"]=(c>priorh(40))&(c.shift(1)<=priorh(40).shift(1))&(rvol>=1.2)&(close_loc>=.6)&((_div(priorh(20),priorl(20))-1)<=.15)
    sig["015"]=_first_retest(breakout,priorh(20),o,l,c,v,vm)
    whigh=w.high.shift(1).rolling(12).max(); wb=(w.close>whigh)&(w.close.shift(1)<=whigh.shift(1))
    sig["016"]=_weekly_event(wb,dates,ix)&(c>e20)
    bh=_known_event(breakout,h); bl=_known_event(breakout,l)
    sig["017"]=((pos-lastpos).between(2,5))&(priorh(2)<=1.01*bh)&(priorl(2)>=bl)&(c>bh)&(c.shift(1)<=bh)
    inner=(c>priorh(10))&(priorh(10)<.98*priorh(60))
    sig["018"]=(inner.shift(1).rolling(15).max()==1)&(c>priorh(60))&((_div(priorh(60),priorl(60))-1)<=.30)
    month_hi=bars.high.groupby(bars.index.to_period("M")).max()
    prev_month=pd.Series((dates.to_period("M")-1).map(month_hi).to_numpy(),index=ix)
    sig["019"]=(c>prev_month)&(c.shift(1)<=prev_month)&((_div(priorh(10),priorl(10))-1)<=.10)
    hslope=_div(h1-h2,ih1-ih2); line=h1+hslope*(pos-ih1)
    sig["020"]=(h1<h2)&((ih1-ih2).between(5,60))&((pos-ih1)<=30)&(c>line)&(c.shift(1)<=line-hslope)&(c>ma50)
    sig["021"]=(c>priorh(20))&(rvol>=1.5)&trend
    sig["022"]=(tv>=2*tv.shift(1).rolling(20).mean())&(close_loc>=.8)&(c>priorh(10))
    if {"delivery_quantity", "delivery_percentage"}.issubset(x.columns):
        delivered = pd.to_numeric(x.delivery_quantity, errors="coerce")
        delivery_pct = pd.to_numeric(x.delivery_percentage, errors="coerce")
        quantity_baseline = delivered.shift(1).rolling(20, min_periods=20).median()
        percentage_baseline = delivery_pct.shift(1).rolling(20, min_periods=20).median()
        delivery_signal = (
            delivered.gt(1.25 * quantity_baseline)
            & delivery_pct.gt(1.25 * percentage_baseline)
            & tv.shift(1).rolling(20, min_periods=20).median().ge(100_000_000)
        )
        # Both source cards specify the same setup and execution rule.
        sig["023"] = delivery_signal
        sig["024"] = delivery_signal.copy()
    sig["025"]=(c>e20)&(e20>e50)&(v.shift(1).rolling(3).mean()<=.70*v.shift(4).rolling(20).mean())&(c.shift(1)<c.shift(4))&(c>priorh(3))&(rvol>=1.3)&(priorl(3)>=.9*priorh(10))
    upvol=(v>=1.5*vm)&(c>c.shift(1))
    sig["026"]=(upvol.shift(1).rolling(10).sum()>=3)&(c>priorh(20))
    obv=(np.sign(c.diff()).fillna(0)*v).cumsum()
    obvlead=(obv>obv.shift(1).rolling(20).max())&(c<=priorh(20))
    sig["027"]=(obvlead.shift(1).rolling(5).max()==1)&(c>priorh(20))
    ad=(_div(2*c-h-l,span).fillna(0)*v).cumsum()
    ad1=pd.Series(np.nan,index=ix); ad2=ad1.copy()
    for i in range(len(x)):
        if np.isfinite(il1.iloc[i]):ad1.iloc[i]=ad.iloc[int(il1.iloc[i])]
        if np.isfinite(il2.iloc[i]):ad2.iloc[i]=ad.iloc[int(il2.iloc[i])]
    sig["028"]=(l1<.99*l2)&(ad1>ad2)&((pos-il1)<=15)&(c>priorh(5))
    lower=pd.concat([o,c],axis=1).min(axis=1)-l
    sig["029"]=(l<=1.02*priorl(20))&(c>o)&(lower>=.6*span)&(close_loc>=.7)&(rvol>=2)
    sig["030"]=_first_retest(breakout&(rvol>=2),priorh(20),o,l,c,v,vm,low_volume=True)
    spread=_div((e9-e21).abs(),e21)
    sig["031"]=_cross(e9,e21)&(spread.shift(1).rolling(5).max()<.015)&(e50>e50.shift(10))
    cross2050=_cross(e20,e50)
    sig["032"]=cross2050&((e20<e50).shift(1).rolling(20).sum()==20)
    # First EMA20 pullback after a known EMA20/EMA50 crossover and separation.
    s33=pd.Series(False,index=ix); active=None; separated=False
    for i in range(len(x)):
        if active is not None:
            if i-active>30 or c.iloc[i]<e50.iloc[i]: active=None; separated=False
            elif i>active:
                had_separated = separated
                if c.iloc[i]>=1.02*e20.iloc[i]:separated=True
                if had_separated and .98*e20.iloc[i]<=l.iloc[i]<=1.01*e20.iloc[i] and c.iloc[i]>e20.iloc[i] and c.iloc[i]>o.iloc[i]:
                    s33.iloc[i]=True;active=None;separated=False
        if active is None and bool(cross2050.iloc[i]):active=i;separated=False
    sig["033"]=s33
    rsi14=_rsi(c,14)
    sig["034"]=(e10>e20)&(e20>e50)&(e50>e50.shift(10))&(rsi14.between(45,60))&(rsi14.shift(1).rolling(5).min()<=50)&(c.between(e20,1.05*e20))&(c>h.shift(1))
    sig["035"]=(ma50>ma50.shift(10))&(c.shift(1)<ma50.shift(1))&(c>ma50)&(l>=.95*ma50)
    sig["036"]=((c<ma200).shift(1).rolling(30).sum()>=20)&_cross(c,ma200)
    ds=ma50-ma50.shift(10); turn=(ds>0)&(ds.shift(1)<=0)
    sig["037"]=(turn.rolling(5).max()==1)&(ds>0)&(c>priorh(5))
    em=pd.concat([e5,e10,e20,e50],axis=1); ribbon=_div(em.max(axis=1)-em.min(axis=1),e50)
    sig["038"]=(ribbon.shift(1).rolling(5).max()<=.03)&(ribbon>ribbon.shift(1))&(e5>e10)&(e10>e20)&(e20>e50)&(c>priorh(10))
    emc=pd.concat([e20,e50,_ema(c,200)],axis=1); top=emc.max(axis=1); bot=emc.min(axis=1)
    gap=(o>1.005*top.shift(1))&(_div(top.shift(1),bot.shift(1))<=1.03)&emc.notna().all(axis=1).shift(1).fillna(False)
    gp=_known_event(gap,pos); gl=_known_event(gap,l); gt=_known_event(gap,top)
    sig["039"]=(pos-gp==2)&(l.rolling(3).min()>=gl)&(c>gt)&(c>o)
    wsma=w.close.rolling(10).mean(); wup=(wsma>wsma.shift(2))
    lev10=_project_weekly(wsma,dates,ix); up10=_project_weekly(wup,dates,ix).fillna(False).astype(bool)
    sig["040"]=up10&(l.shift(1)<=1.02*lev10.shift(1))&(l>=.97*lev10)&(c>h.shift(1))&(c>=lev10)
    peak5=h.shift(5)
    sig["041"]=(_div(c.shift(5),c.shift(25))>=1.12)&(c.shift(1).between(.90*peak5,.97*peak5))&(c>h.shift(1))&(c>e20)
    sig["042"]=ordered&(h1<h2)&(l1>1.01*l2)&((il1-ih2).between(5,20))&((pos-il1)<=7)&(c>priorh(3))&trend
    sig["043"]=(_div(c.shift(4),c.shift(24))>=1.12)&(c.shift(1)<c.shift(4))&(_div(priorh(3)-priorl(3),c.shift(4))<=.08)&(v.shift(1).rolling(3).mean()<=.8*v.shift(4).rolling(20).mean())&(c>priorh(3))&(c>e20)
    sig["044"]=(_div(c.shift(10),c.shift(30))>=1.12)&(h1<h2)&(l1<l2)&((ih1-ih2).between(3,15))&(c>line)&(c.shift(1)<=line-hslope)&(c>e50)
    support=h.shift(20).rolling(40).max()
    sig["045"]=(_div(c.shift(5),c.shift(25))>=1.12)&(l.between(.98*support,1.02*support))&(c>support)&(c>o)&trend
    impulse=(span>=1.5*atr.shift(1))&(c>o)&(close_loc>=.8)&(rvol>=1.5)
    impmid=_known_event(impulse,(h+l)/2); imppos=_known_event(impulse,pos)
    sig["046"]=((pos-imppos).between(3,15))&(l.between(.98*impmid,1.02*impmid))&(c>impmid)&(c>o)
    sig["047"]=trend&(_div(c.shift(1),priorh(10)).between(.90,.97))&(h>h.shift(1))&(l<l.shift(1))&(c>o)&(c>h.shift(1))&(l>=ma50)
    sig["048"]=(_div(c.shift(10),c.shift(30))>=1.12)&((_div(priorh(10),priorl(10))-1)<=.08)&(c>=.97*priorh(20))&(c>priorh(5))
    wb_level=whigh.where(wb).ffill(); wl=_project_weekly(wb_level,dates,ix)
    wb_time=pd.Series(w.index.astype("int64"),index=w.index).where(wb).ffill(); wt=_project_weekly(wb_time,dates,ix)
    cal_age=pd.Series(dates.astype("int64"),index=ix)-wt
    sig["049"]=(cal_age>0)&(cal_age<=42*24*3600*1e9)&(l.between(.98*wl,1.02*wl))&(c>wl)&(c>o)&(c>e20)
    if benchmark is None or "close" not in benchmark:
        sig["050"]=None
    else:
        bd=_dates(benchmark); bc=pd.Series(pd.to_numeric(benchmark["close"],errors="coerce").to_numpy(),index=bd)
        # Exact-date join. Missing benchmark sessions are not silently filled.
        b=pd.Series(bc.reindex(dates).to_numpy(),index=ix)
        rs=_div(c,c.shift(63))-_div(b,b.shift(63))
        sig["050"]=(rs>=.05)&(_div(b,b.shift(5))<=.98)&(l.rolling(5).min()>=l.shift(5).rolling(20).min())&(c>h.shift(1))&(c>ma50)
    sig["051"]=(span<=span.shift(1).rolling(6).min())&(c>e50)
    inside=(h<h.shift(1))&(l>l.shift(1))
    sig["052"]=inside&(c>e50)&(e50>e50.shift(10))
    sig["053"]=inside&inside.shift(1).fillna(False)&(c>e50)
    mean20=c.rolling(20).mean(); sd20=c.rolling(20).std(ddof=0); upper=mean20+2*sd20; lowerbb=mean20-2*sd20
    bw=_div(4*sd20,mean20)
    sig["054"]=(bw.shift(1)<=bw.shift(2).rolling(252).quantile(.10))&(c>upper)&(bw>bw.shift(1))
    squeeze=(upper<e20+1.5*atr)&(lowerbb>e20-1.5*atr)
    sig["055"]=squeeze.shift(1).fillna(False)&(~squeeze)&(c>upper)&(c>e20)
    rv=c.pct_change(fill_method=None).rolling(20).std(ddof=0)
    sig["056"]=(c>priorh(20))&(rv.shift(1)<=rv.shift(2).rolling(252).quantile(.20))
    sig["057"]=(atrn.shift(1)<=atrn.shift(2).rolling(252).quantile(.20))&(tr>=1.5*atr.shift(1))&(c>o)&(c>priorh(5))
    wi=(w.high<w.high.shift(1))&(w.low>w.low.shift(1))
    sig["058"]=_weekly_event(wi,dates,ix)&(c>e50)
    sig["059"]=((_div(priorh(10),priorl(10))-1)<=.08)&(atrn.shift(1)<=atrn.shift(2).rolling(252).quantile(.20))&(o>priorh(10))&(c>=o)
    sig["060"]=(_div(span,c).shift(1).rolling(5).max()<=.025)&(_div(c,c.shift(1))>=1.03)&(c>priorh(10))&(rvol>=1.5)
    valid=(c>0)&(o>0)&(h>=pd.concat([o,c,l],axis=1).max(axis=1))&(l<=pd.concat([o,c,h],axis=1).min(axis=1))&(v>=0)&(tv>=0)
    out={}
    for key,value in sig.items():
        out[key]=None if value is None else (value.fillna(False).astype(bool)&valid).set_axis(original_index)
    return out
