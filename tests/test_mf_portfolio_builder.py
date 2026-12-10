"""Portfolio builder blends funds by weight and measures the mix over their shared window."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from services.mf import portfolio_builder as pb


def _nav(returns: pd.Series, start: float = 100.0) -> pd.Series:
    return start * (1.0 + returns.fillna(0.0)).cumprod()


@pytest.fixture
def days() -> pd.DatetimeIndex:
    return pd.bdate_range("2019-01-01", periods=252 * 6)


def test_normalize_weights_drops_nonpositive_and_sums_to_one():
    out = pb.normalize_weights({"a": 30, "b": 10, "c": 0, "d": -5, "e": None})
    assert out == pytest.approx({"a": 0.75, "b": 0.25})
    assert pb.normalize_weights({"a": 0, "b": -1}) == {}


def test_blended_returns_average_two_equal_funds(monkeypatch, days):
    rng = np.random.RandomState(1)
    a = pd.Series(rng.normal(0.0005, 0.01, len(days)), index=days)
    b = pd.Series(rng.normal(0.0003, 0.008, len(days)), index=days)
    navs = {"A": _nav(a), "B": _nav(b)}
    monkeypatch.setattr(pb, "nav_series", lambda name: navs[name])
    blended, used, dropped = pb.blended_daily_returns({"A": 50, "B": 50}, years=5)
    assert used == pytest.approx({"A": 0.5, "B": 0.5})
    assert dropped == []
    expected = 0.5 * a + 0.5 * b
    aligned = expected.reindex(blended.index)
    assert blended.to_numpy() == pytest.approx(aligned.to_numpy(), abs=1e-7)


def test_short_history_fund_is_dropped(monkeypatch, days):
    long = _nav(pd.Series(0.0004, index=days))
    short = _nav(pd.Series(0.0004, index=days[-50:]))
    navs = {"Long": long, "Short": short}
    monkeypatch.setattr(pb, "nav_series", lambda name: navs[name])
    blended, used, dropped = pb.blended_daily_returns({"Long": 60, "Short": 40})
    assert list(used) == ["Long"]
    assert used["Long"] == pytest.approx(1.0)
    assert dropped == ["Short"]
    assert not blended.empty


def test_worst_drawdowns_finds_distinct_episodes():
    idx = pd.bdate_range("2020-01-01", periods=600)
    level = pd.Series(100.0, index=idx)
    level.iloc[50:80] = np.linspace(100, 70, 30)
    level.iloc[80:200] = np.linspace(70, 130, 120)
    level.iloc[200:260] = np.linspace(130, 100, 60)
    level.iloc[260:600] = np.linspace(100, 160, 340)
    falls = pb.worst_drawdowns(level, n=3)
    assert len(falls) == 2
    (_peak1, trough1, depth1), (peak2, trough2, _depth2) = sorted(falls, key=lambda f: f[1])
    assert depth1 == pytest.approx(-0.30, abs=0.01)
    assert trough1 == idx[79]
    assert trough2 > trough1
    assert peak2 >= trough1


def test_weighted_factor_exposure_renormalises_over_covered():
    weights = {"A": 0.5, "B": 0.3, "C": 0.2}
    codes = {"A": 1, "B": 2, "C": 3}
    style = {1: {"Large": 1.0}, 2: {"Small": 1.0}}
    out = pb.weighted_factor_exposure(weights, codes, style)
    assert out["Large"] == pytest.approx(0.5 / 0.8)
    assert out["Small"] == pytest.approx(0.3 / 0.8)
    assert pb.weighted_factor_exposure(weights, codes, {}) == {}


def test_build_portfolio_end_to_end(monkeypatch, days):
    rng = np.random.RandomState(7)
    market = pd.Series(rng.normal(0.0005, 0.01, len(days)), index=days)
    drag = pd.Series(market.to_numpy() - 0.01 / 252, index=days)
    cashish = pd.Series(0.0002, index=days)
    navs = {"Equity": _nav(drag), "Cash": _nav(cashish)}
    monkeypatch.setattr(pb, "nav_series", lambda name: navs[name])
    monkeypatch.setattr(pb, "benchmark_total_returns", lambda symbol: (market, "TRI"))

    built = pb.build_portfolio(
        {"Equity": 80, "Cash": 20},
        {"Equity": 10, "Cash": 11},
        {"Equity": 1.0, "Cash": 0.2},
        {10: {"Large": 1.0}},
        years=5,
    )
    assert built is not None
    assert built.weights == pytest.approx({"Equity": 0.8, "Cash": 0.2})
    assert built.growth.iloc[0] == pytest.approx(100.0)
    assert built.stats.n_funds == 2
    assert built.stats.ter == pytest.approx(0.8 * 1.0 + 0.2 * 0.2)
    assert built.factor_weights["Large"] == pytest.approx(1.0)
    assert built.stats.max_dd <= 0
    assert not built.benchmark_growth.empty
    assert built.stats.vol < 0.01 * np.sqrt(252)


def test_build_portfolio_none_when_history_too_short(monkeypatch):
    idx = pd.bdate_range("2020-01-01", periods=100)
    navs = {"A": _nav(pd.Series(0.0004, index=idx))}
    monkeypatch.setattr(pb, "nav_series", lambda name: navs[name])
    assert pb.build_portfolio({"A": 100}, {"A": 1}, {"A": 0.5}, {}) is None
