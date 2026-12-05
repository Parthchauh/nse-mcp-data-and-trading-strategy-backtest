"""Small, causal daily-bar research engine; no broker connectivity.

Input prices and share quantities MUST use one coherent corporate-action basis.
With RAW bars, supply verified split/bonus/dividend ``actions`` as described in
run_backtest. Do not supply price actions again for already-adjusted bars.
Historical action completeness and universe construction remain upstream
responsibilities. Generic fee/slippage
defaults are explicitly hypothetical research assumptions, not Indian tariffs.

Signals are order plans known AFTER their ``date`` session closes. Required
columns: instrument, date, stop. Optional columns: entry_type (next_open or
buy_stop), trigger, valid_for, target_r (0 disables target),
max_holding_sessions, max_entry_price, rank (higher wins), strategy_id.

Orders cannot fill on their signal session. They expire after ``valid_for``
subsequent sessions in the supplied calendar (the union of bar dates by default).
Buy stops may fill at the next open or trigger intraday. An opening gap above
the declared maximum entry price cancels the order. Daily candles cannot reveal
intraday ordering: stop-first is used and ambiguous trades are counted. All new
entries are capital/slot constrained BEFORE any intraday exits, so such exits
cannot finance another same-session entry. Opening orders have priority over
intraday stops. Resting intraday stops reserve cash/risk/slots even if their
trigger never occurs that session. Opening exits can release capital.

A time stop exits at the next tradable open AFTER max_holding_sessions completed
holding sessions. Trailing stops calculated at a close apply only later.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import floor, isfinite
from typing import Any

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class BacktestConfig:
    initial_cash: float = 1_000_000.0
    risk_fraction: float = 0.005
    max_position_fraction: float = 0.10
    max_portfolio_risk_fraction: float = 0.03
    max_positions: int = 10
    participation_fraction: float = 0.01
    liquidity_lookback: int = 20
    max_gap_fraction: float = 0.01
    max_stop_fraction: float = 0.12
    fee_bps_per_side: float = 10.0
    fixed_fee_per_order: float = 0.0
    slippage_bps_per_side: float = 10.0
    default_valid_for: int = 3
    target_r: float = 2.0
    max_holding_sessions: int = 20
    trailing_lookback: int = 10
    trail_activation_r: float = 1.0
    fractional_action_policy: str = "error"

    def __post_init__(self) -> None:
        positive = ("initial_cash", "risk_fraction", "max_position_fraction",
                    "max_portfolio_risk_fraction", "participation_fraction",
                    "max_stop_fraction", "trail_activation_r")
        for name in positive:
            if not isfinite(getattr(self, name)) or getattr(self, name) <= 0:
                raise ValueError(f"{name} must be finite and positive")
        for name in ("risk_fraction", "max_position_fraction",
                     "max_portfolio_risk_fraction", "participation_fraction",
                     "max_stop_fraction"):
            if getattr(self, name) > 1:
                raise ValueError(f"{name} cannot exceed one")
        for name in ("max_gap_fraction", "fee_bps_per_side", "fixed_fee_per_order",
                     "slippage_bps_per_side", "target_r"):
            if not isfinite(getattr(self, name)) or getattr(self, name) < 0:
                raise ValueError(f"{name} must be finite and nonnegative")
        if self.slippage_bps_per_side >= 10_000:
            raise ValueError("slippage_bps_per_side must be less than 10,000")
        for name in ("max_positions", "liquidity_lookback", "default_valid_for",
                     "max_holding_sessions"):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if not isinstance(self.trailing_lookback, int) or self.trailing_lookback < 0:
            raise ValueError("trailing_lookback must be a nonnegative integer")
        if self.fractional_action_policy not in ("error", "cash_in_lieu_at_open"):
            raise ValueError("fractional_action_policy must be error or cash_in_lieu_at_open")


@dataclass
class BacktestResult:
    equity: pd.DataFrame
    trades: pd.DataFrame
    orders: pd.DataFrame
    summary: dict[str, Any]
    open_positions: pd.DataFrame = field(default_factory=pd.DataFrame)


def _dates(series: pd.Series) -> pd.Series:
    result = pd.to_datetime(series, errors="raise")
    if result.isna().any():
        raise ValueError("Dates cannot be missing")
    if result.dt.tz is not None:
        result = result.dt.tz_localize(None)
    return result.dt.normalize()


def validate_bars(bars: pd.DataFrame) -> pd.DataFrame:
    """Validate without repairing/filling missing market observations."""
    columns = ["instrument", "date", "open", "high", "low", "close", "volume", "turnover"]
    missing = set(columns).difference(bars.columns)
    if missing:
        raise ValueError(f"Missing bar columns: {sorted(missing)}")
    if bars.empty:
        raise ValueError("No historical bars supplied")
    data = bars.copy()
    if data.instrument.isna().any() or data.instrument.astype(str).str.strip().eq("").any():
        raise ValueError("Instrument IDs cannot be empty")
    data["instrument"] = data.instrument.astype(str)
    data["date"] = _dates(data.date)
    if data.duplicated(["instrument", "date"]).any():
        raise ValueError("Duplicate instrument/date bars")
    for name in columns[2:]:
        data[name] = pd.to_numeric(data[name], errors="raise")
        if not np.isfinite(data[name].to_numpy(dtype=float)).all():
            raise ValueError(f"Nonfinite values in {name}")
    if (data[["open", "high", "low", "close"]] <= 0).any().any():
        raise ValueError("OHLC prices must be positive")
    if (data[["volume", "turnover"]] < 0).any().any():
        raise ValueError("Volume/turnover cannot be negative")
    if (data.high < data[["open", "low", "close"]].max(axis=1)).any():
        raise ValueError("High is below another OHLC field")
    if (data.low > data[["open", "high", "close"]].min(axis=1)).any():
        raise ValueError("Low is above another OHLC field")
    if "can_trade" not in data:
        data["can_trade"] = True
    if not data.can_trade.isin([True, False]).all():
        raise ValueError("can_trade must contain booleans")
    data["can_trade"] = data.can_trade.astype(bool) & data.volume.gt(0)
    return data.sort_values(["date", "instrument"]).reset_index(drop=True)


def _fee(price: float, qty: int, cfg: BacktestConfig) -> float:
    return qty * price * cfg.fee_bps_per_side / 10_000 + cfg.fixed_fee_per_order


def _optional(row: dict[str, Any], name: str, default: Any) -> Any:
    value = row.get(name, default)
    return default if value is None or pd.isna(value) else value


def run_backtest(
    bars: pd.DataFrame,
    signals: pd.DataFrame,
    config: BacktestConfig | None = None,
    *,
    sessions: pd.DatetimeIndex | list[Any] | None = None,
    actions: pd.DataFrame | None = None,
) -> BacktestResult:
    """Simulate one shared-cash strategy, or explicitly ranked combined signals.

    The supplied data must include indicator/liquidity warm-up observations.
    A missing symbol/date does not become a fictitious tradable candle. Held
    positions without a tradable observation are carried at the last close and
    counted as stale; no exit is manufactured. No forced final liquidation.

    Actions columns: instrument, date, price_factor (e.g. 0.5 for 2-for-1),
    dividend_per_share (optional, on PRE-action shares), pay_date (optional).
    Missing factor defaults to 1 and missing dividend to 0: upstream MUST flag
    undisclosed/unknown dividends rather than treating them as known zero.
    Supply one consolidated record per instrument/ex-date. Rights, mergers,
    demergers, and unmodeled distributions are not supported by this API.
    Dividends become receivables at ex-date, cash only at a known payment date.
    Unknown payment dates remain unspendable receivables. Fractional entitlements
    raise by default; cash_in_lieu_at_open is an explicit approximation.
    """
    cfg = config or BacktestConfig()
    data = validate_bars(bars)
    acts = actions.copy() if actions is not None else pd.DataFrame()
    if len(acts):
        if not {"instrument", "date"}.issubset(acts.columns):
            raise ValueError("Actions require instrument and date")
        acts["instrument"] = acts.instrument.astype(str)
        acts["date"] = _dates(acts.date)
        if acts.duplicated(["instrument", "date"]).any():
            raise ValueError("Consolidate actions to one record per instrument/ex-date")
        for column, default in (("price_factor", 1.0), ("dividend_per_share", 0.0)):
            if column not in acts:
                acts[column] = default
            acts[column] = pd.to_numeric(acts[column], errors="raise").fillna(default)
            if not np.isfinite(acts[column]).all():
                raise ValueError(f"Nonfinite action {column}")
        if acts.price_factor.le(0).any() or acts.dividend_per_share.lt(0).any():
            raise ValueError("Action factor must be positive and dividends nonnegative")
        if "pay_date" not in acts:
            acts["pay_date"] = pd.NaT
        else:
            pay_dates = pd.to_datetime(acts.pay_date, errors="raise")
            if pay_dates.dt.tz is not None:
                pay_dates = pay_dates.dt.tz_localize(None)
            acts["pay_date"] = pay_dates.dt.normalize()
            if (acts.pay_date.notna() & acts.pay_date.lt(acts.date)).any():
                raise ValueError("Dividend payment cannot precede its ex-date")
        acts = acts.sort_values(["date", "instrument"])
    actions_by_day = {d: f.to_dict("records") for d, f in acts.groupby("date")} if len(acts) else {}
    if sessions is None:
        calendar = pd.DatetimeIndex(data.date.unique()).sort_values()
    else:
        calendar = pd.DatetimeIndex(_dates(pd.Series(sessions))).unique().sort_values()
        if not pd.DatetimeIndex(data.date.unique()).isin(calendar).all():
            raise ValueError("Supplied calendar omits bar dates")
        calendar = calendar[(calendar >= data.date.min()) & (calendar <= data.date.max())]
    by_symbol = data.sort_values(["instrument", "date"])
    by_symbol["action_factor"] = 1.0
    # A causal normalization keeps rolling raw-price lows consistent across
    # an action. At date t it includes factors effective only on/before t.
    if len(acts):
        action_groups = {s: f for s, f in acts.groupby("instrument")}
        for symbol, frame in by_symbol.groupby("instrument", sort=False):
            stock_actions = action_groups.get(symbol)
            if stock_actions is None:
                continue
            action_series = stock_actions.set_index("date").price_factor
            dates = pd.DatetimeIndex(frame.date)
            factors = action_series.reindex(dates.union(action_series.index)).fillna(1.).cumprod()
            by_symbol.loc[frame.index, "action_factor"] = factors.reindex(dates).to_numpy()
    # These two values are known only at the current bar's CLOSE.
    by_symbol["liquidity"] = by_symbol.groupby("instrument", sort=False).turnover.transform(
        lambda x: x.rolling(cfg.liquidity_lookback, min_periods=cfg.liquidity_lookback).median()
    )
    if cfg.trailing_lookback:
        by_symbol["normalized_low"] = by_symbol.low / by_symbol.action_factor
        by_symbol["trail_floor"] = by_symbol.groupby("instrument", sort=False).normalized_low.transform(
            lambda x: x.rolling(cfg.trailing_lookback, min_periods=cfg.trailing_lookback).min()
        ) * by_symbol.action_factor
    else:
        by_symbol["trail_floor"] = np.nan
    data = by_symbol.sort_values(["date", "instrument"]).reset_index(drop=True)
    bar_rows = pd.Series(data.index, index=pd.MultiIndex.from_frame(data[["date", "instrument"]]))

    plans = signals.copy()
    if plans.empty:
        plans = pd.DataFrame(columns=["instrument", "date", "stop"])
    if not {"instrument", "date", "stop"}.issubset(plans.columns):
        raise ValueError("Signals require instrument, date, stop")
    plans["date"] = _dates(plans.date)
    plans["instrument"] = plans.instrument.astype(str)
    if plans.duplicated(["instrument", "date"]).any():
        raise ValueError("Only one combined order plan per instrument/date is supported")
    bar_keys = pd.MultiIndex.from_frame(data[["instrument", "date"]])
    if not pd.MultiIndex.from_frame(plans[["instrument", "date"]]).isin(bar_keys).all():
        raise ValueError("Every signal needs a corresponding completed bar")
    for row in plans.to_dict("records"):
        entry_type = _optional(row, "entry_type", "next_open")
        if entry_type not in ("next_open", "buy_stop"):
            raise ValueError(f"Unsupported entry_type: {entry_type}")
        stop = float(row["stop"])
        if not isfinite(stop) or stop <= 0:
            raise ValueError("Signal stop must be finite and positive")
        if entry_type == "buy_stop":
            trigger = float(_optional(row, "trigger", np.nan))
            if not isfinite(trigger) or trigger <= stop:
                raise ValueError("buy_stop requires a finite trigger above its stop")
        for name, default in (("valid_for", cfg.default_valid_for),
                              ("max_holding_sessions", cfg.max_holding_sessions)):
            value = float(_optional(row, name, default))
            if not isfinite(value) or value < 1 or value != int(value):
                raise ValueError(f"{name} must be a positive integer")
        for name, default in (("target_r", cfg.target_r), ("rank", 0.0)):
            value = float(_optional(row, name, default))
            if not isfinite(value) or (name == "target_r" and value < 0):
                raise ValueError(f"Invalid {name}")
        if "max_entry_price" in row and pd.notna(row["max_entry_price"]):
            if not isfinite(float(row["max_entry_price"])) or float(row["max_entry_price"]) <= stop:
                raise ValueError("max_entry_price must be finite and above stop")
    plans_by_day = {day: frame.to_dict("records") for day, frame in plans.groupby("date", sort=False)}

    cash = cfg.initial_cash
    sizing_equity = cfg.initial_cash
    marks: dict[str, float] = {}
    positions: dict[str, dict[str, Any]] = {}
    pending: dict[str, dict[str, Any]] = {}
    completed: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    curve: list[dict[str, Any]] = []
    receivables: list[dict[str, Any]] = []
    fractional_action_count = 0
    slippage = cfg.slippage_bps_per_side / 10_000
    next_order_id = 1

    def event(day: pd.Timestamp, order: dict[str, Any], status: str, **details: Any) -> None:
        events.append({"date": day, "order_id": order["order_id"],
                       "instrument": order["instrument"], "status": status,
                       "strategy_id": order.get("strategy_id", "strategy"), **details})

    def close_position(day: pd.Timestamp, day_i: int, symbol: str, base_price: float,
                       reason: str, ambiguous: bool = False) -> None:
        nonlocal cash
        pos = positions.pop(symbol)
        exit_price = base_price * (1 - slippage)
        exit_fee = _fee(exit_price, pos["qty"], cfg) if pos["qty"] else 0.0
        cash += pos["qty"] * exit_price - exit_fee
        gross = pos["qty"] * (exit_price - pos["entry_price"])
        net = gross - pos["entry_fee"] - exit_fee + pos["dividend_accrual"] + pos["action_realized_pnl"]
        completed.append({**pos, "exit_date": day, "exit_price": exit_price,
                          "exit_fee": exit_fee, "exit_reason": reason,
                          "pnl_gross_after_slippage": gross, "pnl_net": net,
                          "r_net": net / pos["risk_cash_at_entry"],
                          "holding_sessions": day_i - pos["entry_day_i"] + 1,
                          "ambiguous_fill": ambiguous})
        event(day, pos, "exit", reason=reason, price=exit_price, qty=pos["qty"],
              fee=exit_fee, ambiguous_fill=ambiguous)

    for day_i, day in enumerate(calendar):
        # Only open positions, pending orders and today's closing signals can
        # consume a quote. Earlier marks are retained for missing held bars.
        wanted = set(positions) | set(pending)
        wanted.update(plan["instrument"] for plan in plans_by_day.get(day, ()))
        if wanted:
            keys = pd.MultiIndex.from_tuples((day, symbol) for symbol in sorted(wanted))
            indices = bar_rows.reindex(keys).dropna().astype(int).to_numpy()
            rows = {row["instrument"]: row for row in data.iloc[indices].to_dict("records")}
        else:
            rows = {}
        # Corporate actions apply before ex-date trading. Only overnight owners
        # receive dividends; new ex-date purchases do not.
        for action in actions_by_day.get(day, []):
            symbol, factor = action["instrument"], float(action["price_factor"])
            pos = positions.get(symbol)
            if pos is not None:
                amount = pos["qty"] * float(action["dividend_per_share"])
                if amount:
                    pos["dividend_accrual"] += amount
                    receivables.append({"instrument": symbol, "amount": amount,
                                        "pay_date": action["pay_date"], "paid": False})
                    event(day, pos, "dividend_accrued", amount=amount,
                          pay_date=action["pay_date"])
            if factor != 1.0:
                if symbol in marks:
                    marks[symbol] *= factor
                order = pending.get(symbol)
                if order is not None:
                    for field_name in ("stop", "trigger", "max_entry_price"):
                        order[field_name] *= factor
                    event(day, order, "pending_action_adjusted", price_factor=factor)
                if pos is not None:
                    exact_qty = pos["qty"] / factor
                    nearest_qty = round(exact_qty)
                    fractional = 0.0 if abs(exact_qty - nearest_qty) < 1e-7 else exact_qty - floor(exact_qty)
                    if fractional and cfg.fractional_action_policy == "error":
                        raise ValueError(f"Fractional entitlement for {symbol} on {day.date()}; provide an explicit cash-in-lieu policy")
                    old_qty = pos["qty"]
                    pos["qty"] = int(nearest_qty if not fractional else floor(exact_qty))
                    for field_name in ("entry_price", "stop", "initial_stop", "initial_risk",
                                       "target", "trigger", "max_entry_price"):
                        pos[field_name] *= factor
                    if fractional:
                        bar = rows.get(symbol)
                        if bar is None or not bar["can_trade"]:
                            raise ValueError(f"No tradable ex-date open for cash-in-lieu approximation: {symbol}")
                        cash_in_lieu = fractional * bar["open"]
                        cash += cash_in_lieu
                        pos["action_realized_pnl"] += fractional * (bar["open"] - pos["entry_price"])
                        fractional_action_count += 1
                        event(day, pos, "fractional_cash_in_lieu_approximation",
                              fraction=fractional, price=bar["open"], amount=cash_in_lieu)
                    event(day, pos, "position_action_adjusted", price_factor=factor,
                          old_qty=old_qty, qty=pos["qty"])
                    if pos["qty"] == 0:
                        close_position(day, day_i, symbol, pos["entry_price"], "fractional_action_closed")
        for receivable in receivables:
            if not receivable["paid"] and pd.notna(receivable["pay_date"]) and day >= receivable["pay_date"]:
                cash += receivable["amount"]
                receivable["paid"] = True
        # Opening exits use only the open and stops/time rules known earlier.
        for symbol in sorted(list(positions)):
            pos, bar = positions[symbol], rows.get(symbol)
            if bar is None or not bar["can_trade"]:
                continue
            if bar["open"] <= pos["stop"]:
                close_position(day, day_i, symbol, bar["open"], "gap_stop")
            elif pos["time_exit_pending"]:
                close_position(day, day_i, symbol, bar["open"], "time_exit")
            elif isfinite(pos["target"]) and bar["open"] >= pos["target"]:
                # Conservative resting-limit model: no favorable gap improvement.
                close_position(day, day_i, symbol, pos["target"], "gap_target")

        # Fill/reserve all new entries before evaluating intraday sell proceeds.
        def entry_priority(symbol: str) -> tuple[int, float, str]:
            order, bar = pending[symbol], rows.get(symbol)
            at_open = order["entry_type"] == "next_open" or (
                bar is not None and bar["open"] >= order["trigger"])
            return (0 if at_open else 1, -order["rank"], symbol)

        ordered = sorted(list(pending), key=entry_priority)
        reserved_cash = 0.0
        reserved_risk = 0.0
        reserved_slots = 0
        for symbol in ordered:
            order = pending.get(symbol)
            if order is None:
                continue
            age = day_i - order["signal_day_i"]
            if age < 1:
                continue
            if age > order["valid_for"]:
                event(day, order, "expired")
                del pending[symbol]
                continue
            bar = rows.get(symbol)
            if bar is None or not bar["can_trade"]:
                if age == order["valid_for"]:
                    event(day, order, "expired", reason="no_tradable_bar")
                    del pending[symbol]
                continue
            if bar["open"] <= order["stop"]:
                event(day, order, "cancelled", reason="opened_below_invalidation")
                del pending[symbol]
                continue
            if bar["open"] > order["max_entry_price"]:
                event(day, order, "cancelled", reason="opening_gap_above_cap")
                del pending[symbol]
                continue
            intraday_entry = False
            would_fill = True
            if order["entry_type"] == "next_open":
                base = bar["open"]
            elif bar["open"] >= order["trigger"]:
                base = bar["open"]
            else:
                base = order["trigger"]
                intraday_entry = True
                would_fill = bar["high"] >= order["trigger"]
            price = base * (1 + slippage)
            if price > order["max_entry_price"]:
                event(day, order, "cancelled", reason="modeled_fill_above_cap")
                del pending[symbol]
                continue
            risk = price - order["stop"]
            reason = None
            if risk <= 0 or risk / price > cfg.max_stop_fraction:
                reason = "invalid_stop_distance"
            elif len(positions) + reserved_slots >= cfg.max_positions:
                reason = "position_limit"
            elif not isfinite(order["liquidity"]) or order["liquidity"] <= 0:
                reason = "insufficient_liquidity_history"
            if reason:
                event(day, order, "rejected", reason=reason)
                del pending[symbol]
                continue
            open_risk = sum(p["qty"] * max(0.0, p["entry_price"] - p["stop"])
                            for p in positions.values())
            risk_budget = max(0.0, sizing_equity * cfg.max_portfolio_risk_fraction - open_risk - reserved_risk)
            affordable = max(0.0, cash - reserved_cash - cfg.fixed_fee_per_order) / (
                price * (1 + cfg.fee_bps_per_side / 10_000))
            qty = floor(min(sizing_equity * cfg.risk_fraction / risk,
                            sizing_equity * cfg.max_position_fraction / price,
                            order["liquidity"] * cfg.participation_fraction / price,
                            risk_budget / risk, affordable))
            if qty < 1:
                event(day, order, "rejected", reason="cash_risk_or_liquidity_limit")
                del pending[symbol]
                continue
            entry_fee = _fee(price, qty, cfg)
            if not would_fill:
                reserved_cash += qty * price + entry_fee
                reserved_risk += qty * risk
                reserved_slots += 1
                event(day, order, "reserved_unfilled", qty=qty, reserved_cash=qty * price + entry_fee)
                if age == order["valid_for"]:
                    event(day, order, "expired", reason="trigger_not_reached")
                    del pending[symbol]
                continue
            cash -= qty * price + entry_fee
            pos = {**order, "entry_date": day, "entry_day_i": day_i,
                   "entry_price": price, "qty": qty, "entry_fee": entry_fee,
                   "initial_stop": order["stop"], "initial_risk": risk,
                   "risk_cash_at_entry": risk * qty, "entry_qty_original": qty,
                   "entry_price_original": price, "dividend_accrual": 0.0,
                   "action_realized_pnl": 0.0,
                   "target": price + order["target_r"] * risk if order["target_r"] else np.nan,
                   "intraday_entry": intraday_entry, "trail_active": False,
                   "time_exit_pending": False}
            positions[symbol] = pos
            event(day, order, "filled", price=price, qty=qty, fee=entry_fee,
                  entry_timing="intraday_assumed" if intraday_entry else "open")
            del pending[symbol]

        # Intraday prices validate fills; they never alter earlier decisions.
        for symbol in sorted(list(positions)):
            pos, bar = positions[symbol], rows.get(symbol)
            if bar is None or not bar["can_trade"]:
                continue
            stop_hit = bar["low"] <= pos["stop"]
            target_hit = isfinite(pos["target"]) and bar["high"] >= pos["target"]
            new_intraday = pos["entry_day_i"] == day_i and pos["intraday_entry"]
            ambiguous = bool(stop_hit and (target_hit or new_intraday))
            if stop_hit:
                close_position(day, day_i, symbol, pos["stop"], "stop", ambiguous)
            elif target_hit:
                close_position(day, day_i, symbol, pos["target"], "target")

        # Closing valuation and next-session stop/time decisions.
        for symbol, bar in rows.items():
            marks[symbol] = bar["close"]
        for symbol, pos in positions.items():
            bar = rows.get(symbol)
            if day_i - pos["entry_day_i"] + 1 >= pos["max_holding_sessions"]:
                pos["time_exit_pending"] = True
            if bar is None or not bar["can_trade"]:
                continue
            if bar["high"] >= pos["entry_price"] + cfg.trail_activation_r * pos["initial_risk"]:
                pos["trail_active"] = True
            if cfg.trailing_lookback and pos["trail_active"] and isfinite(bar["trail_floor"]):
                new_stop = max(pos["stop"], bar["trail_floor"])
                if new_stop > pos["stop"]:
                    event(day, pos, "trailing_stop_updated", old_stop=pos["stop"],
                          new_stop=new_stop, effective="next_session")
                    pos["stop"] = new_stop
        market_value = sum(p["qty"] * marks.get(symbol, p["entry_price"])
                           for symbol, p in positions.items())
        receivable_value = sum(r["amount"] for r in receivables if not r["paid"])
        equity = cash + market_value + receivable_value
        if cash < -1e-7:
            raise AssertionError("Engine spent unavailable cash")
        curve.append({"date": day, "cash": cash, "market_value": market_value,
                      "dividend_receivables": receivable_value,
                      "equity": equity, "positions": len(positions),
                      "stale_positions": sum(s not in rows or not rows[s]["can_trade"] for s in positions)})
        sizing_equity = equity

        # Ingest closing signals LAST: no same-session trading is possible.
        for raw in sorted(plans_by_day.get(day, []), key=lambda r: str(r["instrument"])):
            symbol = str(raw["instrument"])
            bar = rows[symbol]
            entry_type = _optional(raw, "entry_type", "next_open")
            trigger = float(_optional(raw, "trigger", bar["close"]))
            reference = trigger if entry_type == "buy_stop" else bar["close"]
            order = {"order_id": next_order_id, "instrument": symbol,
                     "strategy_id": str(_optional(raw, "strategy_id", "strategy")),
                     "signal_date": day, "signal_day_i": day_i,
                     "entry_type": entry_type, "trigger": trigger, "stop": float(raw["stop"]),
                     "valid_for": int(_optional(raw, "valid_for", 1 if entry_type == "next_open" else cfg.default_valid_for)),
                     "target_r": float(_optional(raw, "target_r", cfg.target_r)),
                     "max_holding_sessions": int(_optional(raw, "max_holding_sessions", cfg.max_holding_sessions)),
                     "max_entry_price": float(_optional(raw, "max_entry_price", reference * (1 + cfg.max_gap_fraction))),
                     "rank": float(_optional(raw, "rank", 0.0)), "liquidity": float(bar["liquidity"])}
            next_order_id += 1
            if symbol in positions or symbol in pending:
                event(day, order, "rejected", reason="already_held_or_pending")
            elif not bar["can_trade"]:
                event(day, order, "rejected", reason="signal_bar_not_tradable")
            else:
                pending[symbol] = order
                event(day, order, "accepted", eligible="subsequent_session")

    equity_frame = pd.DataFrame(curve)
    peak = np.maximum.accumulate(np.r_[cfg.initial_cash, equity_frame.equity.to_numpy()])[1:]
    equity_frame["drawdown"] = equity_frame.equity.to_numpy() / peak - 1
    trade_frame = pd.DataFrame(completed)
    order_frame = pd.DataFrame(events)
    pnl = trade_frame.pnl_net if len(trade_frame) else pd.Series(dtype=float)
    wins, losses = pnl[pnl > 0].sum(), -pnl[pnl < 0].sum()
    years = (calendar[-1] - calendar[0]).days / 365.25
    final_equity = float(equity_frame.equity.iloc[-1])
    summary = {
        "status": "research_simulation", "initial_cash": cfg.initial_cash,
        "final_equity": final_equity, "return_pct": (final_equity / cfg.initial_cash - 1) * 100,
        "cagr_pct": ((final_equity / cfg.initial_cash) ** (1 / years) - 1) * 100 if years >= 1 and final_equity > 0 else None,
        "max_drawdown_pct": float(equity_frame.drawdown.min()) * 100,
        "closed_trades": len(completed), "open_positions": len(positions), "pending_orders": len(pending),
        "net_realized_pnl": float(pnl.sum()), "win_rate_pct": float((pnl > 0).mean() * 100) if len(pnl) else None,
        "profit_factor": float(wins / losses) if losses > 0 else None,
        "mean_net_r": float(trade_frame.r_net.mean()) if len(trade_frame) else None,
        "ambiguous_closed_trades": int(trade_frame.ambiguous_fill.sum()) if len(trade_frame) else 0,
        "stale_valuation_sessions": int(equity_frame.stale_positions.gt(0).sum()),
        "corporate_action_records_supplied": len(acts),
        "fractional_action_policy": cfg.fractional_action_policy,
        "fractional_cash_in_lieu_approximations": fractional_action_count,
        "unpaid_dividend_receivables": float(equity_frame.dividend_receivables.iloc[-1]),
        "fee_model": {"label": "hypothetical research costs, not verified NSE/broker tariffs",
                      "bps_per_side": cfg.fee_bps_per_side, "fixed_per_order": cfg.fixed_fee_per_order},
        "slippage_bps_per_side": cfg.slippage_bps_per_side,
        "limitations": ["Daily intrabar order is unknown; conservative stop-first assumption.",
                        "No final forced liquidation; open holdings are marked to last supplied close.",
                        "Action completeness, PIT universe, tradability, and tariff verification are upstream responsibilities.",
                        "Actions support split/bonus price factors and numeric cash dividends only; no mergers/rights/demergers.",
                        "Numeric dividends with unknown payment dates remain unspendable receivables.",
                        "No intraday-sale proceeds are recycled into same-session new entries.",
                        "Opening entries precede intraday stops; untriggered stops reserve session cash/risk/slots.",
                        "Liquidity uses the last completed signal-day rolling median; no future volume."]}
    return BacktestResult(equity_frame, trade_frame, order_frame, summary, pd.DataFrame(positions.values()))
