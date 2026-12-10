"""Hypothetical portfolio builder: blend chosen funds by weight and measure the resulting mix.

Weights are treated as a daily-rebalanced mix of each fund's split-adjusted NAV returns over the window the
funds share. No Streamlit, no DB writes; NAV and benchmark series are loaded through the existing services.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pandas as pd

from services.constants import RISK_FREE_ANNUAL, TRADING_DAYS
from services.mf.benchmark_returns import benchmark_total_returns
from services.mf.compare import clean_nav, drawdown
from services.mf.metrics import nav_series, on_fund_calendar

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from datetime import date

DEFAULT_BENCHMARK = "Nifty 500"
MIN_BLEND_DAYS = 252
FACTOR_ORDER = ("Large", "Mid", "Small", "Value", "Momentum", "Quality", "LowVol", "Cash")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


@dataclass(frozen=True, slots=True)
class BlendStats:
    """Headline numbers for the blended portfolio over the window its funds share."""

    cagr: float
    vol: float
    max_dd: float
    sharpe: float
    ter: float | None
    n_funds: int
    start: date
    end: date
    years: float


@dataclass(frozen=True, slots=True)
class CrashWindow:
    """One of the benchmark's worst peak-to-trough falls, with how the blend did over the same dates."""

    label: str
    peak: date
    trough: date
    benchmark_dd: float
    blend_return: float
    benchmark_return: float


@dataclass(frozen=True, slots=True)
class BlendedPortfolio:
    """A built portfolio: rebased growth, drawdown, headline stats, factor mix and crash behaviour."""

    growth: pd.Series
    benchmark_growth: pd.Series
    drawdown: pd.Series
    stats: BlendStats
    factor_weights: dict[str, float]
    crashes: tuple[CrashWindow, ...]
    weights: dict[str, float]
    dropped: tuple[str, ...]
    benchmark_symbol: str


def normalize_weights(weights: Mapping[str, float]) -> dict[str, float]:
    """Positive weights rescaled to sum to 1; funds with a non-positive or missing weight are dropped."""
    positive = {name: float(w) for name, w in weights.items() if w is not None and float(w) > 0}
    total = sum(positive.values())
    if total <= 0:
        return {}
    return {name: w / total for name, w in positive.items()}


def _aligned_returns(names: Sequence[str], years: int) -> tuple[pd.DataFrame, list[str]]:
    """Daily returns of each fund on the dates they all share, trimmed to the last `years`; plus dropped names."""
    columns: dict[str, pd.Series] = {}
    dropped: list[str] = []
    for name in names:
        raw = nav_series(name)
        nav = clean_nav(raw)
        returns = nav.pct_change().dropna()
        if len(returns) < MIN_BLEND_DAYS:
            dropped.append(name)
            continue
        columns[name] = returns
    if not columns:
        return pd.DataFrame(), dropped
    frame = pd.concat(columns, axis=1, join="inner").dropna()
    if not frame.empty:
        window_start = frame.index[-1] - pd.DateOffset(years=years)
        frame = frame.loc[frame.index >= window_start]
    return frame, dropped


def blended_daily_returns(
    weights: Mapping[str, float], *, years: int = 5
) -> tuple[pd.Series, dict[str, float], list[str]]:
    """Daily-rebalanced blend of the funds' returns over their shared window; renormalised weights and dropped funds."""
    normalized = normalize_weights(weights)
    frame, dropped = _aligned_returns(list(normalized), years)
    used = {name: w for name, w in normalized.items() if name in frame.columns}
    dropped += [name for name in normalized if name not in frame.columns and name not in dropped]
    if frame.empty or len(frame) < MIN_BLEND_DAYS or not used:
        return pd.Series(dtype=float), {}, dropped
    used = {name: w / sum(used.values()) for name, w in used.items()}
    weight_vector = pd.Series(used)
    blended = frame[list(used)].mul(weight_vector, axis=1).sum(axis=1)
    return blended, used, dropped


def worst_drawdowns(level: pd.Series, *, n: int = 3) -> list[tuple[pd.Timestamp, pd.Timestamp, float]]:
    """The `n` deepest distinct underwater episodes of a level series as (peak, trough, drawdown).

    Each reported fall is one peak-to-trough-to-recovery episode; a later low from the same unrecovered peak is
    part of the same episode, not a new one.
    """
    if level.empty:
        return []
    dd = level / level.cummax() - 1.0
    found: list[tuple[pd.Timestamp, pd.Timestamp, float]] = []
    blocked = pd.Series(False, index=dd.index)
    for _ in range(n):
        candidate = dd.where(~blocked)
        if candidate.dropna().empty or candidate.min() >= 0:
            break
        trough = candidate.idxmin()
        depth = float(candidate.loc[trough])
        peak = level.loc[:trough].idxmax()
        after = level.loc[trough:]
        recovered = after[after >= float(level.loc[peak])]
        recovery = recovered.index[0] if len(recovered) else dd.index[-1]
        found.append((peak, trough, depth))
        blocked |= (dd.index >= peak) & (dd.index <= recovery)
    return found


def weighted_factor_exposure(
    weights: Mapping[str, float], code_by_name: Mapping[str, int], style_by_code: Mapping[int, Mapping[str, float]]
) -> dict[str, float]:
    """Weighted factor mix across funds that have a style fit, renormalised over those funds."""
    totals = dict.fromkeys(FACTOR_ORDER, 0.0)
    covered = 0.0
    for name, weight in weights.items():
        code = code_by_name.get(name)
        fit = style_by_code.get(code) if code is not None else None
        if not fit:
            continue
        covered += weight
        for factor, value in fit.items():
            if factor in totals:
                totals[factor] += weight * float(value)
    if covered <= 0:
        return {}
    return {factor: value / covered for factor, value in totals.items()}


def _weighted_ter(weights: Mapping[str, float], ter_by_name: Mapping[str, float | None]) -> float | None:
    """Weighted expense ratio over funds with a known TER, renormalised over those funds; None if none have one."""
    covered = 0.0
    total = 0.0
    for name, weight in weights.items():
        ter = ter_by_name.get(name)
        if ter is None:
            continue
        covered += weight
        total += weight * float(ter)
    return total / covered if covered > 0 else None


def _crash_label(trough: pd.Timestamp) -> str:
    return f"{_MONTHS[trough.month - 1]} {trough.year}"


def _crashes(level: pd.Series, bench_level: pd.Series) -> tuple[CrashWindow, ...]:
    aligned = pd.concat({"blend": level, "bench": bench_level}, axis=1, join="inner").dropna()
    if aligned.empty:
        return ()
    out: list[CrashWindow] = []
    for peak, trough, depth in worst_drawdowns(aligned["bench"]):
        b_peak, b_trough = float(aligned["bench"].loc[peak]), float(aligned["bench"].loc[trough])
        p_peak, p_trough = float(aligned["blend"].loc[peak]), float(aligned["blend"].loc[trough])
        out.append(
            CrashWindow(
                label=_crash_label(trough),
                peak=peak.date(),
                trough=trough.date(),
                benchmark_dd=depth,
                benchmark_return=b_trough / b_peak - 1.0,
                blend_return=p_trough / p_peak - 1.0,
            )
        )
    return tuple(out)


def build_portfolio(
    weights: Mapping[str, float],
    code_by_name: Mapping[str, int],
    ter_by_name: Mapping[str, float | None],
    style_by_code: Mapping[int, Mapping[str, float]],
    *,
    years: int = 5,
    benchmark_symbol: str = DEFAULT_BENCHMARK,
) -> BlendedPortfolio | None:
    """Blend the weighted funds and measure the mix; None when the funds share fewer than ~1 year of history."""
    daily, used, dropped = blended_daily_returns(weights, years=years)
    if daily.empty or not used:
        return None

    level = (1.0 + daily).cumprod()
    growth = level / float(level.iloc[0]) * 100.0
    dd = drawdown(level)

    rf_daily = (1.0 + RISK_FREE_ANNUAL) ** (1.0 / TRADING_DAYS) - 1.0
    n = len(daily)
    std = float(daily.std(ddof=1))
    cagr = float(level.iloc[-1]) ** (TRADING_DAYS / n) - 1.0
    stats = BlendStats(
        cagr=cagr,
        vol=std * math.sqrt(TRADING_DAYS),
        max_dd=float(dd.min()),
        sharpe=(float(daily.mean()) - rf_daily) / std * math.sqrt(TRADING_DAYS) if std > 0 else math.nan,
        ter=_weighted_ter(used, ter_by_name),
        n_funds=len(used),
        start=level.index[0].date(),
        end=level.index[-1].date(),
        years=n / TRADING_DAYS,
    )

    bench_daily, _ = benchmark_total_returns(benchmark_symbol)
    bench_growth = pd.Series(dtype=float)
    crashes: tuple[CrashWindow, ...] = ()
    if not bench_daily.empty:
        bench_level = (1.0 + on_fund_calendar(bench_daily, level.index).fillna(0.0)).cumprod()
        bench_level = bench_level.reindex(level.index).dropna()
        if not bench_level.empty:
            bench_growth = bench_level / float(bench_level.iloc[0]) * 100.0
            crashes = _crashes(level, bench_level)

    return BlendedPortfolio(
        growth=growth,
        benchmark_growth=bench_growth,
        drawdown=dd,
        stats=stats,
        factor_weights=weighted_factor_exposure(used, code_by_name, style_by_code),
        crashes=crashes,
        weights=used,
        dropped=tuple(dropped),
        benchmark_symbol=benchmark_symbol,
    )
