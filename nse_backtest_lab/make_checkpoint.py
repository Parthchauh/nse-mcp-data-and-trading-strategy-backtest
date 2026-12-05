"""Export the download checkpoint and real-data pilot with reproducible source files."""
from __future__ import annotations

import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUTPUT = Path.cwd() / "deliverables"
OUTPUT.mkdir(exist_ok=True)


def combine_pilot_results():
    names = pd.read_csv(ROOT / "strategy_execution_status.csv", dtype={"strategy_id": str})
    daily = pd.read_csv(DATA / "pilot/results/strategy_results.csv", dtype={"strategy_id": str})
    index = pd.read_csv(DATA / "pilot/benchmark_results/strategy_results.csv", dtype={"strategy_id": str})
    daily = daily[daily.status.eq("RESEARCH_VARIANT_SIMULATED")].copy()
    daily["pilot_window"] = "Daily stock history"
    index = index[index.status.eq("RESEARCH_VARIANT_SIMULATED")].copy()
    index["pilot_window"] = "Shorter Nifty 500 benchmark window"
    results = pd.concat([daily, index]).drop(columns=["name"])
    assert results.strategy_id.nunique() == len(results) == 91
    table = names.merge(results, on="strategy_id", how="left", validate="one_to_one")
    table["status"] = table.status.fillna("BLOCKED_REQUIRED_DATA")
    table["full_nifty500_run_status"] = "NOT_RUN_FULL_UNIVERSE_INPUTS_INCOMPLETE"
    table.to_csv(OUTPUT / "NSE_120_Strategy_Pilot_Results.csv", index=False)
    assert len(table) == 120 and table.status.eq("BLOCKED_REQUIRED_DATA").sum() == 29
    return daily, index


def make_zip():
    daily, index = combine_pilot_results()
    manifest = json.loads((DATA / "nifty500/download_manifest.json").read_text())
    roster = pd.read_csv(DATA / "nifty500_constituents.csv", dtype=str)
    completed = {s: r for s, r in manifest["symbols"].items() if r.get("rows", 0) > 0}
    rows = sum(r["rows"] for r in completed.values())
    normalized = pd.read_csv(DATA / "pilot/prices.csv.gz")
    pilot_members = sorted(normalized.instrument.unique())
    public_receipt = io.StringIO()
    writer = csv.writer(public_receipt)
    writer.writerow(["symbol", "current_series", "download_status", "raw_rows",
                     "windows_with_provider_errors", "corporate_action_status"])
    for item in roster.itertuples(index=False):
        record = manifest["symbols"].get(item.Symbol)
        if not record:
            writer.writerow([item.Symbol, item.Series, "PENDING_AT_CHECKPOINT", "", "", ""])
            continue
        status = "RAW_ROWS_SAVED_VALIDATION_PENDING" if item.Symbol in completed else "NO_ROWS_OR_ERROR"
        writer.writerow([item.Symbol, item.Series, status, record.get("rows", 0),
                         sum(bool(w["error"]) for w in record.get("windows", [])),
                         "ERROR" if record.get("actions_error") else "RESPONSE_SAVED"])

    report = f"""# NSE Nifty 500 download and strategy pilot

Checkpoint UTC: {datetime.now(timezone.utc).isoformat(timespec='seconds')}.

## Official current-constituent snapshot

The exact same 500-symbol, 500-ISIN file was obtained from NSE's archive and NSE
Indices. Its SHA-256 is `{manifest['roster_sha256']}`. The snapshot has
495 EQ, 3 RR and 2 BE entries. The roster is a current snapshot applied to a
historical date range and does not establish historical membership.

- Requested daily price range: {manifest['start']} through {manifest['end']}.
- New downloads at checkpoint: {len(completed)} constituents with saved raw
  CSVs and {rows:,} observations across the series returned by NSE.
- See `data/nifty500/checkpoint_coverage.csv` for all 500 names. A saved raw file
  can be shorter than five years. Some requests returned symbol or history
  errors. Historical identity, venue series, corporate actions and the observed
  calendar need validation before a full-universe backtest.
- The raw JSON cache includes completed requests for additional in-progress
  symbols. There is no claim that the complete 500-security dataset is in this ZIP.
- Full-size Nifty 500 price benchmark coverage obtained through the MCP spans
  7 October 2024 through 4 December 2026. It is a price index.
- A historical breadth probe returned exchange-wide daily advance/decline
  counts in 2021 and 2026. These counts do not identify the point-in-time
  Nifty 500 breadth required by the strategy rules. The equal-weight index
  probe returned 2026 data and no data for the tested 2021 window.

## Six-stock pilot with real NSE data

Symbols: {', '.join(pilot_members)}. The cohort consists of current constituents
for which the original NSE MCP data-quality probe had contiguous normal-market
EQ bars and parseable corporate actions. It is selected for data availability.

- {len(daily)} variants simulated from 6 December 2021 through 4 December 2026,
  with a 260-observation warm-up before entries. These variants produced
  {int(daily.closed_trades.sum()):,} closed trades summed across independent
  strategy simulations.
- {len(index)} benchmark-dependent variants simulated from 2 June 2025 through
  4 December 2026 with the available index history and warm-up. These variants
  produced {int(index.closed_trades.sum()):,} closed trades summed across simulations.
- 29 registry entries remain blocked. The strategy CSV gives the exact input
  needed for each one, including historical sector or breadth data, point-in-time
  events, IPO data, delivery history and intraday volume-at-price.
- No complete 500-stock backtest was run. The pilot results mix two explicitly
  tagged test windows and should not be used to rank all variants together.

The pilot reuses the saved numerical rules and portfolio engine. Common
execution and risk assumptions are documented in the run manifests and the
original research README. Fees and slippage total an assumed 25 basis points
per side. Dividends are tracked as receivables when payment dates are missing.
Same-day split and bonus factors are compounded into one event. The observed
session reference was cross-checked against TCS and ICICIBANK, without independent
exchange-calendar certification.

## Checkpoint files and reproduction

Run commands from inside this ZIP's `nse_backtest_lab` directory after extraction
and dependency installation from `requirements.txt`. Use the existing manifest
and request cache to continue the official NSE MCP collection.

```bash
python -m unittest discover -p "test_*.py" -q
python fetch_nifty500.py
python run_research.py --bars data/pilot/prices.csv.gz --universe data/pilot/universe.csv --actions data/pilot/actions.csv --sessions data/pilot/sessions.csv --universe-mode current_snapshot_pilot --output pilot_reproduced
python run_research.py --bars data/pilot/prices.csv.gz --universe data/pilot/universe.csv --actions data/pilot/actions.csv --sessions data/pilot/sessions.csv --universe-mode current_snapshot_pilot --benchmark data/index_nifty500.csv --start 2025-06-02 --strategy-ids 050 061 090 112 113 115 116 120 --output benchmark_pilot_reproduced
```

The pilot equity curves, trades, individual summaries and input manifests are
under `data/pilot/results` and `data/pilot/benchmark_results`.
The download files and corporate-action responses are under `data/nifty500`.
The strict full-universe runner requires audited data files per `README.md`.
"""
    archive_path = OUTPUT / "NSE_Nifty500_Download_Checkpoint_and_Pilot.zip"
    with ZipFile(archive_path, "w", ZIP_DEFLATED) as archive:
        prefix = "nse_backtest_lab/"
        archive.writestr(prefix + "CHECKPOINT.md", report)
        archive.writestr(prefix + "data/nifty500/checkpoint_coverage.csv", public_receipt.getvalue())
        archive.writestr(prefix + "data/nifty500/download_manifest.json", json.dumps(manifest, indent=2))
        archive.write(OUTPUT / "NSE_120_Strategy_Pilot_Results.csv", prefix + "strategy_pilot_results.csv")
        files = [*ROOT.glob("*.py"), *ROOT.glob("*.md"), *ROOT.glob("strategy_registry.*"),
                 ROOT / "requirements.txt", ROOT / "strategy_execution_status.csv",
                 DATA / "index_nifty500.csv", DATA / "index_nifty500_audit.json",
                 DATA / "nifty500_constituents.csv", DATA / "reference_calendar.csv",
                 DATA / "reference_calendar_audit.json", DATA / "mcp_tools.json",
                 DATA / "live_mcp_tools.json", DATA / "data_quality_audit.json"]
        for symbol in pilot_members:
            files += [DATA / "symbols" / f"{symbol}_{suffix}" for suffix in
                      ("raw.csv.gz", "actions.json")]
        files += [p for p in (DATA / "pilot").rglob("*") if p.is_file()]
        for symbol in completed:
            files += [DATA / "nifty500" / f"{symbol}_{suffix}" for suffix in
                      ("raw.csv.gz", "actions.json", "receipt.json")]
        for file in files:
            archive.write(file, prefix + str(file.relative_to(ROOT)))
        for file in (DATA / "raw").rglob("*.json"):
            try:
                content = file.read_bytes()
                json.loads(content)
            except (OSError, ValueError):
                continue
            archive.writestr(prefix + str(file.relative_to(ROOT)), content)
    with ZipFile(archive_path) as archive:
        assert archive.testzip() is None
    print(json.dumps({"checkpoint_symbols": len(completed), "checkpoint_rows": rows,
                      "pilot_daily_strategies": len(daily), "pilot_benchmark_strategies": len(index),
                      "archive_bytes": archive_path.stat().st_size}))


if __name__ == "__main__":
    make_zip()
