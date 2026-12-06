"""Pure evidence maths for fund-vs-benchmark skill: capture, IR, alpha t-stat, PSR/DSR, style analysis."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import kurtosis, norm, skew

EULER_GAMMA = 0.5772156649
_FREQ_ALIAS = {"W": "W-FRI", "M": "ME"}
_EPS = 1e-12
_WEIGHT_FLOOR = 1e-4


@dataclass(frozen=True, slots=True)
class ExcessStats:
    """Annualised geometric excess return, tracking error and information ratios over `n` aligned periods."""

    excess: float
    te: float
    ir: float
    gross_ir: float | None
    n: int


@dataclass(frozen=True, slots=True)
class StyleFit:
    """Returns-based style fit: factor weights, annualised selection alpha and its t-stat, R-squared, TE."""

    weights: dict[str, float]
    alpha: float
    alpha_t: float
    r2: float
    te: float
    n: int


def period_returns(daily: pd.Series, freq: str = "W") -> pd.Series:
    """Compound daily simple returns into weekly (Friday) or month-end period returns."""
    rule = _FREQ_ALIAS.get(freq, freq)
    grouped = (1.0 + daily.dropna()).resample(rule)
    return (grouped.prod() - 1.0)[grouped.count() > 0]


def align(*series: pd.Series) -> pd.DataFrame:
    """Inner-join the series on their index and drop rows with any NaN."""
    return pd.concat(list(series), axis=1, join="inner").dropna()


def _geo_mean(returns: pd.Series) -> float:
    return float(np.prod(1.0 + returns.to_numpy()) ** (1.0 / len(returns)) - 1.0)


def capture_ratios(fund: pd.Series, bench: pd.Series, min_obs: int = 12) -> tuple[float, float] | None:
    """Geometric up/down capture (1.0 == 100%) on aligned period returns; None if too short or one-sided."""
    df = align(fund.rename("f"), bench.rename("b"))
    if len(df) < min_obs:
        return None
    ratios = []
    for mask in (df["b"] > 0, df["b"] < 0):
        side = df[mask]
        if side.empty:
            return None
        denom = _geo_mean(side["b"])
        if abs(denom) < _EPS:
            return None
        ratios.append(_geo_mean(side["f"]) / denom)
    return ratios[0], ratios[1]


def _annualised(returns: pd.Series, periods_per_year: int) -> float:
    growth = float(np.prod(1.0 + returns.to_numpy()))
    if growth <= 0:
        return math.nan
    return growth ** (periods_per_year / len(returns)) - 1.0


def excess_and_ir(
    fund: pd.Series,
    bench: pd.Series,
    periods_per_year: int,
    ter: float | None = None,
    min_obs: int = 26,
) -> ExcessStats | None:
    """Annualised geometric excess return, tracking error and (gross) information ratio."""
    df = align(fund.rename("f"), bench.rename("b"))
    if len(df) < min_obs:
        return None
    fund_ann = _annualised(df["f"], periods_per_year)
    bench_ann = _annualised(df["b"], periods_per_year)
    if math.isnan(fund_ann) or math.isnan(bench_ann):
        return None
    excess = fund_ann - bench_ann
    te = float((df["f"] - df["b"]).std(ddof=1) * math.sqrt(periods_per_year))
    flat = te < _EPS
    ir = 0.0 if flat else excess / te
    gross_ir = None if ter is None else (0.0 if flat else (excess + ter) / te)
    return ExcessStats(excess=excess, te=te, ir=ir, gross_ir=gross_ir, n=len(df))


def alpha_tstat(fund: pd.Series, bench: pd.Series, min_obs: int = 26) -> float | None:
    """t-statistic of the OLS intercept in fund = a + b * bench (classic standard error)."""
    df = align(fund.rename("f"), bench.rename("b"))
    n = len(df)
    if n < max(min_obs, 3):
        return None
    x = df["b"].to_numpy()
    y = df["f"].to_numpy()
    sxx = float(np.sum((x - x.mean()) ** 2))
    if sxx < _EPS:
        return None
    slope = float(np.sum((x - x.mean()) * (y - y.mean())) / sxx)
    intercept = float(y.mean() - slope * x.mean())
    resid = y - intercept - slope * x
    s2 = float(np.sum(resid**2) / (n - 2))
    se = math.sqrt(s2 * (1.0 / n + x.mean() ** 2 / sxx))
    if se < _EPS:
        return None
    return intercept / se


def probabilistic_sharpe(returns: pd.Series, sr_star: float = 0.0, min_obs: int = 26) -> float | None:
    """Probabilistic Sharpe ratio (Bailey and Lopez de Prado) on per-period returns."""
    r = returns.dropna()
    n = len(r)
    if n < min_obs:
        return None
    std = float(r.std(ddof=1))
    if std < _EPS:
        return None
    sr = float(r.mean()) / std
    g3 = float(skew(r.to_numpy(), bias=False))
    g4 = float(kurtosis(r.to_numpy(), fisher=False, bias=False))
    denom = 1.0 - g3 * sr + (g4 - 1.0) / 4.0 * sr**2
    if denom <= 0:
        return None
    return float(norm.cdf((sr - sr_star) * math.sqrt(n - 1) / math.sqrt(denom)))


def expected_max_sharpe(n_trials: int, sr_variance: float) -> float:
    """Expected maximum Sharpe ratio across `n_trials` independent null trials (deflated Sharpe benchmark)."""
    if n_trials <= 1:
        return 0.0
    return math.sqrt(sr_variance) * (
        (1.0 - EULER_GAMMA) * norm.ppf(1.0 - 1.0 / n_trials) + EULER_GAMMA * norm.ppf(1.0 - 1.0 / (n_trials * math.e))
    )


def style_analysis(
    fund: pd.Series,
    factors: pd.DataFrame,
    periods_per_year: int,
    rf_per_period: float | None = None,
    min_obs: int = 52,
) -> StyleFit | None:
    """Sharpe returns-based style analysis: long-only weights summing to 1 minimising selection variance."""
    usable = factors.dropna(axis=1, how="all")
    if usable.shape[1] == 0:
        return None
    df = align(fund.rename("__fund__"), usable)
    if rf_per_period is not None:
        df["Cash"] = rf_per_period
    if len(df) < min_obs:
        return None
    y = df["__fund__"].to_numpy()
    names = [c for c in df.columns if c != "__fund__"]
    x = df[names].to_numpy()
    k = len(names)

    def objective(w: np.ndarray) -> float:
        return float(np.var(y - x @ w, ddof=1))

    result = minimize(
        objective,
        np.full(k, 1.0 / k),
        method="SLSQP",
        bounds=[(0.0, 1.0)] * k,
        constraints=[{"type": "eq", "fun": lambda w: float(np.sum(w) - 1.0)}],
        options={"ftol": 1e-14, "maxiter": 500},
    )
    if not result.success:
        return None
    w = np.clip(result.x, 0.0, None)
    w[w < _WEIGHT_FLOOR] = 0.0
    total = w.sum()
    if total <= 0:
        return None
    w = w / total
    sel = y - x @ w
    var_fund = float(np.var(y, ddof=1))
    if var_fund < _EPS:
        return None
    n = len(df)
    sel_std = float(np.std(sel, ddof=1))
    alpha_t = 0.0 if sel_std < _EPS else float(sel.mean() / (sel_std / math.sqrt(n)))
    return StyleFit(
        weights={name: float(wi) for name, wi in zip(names, w, strict=True)},
        alpha=float(sel.mean() * periods_per_year),
        alpha_t=alpha_t,
        r2=1.0 - float(np.var(sel, ddof=1)) / var_fund,
        te=sel_std * math.sqrt(periods_per_year),
        n=n,
    )
