"""Fund comparison series: rolling excess, drawdown, rolling style, fund_series wiring and flow joins."""

from __future__ import annotations

import datetime

import numpy as np
import pandas as pd
import polars as pl
import pytest

from services.mf import compare

DAYS = pd.bdate_range("2019-01-01", periods=1800)


def _daily(seed: int, n: int = 1800, scale: float = 0.01) -> pd.Series:
    rng = np.random.default_rng(seed)
    return pd.Series(rng.normal(0.0004, scale, n), index=DAYS[:n])


def _levels(daily: pd.Series) -> pd.Series:
    return 100.0 * (1.0 + daily).cumprod()


def test_rolling_excess_recovers_constant_drag() -> None:
    bench = _daily(1)
    drag = 0.0001
    nav = _levels(bench - drag).reindex(DAYS)
    nav = pd.concat([pd.Series([100.0], index=[DAYS[0] - pd.Timedelta(days=1)]), nav.iloc[1:]])
    nav = _levels((bench - drag).iloc[1:])
    out = compare.rolling_excess(nav, bench, window=252)
    expected = -drag * 252
    assert not out.empty
    assert out.mean() == pytest.approx(expected, abs=0.01)


def test_rolling_excess_empty_when_short() -> None:
    bench = _daily(2, 100)
    assert compare.rolling_excess(_levels(bench), bench, window=252).empty


def test_drawdown_known_path() -> None:
    nav = pd.Series([100.0, 120.0, 90.0, 120.0, 130.0], index=pd.bdate_range("2024-01-01", periods=5))
    dd = compare.drawdown(nav)
    assert dd.min() == pytest.approx(-0.25)
    assert dd.iloc[-1] == 0.0


def test_rolling_style_recovers_weights() -> None:
    a = _daily(3, scale=0.012)
    b = _daily(4, scale=0.008)
    fund = 0.7 * a + 0.3 * b
    out = compare.rolling_style(fund, pd.DataFrame({"A": a, "B": b}))
    assert list(out.columns) == ["A", "B", "Cash"]
    assert not out.isna().any().any()
    assert out["A"].iloc[-1] == pytest.approx(0.7, abs=0.06)
    assert out["B"].iloc[-1] == pytest.approx(0.3, abs=0.06)
    assert out.sum(axis=1).tolist() == pytest.approx([1.0] * len(out))


def test_rolling_style_empty_when_short() -> None:
    a = _daily(5, 300)
    b = _daily(6, 300)
    assert compare.rolling_style(0.5 * a + 0.5 * b, pd.DataFrame({"A": a, "B": b})).empty


def _patch_loaders(monkeypatch: pytest.MonkeyPatch, nav: pd.Series, bench: pd.Series | None) -> None:
    monkeypatch.setattr(compare, "nav_series", lambda name: nav)
    empty: tuple[pd.Series, str] = (pd.Series(dtype=float), "price")
    result = empty if bench is None else (bench, "TRI")
    monkeypatch.setattr(compare, "benchmark_total_returns", lambda symbol: result)


def test_fund_series_end_to_end(monkeypatch: pytest.MonkeyPatch) -> None:
    days = pd.bdate_range("2017-06-01", "2025-12-31")
    bench = pd.Series(np.random.default_rng(7).normal(0.0004, 0.01, len(days)), index=days).iloc[1:]
    nav = _levels(bench - 0.0001)
    nav = pd.concat([pd.Series([100.0], index=[days[0]]), nav]).sort_index()
    _patch_loaders(monkeypatch, nav, bench)
    out = compare.fund_series("Fund", "NIFTY", years=5)
    assert out is not None
    assert out.benchmark_basis == "TRI"
    assert out.growth.iloc[0] == pytest.approx(100.0)
    assert out.benchmark_growth.iloc[0] == pytest.approx(100.0)
    assert out.growth.index.equals(out.benchmark_growth.index)
    assert out.growth.index[0] >= nav.index[-1] - pd.DateOffset(years=5)
    assert out.drawdown.max() <= 0.0
    assert not out.rolling_excess_3y.empty
    assert out.rolling_excess_3y.index[0] >= out.growth.index[0]
    assert not out.rolling_alpha_3y.empty
    assert out.calendar_excess.index.max() == 2024
    assert 2025 not in out.calendar_excess.index
    assert 2017 not in out.calendar_excess.index


def test_fund_series_short_history(monkeypatch: pytest.MonkeyPatch) -> None:
    nav = _levels(_daily(8, 200))
    _patch_loaders(monkeypatch, nav, None)
    assert compare.fund_series("Fund", None) is None


def test_fund_series_without_benchmark(monkeypatch: pytest.MonkeyPatch) -> None:
    nav = _levels(_daily(9, 800))
    _patch_loaders(monkeypatch, nav, None)
    out = compare.fund_series("Fund", None, years=2)
    assert out is not None
    assert out.benchmark_basis is None
    assert out.benchmark_growth.empty
    assert out.rolling_excess_3y.empty
    assert out.calendar_excess.empty
    assert out.growth.iloc[0] == pytest.approx(100.0)


def test_fund_style_drift(monkeypatch: pytest.MonkeyPatch) -> None:
    a = _daily(10, scale=0.012)
    b = _daily(11, scale=0.008)
    nav = _levels(0.7 * a + 0.3 * b)
    monkeypatch.setattr(compare, "nav_series", lambda name: nav)
    monkeypatch.setattr(compare, "factor_total_returns", lambda: pd.DataFrame({"A": a, "B": b}))
    out = compare.fund_style_drift("Fund")
    assert list(out.columns) == ["A", "B", "Cash"]
    assert out["A"].iloc[-1] > out["B"].iloc[-1]


def test_style_weights_passthrough(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(compare, "load_style_weights", lambda codes: {c: {"A": 1.0} for c in codes})
    assert compare.style_weights([1, 2]) == {1: {"A": 1.0}, 2: {"A": 1.0}}
    assert compare.style_weights([]) == {}


def _scheme_flows() -> pl.DataFrame:
    d1, d2 = datetime.date(2024, 3, 31), datetime.date(2024, 6, 30)
    return pl.DataFrame(
        {
            "scheme_code": [1, 2, 1, 2],
            "period_end": [d1, d1, d2, d2],
            "aum_cr": [100.0, 50.0, 130.0, 70.0],
            "flow_cr": [None, None, 10.0, 10.0],
            "prev_aum_lakhs": [None, None, 10000.0, 5000.0],
        }
    )


def test_peer_group_flows_sums_plans(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(compare, "load_scheme_flows", lambda codes: _scheme_flows())
    out = compare.peer_group_flows([1, 2])
    assert out.columns == ["period_end", "aum_cr", "flow_cr", "flow_pct"]
    assert out["aum_cr"].to_list() == [150.0, 200.0]
    assert out["flow_cr"].to_list() == [0.0, 20.0]
    assert out["flow_pct"][1] == pytest.approx(20.0 / 150.0)
    assert out["period_end"].is_sorted()


def test_peer_group_flows_empty() -> None:
    assert compare.peer_group_flows([]).is_empty()


def test_with_family_flows_joins_plans() -> None:
    df = pl.DataFrame(
        {
            "scheme_name": [
                "Alpha Flexi Cap Fund - Direct Plan - Growth",
                "Alpha Flexi Cap Fund - Regular Plan - Growth",
                "Beta Value Fund - Direct Plan - Growth",
            ]
        }
    )
    flows = pl.DataFrame(
        {
            "family": ["Alpha Flexi Cap Fund"],
            "as_of": [datetime.date(2024, 6, 30)],
            "aum_cr": [500.0],
            "aum_cr_start": [400.0],
            "flow_cr": [30.0],
            "inflow_periods": [3],
            "flow_pct_of_start": [0.075],
            "aum_growth": [0.25],
        }
    )
    out = compare.with_family_flows(df, flows)
    assert out.height == 3
    assert out["flow_cr_1y"].to_list() == [30.0, 30.0, None]
    assert out["family_aum_cr"].to_list() == [500.0, 500.0, None]
    assert out["flow_pct_1y"][0] == 0.075
    assert out["aum_growth_1y"][1] == 0.25
    assert out["flow_pct_1y"][2] is None
