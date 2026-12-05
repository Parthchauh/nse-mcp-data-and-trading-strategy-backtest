"""Export the verified exchange files, coverage and reproducible ranking code."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
COVERAGE = DATA / "full_coverage"


def add_files(archive, files):
    for file in sorted(files):
        if file.is_file():
            archive.write(file, f"nse_backtest_lab/{file.relative_to(ROOT)}")


def main(output):
    summary = json.loads((COVERAGE / "Nifty500_Archive_Identity_Summary.json").read_text())
    corporate = pd.read_csv(COVERAGE / "Corporate_Action_Status.csv")
    deliveries = sorted(path for path in (DATA / "delivery_daily").glob("*.csv.gz")
                        if path.with_name(path.name.removesuffix(".csv.gz") + ".json").is_file())
    requested = summary["required_sessions"]
    daily_receipts = sorted((DATA / "bhavcopy_daily").glob("????-??-??.json"))
    daily = [path for path in daily_receipts if path.with_suffix(".csv.gz").is_file()]
    report = {
        "official_roster": 500,
        "daily_price_sessions_compiled": summary["files"],
        "daily_exchange_sessions": requested,
        "archive_rows_compiled": summary["archive_rows"],
        "archive_identity_categories": summary["identity_counts"],
        "corporate_lookup_status": corporate.status.value_counts().to_dict(),
        "delivery_files_in_checkpoint": len(deliveries),
        "benchmarks": ["Nifty 500", "Nifty500 Equal Weight"],
        "full_universe_strategy_ranking": "NOT_PRODUCED",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr("nse_backtest_lab/CHECKPOINT_STATUS.json", json.dumps(report, indent=2))
        add_files(archive, ROOT.glob("*.py"))
        add_files(archive, ROOT.glob("*.md"))
        add_files(archive, [ROOT / "requirements.txt", ROOT / "strategy_registry.json",
                            ROOT / "strategy_execution_status.csv", DATA / "nifty500_constituents.csv",
                            DATA / "official_index_sessions.csv", DATA / "official_early_sessions.csv",
                            DATA / "official_late_sessions.csv", DATA / "nifty500_official_benchmark.csv",
                            DATA / "nifty500_equal_weight_official.csv", DATA / "index_nifty500.csv",
                            DATA / "archive_extra_sessions.log"])
        add_files(archive, COVERAGE.glob("*"))
        add_files(archive, (DATA / "official").glob("*.csv"))
        add_files(archive, (DATA / "official").glob("*.pdf"))
        for folder in ("index_range_probes", "equal_weight_index_ranges", "roster_actions"):
            add_files(archive, (DATA / folder).glob("*.json"))
        add_files(archive, daily)
        add_files(archive, [path.with_suffix(".csv.gz") for path in daily])
        add_files(archive, deliveries)
        add_files(archive, [path.with_name(path.name.removesuffix(".csv.gz") + ".json") for path in deliveries])
    with ZipFile(output) as archive:
        assert archive.testzip() is None
    print(json.dumps(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    main(parser.parse_args().output)
