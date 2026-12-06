from __future__ import annotations

import numpy as np
import pandas as pd

from services.mf.evidence_math import (
    align,
    alpha_tstat,
    capture_ratios,
    excess_and_ir,
    expected_max_sharpe,
    period_returns,
    probabilistic_sharpe,
    style_analysis,
)


def weekly_index(n: int) -> pd.DatetimeIndex:
    return pd.date_range("2020-01-03", periods=n, freq="W-FRI")


def noisy(seed: int, n: int, mean: float = 0.002, sd: float = 0.02) -> pd.Series:
    return pd.Series(np.random.RandomState(seed).normal(mean, sd, n), index=weekly_index(n))


def test_period_returns_compounds_daily_into_week():
    idx = pd.to_datetime(["2024-01-01", "2024-01-02"])
    out = period_returns(pd.Series([0.10, 0.10], index=idx), "W")
    assert len(out) == 1
    assert abs(out.iloc[0] - 0.21) < 1e-12


def test_period_returns_drops_empty_periods_and_monthly():
    idx = pd.to_datetime(["2024-01-02", "2024-03-05"])
    out = period_returns(pd.Series([0.01, 0.02], index=idx), "M")
    assert list(out.round(4)) == [0.01, 0.02]


def test_align_inner_joins_and_drops_nan():
    a = pd.Series([1.0, np.nan, 3.0], index=[1, 2, 3])
    b = pd.Series([1.0, 2.0, 3.0, 4.0], index=[1, 2, 3, 4])
    assert list(align(a, b).index) == [1, 3]


def test_capture_identity_and_half():
    bench = noisy(1, 120)
    up, down = capture_ratios(bench, bench)
    assert abs(up - 1) < 1e-9 and abs(down - 1) < 1e-9
    up, down = capture_ratios(0.5 * bench, bench)
    assert up < 0.6 and down < 0.6


def test_capture_none_when_short_or_one_sided():
    bench = noisy(1, 8)
    assert capture_ratios(bench, bench) is None
    positive = pd.Series(0.01, index=weekly_index(30))
    assert capture_ratios(positive, positive) is None


def test_excess_identical_is_zero():
    bench = noisy(2, 104)
    stats = excess_and_ir(bench, bench, 52)
    assert abs(stats.excess) < 1e-12
    assert stats.ir == 0.0
    assert stats.n == 104


def test_excess_with_drag_and_gross_ir():
    bench = noisy(3, 156)
    fund = bench - 0.01 / 52 + noisy(4, 156, 0.0, 0.002)
    stats = excess_and_ir(fund, bench, 52, ter=0.01)
    assert stats.excess < 0
    assert stats.te > 0
    assert stats.gross_ir > stats.ir
    assert excess_and_ir(fund, bench, 52).gross_ir is None


def test_alpha_tstat_positive_constant():
    bench = noisy(5, 156)
    fund = 0.9 * bench + 0.005 + noisy(6, 156, 0.0, 0.003)
    assert alpha_tstat(fund, bench) > 5


def test_psr_behaviour():
    pos = noisy(7, 260, 0.004, 0.02)
    zero = noisy(11, 260, 0.0, 0.02)
    assert probabilistic_sharpe(pos) > 0.5
    assert abs(probabilistic_sharpe(zero) - 0.5) < 0.15
    short = pos.iloc[:60]
    longer = pd.concat([short, short.set_axis(short.index + pd.Timedelta(weeks=60))])
    assert probabilistic_sharpe(longer) > probabilistic_sharpe(short)


def test_expected_max_sharpe_monotone():
    assert expected_max_sharpe(1, 0.1) == 0.0
    assert expected_max_sharpe(100, 0.1) > expected_max_sharpe(10, 0.1) > 0


def factor_frame(n: int = 260) -> pd.DataFrame:
    idx = weekly_index(n)
    rs = np.random.RandomState(11)
    return pd.DataFrame(
        {
            "A": rs.normal(0.003, 0.02, n),
            "B": rs.normal(0.002, 0.03, n),
            "C": rs.normal(0.001, 0.015, n),
        },
        index=idx,
    )


def test_style_recovers_weights():
    f = factor_frame()
    noise = np.random.RandomState(12).normal(0, 0.001, len(f))
    fund = 0.6 * f["A"] + 0.3 * f["B"] + 0.1 * f["C"] + noise
    fit = style_analysis(fund, f, 52)
    assert abs(fit.weights["A"] - 0.6) < 0.05
    assert abs(fit.weights["B"] - 0.3) < 0.05
    assert abs(fit.weights["C"] - 0.1) < 0.05
    assert abs(sum(fit.weights.values()) - 1) < 1e-9
    assert fit.r2 > 0.95


def test_style_cash_leg():
    f = factor_frame()
    rf = 0.0012
    fund = 0.8 * f["A"] + 0.2 * rf
    fit = style_analysis(fund, f, 52, rf_per_period=rf)
    assert abs(fit.weights["Cash"] - 0.2) < 0.05


def test_style_index_fund_alpha_is_drag():
    f = factor_frame()
    drag = 0.01
    fund = f["A"] - drag / 52 + np.random.RandomState(13).normal(0, 0.0003, len(f))
    fit = style_analysis(fund, f, 52)
    assert fit.weights["A"] > 0.98
    assert abs(fit.alpha + drag) < 0.005


def test_style_ignores_all_nan_factor_column():
    f = factor_frame()
    f["D"] = np.nan
    fit = style_analysis(0.5 * f["A"] + 0.5 * f["B"], f, 52)
    assert "D" not in fit.weights


def test_none_for_short_inputs():
    short = noisy(9, 10)
    f = factor_frame(30)
    assert excess_and_ir(short, short, 52) is None
    assert alpha_tstat(short, short) is None
    assert probabilistic_sharpe(short) is None
    assert style_analysis(f["A"], f, 52) is None
