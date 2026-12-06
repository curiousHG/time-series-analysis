"""Risk map tab: risk-vs-return scatter of the filtered universe."""

from __future__ import annotations

from typing import TYPE_CHECKING

import streamlit as st

from ui.views.mf_screener.chart import render_risk_return_chart
from ui.views.mf_screener.common import method_expander

if TYPE_CHECKING:
    import polars as pl

__all__ = ["render"]

_METHOD = """
Each bubble is a fund. Pick the axes: the 3Y options use three years of daily NAV and are the most stable.
**Excess vs category TRI** is the fund's annualised return minus its benchmark's total-return index.
**Selection alpha** is the return left after regressing the fund on factor indices (size, value, momentum,
quality, low volatility), so it strips out exposure you could have bought cheaply.
Bubble colour can show the peer-relative score. The dashed line is the efficient frontier of the funds shown.
"""


def render(filtered: pl.DataFrame) -> None:
    if filtered.height == 0:
        st.info("No funds match the current filters.")
    else:
        render_risk_return_chart(filtered)
    method_expander(_METHOD)
