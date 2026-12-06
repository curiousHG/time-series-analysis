"""Per-scheme risk/return metrics from NAV history: DB loading, computation and persistence."""

from __future__ import annotations

import datetime
import logging
import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import TYPE_CHECKING, TypeVar

import pandas as pd
import quantstats as qs

from core.timing import timed, timeit
from data.repositories.amfi import get_scheme_code, load_sub_categories
from data.repositories.holdings import load_holding_weights
from data.repositories.metadata import load_expense_ratios, load_metadata_benchmarks
from data.repositories.nav import load_nav_points, load_scheme_names_with_nav
from data.repositories.scheme_codes import resolve_codes
from data.repositories.scheme_metrics import clear_metrics, find_stale_schemes, load_metrics, upsert_metrics
from services.benchmarks import benchmark_for_fund
from services.constants import RISK_FREE_ANNUAL, TRADING_DAYS
from services.mf.benchmark_returns import benchmark_total_returns, factor_total_returns
from services.mf.evidence_math import (
    capture_ratios,
    excess_and_ir,
    period_returns,
    probabilistic_sharpe,
    style_analysis,
)
from services.mf.metrics_math import (
    absolute_return_or_nan,
    compute_alpha_beta,
    rolling_beat_rate,
    rolling_cagr_stats,
    safe_stat,
    windowed_cagr,
)
from services.price_adjust import adjust_splits

if TYPE_CHECKING:
    import polars as pl

logger = logging.getLogger(__name__)

_Frame = TypeVar("_Frame", pd.Series, pd.DataFrame)

_DEFUNCT_AFTER_DAYS = 270
_MAX_PLAUSIBLE_DAILY_RETURN = 1.0
_PERCENT_SCALE_MIN_TOTAL = 1.5
_THREE_YEARS = TRADING_DAYS * 3
_FIVE_YEARS = TRADING_DAYS * 5
_WEEKS_PER_YEAR = 52
_RF_WEEKLY = RISK_FREE_ANNUAL / _WEEKS_PER_YEAR
_EVIDENCE_KEYS = (
    "vol_3y", "sharpe_3y", "sortino_3y", "max_dd_3y", "psr_3y",
    "excess_3y", "excess_5y", "alpha_3y", "beta_3y", "te_3y", "ir_3y", "ir_5y", "gross_ir_3y", "te_5y", "gross_ir_5y",
    "up_capture_3y", "down_capture_3y", "beat_rate_1y_windows",
    "style_alpha_3y", "style_alpha_t_3y", "style_r2_3y",
)  # fmt: skip


def nav_series(scheme_name: str) -> pd.Series:
    """Daily NAV as a date-indexed pd.Series, read by the resolved scheme_code (empty if none)."""
    code = resolve_codes([scheme_name]).get(scheme_name)
    rows = load_nav_points(scheme_name, code)
    if not rows:
        return pd.Series(dtype=float)
    s = pd.Series({pd.Timestamp(d): float(v) for d, v in rows})
    return s.sort_index()


def _holdings_composition(scheme_name: str) -> dict[str, float]:
    """Composition + concentration weights from the latest mf_holdings snapshot; floats in [0, 1], NaN if absent."""
    nan = dict.fromkeys(("pct_equity", "pct_debt", "pct_cash", "pct_top3", "pct_top5", "pct_top10"), math.nan)  # fmt: skip
    code = get_scheme_code(scheme_name)
    if code is None:
        return nan
    rows = load_holding_weights(code)
    if not rows:
        return nan

    latest_date = rows[0][2]
    latest = [r for r in rows if r[2] == latest_date and r[0] is not None]
    if not latest:
        return nan

    weights = [float(w) for (w, _, _) in latest]
    total = sum(weights) or 1.0
    weights = [w / 100.0 if total > _PERCENT_SCALE_MIN_TOTAL else w for w in weights]

    pct_equity = pct_debt = pct_cash = 0.0
    for w, ac, _ in latest:
        if ac is None:
            continue
        a = str(ac).lower()
        weight = (w / 100.0) if total > _PERCENT_SCALE_MIN_TOTAL else w
        if "equity" in a:
            pct_equity += weight
        elif "debt" in a or "bond" in a:
            pct_debt += weight
        elif "cash" in a or "money market" in a or "tbill" in a or "tri-party" in a:
            pct_cash += weight

    weights_sorted = sorted(weights, reverse=True)
    return {
        "pct_equity": pct_equity,
        "pct_debt": pct_debt,
        "pct_cash": pct_cash,
        "pct_top3": float(sum(weights_sorted[:3])),
        "pct_top5": float(sum(weights_sorted[:5])),
        "pct_top10": float(sum(weights_sorted[:10])),
    }


def _weekly_pair(fund: pd.Series, bench: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Weekly fund and benchmark returns over their shared daily dates."""
    common = pd.concat([fund.rename("f"), bench.rename("b")], axis=1, join="inner").dropna()
    return period_returns(common["f"], "W"), period_returns(common["b"], "W")


def _style_metrics(fund_3y: pd.Series, factor_returns: pd.DataFrame) -> dict[str, float | dict[str, float]]:
    weekly_fund = period_returns(fund_3y, "W")
    weekly_factors = pd.DataFrame({c: period_returns(factor_returns[c].dropna(), "W") for c in factor_returns})
    weekly_factors = weekly_factors.reindex(weekly_fund.index).dropna()
    fit = style_analysis(
        weekly_fund.reindex(weekly_factors.index), weekly_factors, _WEEKS_PER_YEAR, rf_per_period=_RF_WEEKLY
    )
    if fit is None:
        return {}
    return {
        "style_alpha_3y": fit.alpha,
        "style_alpha_t_3y": fit.alpha_t,
        "style_r2_3y": fit.r2,
        "style_weights_3y": {k: round(float(v), 4) for k, v in fit.weights.items()},
    }


def _relative_metrics(
    returns: pd.Series,
    nav: pd.Series,
    benchmark: pd.Series,
    factor_returns: pd.DataFrame | None,
    ter: float | None,
) -> dict[str, float | dict[str, float] | None]:
    """Benchmark-relative 3Y/5Y evidence metrics; keys absent when the history or overlap is insufficient."""
    out: dict[str, float | dict[str, float] | None] = {}
    if len(returns) >= _THREE_YEARS:
        fund_3y = returns.iloc[-_THREE_YEARS:]
        bench_3y = benchmark.loc[fund_3y.index[0] : fund_3y.index[-1]]
        ab = compute_alpha_beta(fund_3y, bench_3y)
        if ab is not None:
            out["alpha_3y"], out["beta_3y"] = ab.alpha, ab.beta
        weekly_fund, weekly_bench = _weekly_pair(fund_3y, bench_3y)
        stats = excess_and_ir(weekly_fund, weekly_bench, _WEEKS_PER_YEAR, ter)
        if stats is not None:
            out.update(excess_3y=stats.excess, te_3y=stats.te, ir_3y=stats.ir, gross_ir_3y=stats.gross_ir)
        captures = capture_ratios(period_returns(fund_3y, "M"), period_returns(bench_3y, "M"))
        if captures is not None:
            out["up_capture_3y"], out["down_capture_3y"] = captures
        if factor_returns is not None and not factor_returns.empty:
            out.update(_style_metrics(fund_3y, factor_returns))
    if len(returns) >= _FIVE_YEARS:
        fund_5y = returns.iloc[-_FIVE_YEARS:]
        weekly_fund, weekly_bench = _weekly_pair(fund_5y, benchmark.loc[fund_5y.index[0] : fund_5y.index[-1]])
        stats = excess_and_ir(weekly_fund, weekly_bench, _WEEKS_PER_YEAR, ter)
        if stats is not None:
            out.update(excess_5y=stats.excess, te_5y=stats.te, ir_5y=stats.ir, gross_ir_5y=stats.gross_ir)
    out["beat_rate_1y_windows"] = rolling_beat_rate(nav, (1.0 + benchmark).cumprod(), TRADING_DAYS)
    return out


def _absolute_3y_metrics(returns: pd.Series) -> dict[str, float | None]:
    if len(returns) < _THREE_YEARS:
        return {}
    last_3y = returns.iloc[-_THREE_YEARS:]
    weekly = period_returns(last_3y, "W")
    return {
        "vol_3y": safe_stat(qs.stats.volatility, last_3y),
        "sharpe_3y": safe_stat(qs.stats.sharpe, last_3y, rf=RISK_FREE_ANNUAL),
        "sortino_3y": safe_stat(qs.stats.sortino, last_3y, rf=RISK_FREE_ANNUAL),
        "max_dd_3y": safe_stat(qs.stats.max_drawdown, last_3y),
        "psr_3y": probabilistic_sharpe(weekly - _RF_WEEKLY),
    }


def on_fund_calendar(returns: _Frame, dates: pd.DatetimeIndex) -> _Frame:
    """Daily index returns re-based onto a fund's NAV dates, so both sides of every return span the same days.

    Index levels are carried forward to each NAV date before differencing: a session only one side traded
    (a Sunday Budget or Muhurat session) folds into the next shared day instead of misaligning the pair.
    Rebuilt from raw arrays so concurrent workers never share a pandas index, whose lazy engine is not thread-safe.
    """
    private_index = pd.DatetimeIndex(returns.index.to_numpy())
    if isinstance(returns, pd.DataFrame):
        private = pd.DataFrame(returns.to_numpy(), index=private_index, columns=list(returns.columns))
    else:
        private = pd.Series(returns.to_numpy(), index=private_index, name=returns.name)
    levels = (1.0 + private.fillna(0.0)).cumprod()
    on_dates = levels.reindex(levels.index.union(dates)).ffill().reindex(dates)
    return on_dates.pct_change(fill_method=None).dropna(how="all")


@timeit("mf_metrics.compute_metrics_for_scheme", slow_threshold_ms=50)
def compute_metrics_for_scheme(
    scheme_name: str,
    benchmark_returns: pd.Series | None = None,
    *,
    benchmark_symbol: str | None = None,
    benchmark_basis: str | None = None,
    factor_returns: pd.DataFrame | None = None,
    ter: float | None = None,
) -> dict | None:
    """Metrics dict (keys mirror data.constants.METRIC_FIELDS + `scheme_name`), or None if < ~1Y history.

    `benchmark_returns` (e.g. Nifty 50 daily total returns) populates the alpha/beta/TE and 3Y/5Y relative
    metrics; NaN without it. `factor_returns` adds style analysis; `ter` (decimal) nets the fund's information ratio.
    """
    if "segregated" in scheme_name.lower():
        return None

    nav = nav_series(scheme_name)
    nav = nav[nav > 0]
    if len(nav) < TRADING_DAYS:
        return None
    if (datetime.date.today() - nav.index[-1].date()).days > _DEFUNCT_AFTER_DAYS:
        return None

    nav = adjust_splits(nav)
    returns = nav.pct_change().dropna()
    if returns.empty:
        return None

    bad = returns[returns.abs() > _MAX_PLAUSIBLE_DAILY_RETURN]
    if not bad.empty:
        logger.info(
            "'%s': dropping %d corrupt NAV return-day(s); worst %.0f%% on %s",
            scheme_name,
            len(bad),
            float(bad.loc[bad.abs().idxmax()]) * 100,
            bad.abs().idxmax().date(),
        )
        returns = returns.drop(bad.index)
        if len(returns) < TRADING_DAYS:
            return None

    if benchmark_returns is not None and not benchmark_returns.empty:
        benchmark_returns = on_fund_calendar(benchmark_returns, nav.index)
    if factor_returns is not None and not factor_returns.empty:
        factor_returns = on_fund_calendar(factor_returns, nav.index)

    last_year = returns.iloc[-TRADING_DAYS:]

    sharpe = safe_stat(qs.stats.sharpe, last_year, rf=RISK_FREE_ANNUAL)
    sortino = safe_stat(qs.stats.sortino, last_year, rf=RISK_FREE_ANNUAL)
    calmar = safe_stat(qs.stats.calmar, last_year)
    gain_to_pain = safe_stat(qs.stats.gain_to_pain_ratio, last_year)
    vol = safe_stat(qs.stats.volatility, last_year)
    negative_returns = last_year[last_year < 0]
    downside_vol = float(negative_returns.std() * math.sqrt(TRADING_DAYS)) if len(negative_returns) > 1 else math.nan

    max_dd = safe_stat(qs.stats.max_drawdown, last_year)
    cumulative_return_1y = float((1.0 + last_year).prod() - 1.0)
    avg_daily_return_1y = float(last_year.mean())

    pos = last_year[last_year > 0]
    neg = last_year[last_year < 0]
    win_rate = float(len(pos) / len(last_year)) if len(last_year) else math.nan
    best_day = safe_stat(qs.stats.best, last_year)
    worst_day = safe_stat(qs.stats.worst, last_year)
    var_95 = safe_stat(qs.stats.var, last_year)
    cvar_95 = safe_stat(qs.stats.cvar, last_year)
    skew = safe_stat(qs.stats.skew, last_year)
    kurt = safe_stat(qs.stats.kurtosis, last_year)

    kelly = safe_stat(qs.stats.kelly_criterion, last_year)
    avg_win = float(pos.mean()) if len(pos) else math.nan
    avg_loss = float(neg.mean()) if len(neg) else math.nan
    payoff_ratio = float(abs(avg_win / avg_loss)) if avg_loss and not math.isnan(avg_win) else math.nan

    all_time_high = float(nav.max())
    pct_from_ath = float(nav.iloc[-1] / all_time_high - 1) if all_time_high > 0 else math.nan
    max_dd_all = safe_stat(qs.stats.max_drawdown, returns)

    rolling_1y = rolling_cagr_stats(nav, TRADING_DAYS)
    rolling_3y = rolling_cagr_stats(nav, TRADING_DAYS * 3)
    rolling_5y = rolling_cagr_stats(nav, TRADING_DAYS * 5)

    abs_3m = absolute_return_or_nan(nav, TRADING_DAYS // 4)
    abs_6m = absolute_return_or_nan(nav, TRADING_DAYS // 2)
    abs_1y = absolute_return_or_nan(nav, TRADING_DAYS)

    composition = _holdings_composition(scheme_name)

    alpha = beta = r2 = tracking_err = math.nan
    if benchmark_returns is not None and not benchmark_returns.empty:
        ab = compute_alpha_beta(last_year, benchmark_returns)
        if ab is not None:
            alpha, beta, r2 = ab.alpha, ab.beta, ab.r2
        te = compute_tracking_error(scheme_name, benchmark_returns)
        if te is not None:
            tracking_err = te

    evidence = dict.fromkeys(_EVIDENCE_KEYS, math.nan)
    evidence.update(_absolute_3y_metrics(returns))
    if benchmark_returns is not None and not benchmark_returns.empty:
        evidence.update(_relative_metrics(returns, nav, benchmark_returns, factor_returns, ter))

    return {
        **evidence,
        "style_weights_3y": evidence.get("style_weights_3y"),
        "benchmark_symbol": benchmark_symbol,
        "benchmark_basis": benchmark_basis,
        "scheme_name": scheme_name,
        "cagr_1y": windowed_cagr(nav, TRADING_DAYS),
        "cagr_3y": windowed_cagr(nav, TRADING_DAYS * 3),
        "cagr_5y": windowed_cagr(nav, TRADING_DAYS * 5),
        "cagr_10y": windowed_cagr(nav, TRADING_DAYS * 10),
        "vol_1y": vol,
        "downside_vol_1y": downside_vol,
        "sharpe_1y": sharpe,
        "sortino_1y": sortino,
        "calmar_1y": calmar,
        "gain_to_pain_1y": gain_to_pain,
        "max_dd_1y": max_dd,
        "cumulative_return_1y": cumulative_return_1y,
        "avg_daily_return_1y": avg_daily_return_1y,
        "win_rate_1y": win_rate,
        "best_day_1y": best_day,
        "worst_day_1y": worst_day,
        "var_95_1y": var_95,
        "cvar_95_1y": cvar_95,
        "skew_1y": skew,
        "kurt_1y": kurt,
        "kelly_1y": kelly,
        "avg_win_1y": avg_win,
        "avg_loss_1y": avg_loss,
        "payoff_ratio_1y": payoff_ratio,
        "max_dd_all": max_dd_all,
        "pct_from_ath": pct_from_ath,
        "abs_return_3m": abs_3m,
        "abs_return_6m": abs_6m,
        "abs_return_1y": abs_1y,
        "pct_equity": composition["pct_equity"],
        "pct_debt": composition["pct_debt"],
        "pct_cash": composition["pct_cash"],
        "pct_top3": composition["pct_top3"],
        "pct_top5": composition["pct_top5"],
        "pct_top10": composition["pct_top10"],
        "alpha_1y": alpha,
        "beta_1y": beta,
        "r2_1y": r2,
        "tracking_error_1y": tracking_err,
        "rolling_1y_min": rolling_1y["min"],
        "rolling_1y_median": rolling_1y["median"],
        "rolling_1y_mean": rolling_1y["mean"],
        "rolling_1y_max": rolling_1y["max"],
        "rolling_3y_min": rolling_3y["min"],
        "rolling_3y_median": rolling_3y["median"],
        "rolling_3y_mean": rolling_3y["mean"],
        "rolling_3y_max": rolling_3y["max"],
        "rolling_5y_min": rolling_5y["min"],
        "rolling_5y_median": rolling_5y["median"],
        "rolling_5y_mean": rolling_5y["mean"],
        "rolling_5y_max": rolling_5y["max"],
        "inception_date": nav.index[0].date(),
        "last_nav": float(nav.iloc[-1]),
        "last_nav_date": nav.index[-1].date(),
        "history_days": len(nav),
    }


def compute_tracking_error(scheme_name: str, benchmark_returns: pd.Series, window: int = TRADING_DAYS) -> float | None:
    """Annualised tracking error: std-dev of (fund - benchmark) daily returns; None if < 60 overlapping days."""
    if benchmark_returns is None or benchmark_returns.empty:
        return None
    nav = nav_series(scheme_name)
    if len(nav) < window + 1:
        return None
    fund_ret = nav.pct_change().dropna().iloc[-window:]
    common = pd.concat([fund_ret.rename("f"), benchmark_returns.rename("b")], axis=1, join="inner").dropna()
    if len(common) < 60:
        return None
    diff = common["f"] - common["b"]
    return float(diff.std() * math.sqrt(TRADING_DAYS))


@timeit("mf_metrics.recompute_metrics")
def recompute_metrics(scheme_names: list[str] | None = None, *, max_workers: int = 4) -> int:
    """Recompute and persist metrics for `scheme_names` (or every scheme with NAV); returns rows upserted.

    Schemes that compute to None (corrupt NAV, short history) get their stale cache row evicted.
    """
    if scheme_names is None:
        scheme_names = load_scheme_names_with_nav()

    scheme_names = list(dict.fromkeys(scheme_names))
    if not scheme_names:
        return 0

    subcats = load_sub_categories(scheme_names)
    meta_bench = load_metadata_benchmarks(scheme_names)
    bench_sym_by_name = {n: benchmark_for_fund(subcats.get(n), meta_bench.get(n)) for n in scheme_names}
    distinct_syms = sorted({s for s in bench_sym_by_name.values() if s})
    logger.info("recompute: %d funds across %d benchmark(s): %s", len(scheme_names), len(distinct_syms), distinct_syms)
    bench_cache = {sym: benchmark_total_returns(sym) for sym in distinct_syms}
    factor_returns = factor_total_returns()
    ters = {n: (pct / 100.0 if pct is not None else None) for n, pct in load_expense_ratios(scheme_names).items()}

    def _submit(pool: ThreadPoolExecutor, name: str):
        symbol = bench_sym_by_name.get(name)
        returns, basis = bench_cache.get(symbol or "", (None, None))
        return pool.submit(
            compute_metrics_for_scheme,
            name,
            returns,
            benchmark_symbol=symbol,
            benchmark_basis=basis,
            factor_returns=factor_returns,
            ter=ters.get(name),
        )

    rows: list[dict] = []
    skipped: list[str] = []
    with (
        timed(f"mf_metrics.recompute_metrics.parallel(n={len(scheme_names)})"),
        ThreadPoolExecutor(max_workers=max_workers) as pool,
    ):
        futures = {_submit(pool, n): n for n in scheme_names}
        for future in as_completed(futures):
            name = futures[future]
            try:
                m = future.result()
                if m is None:
                    skipped.append(name)
                else:
                    rows.append(m)
            except Exception as e:
                logger.warning("Metric compute failed for %s: %s", name, e)
                skipped.append(name)

    upserted = upsert_metrics(rows)
    if skipped:
        evicted = clear_metrics(skipped)
        logger.info("Evicted %d stale cache row(s) for %d skipped scheme(s)", evicted, len(skipped))
    return upserted


@timeit("mf_metrics.recompute_stale")
def recompute_stale_metrics(*, max_workers: int = 4) -> int:
    """Recompute metrics only for schemes whose cache is older than the latest NAV (daily cron / post-sync hook)."""
    stale = find_stale_schemes()
    if not stale:
        return 0
    logger.info("Recomputing metrics for %d stale scheme(s)", len(stale))
    return recompute_metrics(stale, max_workers=max_workers)


def load_cached_metrics(scheme_names: list[str] | None = None) -> pl.DataFrame:
    """Read pre-computed metrics from mf_scheme_metrics — single SELECT, no quantstats."""
    return load_metrics(scheme_names)
