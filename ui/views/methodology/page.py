"""Methodology page: the fund analytics built up from basics, with every formula, symbol and source spelled out."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from ui.components.chrome import page_header
from ui.components.mermaid import render_mermaid
from ui.views.methodology.content import (
    ABBREVIATIONS,
    INDEX,
    LEARNING_PATH,
    PIPELINE,
    REFERENCES,
    SYMBOLS,
    TABS,
    Block,
    Callout,
    CalloutKind,
    Diagram,
    Eq,
    Example,
    Md,
    Section,
    Status,
    Tab,
    Where,
)

_STATUS_BADGE = {
    Status.LIVE: ":green-badge[Live]",
    Status.COMPUTED: ":orange-badge[Computed, UI pending]",
    Status.PLANNED: ":gray-badge[Planned]",
}


def _render_where(block: Where) -> None:
    lines = "\n".join(f"- ${symbol}$ : {meaning}" for symbol, meaning in block.terms)
    st.markdown(f"**where**\n\n{lines}")


def _render_block(block: Block) -> None:
    if isinstance(block, Md):
        st.markdown(block.text)
    elif isinstance(block, Eq):
        st.latex(block.latex)
    elif isinstance(block, Where):
        _render_where(block)
    elif isinstance(block, Example):
        with st.container(border=True):
            st.markdown(f":material/calculate: **Worked example.** {block.text}")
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


def _render_overview() -> None:
    st.markdown(
        "This page explains every number the mutual-fund analytics produce. Tabs 1 to 6 build up from basics: "
        "each one uses only ideas from the tabs before it. Every formula is shown in words first, then in "
        "symbols, with a **where** list spelling out each symbol and a worked example with real numbers. The "
        "**Glossary** tab expands every abbreviation and explains how to read the notation."
    )
    render_mermaid(LEARNING_PATH, height=80)

    counts = {s: sum(1 for r in INDEX if r.status == s) for s in Status}
    c1, c2, c3 = st.columns(3)
    c1.metric("Live in the app", counts[Status.LIVE])
    c2.metric("Computed, UI pending", counts[Status.COMPUTED])
    c3.metric("Planned", counts[Status.PLANNED])
    st.markdown(
        f"{_STATUS_BADGE[Status.LIVE]} is visible in the app today. {_STATUS_BADGE[Status.COMPUTED]} is calculated "
        "by the services (or stored in the metrics table) and will appear in the redesigned MF Screener. "
        f"{_STATUS_BADGE[Status.PLANNED]} is designed but not built yet."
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
    st.dataframe(table, hide_index=True, width="stretch", height=(len(table) + 1) * 32 + 3)
    st.markdown("#### How the data flows")
    st.caption("Dashed boxes are planned. Every external fetch is DB-first: only the missing range is downloaded.")
    render_mermaid(PIPELINE, height=330)


def _render_glossary() -> None:
    st.markdown("#### Abbreviations")
    rows = "\n".join(f"| **{a.short}** | {a.full} | {a.meaning} |" for a in ABBREVIATIONS)
    st.markdown(f"| Short | In full | Meaning |\n|---|---|---|\n{rows}")
    st.markdown("#### Symbols and how to read them")
    rows = "\n".join(f"| ${s.latex}$ | {s.name} | {s.meaning} |" for s in SYMBOLS)
    st.markdown(f"| Symbol | Read as | Meaning |\n|---|---|---|\n{rows}")
    st.markdown("#### Conventions")
    st.markdown(
        "- Returns are decimals in formulas (0.015) and percentages in prose (1.5%).\n"
        "- A subscript names what a quantity belongs to: $r_f$ is the fund's return, $r_b$ the benchmark's, "
        "$\\mathrm{NAV}_t$ the NAV on day $t$.\n"
        '- "Annualised" means scaled to one year: averages by the number of periods in a year, standard '
        "deviations by its square root.\n"
        "- 1Y, 3Y and 5Y mean the trailing one, three and five years up to the latest NAV."
    )


def _render_sources() -> None:
    st.caption(
        "Each design choice traces back to published evidence. Where the evidence is contested the measure is "
        "shown descriptively or left out."
    )
    for ref in REFERENCES:
        st.markdown(f"**{ref.finding}**  \nConsequence here: {ref.consequence}  \nSource: [{ref.source}]({ref.url})")


page_header("Methodology", "The fund analytics built up from basics: what each number means and how it is computed")

_tabs = st.tabs(["Overview", *(t.title for t in TABS), "Glossary", "Evidence & sources"])
with _tabs[0]:
    _render_overview()
for _tab, _content in zip(_tabs[1:-2], TABS, strict=True):
    with _tab:
        _render_tab(_content)
with _tabs[-2]:
    _render_glossary()
with _tabs[-1]:
    _render_sources()
