"""Plotly builders for the MF Screener evidence, compare and flow views.

Pure figure construction: callers own data assembly, Streamlit renders the result.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from ui.charts import theme

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping, Sequence

FUND_COLORS = ("#6366f1", "#d97706", "#0ea5e9", "#db2777")
MAX_COMPARE = len(FUND_COLORS)
BENCHMARK_COLOR = "#94a3b8"
NEGATIVE_COLOR = "#ea580c"
MIDPOINT_COLOR = "#334155"
POSITIVE_COLOR = "#0284c7"
NEUTRAL_MARK = "#64748b"
SEQUENTIAL_SCALE = [[0.0, "#1e1b4b"], [1.0, "#a5b4fc"]]
SIGNIFICANCE_T = 1.96
CLOSET_INDEXER_R2 = 0.97
CALENDAR_CLAMP = 0.15
PERSISTENCE_MAX_SHARE = 0.5
QUARTILE_LABELS = ("Q1", "Q2", "Q3", "Q4")


def _base_layout(fig: go.Figure, height: int, **extra: object) -> go.Figure:
    fig.update_layout(height=height, **{"margin": theme.COMPACT_MARGIN, **extra})
    return fig


def _check_compare_size(count: int) -> None:
    if count > MAX_COMPARE:
        raise ValueError(f"at most {MAX_COMPARE} funds can be compared, got {count}")


def _fund_color(i: int, name: str, colors: Mapping[str, str] | None) -> str:
    if colors and name in colors:
        return colors[name]
    return FUND_COLORS[i]


def _ring(color: str = FUND_COLORS[0]) -> dict[str, object]:
    return {
        "symbol": "circle-open",
        "size": 15,
        "line": {"color": color, "width": 2},
    }


def _signed_colors(values: Sequence[float]) -> list[str]:
    return [POSITIVE_COLOR if v >= 0 else NEGATIVE_COLOR for v in values]


def excess_distribution(points: pd.DataFrame, highlight: Collection[str] = (), *, height: int = 380) -> go.Figure:
    """Box + jittered points of trailing excess return per horizon, with highlighted funds ringed."""
    fig = go.Figure()
    horizons = ["3Y", "5Y"]
    present = [h for h in horizons if not points.empty and (points["horizon"] == h).any()]
    rng = np.random.default_rng(7)
    marked_x: list[float] = []
    marked_y: list[float] = []
    marked_labels: list[str] = []
    for idx, horizon in enumerate(horizons):
        if horizon not in present:
            continue
        sub = points[points["horizon"] == horizon]
        values = sub["excess"].astype(float) * 100
        fig.add_trace(
            go.Box(
                x=[idx] * len(sub),
                y=values,
                name=horizon,
                boxpoints=False,
                fillcolor="rgba(0,0,0,0)",
                line={"color": theme.TEXT_COLOR, "width": 1.5},
                width=0.5,
                hoverinfo="skip",
                showlegend=False,
            )
        )
        jitter = rng.uniform(-0.18, 0.18, size=len(sub))
        xs = idx + jitter
        fig.add_trace(
            go.Scatter(
                x=xs,
                y=values,
                mode="markers",
                name=horizon,
                marker={"color": NEUTRAL_MARK, "size": 8, "opacity": 0.55},
                customdata=sub["label"],
                hovertemplate="<b>%{customdata}</b><br>Excess %{y:+.2f}%<extra></extra>",
                showlegend=False,
            )
        )
        chosen = sub["label"].isin(set(highlight)).to_numpy()
        marked_x.extend(xs[chosen])
        marked_y.extend(values.to_numpy()[chosen])
        marked_labels.extend(sub["label"].to_numpy()[chosen])
    if marked_labels:
        fig.add_trace(
            go.Scatter(
                x=marked_x,
                y=marked_y,
                mode="markers+text",
                marker=_ring(),
                text=marked_labels,
                textposition="middle right",
                textfont={"size": 11, "color": theme.TEXT_COLOR},
                customdata=marked_labels,
                hovertemplate="<b>%{customdata}</b><br>Excess %{y:+.2f}%<extra></extra>",
                name="Highlighted",
                showlegend=False,
            )
        )
    fig.add_hline(
        y=0,
        line_color=BENCHMARK_COLOR,
        line_width=1,
        annotation_text="benchmark TRI",
        annotation_position="top left",
        annotation_font={"size": 11, "color": BENCHMARK_COLOR},
    )
    fig.update_xaxes(
        tickmode="array",
        tickvals=list(range(len(horizons))),
        ticktext=[f"Trailing {h}" for h in horizons],
        range=[-0.6, len(horizons) - 0.4],
        showgrid=False,
    )
    fig.update_yaxes(title_text="Excess return vs TRI (%/yr)", ticksuffix="%")
    return _base_layout(fig, height, showlegend=False)


def persistence_heatmap(
    probs: Sequence[Sequence[float]], counts: Sequence[Sequence[int]], *, height: int = 360
) -> go.Figure:
    """Quartile transition matrix: share of funds landing in each next-year quartile."""
    z = [[float(v) for v in row] for row in probs]
    text = [
        [f"{p:.0%}<br>n={int(n)}" for p, n in zip(prob_row, count_row, strict=False)]
        for prob_row, count_row in zip(z, counts, strict=False)
    ]
    fig = go.Figure(
        go.Heatmap(
            z=z,
            x=list(QUARTILE_LABELS),
            y=list(QUARTILE_LABELS),
            zmin=0,
            zmax=PERSISTENCE_MAX_SHARE,
            colorscale=SEQUENTIAL_SCALE,
            text=text,
            texttemplate="%{text}",
            textfont={"size": 13, "color": theme.TEXT_COLOR},
            xgap=2,
            ygap=2,
            colorbar={"title": {"text": "Share of funds"}, "tickformat": ".0%", "thickness": 12},
            hovertemplate="This year %{y} -> next year %{x}<br>%{z:.1%}<extra></extra>",
        )
    )
    fig.update_xaxes(title_text="Next year's quartile", showgrid=False)
    fig.update_yaxes(title_text="This year's quartile", autorange="reversed", showgrid=False)
    return _base_layout(fig, height, margin={**theme.COMPACT_MARGIN, "b": 48})


def fee_vs_excess(
    points: pd.DataFrame, slope: float | None, intercept: float | None, *, height: int = 380
) -> go.Figure:
    """Expense ratio against 3Y excess return with the fitted fee drag line."""
    fig = go.Figure()
    if not points.empty:
        x = points["ter"].astype(float)
        y = points["excess"].astype(float) * 100
        fig.add_trace(
            go.Scatter(
                x=x,
                y=y,
                mode="markers",
                marker={"color": NEUTRAL_MARK, "size": 8, "opacity": 0.6},
                customdata=points["label"],
                hovertemplate="<b>%{customdata}</b><br>TER %{x:.2f}%<br>Excess %{y:+.2f}%<extra></extra>",
                name="Funds",
                showlegend=False,
            )
        )
        held = points[points["held"].astype(bool)]
        if not held.empty:
            fig.add_trace(
                go.Scatter(
                    x=held["ter"].astype(float),
                    y=held["excess"].astype(float) * 100,
                    mode="markers+text",
                    marker=_ring(),
                    text=held["label"],
                    textposition="top center",
                    textfont={"size": 11, "color": theme.TEXT_COLOR},
                    customdata=held["label"],
                    hovertemplate="<b>%{customdata}</b><br>TER %{x:.2f}%<br>Excess %{y:+.2f}%<extra></extra>",
                    name="Held",
                    showlegend=False,
                )
            )
        if slope is not None and intercept is not None:
            x_ends = [float(x.min()), float(x.max())]
            fig.add_trace(
                go.Scatter(
                    x=x_ends,
                    y=[intercept + slope * v for v in x_ends],
                    mode="lines",
                    line={"color": BENCHMARK_COLOR, "width": 1.5, "dash": "dash"},
                    hovertemplate="Fit: %{y:+.2f}% at TER %{x:.2f}%<extra></extra>",
                    name="Fit",
                    showlegend=False,
                )
            )
    fig.add_hline(y=0, line_color=BENCHMARK_COLOR, line_width=1)
    fig.update_xaxes(title_text="Total Expense Ratio (%)")
    fig.update_yaxes(title_text="3Y excess return vs TRI (%)", ticksuffix="%")
    return _base_layout(fig, height, showlegend=False)


def _t_bucket(t: float) -> str:
    if pd.notna(t) and t > SIGNIFICANCE_T:
        return "Significant positive"
    if pd.notna(t) and t < -SIGNIFICANCE_T:
        return "Significant negative"
    return "Not significant"


def r2_vs_alpha(points: pd.DataFrame, *, height: int = 400) -> go.Figure:
    """Style R-squared against selection alpha, coloured by alpha significance."""
    fig = go.Figure()
    bucket_colors = {
        "Significant positive": POSITIVE_COLOR,
        "Significant negative": NEGATIVE_COLOR,
        "Not significant": NEUTRAL_MARK,
    }
    if not points.empty:
        buckets = points["t"].map(_t_bucket)
        for name, color in bucket_colors.items():
            sub = points[buckets == name]
            if sub.empty:
                continue
            fig.add_trace(
                go.Scatter(
                    x=sub["r2"].astype(float),
                    y=sub["alpha"].astype(float) * 100,
                    mode="markers",
                    marker={"color": color, "size": 9, "opacity": 0.75},
                    customdata=np.column_stack([sub["label"], sub["t"].astype(float)]),
                    hovertemplate="<b>%{customdata[0]}</b><br>R² %{x:.2f}<br>Alpha %{y:+.2f}%/yr<br>t %{customdata[1]:.2f}<extra></extra>",
                    name=name,
                )
            )
        held = points[points["held"].astype(bool)]
        if not held.empty:
            fig.add_trace(
                go.Scatter(
                    x=held["r2"].astype(float),
                    y=held["alpha"].astype(float) * 100,
                    mode="markers+text",
                    marker=_ring(),
                    text=held["label"],
                    textposition="top center",
                    textfont={"size": 11, "color": theme.TEXT_COLOR},
                    customdata=held["label"],
                    hovertemplate="<b>%{customdata}</b><br>R² %{x:.2f}<br>Alpha %{y:+.2f}%/yr<extra></extra>",
                    name="Held",
                    showlegend=False,
                )
            )
    fig.add_vline(
        x=CLOSET_INDEXER_R2,
        line_color=BENCHMARK_COLOR,
        line_width=1,
        line_dash="dot",
        annotation_text="closet-indexer zone →",
        annotation_position="top left",
        annotation_font={"size": 11, "color": BENCHMARK_COLOR},
    )
    fig.add_hline(y=0, line_color=BENCHMARK_COLOR, line_width=1)
    fig.update_xaxes(title_text="Style R² (share explained by factor indices)")
    fig.update_yaxes(title_text="Selection alpha (%/yr)", ticksuffix="%")
    return _base_layout(fig, height, legend={"orientation": "h", "y": 1.08, "yanchor": "bottom", "x": 0})


def flows_bars(flows: pd.DataFrame, *, height: int = 320) -> go.Figure:
    """Quarterly net flow bars coloured by inflow or outflow."""
    values = flows["flow_cr"].astype(float).tolist() if not flows.empty else []
    fig = go.Figure(
        go.Bar(
            x=flows["period_end"] if not flows.empty else [],
            y=values,
            marker_color=_signed_colors(values),
            hovertemplate="%{x|%b %Y}<br>Net flow ₹%{y:,.0f} cr<extra></extra>",
            name="Net flow",
        )
    )
    fig.update_yaxes(title_text="Net flow (₹ crore)", tickformat=",.0f")
    return _base_layout(fig, height, showlegend=False)


def growth_lines(
    funds: Mapping[str, pd.Series],
    benchmarks: Mapping[str, pd.Series],
    *,
    colors: Mapping[str, str] | None = None,
    height: int = 420,
) -> go.Figure:
    """Growth of 100 for compared funds against dashed benchmark lines; `colors` pins a colour per fund label."""
    _check_compare_size(len(funds))
    fig = go.Figure()
    for i, (name, series) in enumerate(funds.items()):
        fig.add_trace(
            go.Scatter(
                x=series.index,
                y=series.to_numpy(),
                mode="lines",
                line={"color": _fund_color(i, name, colors), "width": 2},
                name=name,
                hovertemplate="%{y:,.1f}<extra>" + name + "</extra>",
            )
        )
    for name, series in benchmarks.items():
        fig.add_trace(
            go.Scatter(
                x=series.index,
                y=series.to_numpy(),
                mode="lines",
                line={"color": BENCHMARK_COLOR, "width": 1.5, "dash": "dash"},
                name=name,
                hovertemplate="%{y:,.1f}<extra>" + name + "</extra>",
            )
        )
    fig.update_yaxes(title_text="Growth of 100")
    return _base_layout(
        fig,
        height,
        hovermode="x unified",
        legend={"orientation": "h", "y": 1.08, "yanchor": "bottom", "x": 0},
    )


def line_panel(
    series: Mapping[str, pd.Series],
    *,
    y_title: str,
    as_percent: bool = True,
    zero_line: bool = True,
    colors: Mapping[str, str] | None = None,
    height: int = 340,
) -> go.Figure:
    """Generic multi-fund line chart for rolling excess, rolling alpha and drawdown; `colors` pins a colour per label."""
    _check_compare_size(len(series))
    scale = 100.0 if as_percent else 1.0
    fmt = "%{y:+.2f}%" if as_percent else "%{y:,.2f}"
    fig = go.Figure()
    for i, (name, values) in enumerate(series.items()):
        fig.add_trace(
            go.Scatter(
                x=values.index,
                y=values.to_numpy() * scale,
                mode="lines",
                line={"color": _fund_color(i, name, colors), "width": 2},
                name=name,
                hovertemplate=fmt + "<extra>" + name + "</extra>",
            )
        )
    if zero_line:
        fig.add_hline(y=0, line_color=BENCHMARK_COLOR, line_width=1)
    fig.update_yaxes(title_text=y_title, ticksuffix="%" if as_percent else "")
    return _base_layout(
        fig,
        height,
        hovermode="x unified",
        legend={"orientation": "h", "y": 1.08, "yanchor": "bottom", "x": 0},
    )


def style_bars(
    weights: Mapping[str, Mapping[str, float]],
    factor_order: Sequence[str],
    *,
    colors: Mapping[str, str] | None = None,
    height: int = 340,
) -> go.Figure:
    """Grouped factor-weight bars, one trace per fund; `colors` pins a colour per fund label."""
    _check_compare_size(len(weights))
    fig = go.Figure()
    for i, (name, fund_weights) in enumerate(weights.items()):
        fig.add_trace(
            go.Bar(
                x=list(factor_order),
                y=[float(fund_weights.get(factor, 0.0)) * 100 for factor in factor_order],
                marker_color=_fund_color(i, name, colors),
                name=name,
                hovertemplate="%{x}: %{y:.1f}%<extra>" + name + "</extra>",
            )
        )
    fig.update_yaxes(title_text="Weight (%)", range=[0, 100], ticksuffix="%")
    return _base_layout(
        fig,
        height,
        barmode="group",
        bargap=0.25,
        bargroupgap=0.08,
        legend={"orientation": "h", "y": 1.08, "yanchor": "bottom", "x": 0},
    )


def style_drift_heatmap(drift: pd.DataFrame, *, height: int = 320) -> go.Figure:
    """Rolling factor weights over time: factors as rows, window-end dates as columns."""
    fig = go.Figure(
        go.Heatmap(
            z=drift.to_numpy().T * 100 if not drift.empty else [],
            x=drift.index,
            y=list(drift.columns),
            zmin=0,
            zmax=100,
            colorscale=SEQUENTIAL_SCALE,
            xgap=1,
            ygap=2,
            colorbar={"title": {"text": "Weight"}, "ticksuffix": "%", "thickness": 12},
            hovertemplate="%{y} · %{x|%b %Y} · %{z:.0f}%<extra></extra>",
        )
    )
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(showgrid=False)
    return _base_layout(fig, height)


def capture_scatter(points: pd.DataFrame, *, colors: Mapping[str, str] | None = None, height: int = 380) -> go.Figure:
    """Up capture against down capture, one marker per compared fund; `colors` pins a colour per label."""
    _check_compare_size(len(points))
    fig = go.Figure()
    down = points["down"].astype(float) * 100 if not points.empty else pd.Series(dtype=float)
    up = points["up"].astype(float) * 100 if not points.empty else pd.Series(dtype=float)
    for i, label in enumerate(points["label"] if not points.empty else []):
        fig.add_trace(
            go.Scatter(
                x=[down.iloc[i]],
                y=[up.iloc[i]],
                mode="markers+text",
                marker={"color": _fund_color(i, label, colors), "size": 12},
                text=[label],
                textposition="top center",
                textfont={"size": 11, "color": theme.TEXT_COLOR},
                name=label,
                hovertemplate="<b>" + label + "</b><br>Up %{y:.0f}%<br>Down %{x:.0f}%<extra></extra>",
            )
        )
    lo = float(min(down.min(), up.min(), 100.0)) - 10 if len(points) else 80.0
    hi = float(max(down.max(), up.max(), 100.0)) + 10 if len(points) else 120.0
    fig.add_shape(type="line", x0=lo, y0=lo, x1=hi, y1=hi, line={"color": theme.GRID_COLOR, "width": 1, "dash": "dot"})
    fig.add_hline(y=100, line_color=BENCHMARK_COLOR, line_width=1)
    fig.add_vline(x=100, line_color=BENCHMARK_COLOR, line_width=1)
    fig.update_xaxes(title_text="Down capture (%)", range=[lo, hi])
    fig.update_yaxes(title_text="Up capture (%)", range=[lo, hi])
    return _base_layout(fig, height, legend={"orientation": "h", "y": 1.08, "yanchor": "bottom", "x": 0})


def calendar_heatmap(table: pd.DataFrame, *, height: int = 300) -> go.Figure:
    """Calendar-year excess return per fund on a diverging scale."""
    values = table.to_numpy(dtype=float) if not table.empty else np.empty((0, 0))
    text = [["" if np.isnan(v) else f"{v:+.1%}" for v in row] for row in values]
    fig = go.Figure(
        go.Heatmap(
            z=values,
            x=[str(c) for c in table.columns],
            y=[str(i) for i in table.index],
            zmid=0,
            zmin=-CALENDAR_CLAMP,
            zmax=CALENDAR_CLAMP,
            colorscale=[[0.0, NEGATIVE_COLOR], [0.5, MIDPOINT_COLOR], [1.0, POSITIVE_COLOR]],
            text=text,
            texttemplate="%{text}",
            textfont={"size": 12, "color": theme.TEXT_COLOR},
            xgap=2,
            ygap=2,
            colorbar={"title": {"text": "Excess"}, "tickformat": ".0%", "thickness": 12},
            hovertemplate="%{y} · %{x} · %{z:+.1%}<extra></extra>",
        )
    )
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(showgrid=False, type="category")
    return _base_layout(fig, height)


def flow_pct_bars(points: pd.DataFrame, *, height: int = 260) -> go.Figure:
    """Trailing four-quarter net flow as a share of AUM, one horizontal bar per fund."""
    values = (points["flow_pct"].astype(float) * 100).tolist() if not points.empty else []
    fig = go.Figure(
        go.Bar(
            x=values,
            y=points["label"] if not points.empty else [],
            orientation="h",
            marker_color=_signed_colors(values),
            customdata=points["aum_cr"].astype(float) if not points.empty else [],
            hovertemplate="<b>%{y}</b><br>Flow %{x:+.1f}% of AUM<br>AUM ₹%{customdata:,.0f} cr<extra></extra>",
            name="Net flow",
        )
    )
    fig.add_vline(x=0, line_color=BENCHMARK_COLOR, line_width=1)
    fig.update_xaxes(title_text="Net flow, last 4 quarters (% of AUM)", ticksuffix="%")
    fig.update_yaxes(autorange="reversed")
    return _base_layout(fig, height, showlegend=False)
