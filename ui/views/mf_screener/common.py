"""Helpers shared by the MF Screener tabs."""

from __future__ import annotations

import polars as pl
import streamlit as st

METHODOLOGY_PAGE = "ui/views/methodology/page.py"

__all__ = ["METHODOLOGY_PAGE", "method_expander", "peer_rows"]


def peer_rows(df: pl.DataFrame) -> pl.DataFrame:
    """Direct-Growth rows that belong to a peer group, so each fund counts once."""
    if "is_peer_row" not in df.columns:
        return df.clear()
    return df.filter(pl.col("is_peer_row"))


def method_expander(text: str) -> None:
    """Closing 'Method & sources' expander with a link to the full maths."""
    with st.expander("Method & sources"):
        st.markdown(text)
        st.page_link(METHODOLOGY_PAGE, label="Full maths on the Methodology page")
