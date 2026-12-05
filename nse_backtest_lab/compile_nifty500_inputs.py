"""Compile audited NSE archival rows into portfolio simulation inputs."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


KEY = ["source_symbol", "isin", "series"]
PRICE_FIELDS = ["open", "high", "low", "close", "volume", "turnover"]


def compile_inputs(args):
    roster = pd.read_csv(args.roster, dtype=str, keep_default_na=False)
    calendar = pd.read_csv(args.sessions, dtype=str, keep_default_na=False)
    identities = pd.read_csv(args.identity, dtype=str, keep_default_na=False)
    missing = [day for day in calendar.date
               if not (args.archive / f"{day}.json").is_file()
               or not (args.archive / f"{day}.csv.gz").is_file()]
    if missing:
        raise ValueError(f"{len(missing)} sessions still lack verified archive files")
    if (len(roster) != 500 or roster.Symbol.nunique() != 500 or calendar.date.duplicated().any()
            or not set(identities.instrument).issubset(set(roster.Symbol))
            or identities[KEY + ["effective_from", "effective_to", "evidence_reference"]].eq("").any().any()
            or identities.effective_from.gt(identities.effective_to).any()):
        raise ValueError("Invalid roster, calendar, or reviewed identity evidence")
    pieces = [pd.read_csv(args.archive / f"{day}.csv.gz", dtype=str, keep_default_na=False)
              for day in calendar.date]
    source = pd.concat(pieces, ignore_index=True).drop_duplicates()
    audited = source.merge(identities, on=KEY, how="inner", validate="many_to_many")
    audited = audited[audited.date.ge(audited.effective_from) & audited.date.le(audited.effective_to)]
    if audited.duplicated(["instrument", "date"]).any():
        raise ValueError("Overlapping identity rows or concurrent series need audited selection")
    absent = set(roster.Symbol) - set(audited.instrument)
    if absent:
        raise ValueError(f"{len(absent)} roster symbols lack reviewed archive history")
    explicit = audited.can_trade.str.lower().map({"true": True, "false": False})
    if explicit.isna().any() or (explicit & audited.series.ne("EQ")).any():
        raise ValueError("Mark non-EQ rows ineligible under the ordinary-equity execution model")
    audited["can_trade"] = explicit
    for field in PRICE_FIELDS:
        audited[field] = pd.to_numeric(audited[field], errors="raise")
    if args.delivery:
        needed = set(audited.loc[audited.can_trade, "date"])
        files = [args.delivery / f"{day}.csv.gz" for day in sorted(needed)]
        missing_delivery = [str(file) for file in files if not file.is_file()]
        if missing_delivery:
            raise ValueError(f"{len(missing_delivery)} required delivery archive sessions are missing")
        deliveries = pd.concat((pd.read_csv(file, dtype=str, keep_default_na=False) for file in files),
                               ignore_index=True)
        delivery_keys = ["source_symbol", "date", "series"]
        deliveries = deliveries[deliveries.series.eq("EQ")].drop_duplicates()
        for name in ("close", "volume", "delivery_quantity", "delivery_percentage"):
            deliveries[name] = pd.to_numeric(deliveries[name], errors="coerce")
        checked = audited.merge(deliveries, on=delivery_keys, how="left", suffixes=("", "_delivery"),
                                validate="many_to_one")
        tradable = checked.can_trade
        validated = (
            checked.close.sub(checked.close_delivery).abs().lt(.005)
            & checked.volume.eq(checked.volume_delivery)
            & checked.delivery_quantity.between(0, checked.volume)
            & checked.delivery_percentage.between(0, 100)
        )
        if (tradable & ~validated).any():
            raise ValueError(f"{int((tradable & ~validated).sum())} tradable rows lack corroborated delivery values")
        audited = checked.drop(columns=["close_delivery", "volume_delivery"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    columns = ["instrument", "date", *KEY, "can_trade", *PRICE_FIELDS]
    if args.delivery:
        columns += ["delivery_quantity", "delivery_percentage"]
    audited[columns].sort_values(["instrument", "date"]).to_csv(args.output, index=False)
    print(f"{audited.instrument.nunique()} instrument histories and {len(audited)} audited rows")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("roster", "sessions", "archive", "identity", "output"):
        parser.add_argument(f"--{field}", required=True, type=Path)
    parser.add_argument("--delivery", type=Path)
    compile_inputs(parser.parse_args())
