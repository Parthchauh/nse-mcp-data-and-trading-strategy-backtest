"""Collect the frozen 2021 liquidity cohort from official read-only NSE MCP."""
from __future__ import annotations
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import pandas as pd
from mcp_client import call_tool, DATA

START = '2021-12-06'
END = '2026-12-04'


def fetch_symbol(symbol, *, output=None):
    start_time = time.monotonic()
    out = output if output is not None else DATA / 'symbols'
    try:
        actions = call_tool('get_corporate_actions',
                            {'symbol': symbol, 'fromDate': START, 'toDate': END})
    except Exception as exc:
        actions = {'error': f'{type(exc).__name__}: {exc}'}
    out.mkdir(parents=True, exist_ok=True)
    (out / f'{symbol}_actions.json').write_text(json.dumps(actions, indent=2))
    rows, notes, windows = [], [], []
    end = pd.Timestamp(END)
    for chunk in range(24):
        if end < pd.Timestamp(START):
            break
        args = {'symbol': symbol, 'months': 3, 'endDate': end.strftime('%Y-%m-%d')}
        result = call_tool('get_stock_history', args)
        if not isinstance(result, dict):
            raise ValueError(f'{symbol}: unexpected history envelope')
        new = result.get('data', [])
        windows.append({'requested_end': args['endDate'],
                        'from': result.get('from_date'), 'to': result.get('to_date'),
                        'rows': len(new), 'error': result.get('error'),
                        'warning': result.get('warning')})
        rows.extend(new)
        if result.get('warning'):
            notes.append(str(result['warning']))
        # The provider cursor has been observed skipping actual sessions across
        # a storage boundary. Continue from the earliest RETURNED observation.
        actual_dates = [pd.Timestamp(row['date']) for row in new if row.get('date')]
        new_end = (min(actual_dates) - pd.Timedelta(days=1) if actual_dates else
                   end - pd.DateOffset(months=3))
        if new_end >= end:
            raise ValueError(f'{symbol}: non-decreasing pagination')
        end = new_end
        if (chunk+1) % 5 == 0:
            print(f'FETCH {symbol}: {chunk+1} windows, {len(rows)} raw rows', flush=True)
    if end >= pd.Timestamp(START):
        raise ValueError(f'{symbol}: pagination did not cover the requested start')
    frame = pd.DataFrame(rows)
    if len(frame):
        frame = frame[frame['date'].between(START, END)].sort_values(['date','series'])
        frame.to_csv(out / f'{symbol}_raw.csv.gz', index=False, compression='gzip')
    receipt = {'symbol': symbol, 'rows': len(frame), 'windows': windows,
               'warnings': notes, 'actions_error': actions.get('error') if isinstance(actions,dict) else 'unexpected envelope',
               'actions_warning': actions.get('warning') if isinstance(actions,dict) else None,
               'elapsed_seconds': round(time.monotonic()-start_time,2)}
    (out / f'{symbol}_receipt.json').write_text(json.dumps(receipt, indent=2))
    return receipt


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    universe = call_tool('get_top_by_volume', {'date': START, 'n': 50, 'sortBy': 'value'})
    if universe.get('date') != START:
        raise ValueError('Universe date differs from frozen study start')
    (DATA / 'universe_20211206.json').write_text(json.dumps(universe, indent=2))
    symbols = [x['symbol'] for x in universe['stocks'] if x.get('series') == 'EQ']
    results = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending = {pool.submit(fetch_symbol, symbol): symbol for symbol in symbols}
        for future in as_completed(pending):
            symbol = pending[future]
            try:
                result = future.result()
            except Exception as exc:
                result = {'symbol': symbol, 'fatal_error': type(exc).__name__+': '+str(exc)}
            results.append(result)
            (DATA / 'download_manifest.json').write_text(json.dumps(results, indent=2))
            print('COMPLETE', symbol, 'rows',result.get('rows'), 'error',result.get('fatal_error'), flush=True)
    print('DOWNLOAD_FINISHED',len(results),flush=True)


if __name__ == '__main__':
    main()
