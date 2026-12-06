"""Screen tab: universe summary, evidence KPIs and the filterable AgGrid table."""

from __future__ import annotations

from typing import Any

import polars as pl
import streamlit as st

from core.enums import SourceStatus
from mutual_funds.metric_catalog import ALL_METRIC_COLS, DEFAULT_VISIBLE_METRICS, EVIDENCE_PRESET
from services.mf.compare import with_family_flows
from services.mf.registry import list_tracked
from ui.components.metric_tiles import Kpi, render_kpi_row
from ui.state.loaders import load_family_flows_cached
from ui.views.mf_screener.backfill import DISPLAY_ORDER_KEY, render_inline_backfill
from ui.views.mf_screener.common import method_expander, peer_rows
from ui.views.mf_screener.filters import persist_filters
from ui.views.mf_screener.table import render_open_action, render_table

__all__ = ["render"]

COLUMN_MODES = ("Evidence", "Classic", "Custom")
CUSTOM_METRICS_KEY = "screener_custom_metrics"
CUSTOM_METRICS_WIDGET = "screener_custom_metrics_widget"
FLOW_COLUMNS = ("Family AUM (₹ Cr)", "Net flow 1Y %", "AUM growth 1Y %")
MAX_FLOW_ROWS = 1500

_METHOD = """
**Score (0-100)** blends four pillars, each a percentile among Direct-Growth funds of the same SEBI peer group:
price (lower TER is better), process (gross information ratio vs the category TRI), reliability (selection-alpha
t-stat, 1-year beat rate, down-capture) and parent (the AMC's share of funds beating their TRI). Weights are set in
the sidebar and rescaled to 100%.

**Excess vs TRI** compares a fund with its category's total-return index, so dividends are included on both sides.
**Closet indexer** means the factor-index regression explains over 97% of the fund and the selection alpha is not
positive.

Index funds, ETFs, FoFs and funds with under 3 years of history are not scored. Only funds still running are in
the data, so the share of funds beating the index looks better than it really was.
"""


def _render_universe_summary(amfi_count: int, filtered: pl.DataFrame) -> None:
    """Header metrics, inline add-to-tracked controls, and per-source availability."""
    tracked_df = list_tracked()
    tracked_count = tracked_df.height

    nav_count = metadata_count = holdings_count = 0
    if tracked_count:
        nav_count = tracked_df.filter(pl.col("navStatus") == SourceStatus.AVAILABLE).height
        metadata_count = tracked_df.filter(pl.col("metadataStatus") == SourceStatus.AVAILABLE).height
        holdings_count = tracked_df.filter(pl.col("holdingsStatus") == SourceStatus.AVAILABLE).height

    m1, m2, m3, m4 = st.columns([1, 1, 1, 2], vertical_alignment="bottom")
    m1.metric("All schemes (AMFI)", f"{amfi_count:,}", help="The full searchable AMFI universe.")
    m2.metric(
        "With data loaded",
        f"{tracked_count:,}",
        help="Funds with fetched NAV/metadata; metrics and the chart only appear for these.",
    )
    render_inline_backfill(filtered, m3, m4)

    if tracked_count:
        st.caption(
            f"Of {tracked_count:,} loaded — "
            f"NAV: **{nav_count:,}** · Metadata: **{metadata_count:,}** · Holdings: **{holdings_count:,}**."
        )


def _column(df: pl.DataFrame, name: str) -> pl.Series | None:
    return df[name] if name in df.columns else None


def _evidence_kpis(filtered: pl.DataFrame) -> list[Kpi]:
    peers = peer_rows(filtered)
    score = _column(filtered, "score")
    scored = int(score.is_not_null().sum()) if score is not None else 0
    ter = _column(filtered, "expense_ratio")
    median_ter = ter.drop_nulls().median() if ter is not None else None
    excess = _column(peers, "excess_3y")
    excess = excess.drop_nulls() if excess is not None else None
    beat = float((excess > 0).mean()) if excess is not None and len(excess) else None
    closet = _column(peers, "flag_closet_indexer")
    return [
        Kpi("Funds matched", f"{filtered.height:,}"),
        Kpi("Scored funds", f"{scored:,}", help="Funds with a peer-relative score."),
        Kpi("Median TER %", f"{median_ter:.2f}%" if median_ter is not None else None),
        Kpi(
            "Beat TRI over 3Y",
            beat,
            fmt="pct_unsigned",
            help="Share of Direct-Growth peer funds with a positive 3Y excess return vs their category TRI.",
        ),
        Kpi(
            "Possible closet indexers",
            f"{int(closet.sum()):,}" if closet is not None else None,
            help="Style R² above 97% and selection alpha not positive.",
        ),
    ]


def _remember_custom_metrics() -> None:
    st.session_state[CUSTOM_METRICS_KEY] = list(st.session_state[CUSTOM_METRICS_WIDGET])
    persist_filters()


def _visible_metrics(mode: str) -> list[str]:
    if mode == "Classic":
        return list(DEFAULT_VISIBLE_METRICS)
    if mode == "Custom":
        if CUSTOM_METRICS_WIDGET not in st.session_state:
            saved = st.session_state.get(CUSTOM_METRICS_KEY) or list(DEFAULT_VISIBLE_METRICS)
            st.session_state[CUSTOM_METRICS_WIDGET] = [c for c in saved if c in ALL_METRIC_COLS]
        return st.multiselect(
            "Visible metrics",
            options=list(ALL_METRIC_COLS),
            key=CUSTOM_METRICS_WIDGET,
            on_change=_remember_custom_metrics,
            help="Columns to display; Scheme and Category are always shown.",
        )
    return list(EVIDENCE_PRESET)


def _with_flows(filtered: pl.DataFrame) -> tuple[pl.DataFrame, bool]:
    """Join trailing family flows when asked and affordable; second value is whether flow columns apply."""
    wanted = st.checkbox(
        "Add money-flow columns",
        key="screener_with_flows",
        on_change=persist_filters,
        help="Loads AMFI quarterly AUM for the filtered funds; first load can take ~30 s.",
    )
    if not wanted:
        return filtered, False
    if filtered.height > MAX_FLOW_ROWS:
        st.info(f"Narrow the filters to {MAX_FLOW_ROWS:,} funds or fewer to load money flows.")
        return filtered, False
    codes = tuple(int(c) for c in filtered["scheme_code"].to_list())
    return with_family_flows(filtered, load_family_flows_cached(codes)), True


def render(filtered: pl.DataFrame, universe_total: int, amfi_count: int, aggrid_theme: Any) -> None:
    _render_universe_summary(amfi_count, filtered)
    render_kpi_row(_evidence_kpis(filtered))

    mode = (
        st.segmented_control("Columns", COLUMN_MODES, key="screener_columns_mode", on_change=persist_filters)
        or COLUMN_MODES[0]
    )
    visible = _visible_metrics(mode)
    table_df, with_flows = _with_flows(filtered)
    if with_flows:
        visible = [*visible, *(c for c in FLOW_COLUMNS if c not in visible)]
    if mode == "Evidence" and "score" in table_df.columns:
        table_df = table_df.sort("score", descending=True, nulls_last=True)

    st.caption(f"{filtered.height:,} of {universe_total:,} schemes match · click a fund name to open it in MF Analysis")
    _, grid_response = render_table(table_df, visible, aggrid_theme)
    render_open_action(grid_response)

    grid_data = grid_response.get("data")
    if grid_data is not None and len(grid_data) and "Scheme" in grid_data.columns:
        st.session_state[DISPLAY_ORDER_KEY] = grid_data["Scheme"].tolist()

    st.caption(
        "Scores rank Direct-plan Growth funds within their SEBI peer group; index funds, ETFs, FoFs and funds under "
        "3 years of history are unscored. Only funds still running are in the data, so % beating is flattering."
    )
    method_expander(_METHOD)
