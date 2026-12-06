"""Sidebar + inline filter widgets for the MF Screener. Returns a `FilterState`."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import streamlit as st

if TYPE_CHECKING:
    import polars as pl

from mutual_funds.constants import FundOption, Plan
from ui.components.aggrid_theme import streamlit_dark_aggrid_theme
from ui.constants import FILTER_DEFAULTS, SCREENER_PERSIST_KEY, SLIDER_DEFAULTS
from ui.state.filter_persistence import cascade_subcategory_options, hydrate_filters, make_persist_callback

_ALL_DEFAULTS = {**FILTER_DEFAULTS, **SLIDER_DEFAULTS}
persist_filters = make_persist_callback(SCREENER_PERSIST_KEY, _ALL_DEFAULTS)


@dataclass
class FilterState:
    """Resolved filter selections for one render of the screener page."""

    name_query: str
    amcs: list[str]
    cats: list[str]
    sub_cats: list[str]
    plans: list[str]
    options: list[str]
    aum_min: float
    ter_max: float
    min_age_years: float
    only_untracked: bool
    has_nav: bool
    cagr_min: float | None
    sharpe_min: float | None
    dd_min: float | None
    score_weights: tuple[float, float, float, float]
    aggrid_theme: Any


def render_sidebar(df: pl.DataFrame) -> FilterState:
    """Render the sidebar: heavy filters and score weights."""
    hydrate_filters(SCREENER_PERSIST_KEY, _ALL_DEFAULTS)

    amc_options = sorted(df["fund_house"].drop_nulls().unique().to_list())
    cat_options = sorted(df["category"].drop_nulls().unique().to_list())
    sub_cat_options = cascade_subcategory_options(df, cat_key="screener_cats", sub_cat_key="screener_sub_cats")

    with st.sidebar:
        st.header("Filters")

        with st.container(border=True):
            name_query = st.text_input(
                "Search by name",
                placeholder="e.g. parag parikh flexi",
                help="Case-insensitive; all tokens must match.",
                key="screener_name_query",
                on_change=persist_filters,
            )
            amcs = st.multiselect("AMC", amc_options, key="screener_amcs", on_change=persist_filters)
            cats = st.multiselect("Category", cat_options, key="screener_cats", on_change=persist_filters)
            sub_cats = st.multiselect(
                "Sub-category", sub_cat_options, key="screener_sub_cats", on_change=persist_filters
            )
            plans = st.multiselect("Plan", list(Plan), key="screener_plans", on_change=persist_filters)
            options = st.multiselect(
                "Option",
                list(FundOption),
                key="screener_options",
                on_change=persist_filters,
            )

        with st.container(border=True):
            n1, n2 = st.columns(2)
            aum_min = n1.number_input(
                "Min AUM (₹ Cr)", min_value=0, step=100, key="screener_aum_min", on_change=persist_filters
            )
            ter_max = n2.number_input(
                "Max TER %",
                min_value=0.0,
                step=0.05,
                format="%.2f",
                key="screener_ter_max",
                on_change=persist_filters,
                help="0 = no limit.",
            )
            min_age_years = st.slider(
                "Min fund age (years)",
                0.0,
                25.0,
                step=0.5,
                key="screener_min_age",
                on_change=persist_filters,
                help="Keep funds with at least this much NAV history; funds without metrics drop out when > 0.",
            )
            only_untracked = st.checkbox(
                "Only untracked schemes",
                key="screener_only_untracked",
                help="Show only schemes not in the tracked registry.",
                on_change=persist_filters,
            )
            has_nav = st.checkbox(
                "Has NAV history (enables risk sliders)", key="screener_has_nav", on_change=persist_filters
            )
            cagr_min = sharpe_min = dd_min = None
            if has_nav:
                cagr_min = st.slider("Min 1Y CAGR %", -50, 100, key="screener_cagr_min", on_change=persist_filters)
                sharpe_min = st.slider(
                    "Min Sharpe", -2.0, 4.0, step=0.1, key="screener_sharpe_min", on_change=persist_filters
                )
                dd_min = st.slider("Max drawdown ≥ (%)", -100, 0, key="screener_dd_min", on_change=persist_filters)

        with st.expander("Score weights"):
            w_price = st.slider("Price", 0, 100, key="screener_w_price", on_change=persist_filters)
            w_process = st.slider("Process", 0, 100, key="screener_w_process", on_change=persist_filters)
            w_reliability = st.slider("Reliability", 0, 100, key="screener_w_reliability", on_change=persist_filters)
            w_parent = st.slider("Parent", 0, 100, key="screener_w_parent", on_change=persist_filters)
            st.caption("Weights are rescaled to sum to 100%.")

        st.caption("Each table column also has its own header filter for ad-hoc slicing.")

    aggrid_theme = streamlit_dark_aggrid_theme()

    return FilterState(
        name_query=name_query.strip() if name_query else "",
        amcs=amcs,
        cats=cats,
        sub_cats=sub_cats,
        plans=plans,
        options=options,
        aum_min=aum_min,
        ter_max=ter_max,
        min_age_years=min_age_years,
        only_untracked=only_untracked,
        has_nav=has_nav,
        cagr_min=cagr_min,
        sharpe_min=sharpe_min,
        dd_min=dd_min,
        score_weights=(float(w_price), float(w_process), float(w_reliability), float(w_parent)),
        aggrid_theme=aggrid_theme,
    )
