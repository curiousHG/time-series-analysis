from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pytest

from ui.charts import mf_evidence as ev


def _series(seed: int, n: int = 30) -> pd.Series:
    rng = np.random.default_rng(seed)
    return pd.Series(100 + rng.normal(size=n).cumsum(), index=pd.date_range("2024-01-01", periods=n))


def _funds(count: int) -> dict[str, pd.Series]:
    return {f"Fund {i}": _series(i) for i in range(count)}


def test_excess_distribution_traces_and_highlight():
    points = pd.DataFrame(
        {
            "label": ["A", "B", "C", "A", "B"],
            "horizon": ["3Y", "3Y", "3Y", "5Y", "5Y"],
            "excess": [0.01, -0.02, 0.03, 0.0, 0.02],
        }
    )
    plain = ev.excess_distribution(points)
    assert isinstance(plain, go.Figure)
    assert [t.type for t in plain.data] == ["box", "scatter", "box", "scatter"]
    marked = ev.excess_distribution(points, highlight={"A"})
    assert len(marked.data) == 5
    assert marked.data[-1].marker.line.color == ev.FUND_COLORS[0]
    assert list(marked.data[-1].text) == ["A", "A"]


def test_persistence_heatmap_shape_and_scale():
    probs = [[0.31, 0.25, 0.25, 0.19]] * 4
    counts = [[7, 6, 6, 5]] * 4
    fig = ev.persistence_heatmap(probs, counts)
    heat = fig.data[0]
    assert np.asarray(heat.z).shape == (4, 4)
    assert heat.zmin == 0
    assert heat.zmax == 0.5
    assert heat.text[0][0] == "31%<br>n=7"


def test_fee_vs_excess_fit_line_only_with_slope():
    points = pd.DataFrame({"label": ["A", "B"], "ter": [0.5, 1.5], "excess": [0.02, -0.01], "held": [True, False]})
    with_fit = ev.fee_vs_excess(points, -2.0, 3.0)
    without = ev.fee_vs_excess(points, None, None)
    assert len(with_fit.data) == len(without.data) + 1
    assert with_fit.data[-1].line.color == ev.BENCHMARK_COLOR
    assert list(with_fit.data[-1].y) == [2.0, 0.0]


def test_r2_vs_alpha_one_legend_entry_per_bucket():
    points = pd.DataFrame(
        {
            "label": ["A", "B", "C", "D"],
            "r2": [0.9, 0.95, 0.5, 0.99],
            "alpha": [0.03, -0.04, 0.0, 0.01],
            "t": [3.0, -2.5, 0.4, np.nan],
            "held": [False, False, False, True],
        }
    )
    fig = ev.r2_vs_alpha(points)
    legend = [t.name for t in fig.data if t.showlegend is not False]
    assert sorted(legend) == ["Not significant", "Significant negative", "Significant positive"]
    only_neutral = ev.r2_vs_alpha(points.assign(t=0.1))
    assert [t.name for t in only_neutral.data if t.showlegend is not False] == ["Not significant"]


def test_flows_bars_colour_by_sign():
    flows = pd.DataFrame(
        {"period_end": pd.date_range("2024-03-31", periods=3, freq="QE"), "flow_cr": [10.0, -5.0, 0.0]}
    )
    fig = ev.flows_bars(flows)
    assert list(fig.data[0].marker.color) == [ev.POSITIVE_COLOR, ev.NEGATIVE_COLOR, ev.POSITIVE_COLOR]


def test_growth_lines_colours_and_benchmark():
    fig = ev.growth_lines(_funds(3), {"Nifty 500 TRI": _series(9)})
    assert len(fig.data) == 4
    for i in range(3):
        assert fig.data[i].line.color == ev.FUND_COLORS[i]
    assert fig.data[3].line.color == ev.BENCHMARK_COLOR
    assert fig.data[3].line.dash == "dash"
    assert fig.layout.hovermode == "x unified"


def test_growth_lines_and_line_panel_reject_five_funds():
    with pytest.raises(ValueError):
        ev.growth_lines(_funds(5), {})
    with pytest.raises(ValueError):
        ev.line_panel(_funds(5), y_title="x")


def test_line_panel_colours_and_percent_scale():
    fig = ev.line_panel({"A": pd.Series([0.01, 0.02]), "B": pd.Series([0.0, -0.01])}, y_title="Excess")
    assert [t.line.color for t in fig.data] == list(ev.FUND_COLORS[:2])
    assert list(fig.data[0].y) == [1.0, 2.0]


def test_style_bars_colours_and_range():
    weights = {"A": {"Value": 0.6, "Cash": 0.4}, "B": {"Value": 0.2}}
    fig = ev.style_bars(weights, ["Value", "Cash"])
    assert [t.marker.color for t in fig.data] == list(ev.FUND_COLORS[:2])
    assert list(fig.layout.yaxis.range) == [0, 100]
    assert list(fig.data[1].y) == [20.0, 0.0]
    assert fig.layout.bargap == 0.25
    assert fig.layout.bargroupgap == 0.08


def test_style_drift_heatmap_orientation():
    drift = pd.DataFrame(
        {"Value": [0.2, 0.3, 0.4], "Cash": [0.8, 0.7, 0.6]}, index=pd.date_range("2024-01-01", periods=3)
    )
    heat = ev.style_drift_heatmap(drift).data[0]
    assert list(heat.y) == ["Value", "Cash"]
    assert np.asarray(heat.z).shape == (2, 3)
    assert heat.zmin == 0
    assert heat.zmax == 100


def test_capture_scatter_colours_per_fund():
    points = pd.DataFrame({"label": ["A", "B"], "up": [1.1, 0.9], "down": [0.95, 1.0]})
    fig = ev.capture_scatter(points)
    assert [t.marker.color for t in fig.data] == list(ev.FUND_COLORS[:2])
    assert fig.data[0].x[0] == pytest.approx(95.0)
    assert fig.data[0].y[0] == pytest.approx(110.0)
    with pytest.raises(ValueError):
        ev.capture_scatter(pd.DataFrame({"label": list("abcde"), "up": [1.0] * 5, "down": [1.0] * 5}))


def test_calendar_heatmap_midpoint_and_blank_nan():
    table = pd.DataFrame([[0.031, np.nan], [-0.02, 0.5]], index=["A", "B"], columns=[2023, 2024])
    heat = ev.calendar_heatmap(table).data[0]
    assert heat.zmid == 0
    assert heat.zmin == -0.15
    assert heat.zmax == 0.15
    assert heat.text[0][0] == "+3.1%"
    assert heat.text[0][1] == ""


def test_flow_pct_bars_sign_colours():
    points = pd.DataFrame({"label": ["A", "B"], "flow_pct": [0.1, -0.05], "aum_cr": [100.0, 200.0]})
    fig = ev.flow_pct_bars(points)
    assert list(fig.data[0].marker.color) == [ev.POSITIVE_COLOR, ev.NEGATIVE_COLOR]
    assert fig.data[0].orientation == "h"


def test_empty_inputs_return_figures():
    empty = pd.DataFrame()

    def cols(*names: str) -> pd.DataFrame:
        return pd.DataFrame({name: [] for name in names})

    figures = [
        ev.excess_distribution(cols("label", "horizon", "excess")),
        ev.fee_vs_excess(cols("label", "ter", "excess", "held"), None, None),
        ev.r2_vs_alpha(cols("label", "r2", "alpha", "t", "held")),
        ev.flows_bars(cols("period_end", "flow_cr")),
        ev.growth_lines({}, {}),
        ev.line_panel({}, y_title="x"),
        ev.style_bars({}, []),
        ev.style_drift_heatmap(empty),
        ev.capture_scatter(cols("label", "up", "down")),
        ev.calendar_heatmap(empty),
        ev.flow_pct_bars(cols("label", "flow_pct", "aum_cr")),
    ]
    assert all(isinstance(f, go.Figure) for f in figures)
