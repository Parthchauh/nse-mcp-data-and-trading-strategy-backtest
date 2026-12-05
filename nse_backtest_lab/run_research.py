"""Offline runner for documented research variants; never downloads prices.

Requires an explicit verified Nifty 500 universe and normalized, action-audited
raw EQ bars. It deliberately has no fallback to the 50-stock data-quality probe.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import time
from dataclasses import asdict
from pathlib import Path
import numpy as np
import pandas as pd
from engine import BacktestConfig, run_backtest, validate_bars
from strategies_001_060 import generate_signals as first_signals
from strategies_061_120 import generate_signals as second_signals

ROOT = Path(__file__).resolve().parent


def read_frame(path):
    if str(path).lower().endswith('.parquet'):
        return pd.read_parquet(path)
    return pd.read_csv(path)


def load_membership(path, mode):
    frame = read_frame(path).rename(columns={'Symbol': 'instrument', 'symbol': 'instrument'})
    if 'instrument' not in frame:
        raise ValueError('Universe needs instrument or Symbol column')
    frame['instrument'] = frame.instrument.astype(str).str.strip().str.upper()
    if mode == 'point_in_time':
        if not {'effective_from','effective_to'}.issubset(frame):
            raise ValueError('Historical membership needs effective_from and effective_to')
        for key in ('effective_from','effective_to'):
            frame[key] = pd.to_datetime(frame[key], errors='raise')
        if frame[['effective_from','effective_to']].isna().any().any():
            raise ValueError('Historical membership intervals cannot be missing')
        if frame.effective_to.lt(frame.effective_from).any():
            raise ValueError('Invalid historical membership interval')
    else:
        if frame.instrument.duplicated().any():
            raise ValueError('Duplicate current constituents')
        if mode == 'current_snapshot' and len(frame) != 500:
            raise ValueError('Current-snapshot mode requires a verified 500-stock list; do not substitute arbitrary NSE stocks')
    return frame


def eligible_dates(stock, membership, mode):
    if mode in ('current_snapshot', 'current_snapshot_pilot'):
        return pd.Series(True, index=stock.index)
    intervals = membership[membership.instrument.eq(stock.instrument.iloc[0])]
    keep = pd.Series(False,index=stock.index)
    for row in intervals.itertuples():
        keep |= stock.date.between(row.effective_from,row.effective_to)
    return keep


def normalize_features(stock, actions):
    """Causal forward normalization: no future corporate action changes a past bar."""
    stock = stock.sort_values('date').reset_index(drop=True).copy()
    factor = pd.Series(1., index=pd.DatetimeIndex(stock.date))
    if len(actions):
        events = actions[actions.instrument.eq(stock.instrument.iloc[0])].groupby('date').price_factor.prod()
        factor = events.reindex(factor.index.union(events.index)).fillna(1.).cumprod().reindex(factor.index)
    stock['action_factor'] = factor.to_numpy()
    for field in ('open','high','low','close'):
        stock[field] = stock[field] / stock.action_factor
    stock['volume'] = stock.volume * stock.action_factor
    if 'delivery_quantity' in stock:
        stock['delivery_quantity'] = stock.delivery_quantity * stock.action_factor
    return stock


def run(args):
    started = time.monotonic()
    membership = load_membership(args.universe,args.universe_mode)
    raw = read_frame(args.bars)
    if 'series' not in raw:
        raise ValueError('Bars require the original exchange series')
    if not raw.series.eq('EQ').all():
        if not getattr(args, "allow_non_eq_marks", False) or 'can_trade' not in raw:
            raise ValueError('Non-EQ data requires explicitly audited valuation-only rows')
        ineligible = raw.loc[raw.series.ne('EQ'), 'can_trade'].astype(str).str.lower().eq('false')
        if not ineligible.all():
            raise ValueError('Non-EQ valuation rows must have can_trade=false')
    bars = validate_bars(raw)
    members = set(membership.instrument)
    missing = members - set(bars.instrument)
    if missing:
        raise ValueError(f'Missing price history for {len(missing)} universe members: {sorted(missing)[:20]}')
    bars = bars[bars.instrument.isin(members)].copy()
    bars = bars[bars.date.le(pd.Timestamp(args.end))]
    actions = read_frame(args.actions)
    if not {'instrument','date','price_factor','dividend_per_share'}.issubset(actions):
        raise ValueError('Actions need instrument,date,price_factor,dividend_per_share, even for an explicitly verified empty action file')
    actions['date'] = pd.to_datetime(actions.date,errors='raise')
    if 'action_type' in actions:
        unsupported = ~actions.action_type.isin(['SPLIT','BONUS','DIVIDEND','NONE'])
        if unsupported.any():
            raise ValueError('Unmodeled corporate actions require resolution before simulation')
    if actions.price_factor.isna().any() or actions.price_factor.le(0).any():
        raise ValueError('Invalid corporate-action price factor')
    sessions_frame = read_frame(args.sessions)
    sessions = pd.DatetimeIndex(pd.to_datetime(sessions_frame['date'])).unique().sort_values()
    in_range_actions = actions[actions.date.between(bars.date.min(),bars.date.max())]
    if not pd.DatetimeIndex(in_range_actions.date).isin(sessions).all():
        raise ValueError('An in-range action ex-date is absent from the session calendar; resolve it before feature/engine adjustment')
    boundaries = read_frame(args.coverage) if args.coverage else pd.DataFrame()
    if len(boundaries) and not {'instrument','boundary','date','reason','evidence_reference'}.issubset(boundaries):
        raise ValueError('Boundary audit needs instrument,boundary,date,reason,evidence_reference')
    if len(boundaries):
        boundaries['date'] = pd.to_datetime(boundaries.date,errors='raise')
    benchmark = read_frame(args.benchmark) if args.benchmark else None
    if benchmark is not None:
        benchmark['date'] = pd.to_datetime(benchmark.date)
        expected_benchmark = sessions[(sessions>=pd.Timestamp(args.start))&(sessions<=pd.Timestamp(args.end))]
        if not expected_benchmark.isin(pd.DatetimeIndex(benchmark.date)).all():
            print('Benchmark-dependent strategies BLOCKED: benchmark does not cover the full requested window.',flush=True)
            benchmark = None
    frames = []
    coverage = []
    for name, stock in bars.groupby('instrument',sort=True):
        stock = normalize_features(stock,actions)
        for kind,actual,required in [('start',stock.date.min(),pd.Timestamp(args.start)),
                                      ('end',stock.date.max(),pd.Timestamp(args.end))]:
            incomplete = actual>required if kind=='start' else actual<required
            if incomplete:
                evidence = boundaries[(boundaries.instrument.eq(name)) & (boundaries.boundary.eq(kind)) &
                                      boundaries.date.eq(actual)] if len(boundaries) else pd.DataFrame()
                if evidence.empty or evidence.reason.fillna('').eq('').any() or evidence.evidence_reference.fillna('').eq('').any():
                    raise ValueError(f'{name}: unexplained {kind} boundary {actual.date()}; supply audited listing/delisting/continuity evidence')
        expected = sessions[(sessions>=stock.date.min())&(sessions<=stock.date.max())]
        holes = expected.difference(pd.DatetimeIndex(stock.date))
        coverage.append({'instrument':name,'rows':len(stock),
                         'first_date':str(stock.date.min().date()),
                         'last_date':str(stock.date.max().date()),
                         'missing_internal_sessions':len(holes)})
        stock['eligible'] = eligible_dates(stock,membership,args.universe_mode)
        stock['warmup_complete'] = np.arange(len(stock)) >= 260
        stock['momentum60'] = stock.close.pct_change(60,fill_method=None)
        frames.append(stock)
    if any(x['missing_internal_sessions'] for x in coverage):
        raise ValueError('Internal session gaps detected; resolve source gaps or supply audited tradability records before this strict full-universe run')
    features = pd.concat(frames,ignore_index=True)
    rank_source = features.momentum60.where(features.eligible & features.can_trade)
    features['rs_rank'] = rank_source.groupby(features.date).rank(pct=True)
    plans = {f'{i:03d}':[] for i in range(1,121)}
    supported = set()
    start = pd.Timestamp(args.start)
    end = pd.Timestamp(args.end)
    for name, stock in features.groupby('instrument',sort=True):
        stock = stock.sort_values('date').reset_index(drop=True)
        signals = first_signals(stock,benchmark) | second_signals(stock,benchmark)
        tr = pd.concat([stock.high-stock.low,
                        (stock.high-stock.close.shift()).abs(),
                        (stock.low-stock.close.shift()).abs()],axis=1).max(axis=1)
        atr = tr.rolling(20,min_periods=20).mean()
        trigger = stock.high * 1.001
        stop = pd.concat([stock.low*.999,trigger-1.5*atr],axis=1).max(axis=1)
        liquid = stock.turnover.shift(1).rolling(20,min_periods=20).median().ge(100_000_000)
        base = (stock.eligible & stock.warmup_complete & liquid & stock.date.between(start,end)
                & stock.can_trade & stop.gt(0) & stop.lt(trigger))
        for strategy_id,mask in signals.items():
            if mask is None:
                continue
            supported.add(strategy_id)
            chosen = mask.fillna(False) & base
            if chosen.any():
                p = pd.DataFrame({'instrument':name,'date':stock.loc[chosen,'date'],
                                  'entry_type':'buy_stop',
                                  'trigger':(trigger*stock.action_factor)[chosen],
                                  'stop':(stop*stock.action_factor)[chosen],
                                  'rank':stock.loc[chosen,'momentum60'].fillna(0),
                                  'strategy_id':strategy_id,'valid_for':3,
                                  'max_holding_sessions':20,'target_r':2.0})
                plans[strategy_id].append(p)
    output = Path(args.output)
    output.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(coverage).to_csv(output/'input_coverage.csv',index=False)
    config = BacktestConfig(fee_bps_per_side=getattr(args, "fee_bps", 15.), slippage_bps_per_side=args.slippage_bps,
                           risk_fraction=getattr(args, "risk_fraction", .005),
                           fractional_action_policy='cash_in_lieu_at_open')
    source_registry = json.loads((ROOT/'strategy_registry.json').read_text())
    if isinstance(source_registry,dict):
        source_registry = source_registry.get('strategies',source_registry.get('registry',[]))
    names = {str(r.get('id',r.get('strategy_id'))).zfill(3):r.get('name',r.get('strategy_name')) for r in source_registry}
    summaries=[]
    for number in range(1,121):
        sid=f'{number:03d}'
        if args.strategy_ids and sid not in args.strategy_ids:
            summaries.append({'strategy_id':sid,'name':names.get(sid),'status':'NOT_SELECTED_FOR_THIS_RUN'})
            continue
        if sid not in supported:
            summaries.append({'strategy_id':sid,'name':names.get(sid),'status':'BLOCKED_REQUIRED_DATA'})
            continue
        orders = pd.concat(plans[sid],ignore_index=True) if plans[sid] else pd.DataFrame(columns=['instrument','date','stop'])
        result = run_backtest(bars,orders,config,sessions=sessions,actions=actions)
        curve = result.equity[result.equity.date.between(start,end)].copy()
        if curve.empty:
            raise ValueError('No equity observations inside the requested study period')
        summary = dict(result.summary)
        final_equity=float(curve.equity.iloc[-1]);years=(curve.date.iloc[-1]-curve.date.iloc[0]).days/365.25
        summary.update({'strategy_id':sid,'name':names.get(sid),'status':'RESEARCH_VARIANT_SIMULATED',
                        'study_start':str(curve.date.iloc[0].date()),'study_end':str(curve.date.iloc[-1].date()),
                        'cagr_pct':((final_equity/config.initial_cash)**(1/years)-1)*100 if years>=1 else None,
                        'signal_count':len(orders),'universe_mode':args.universe_mode})
        folder=output/sid;folder.mkdir(exist_ok=True)
        curve.to_csv(folder/'equity.csv',index=False)
        result.trades.to_csv(folder/'trades.csv',index=False)
        result.orders.to_csv(folder/'order_log.csv',index=False)
        result.open_positions.to_csv(folder/'open_positions.csv',index=False)
        (folder/'summary.json').write_text(json.dumps(summary,indent=2,default=str))
        summaries.append({k:v for k,v in summary.items() if not isinstance(v,(dict,list))})
        print(sid,summary['status'],'closed trades',summary['closed_trades'],flush=True)
    pd.DataFrame(summaries).to_csv(output/'strategy_results.csv',index=False)
    manifest={'configuration':asdict(config),'arguments':vars(args),
              'runtime_seconds':time.monotonic()-started,
              'method':'fixed research interpretations; common next-session signal-high buy-stop; no optimization',
              'warmup':'260 observed bars; no invented pre-availability observations',
              'code_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.glob('*.py')},
              'input_sha256':{str(p):hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in [args.bars,args.universe,args.actions,args.sessions,args.coverage,args.benchmark] if p}}
    (output/'run_manifest.json').write_text(json.dumps(manifest,indent=2,default=str))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('bars','universe','actions','sessions'):
        parser.add_argument('--'+name,required=True)
    parser.add_argument('--universe-mode',choices=['current_snapshot','point_in_time','current_snapshot_pilot'],required=True)
    parser.add_argument('--benchmark')
    parser.add_argument('--coverage',help='Audited evidence for listing/delisting/series boundaries within the study period')
    parser.add_argument('--start',default='2021-12-06')
    parser.add_argument('--end',default='2026-12-04')
    parser.add_argument('--allow-non-eq-marks',action='store_true')
    parser.add_argument('--risk-fraction',type=float,default=.005)
    parser.add_argument('--fee-bps',type=float,default=15.)
    parser.add_argument('--slippage-bps',type=float,default=10.)
    parser.add_argument('--strategy-ids',nargs='*',help='Optional subset for explicit debugging; omitted means all 120 IDs')
    parser.add_argument('--output',default=str(ROOT/'results'))
    run(parser.parse_args())
