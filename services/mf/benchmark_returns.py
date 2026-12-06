"""Daily benchmark and style-factor returns: total-return indices first, price indices as the fallback."""

from __future__ import annotations

import logging

import pandas as pd

from data.repositories.index_tri import ensure_index_tri
from data.repositories.stock_ohlcv import ensure_stock_data, refresh_stock_to_today
from services.benchmarks import FACTOR_TRI, TRI_NAME, daily_returns_from_ohlcv

logger = logging.getLogger(__name__)

BASIS_TRI = "TRI"
BASIS_PRICE = "price"


def _start(years: int) -> pd.Timestamp:
    return pd.Timestamp.today().normalize() - pd.DateOffset(years=years)


def _tri_returns(tri_name: str, years: int) -> pd.Series:
    """Daily returns of an NSE total-return index; empty Series when none are available."""
    frame = ensure_index_tri(tri_name, _start(years).date(), None)
    if frame.is_empty():
        return pd.Series(dtype="float64")
    closes = frame.select(["date", "tri"]).to_pandas()
    closes["date"] = pd.to_datetime(closes["date"])
    levels = closes.set_index("date").sort_index()["tri"]
    return levels.pct_change().dropna().rename(tri_name)


def _price_returns(symbol: str, years: int) -> pd.Series:
    """Daily returns for a benchmark price index from stock_ohlcv, force-refreshed to today."""
    try:
        today, db_max = refresh_stock_to_today(symbol)
        if db_max is None:
            logger.warning("Benchmark %s refresh returned no rows — CAPM stats vs it will be NaN", symbol)
            return pd.Series(dtype="float64")
        if db_max < today:
            logger.info(
                "Benchmark %s %d day(s) behind today (weekend/holiday) — using last available",
                symbol,
                (today - db_max).days,
            )
    except Exception:
        logger.exception("Forced refresh of benchmark %s failed — using whatever's in DB", symbol)

    try:
        df = ensure_stock_data(symbol, _start(years).to_pydatetime(), pd.Timestamp.today().to_pydatetime())
    except Exception:
        logger.exception("Failed to load benchmark %s — alpha/beta/TE will be NaN", symbol)
        return pd.Series(dtype="float64")
    return daily_returns_from_ohlcv(df, symbol)


def benchmark_total_returns(symbol: str, years: int = 10) -> tuple[pd.Series, str]:
    """(daily returns, basis) for a benchmark symbol; basis is "TRI" when a total-return index was used, else "price"."""
    tri_name = TRI_NAME.get(symbol)
    if tri_name:
        try:
            returns = _tri_returns(tri_name, years)
        except Exception:
            logger.exception("TRI fetch for %s failed — falling back to the price index", tri_name)
        else:
            if not returns.empty:
                return returns, BASIS_TRI
            logger.warning("No TRI rows for %s — falling back to the price index", tri_name)
    return _price_returns(symbol, years), BASIS_PRICE


def factor_total_returns(years: int = 10) -> pd.DataFrame:
    """Daily total-return series per style factor (columns = FACTOR_TRI labels); unavailable factors are omitted."""
    columns: dict[str, pd.Series] = {}
    for label, tri_name in FACTOR_TRI.items():
        try:
            returns = _tri_returns(tri_name, years)
        except Exception:
            logger.exception("Factor TRI %s (%s) failed — omitting it", label, tri_name)
            continue
        if returns.empty:
            logger.warning("Factor TRI %s (%s) has no rows — omitting it", label, tri_name)
            continue
        columns[label] = returns
    if not columns:
        return pd.DataFrame()
    return pd.DataFrame(columns).dropna(how="all")
