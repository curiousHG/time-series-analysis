"""MF Screener page entry. Sidebar filters feed four tabs (Screen, Category lens, Compare, Risk map) over the
scored screener frame from services.mf.peer."""

from __future__ import annotations

import streamlit as st

from services.mf.screener import apply_filters
from ui.components.chrome import page_header
from ui.state.loaders import load_amfi_status_cached, load_scorecard_cached, load_screener_df_cached
from ui.views.mf_screener import builder_tab, category_tab, compare_tab, risk_map_tab, screen_tab
from ui.views.mf_screener.filters import render_sidebar

_amfi_count = load_amfi_status_cached().scheme_count
if _amfi_count == 0:
    st.warning("AMFI master data not loaded. Run **Sync AMFI Master** from Settings first.")
    st.stop()

page_header("MF Screener", "The AMFI universe with cached risk, return and peer-relative evidence")

_state = render_sidebar(load_screener_df_cached())
_df = load_scorecard_cached(_state.score_weights)

_filtered = apply_filters(
    _df,
    name_query=_state.name_query,
    amcs=_state.amcs,
    cats=_state.cats,
    sub_cats=_state.sub_cats,
    plans=_state.plans,
    options=_state.options,
    aum_min=_state.aum_min,
    ter_max=_state.ter_max,
    min_age_years=_state.min_age_years,
    only_tracked=False,
    only_untracked=_state.only_untracked,
    has_nav=_state.has_nav,
    cagr_min=_state.cagr_min,
    sharpe_min=_state.sharpe_min,
    dd_min=_state.dd_min,
)

_screen, _category, _compare, _builder, _risk_map = st.tabs(
    ["Screen", "Category lens", "Compare", "Builder", "Risk map"]
)
with _screen:
    screen_tab.render(_filtered, _df.height, _amfi_count, _state.aggrid_theme)
with _category:
    category_tab.render(_filtered, _df)
with _compare:
    compare_tab.render(_filtered, _df)
with _builder:
    builder_tab.render(_df)
with _risk_map:
    risk_map_tab.render(_filtered)
