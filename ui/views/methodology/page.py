"""Methodology page: an index of the fund analytics and the maths and evidence behind each number."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from ui.components.chrome import page_header
from ui.components.mermaid import render_mermaid
from ui.views.methodology.content import (
    INDEX,
    PIPELINE,
    REFERENCES,
    TABS,
    Block,
    Callout,
    CalloutKind,
    Diagram,
    Eq,
    Md,
    Section,
    Status,
    Tab,
)

_STATUS_BADGE = {
    Status.LIVE: ":green-badge[Live]",
    Status.COMPUTED: ":orange-badge[Computed, UI pending]",
    Status.PLANNED: ":gray-badge[Planned]",
}


def _render_block(block: Block) -> None:
    if isinstance(block, Md):
        st.markdown(block.text)
    elif isinstance(block, Eq):
        st.latex(block.latex)
        if block.note:
            st.caption(block.note)
    elif isinstance(block, Diagram):
        render_mermaid(block.code, height=block.height)
    elif isinstance(block, Callout):
        (st.warning if block.kind == CalloutKind.WARNING else st.info)(block.text)


def _render_section(section: Section) -> None:
    st.markdown(f"#### {section.title} &nbsp; {_STATUS_BADGE[section.status]}")
    for block in section.blocks:
        _render_block(block)
    st.divider()


def _render_tab(tab: Tab) -> None:
    st.caption(tab.intro)
    for section in tab.sections:
        _render_section(section)


def _render_index() -> None:
    counts = {s: sum(1 for r in INDEX if r.status == s) for s in Status}
    c1, c2, c3 = st.columns(3)
    c1.metric("Live in the app", counts[Status.LIVE])
    c2.metric("Computed, UI pending", counts[Status.COMPUTED])
    c3.metric("Planned", counts[Status.PLANNED])
    st.markdown(
        "Every number the MF analytics produce, where it is stored, and which tab of this page explains it. "
        f"{_STATUS_BADGE[Status.LIVE]} is visible in the app today; "
        f"{_STATUS_BADGE[Status.COMPUTED]} is calculated into `mf_scheme_metrics` once metrics are "
        f"recomputed and will appear in the redesigned MF Screener; {_STATUS_BADGE[Status.PLANNED]} is designed "
        "but not built yet."
    )
    table = pd.DataFrame(
        [
            {
                "Area": r.area,
                "Measure": r.measure,
                "Columns / function": r.columns,
                "Data": r.data,
                "Shown in": r.where,
                "Status": r.status.value,
                "Explained in": r.tab,
            }
            for r in INDEX
        ]
    )
    st.dataframe(table, hide_index=True, width="stretch", height=(len(table) + 1) * 35 + 3)
    st.markdown("#### How the data flows")
    st.caption("Dashed boxes are planned. Every external fetch is DB-first: only the missing range is downloaded.")
    render_mermaid(PIPELINE, height=330)


def _render_sources() -> None:
    st.caption(
        "Each design choice traces back to published evidence. Where the evidence is contested the measure is "
        "shown descriptively or left out."
    )
    for ref in REFERENCES:
        st.markdown(f"**{ref.finding}**  \nConsequence here: {ref.consequence}  \nSource: [{ref.source}]({ref.url})")


page_header("Methodology", "What the fund analytics compute, the maths behind each number, and why")

_tabs = st.tabs(["Index", *(t.title for t in TABS), "Evidence & sources"])
with _tabs[0]:
    _render_index()
for _tab, _content in zip(_tabs[1:-1], TABS, strict=True):
    with _tab:
        _render_tab(_content)
with _tabs[-1]:
    _render_sources()
