"""Multi-fund comparison series: growth, rolling excess/alpha, drawdown, style drift and flows."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pandas as pd
import polars as pl

from data.repositories.scheme_metrics import load_style_weights
from services.constants import RISK_FREE_ANNUAL, TRADING_DAYS
from services.mf.benchmark_returns import benchmark_total_returns, factor_total_returns
from services.mf.evidence_math import period_returns, style_analysis
from services.mf.flows import aggregate_flows, fund_family, load_scheme_flows
from services.mf.metrics import nav_series, on_fund_calendar
from services.mf.metrics_math import rolling_alpha
from services.mf.peer import calendar_year_excess
from services.price_adjust import adjust_splits

if TYPE_CHECKING:
    from collections.abc import Iterable

MIN_NAV_POINTS = TRADING_DAYS
ROLLING_WINDOW = TRADING_DAYS * 3
CASH_LABEL = "Cash"
_MAX_PLAUSIBLE_DAILY_RETURN = 1.0
_WEEKS_PER_YEAR = 52
_RF_WEEKLY = RISK_FREE_ANNUAL / _WEEKS_PER_YEAR
_FLOW_COLUMNS = ("period_end", "aum_cr", "flow_cr", "flow_pct")
_GROUP_COLUMN = "peer_group_key"


@dataclass(frozen=True, slots=True)
class FundSeries:
    """Comparison series for one fund over a trailing window, all indexed by NAV dates."""

    scheme_name: str
    benchmark_symbol: str | None
    benchmark_basis: str | None
    growth: pd.Series
    benchmark_growth: pd.Series
    rolling_excess_3y: pd.Series
    rolling_alpha_3y: pd.Series
    drawdown: pd.Series
    calendar_excess: pd.Series


def _clean_nav(nav: pd.Series) -> pd.Series:
    """Positive, split-adjusted NAV with implausible (>100%) daily moves neutralised."""
    nav = nav[nav > 0]
    if nav.empty:
        return nav
    nav = adjust_splits(nav)
    returns = nav.pct_change()
    returns[returns.abs() > _MAX_PLAUSIBLE_DAILY_RETURN] = 0.0
    return float(nav.iloc[0]) * (1.0 + returns.fillna(0.0)).cumprod()


def _levels(daily: pd.Series) -> pd.Series:
    return (1.0 + daily.fillna(0.0)).cumprod()


def rolling_excess(nav: pd.Series, bench_daily: pd.Series, window: int = ROLLING_WINDOW) -> pd.Series:
    """Rolling annualised fund minus benchmark return over `window` NAV days (decimal)."""
    if nav.empty or bench_daily.empty:
        return pd.Series(dtype=float)
    bench_levels = _levels(on_fund_calendar(bench_daily, nav.index))
    joined = pd.concat({"f": nav, "b": bench_levels}, axis=1, join="inner").dropna()
    if len(joined) <= window:
        return pd.Series(dtype=float)
    exponent = TRADING_DAYS / window
    fund_ann = (joined["f"] / joined["f"].shift(window)) ** exponent
    bench_ann = (joined["b"] / joined["b"].shift(window)) ** exponent
    return (fund_ann - bench_ann).dropna()


def drawdown(nav: pd.Series) -> pd.Series:
    """Decline from the running peak (decimal <= 0)."""
    if nav.empty:
        return pd.Series(dtype=float)
    return nav / nav.cummax() - 1.0


def _trim(series: pd.Series, start: pd.Timestamp) -> pd.Series:
    return series if series.empty else series.loc[series.index >= start]


def _rebased(levels: pd.Series) -> pd.Series:
    return levels / float(levels.iloc[0]) * 100.0


def fund_series(scheme_name: str, benchmark_symbol: str | None, *, years: int = 5) -> FundSeries | None:
    """Window series for one fund against its benchmark; None when fewer than a year of NAV exists."""
    raw = nav_series(scheme_name)
    if len(raw[raw > 0]) < MIN_NAV_POINTS:
        return None
    nav = _clean_nav(raw)
    bench_daily = pd.Series(dtype=float)
    basis: str | None = None
    if benchmark_symbol:
        bench_daily, basis = benchmark_total_returns(benchmark_symbol)
    has_bench = not bench_daily.empty

    bench_levels = _levels(on_fund_calendar(bench_daily, nav.index)) if has_bench else pd.Series(dtype=float)
    window_start = nav.index[-1] - pd.DateOffset(years=years)
    in_window = nav.index[nav.index >= window_start]
    if has_bench:
        in_window = in_window.intersection(bench_levels.index)
    if in_window.empty:
        return None

    growth = _rebased(nav.loc[in_window])
    bench_growth = _rebased(bench_levels.loc[in_window]) if has_bench else pd.Series(dtype=float)

    fund_daily = nav.pct_change().dropna()
    excess = pd.Series(dtype=float)
    alpha = pd.Series(dtype=float)
    calendar = pd.Series(dtype=float)
    if has_bench:
        excess = rolling_excess(nav, bench_daily)
        alpha = rolling_alpha(fund_daily, on_fund_calendar(bench_daily, nav.index), window=ROLLING_WINDOW)
        calendar = calendar_year_excess(nav, bench_daily)

    return FundSeries(
        scheme_name=scheme_name,
        benchmark_symbol=benchmark_symbol,
        benchmark_basis=basis,
        growth=growth,
        benchmark_growth=bench_growth,
        rolling_excess_3y=_trim(excess, in_window[0]),
        rolling_alpha_3y=_trim(alpha, in_window[0]),
        drawdown=drawdown(nav.loc[in_window]),
        calendar_excess=calendar,
    )


def rolling_style(
    fund_daily: pd.Series, factors_daily: pd.DataFrame, *, window_weeks: int = 156, step_weeks: int = 13
) -> pd.DataFrame:
    """Style weights re-fitted on rolling weekly windows; rows = window end, columns = factors plus Cash."""
    if fund_daily.empty or factors_daily.empty:
        return pd.DataFrame()
    weekly_fund = period_returns(fund_daily, "W")
    weekly_factors = pd.DataFrame({c: period_returns(factors_daily[c].dropna(), "W") for c in factors_daily})
    joined = pd.concat([weekly_fund.rename("__fund__"), weekly_factors], axis=1, join="inner").dropna()
    if len(joined) < window_weeks:
        return pd.DataFrame()
    fund = joined["__fund__"]
    factors = joined.drop(columns="__fund__")
    columns = [*factors.columns, CASH_LABEL]
    rows: dict[pd.Timestamp, dict[str, float]] = {}
    for end in range(len(joined), window_weeks - 1, -step_weeks):
        sl = slice(end - window_weeks, end)
        fit = style_analysis(fund.iloc[sl], factors.iloc[sl], _WEEKS_PER_YEAR, rf_per_period=_RF_WEEKLY)
        if fit is None:
            continue
        rows[joined.index[end - 1]] = {c: fit.weights.get(c, 0.0) for c in columns}
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame.from_dict(rows, orient="index", columns=columns).sort_index()


def fund_style_drift(scheme_name: str) -> pd.DataFrame:
    """Rolling style weights of one fund against the factor total-return indices."""
    nav = _clean_nav(nav_series(scheme_name))
    if len(nav) < MIN_NAV_POINTS:
        return pd.DataFrame()
    factors = factor_total_returns()
    if factors.empty:
        return pd.DataFrame()
    return rolling_style(nav.pct_change().dropna(), on_fund_calendar(factors, nav.index))


def style_weights(scheme_codes: Iterable[int]) -> dict[int, dict[str, float]]:
    """Latest stored style weights per scheme code (codes without a fit omitted)."""
    codes = list(scheme_codes)
    if not codes:
        return {}
    return load_style_weights(codes)


def _empty_flows() -> pl.DataFrame:
    return pl.DataFrame(
        schema={"period_end": pl.Date, "aum_cr": pl.Float64, "flow_cr": pl.Float64, "flow_pct": pl.Float64}
    )


def peer_group_flows(scheme_codes: Iterable[int]) -> pl.DataFrame:
    """Net flow and AUM per disclosure period summed over all given plans."""
    codes = list(scheme_codes)
    if not codes:
        return _empty_flows()
    flows = load_scheme_flows(codes)
    if flows.is_empty():
        return _empty_flows()
    grouped = aggregate_flows(flows.with_columns(pl.lit("all").alias(_GROUP_COLUMN)), by=_GROUP_COLUMN)
    return grouped.select(_FLOW_COLUMNS).sort("period_end")


def with_family_flows(df: pl.DataFrame, flows: pl.DataFrame) -> pl.DataFrame:
    """Left-join trailing family flows onto screener rows by plan-agnostic fund family."""
    renamed = flows.select(
        pl.col("family").alias("_family_key"),
        pl.col("aum_cr").alias("family_aum_cr"),
        pl.col("flow_cr").alias("flow_cr_1y"),
        pl.col("flow_pct_of_start").alias("flow_pct_1y"),
        pl.col("aum_growth").alias("aum_growth_1y"),
    ).unique(subset="_family_key", keep="first")
    keyed = df.with_columns(pl.col("scheme_name").map_elements(fund_family, return_dtype=pl.Utf8).alias("_family_key"))
    return keyed.join(renamed, on="_family_key", how="left").drop("_family_key")
