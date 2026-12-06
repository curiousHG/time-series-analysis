"""Unit tests for rolling_alpha and rolling_beat_rate (services.mf.metrics_math)."""

import numpy as np
import pandas as pd
import pytest

from services.mf.metrics_math import rolling_alpha, rolling_beat_rate


def _dates(n: int) -> pd.DatetimeIndex:
    return pd.bdate_range("2022-01-03", periods=n)


def test_rolling_alpha_recovers_constructed_drift():
    """fund = 1.0 x bench + constant daily drift → alpha ≈ drift * 252, beta absorbed."""
    rng = np.random.default_rng(42)
    n, window = 500, 126
    bench = pd.Series(rng.normal(0.0004, 0.01, n), index=_dates(n))
    drift = 0.0002  # 5.04% annualised
    fund = bench + drift
    alpha = rolling_alpha(fund, bench, window=window)
    assert len(alpha) == n - window + 1
    assert alpha.mean() == pytest.approx(drift * 252, rel=1e-6)
    assert alpha.std() == pytest.approx(0.0, abs=1e-9)  # exact relationship → constant alpha


def test_rolling_alpha_short_overlap_empty():
    short = pd.Series([0.01] * 50, index=_dates(50))
    assert rolling_alpha(short, short, window=126).empty


def test_rolling_beat_rate_exact_fraction():
    """Fund beats the benchmark in exactly the windows ending in the second half."""
    n, w = 160, 20
    idx = _dates(n)
    bench_prices = pd.Series(100.0 * (1.001 ** np.arange(n)), index=idx)
    # Fund flat in the first half (loses every window), then rises faster (wins every window
    # fully inside the second half).
    fund = np.concatenate([np.full(80, 100.0), 100.0 * (1.005 ** np.arange(1, 81))])
    nav = pd.Series(fund, index=idx)

    rate = rolling_beat_rate(nav, bench_prices, window_days=w, min_windows=10)
    assert rate is not None
    # Windows fully inside the flat half lose; fully inside the rising half win (0.5%>0.1%/day).
    assert 0.3 < rate < 0.7


def test_rolling_beat_rate_insufficient_windows():
    nav = pd.Series([100.0, 101.0], index=_dates(2))
    assert rolling_beat_rate(nav, nav, window_days=20) is None


def test_rolling_beat_rate_always_beats():
    n, w = 120, 20
    idx = _dates(n)
    bench = pd.Series(100.0 * (1.0001 ** np.arange(n)), index=idx)
    nav = pd.Series(100.0 * (1.001 ** np.arange(n)), index=idx)
    assert rolling_beat_rate(nav, bench, window_days=w) == pytest.approx(1.0)


def test_portfolio_axis_metrics_covers_all_risk_axes():
    from services.mf.metrics_math import portfolio_axis_metrics

    rng = np.random.default_rng(7)
    returns = pd.Series(rng.normal(0.0005, 0.01, 400), index=_dates(400))
    m = portfolio_axis_metrics(returns)
    for key in ("cagr_1y", "vol_1y", "downside_vol_1y", "cvar_95_1y", "max_dd_1y", "sharpe_1y"):
        assert key in m and not np.isnan(m[key]), key
    assert m["vol_1y"] > 0
    assert m["downside_vol_1y"] > 0
    assert m["cvar_95_1y"] < 0
    assert m["max_dd_1y"] < 0


def test_portfolio_axis_metrics_short_series_nan():
    from services.mf.metrics_math import portfolio_axis_metrics

    short = pd.Series([0.001] * 100, index=_dates(100))
    assert all(np.isnan(v) for v in portfolio_axis_metrics(short).values())


def test_sharpe_uses_annual_risk_free_rate():
    import numpy as np
    import pandas as pd

    from services.constants import RISK_FREE_ANNUAL, TRADING_DAYS
    from services.mf.metrics_math import compute_metrics_from_returns

    returns = pd.Series(
        np.random.RandomState(1).normal(0.0006, 0.01, TRADING_DAYS),
        index=pd.bdate_range("2025-01-01", periods=TRADING_DAYS),
    )
    rf_daily = (1 + RISK_FREE_ANNUAL) ** (1 / TRADING_DAYS) - 1
    expected = (returns - rf_daily).mean() / returns.std(ddof=1) * np.sqrt(TRADING_DAYS)
    assert compute_metrics_from_returns(returns)["sharpe_1y"] == pytest.approx(expected, rel=1e-6)
