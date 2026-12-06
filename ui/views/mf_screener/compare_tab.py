"""Compare tab: up to four funds side by side against their benchmark TRI, with style and flow evidence."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd
import polars as pl
import streamlit as st

from services.benchmarks import index_display_name
from services.mf.flows import fund_family
from ui.charts.mf_evidence import (
    FUND_COLORS,
    MAX_COMPARE,
    calendar_heatmap,
    capture_scatter,
    flow_pct_bars,
    growth_lines,
    line_panel,
    style_bars,
    style_drift_heatmap,
)
from ui.state.loaders import (
    get_short_names,
    load_family_flows_cached,
    load_fund_series_cached,
    load_style_drift_cached,
    load_style_weights_cached,
)
from ui.views.mf_screener.backfill import DISPLAY_ORDER_KEY
from ui.views.mf_screener.common import method_expander

if TYPE_CHECKING:
    from collections.abc import Sequence

    from services.mf.compare import FundSeries

__all__ = ["render"]

WINDOWS = (3, 5, 10)
DEFAULT_PICKS = 3
FACTOR_ORDER = ("Large", "Mid", "Small", "Value", "Momentum", "Quality", "LowVol", "Cash")
SELECTION_KEY = "screener_compare_funds"
WINDOW_KEY = "screener_compare_years"

_METHOD = """
Growth lines rebase each fund and its benchmark total-return index (TRI) to 100 at the start of the window.
**Rolling 3-year excess** is the fund's annualised 3-year return minus the benchmark's; **rolling alpha** is the
CAPM intercept over the same window. **Factor style** is a regression of weekly fund returns on size, value,
momentum, quality and low-volatility indices plus cash; the drift view repeats it over rolling 3-year windows.
**Capture** ratios compare the fund's average return in up and down months of the benchmark.
**Net flow** is estimated from quarterly AMFI average AUM and NAV change, summed over every plan of the fund.
"""


def _default_picks(options: Sequence[str], filtered: pl.DataFrame) -> list[str]:
    valid = set(options)
    displayed = [n for n in st.session_state.get(DISPLAY_ORDER_KEY, []) if n in valid]
    if displayed:
        return displayed[:DEFAULT_PICKS]
    if "score" in filtered.columns:
        ranked = (
            filtered.filter(pl.col("scheme_name").is_in(list(valid)))
            .sort("score", descending=True, nulls_last=True)["scheme_name"]
            .to_list()
        )
        return ranked[:DEFAULT_PICKS]
    return list(options)[:DEFAULT_PICKS]


def _select_funds(filtered: pl.DataFrame) -> list[str]:
    with_metrics = (
        filtered.filter(pl.col("cagr_1y").is_not_null()) if "cagr_1y" in filtered.columns else filtered.clear()
    )
    options = sorted(with_metrics["scheme_name"].to_list())
    if not options:
        return []
    labels = get_short_names(tuple(options))
    if SELECTION_KEY in st.session_state:
        st.session_state[SELECTION_KEY] = [n for n in st.session_state[SELECTION_KEY] if n in set(options)]
    else:
        st.session_state[SELECTION_KEY] = _default_picks(options, with_metrics)
    return st.multiselect(
        f"Funds to compare (up to {MAX_COMPARE})",
        options,
        key=SELECTION_KEY,
        max_selections=MAX_COMPARE,
        format_func=lambda n: labels.get(n, n),
    )


def _benchmark_name(series: FundSeries) -> str:
    basis = "TRI" if series.benchmark_basis == "TRI" else "price"
    return f"{index_display_name(series.benchmark_symbol or '')} {basis}"


def _benchmarks(loaded: dict[str, FundSeries]) -> dict[str, pd.Series]:
    seen: dict[str, pd.Series] = {}
    for series in loaded.values():
        if series.benchmark_symbol is None or series.benchmark_growth.empty:
            continue
        seen.setdefault(_benchmark_name(series), series.benchmark_growth)
    return seen


def _panel(title: str, caption: str) -> None:
    st.subheader(title)
    st.caption(caption)


def _style_section(codes: dict[str, int], labels: dict[str, str], colors: dict[str, str]) -> None:
    _panel("Factor style today", "How each fund's returns split across factor indices over the last 3 years.")
    weights = load_style_weights_cached(tuple(codes.values()))
    shown = {labels[name]: weights[code] for name, code in codes.items() if weights.get(code)}
    if not shown:
        st.info("No factor-style fit stored for the selected funds.")
        return
    st.plotly_chart(style_bars(shown, FACTOR_ORDER, colors=colors), width="stretch")


def _drift_section(names: list[str], labels: dict[str, str]) -> None:
    _panel("Style drift", "Factor weights over rolling 3-year windows; a steady fund keeps its colours stable.")
    chosen = st.selectbox("Fund", names, format_func=lambda n: labels[n], key="screener_compare_drift")
    drift = load_style_drift_cached(chosen)
    if drift.empty:
        st.info("Not enough history to estimate style drift.")
        return
    st.plotly_chart(style_drift_heatmap(drift), width="stretch")


def _capture_section(rows: pl.DataFrame, labels: dict[str, str], order: list[str], colors: dict[str, str]) -> None:
    _panel("Up/down capture", "Left of the diagonal keeps more of the benchmark's rallies than of its falls.")
    by_name = {r["scheme_name"]: r for r in rows.iter_rows(named=True)}
    records = []
    for name in order:
        row = by_name.get(name)
        if row and row.get("up_capture_3y") is not None and row.get("down_capture_3y") is not None:
            records.append({"label": labels[name], "up": row["up_capture_3y"], "down": row["down_capture_3y"]})
    if not records:
        st.info("No capture ratios stored for the selected funds.")
        return
    st.plotly_chart(capture_scatter(pd.DataFrame(records), colors=colors), width="stretch")


def _flow_section(names: list[str], rows: pl.DataFrame, scorecard: pl.DataFrame, labels: dict[str, str]) -> None:
    _panel("Money flows", "Net flow over the last four quarters as a share of AUM, summed over all plans of each fund.")
    families = {name: fund_family(name) for name in names}
    wanted = {f for f in families.values() if f}
    sibling_codes = (
        scorecard.with_columns(pl.col("scheme_name").map_elements(fund_family, return_dtype=pl.Utf8).alias("_family"))
        .filter(pl.col("_family").is_in(list(wanted)))["scheme_code"]
        .to_list()
    )
    codes = sorted({int(c) for c in sibling_codes} | {int(c) for c in rows["scheme_code"].to_list()})
    flows = load_family_flows_cached(tuple(codes))
    by_family = {r["family"]: r for r in flows.iter_rows(named=True)}
    records = [
        {
            "label": labels[name],
            "flow_pct": by_family[families[name]]["flow_pct_of_start"],
            "aum_cr": by_family[families[name]]["aum_cr"],
        }
        for name in names
        if families[name] in by_family and by_family[families[name]]["flow_pct_of_start"] is not None
    ]
    if not records:
        st.info("No AMFI AUM history stored for the selected funds.")
        return
    st.plotly_chart(flow_pct_bars(pd.DataFrame(records)), width="stretch")


def _comparison_table(rows: pl.DataFrame, labels: dict[str, str], order: list[str]) -> None:
    st.subheader("Side by side")
    by_name = {r["scheme_name"]: r for r in rows.iter_rows(named=True)}

    def pct(row: dict, key: str) -> float | None:
        value = row.get(key)
        return None if value is None else value * 100

    records = []
    for name in order:
        row = by_name[name]
        records.append(
            {
                "Fund": labels[name],
                "Score": row.get("score"),
                "Price": row.get("price_pct"),
                "Process": row.get("process_pct"),
                "Reliability": row.get("reliability_pct"),
                "Parent": row.get("parent_pct"),
                "TER %": row.get("expense_ratio"),
                "3Y excess %": pct(row, "excess_3y"),
                "5Y excess %": pct(row, "excess_5y"),
                "3Y gross IR": row.get("gross_ir_3y"),
                "5Y gross IR": row.get("gross_ir_5y"),
                "Selection alpha %": pct(row, "style_alpha_3y"),
                "Selection alpha t": row.get("style_alpha_t_3y"),
                "Style R²": row.get("style_r2_3y"),
                "Up capture %": pct(row, "up_capture_3y"),
                "Down capture %": pct(row, "down_capture_3y"),
                "1Y beat rate %": pct(row, "beat_rate_1y_windows"),
                "Benchmark": row.get("benchmark_symbol"),
                "Basis": row.get("benchmark_basis"),
            }
        )
    table = pd.DataFrame(records)
    numeric = [c for c in table.columns if c not in ("Fund", "Benchmark", "Basis")]
    table[numeric] = table[numeric].apply(pd.to_numeric, errors="coerce")
    st.dataframe(table.round(2), hide_index=True, width="stretch")


def render(filtered: pl.DataFrame, scorecard: pl.DataFrame) -> None:
    selected = _select_funds(filtered)
    if not selected:
        st.info("Pick one or more funds with NAV metrics to compare.")
        method_expander(_METHOD)
        return

    years = st.radio("Window", WINDOWS, index=1, horizontal=True, format_func=lambda y: f"{y}Y", key=WINDOW_KEY)
    rows = filtered.filter(pl.col("scheme_name").is_in(selected))
    row_by_name = {r["scheme_name"]: r for r in rows.iter_rows(named=True)}
    loaded: dict[str, FundSeries] = {}
    for name in selected:
        series = load_fund_series_cached(name, row_by_name[name].get("benchmark_symbol"), years)
        if series is None:
            st.warning(f"Not enough NAV history to chart {name}.")
            continue
        loaded[name] = series
    if not loaded:
        method_expander(_METHOD)
        return

    names = list(loaded)
    labels = get_short_names(tuple(selected))
    colors = {labels[n]: FUND_COLORS[i] for i, n in enumerate(selected)}
    codes = {n: int(row_by_name[n]["scheme_code"]) for n in names}

    _panel("Growth of 100 vs benchmark TRI", "Both rebased to 100 at the window start; dashed lines are benchmarks.")
    st.plotly_chart(
        growth_lines({labels[n]: loaded[n].growth for n in names}, _benchmarks(loaded), colors=colors),
        width="stretch",
    )

    left, right = st.columns(2)
    with left:
        _panel(
            "Rolling 3-year excess return vs TRI",
            "Above zero the fund is ahead of its index over the trailing 3 years.",
        )
        st.plotly_chart(
            line_panel({labels[n]: loaded[n].rolling_excess_3y for n in names}, y_title="Excess return", colors=colors),
            width="stretch",
        )
    with right:
        _panel("Rolling 3-year alpha", "CAPM intercept over trailing 3 years; persistent positives are the signal.")
        st.plotly_chart(
            line_panel({labels[n]: loaded[n].rolling_alpha_3y for n in names}, y_title="Alpha", colors=colors),
            width="stretch",
        )

    left, right = st.columns(2)
    with left:
        _panel("Drawdown", "Fall from the running peak; shallower is better.")
        st.plotly_chart(
            line_panel(
                {labels[n]: loaded[n].drawdown for n in names}, y_title="Drawdown", zero_line=False, colors=colors
            ),
            width="stretch",
        )
    with right:
        _style_section(codes, labels, colors)

    left, right = st.columns(2)
    with left:
        _drift_section(names, labels)
    with right:
        _capture_section(rows, labels, names, colors)

    _panel("Calendar-year excess vs TRI", "Each cell is the fund's return minus its benchmark in a full calendar year.")
    table = pd.DataFrame({labels[n]: loaded[n].calendar_excess for n in names}).T
    if table.empty:
        st.info("No complete calendar year in the window.")
    else:
        st.plotly_chart(calendar_heatmap(table), width="stretch")

    _flow_section(names, rows, scorecard, labels)
    _comparison_table(rows, labels, names)
    method_expander(_METHOD)
