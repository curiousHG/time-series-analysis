"""Benchmark total-return loading (TRI first, price fallback) and the 3Y/5Y evidence metrics wiring."""

from __future__ import annotations

import datetime as dt
import math

import numpy as np
import pandas as pd
import polars as pl
import pytest

from data.fetchers.niftyindices import TRI_SCHEMA
from services.mf import benchmark_returns as br
from services.mf import metrics as mf_metrics

_NO_HOLDINGS = dict.fromkeys(("pct_equity", "pct_debt", "pct_cash", "pct_top3", "pct_top5", "pct_top10"), math.nan)
_PRICE = pd.Series([0.01, -0.02], index=pd.to_datetime(["2026-01-01", "2026-01-02"]), name="price")


def _tri_frame(levels: list[float]) -> pl.DataFrame:
    start = dt.date(2026, 1, 1)
    return pl.DataFrame(
        {"date": [start + dt.timedelta(days=i) for i in range(len(levels))], "tri": levels, "ntr": levels},
        schema=TRI_SCHEMA,
    )


@pytest.fixture
def price_fallback(monkeypatch):
    calls: list[str] = []

    def fake_price(symbol: str, years: int) -> pd.Series:
        calls.append(symbol)
        return _PRICE

    monkeypatch.setattr(br, "_price_returns", fake_price)
    return calls


def test_mapped_symbol_uses_tri(monkeypatch, price_fallback):
    monkeypatch.setattr(br, "ensure_index_tri", lambda name, start, end: _tri_frame([100.0, 110.0, 99.0]))
    returns, basis = br.benchmark_total_returns("^NSEI")
    assert basis == br.BASIS_TRI
    assert returns.tolist() == pytest.approx([0.10, -0.10])
    assert price_fallback == []


def test_empty_tri_falls_back_to_price(monkeypatch, price_fallback):
    monkeypatch.setattr(br, "ensure_index_tri", lambda name, start, end: _tri_frame([]))
    returns, basis = br.benchmark_total_returns("Nifty 100")
    assert basis == br.BASIS_PRICE
    assert returns is _PRICE
    assert price_fallback == ["Nifty 100"]


def test_tri_failure_falls_back_to_price(monkeypatch, price_fallback):
    def boom(name, start, end):
        raise RuntimeError("niftyindices down")

    monkeypatch.setattr(br, "ensure_index_tri", boom)
    _, basis = br.benchmark_total_returns("Nifty 500")
    assert basis == br.BASIS_PRICE
    assert price_fallback == ["Nifty 500"]


def test_unmapped_symbol_never_asks_for_tri(monkeypatch, price_fallback):
    def unexpected(name, start, end):
        raise AssertionError("TRI lookup for an unmapped symbol")

    monkeypatch.setattr(br, "ensure_index_tri", unexpected)
    _, basis = br.benchmark_total_returns("^GSPC")
    assert basis == br.BASIS_PRICE
    assert price_fallback == ["^GSPC"]


def test_factor_returns_omit_missing_factors(monkeypatch):
    def frame_for(name, start, end):
        return _tri_frame([]) if name == br.FACTOR_TRI["Value"] else _tri_frame([100.0, 101.0, 102.0])

    monkeypatch.setattr(br, "ensure_index_tri", frame_for)
    factors = br.factor_total_returns()
    assert "Value" not in factors.columns
    assert "Large" in factors.columns
    assert len(factors) == 2


def test_index_like_fund_gets_tri_relative_evidence(monkeypatch):
    rng = np.random.RandomState(7)
    days = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=252 * 6)
    market = pd.Series(rng.normal(0.0005, 0.01, len(days)), index=days)
    factors = pd.DataFrame(
        {
            "Large": market,
            "Mid": market * 1.1 + rng.normal(0, 0.006, len(days)),
            "Small": market * 1.2 + rng.normal(0, 0.009, len(days)),
            "Value": market + rng.normal(0, 0.005, len(days)),
        },
        index=days,
    )
    drag = 0.01
    fund = market - drag / 252
    nav = 100.0 * (1.0 + fund).cumprod()

    monkeypatch.setattr(mf_metrics, "nav_series", lambda name: nav)
    monkeypatch.setattr(mf_metrics, "_holdings_composition", lambda name: _NO_HOLDINGS)

    out = mf_metrics.compute_metrics_for_scheme(
        "Synthetic Nifty 50 Index Fund",
        market,
        benchmark_symbol="^NSEI",
        benchmark_basis=br.BASIS_TRI,
        factor_returns=factors,
        ter=drag,
    )

    assert out is not None
    assert out["benchmark_basis"] == br.BASIS_TRI
    assert out["excess_3y"] == pytest.approx(-drag, abs=0.003)
    assert out["excess_5y"] == pytest.approx(-drag, abs=0.003)
    assert out["te_5y"] > 0
    assert out["gross_ir_5y"] > out["ir_5y"]
    assert out["alpha_3y"] == pytest.approx(-drag, abs=0.003)
    assert out["beta_3y"] == pytest.approx(1.0, abs=0.01)
    assert out["up_capture_3y"] == pytest.approx(1.0, abs=0.05)
    assert out["down_capture_3y"] == pytest.approx(1.0, abs=0.05)
    assert out["style_weights_3y"]["Large"] > 0.95
    assert out["style_r2_3y"] > 0.99
    assert out["style_alpha_3y"] == pytest.approx(-drag, abs=0.005)
    assert out["beat_rate_1y_windows"] == pytest.approx(0.0, abs=0.01)
    assert out["vol_3y"] > 0
    assert 0.0 <= out["psr_3y"] <= 1.0


def test_short_history_leaves_evidence_nan(monkeypatch):
    days = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=300)
    market = pd.Series(np.full(len(days), 0.0004), index=days)
    nav = 100.0 * (1.0 + market).cumprod()
    monkeypatch.setattr(mf_metrics, "nav_series", lambda name: nav)
    monkeypatch.setattr(mf_metrics, "_holdings_composition", lambda name: _NO_HOLDINGS)

    out = mf_metrics.compute_metrics_for_scheme("Young Fund", market, benchmark_symbol="^NSEI", benchmark_basis="TRI")

    assert out is not None
    assert math.isnan(out["excess_3y"])
    assert math.isnan(out["vol_3y"])
    assert out["style_weights_3y"] is None


def test_on_fund_calendar_folds_a_session_the_fund_skipped():
    bench_dates = pd.to_datetime(["2026-01-30", "2026-02-01", "2026-02-02"])
    bench = pd.Series([0.01, 0.02, 0.03], index=bench_dates)
    nav_dates = pd.to_datetime(["2026-01-29", "2026-01-30", "2026-02-02"])
    aligned = mf_metrics.on_fund_calendar(bench, nav_dates)
    assert list(aligned.index) == list(pd.to_datetime(["2026-02-02"]))
    assert aligned.iloc[0] == pytest.approx(1.02 * 1.03 - 1)


def test_special_session_does_not_masquerade_as_underperformance(monkeypatch):
    rng = np.random.RandomState(3)
    days = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=252 * 4)
    sunday = days[-200] - pd.Timedelta(days=1)
    while sunday.weekday() != 6:
        sunday -= pd.Timedelta(days=1)
    bench_days = days.union([sunday])
    bench = pd.Series(rng.normal(0.0004, 0.01, len(bench_days)), index=bench_days)
    bench.loc[sunday] = 0.02
    drag = 0.002
    levels = (1.0 + bench).cumprod()
    nav = 100.0 * levels.reindex(days) * np.exp(-drag * np.arange(len(days)) / 252)

    monkeypatch.setattr(mf_metrics, "nav_series", lambda name: nav)
    monkeypatch.setattr(mf_metrics, "_holdings_composition", lambda name: _NO_HOLDINGS)

    out = mf_metrics.compute_metrics_for_scheme("Index Fund Without Sunday NAV", bench, benchmark_basis=br.BASIS_TRI)

    assert out["excess_3y"] == pytest.approx(-drag, abs=0.001)
    assert out["te_3y"] < 0.001
