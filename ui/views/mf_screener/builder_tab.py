"""Builder tab: blend chosen funds by weight and measure the mix — growth, drawdown, factor style, crashes, overlap.

A planning sandbox over the fund universe, not a recommendation; it measures a hypothetical daily-rebalanced mix.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd
import polars as pl
import streamlit as st

from mutual_funds.analytics import overlap_matrix
from mutual_funds.display import make_slug
from services.mf.portfolio_builder import DEFAULT_BENCHMARK, FACTOR_ORDER
from ui.charts.mf_evidence import growth_lines, line_panel, style_bars
from ui.charts.plotters import plot_overlap_heatmap
from ui.components.metric_tiles import Kpi, render_kpi_row
from ui.state.loaders import (
    get_short_names,
    load_blended_portfolio_cached,
    load_holdings_db_cached,
)
from ui.views.mf_screener.common import method_expander

if TYPE_CHECKING:
    from services.mf.portfolio_builder import BlendedPortfolio

__all__ = ["render"]

MAX_FUNDS = 12
WINDOWS = (3, 5, 10)
WEIGHTS_PER_ROW = 4
BENCHMARKS = ("Nifty 500", "Nifty 50", "Nifty Midcap 150", "Nifty Smallcap 250")
SELECTION_KEY = "builder_funds"
WINDOW_KEY = "builder_years"
BENCHMARK_KEY = "builder_benchmark"

_METHOD = """
This is a planning sandbox, not advice. It blends the funds you pick into one daily-rebalanced portfolio and
measures the mix over the window the funds **share** (a young fund shortens that window). Growth rebases the blend
and its benchmark total-return index (TRI) to 100. **Weighted TER** and **factor style** average each fund's own
figure by weight. **Crashes** are the benchmark's deepest peak-to-trough falls in the window, with how the blend
did over the same dates. **Overlap** is the share of portfolio weight two funds hold in the same securities.
Everything is net of fees and before tax; switching funds can trigger exit loads and capital-gains tax that this
does not model.
"""


def _weight_inputs(names: list[str], labels: dict[str, str]) -> dict[str, float]:
    equal = round(100.0 / len(names), 1)
    weights: dict[str, float] = {}
    for start in range(0, len(names), WEIGHTS_PER_ROW):
        chunk = names[start : start + WEIGHTS_PER_ROW]
        for col, name in zip(st.columns(WEIGHTS_PER_ROW), chunk, strict=False):
            weights[name] = col.number_input(
                labels[name],
                min_value=0.0,
                max_value=100.0,
                value=equal,
                step=5.0,
                key=f"builder_w_{make_slug(name)}",
            )
    return weights


def _kpis(built: BlendedPortfolio) -> list[Kpi]:
    s = built.stats
    return [
        Kpi("CAGR", s.cagr, fmt="pct"),
        Kpi("Volatility", s.vol, fmt="pct"),
        Kpi("Max drawdown", s.max_dd, fmt="pct"),
        Kpi("Sharpe", s.sharpe, fmt="ratio"),
        Kpi("Weighted TER", f"{s.ter:.2f}%" if s.ter is not None else None),
        Kpi("Window", f"{s.years:.1f}y · {s.n_funds} funds"),
    ]


def _crash_table(built: BlendedPortfolio) -> None:
    if not built.crashes:
        return
    st.subheader("How it would have fallen in past corrections")
    st.caption(f"The {built.benchmark_symbol}'s deepest drops in the window, and the blend over the same dates.")
    table = pd.DataFrame(
        [
            {
                "Correction": c.label,
                "From": c.peak.isoformat(),
                "To": c.trough.isoformat(),
                f"{built.benchmark_symbol} %": round(c.benchmark_return * 100, 1),
                "Portfolio %": round(c.blend_return * 100, 1),
                "Cushion %": round((c.blend_return - c.benchmark_return) * 100, 1),
            }
            for c in built.crashes
        ]
    )
    st.dataframe(table, hide_index=True, width="stretch")


def _overlap(names: list[str], labels: dict[str, str]) -> None:
    if len(names) < 2:
        return
    slugs = [make_slug(n) for n in names]
    holdings = load_holdings_db_cached(tuple(slugs))
    present = [s for s in slugs if not holdings.filter(pl.col("schemeSlug") == s).is_empty()]
    if len(present) < 2:
        st.info("Holdings aren't stored for enough of these funds to compute overlap. Fetch them in Settings.")
        return
    st.subheader("Holdings overlap")
    st.caption(
        "Share of portfolio weight two funds hold in the same securities; high overlap means little added spread."
    )
    slug_to_label = {make_slug(n): labels[n] for n in names}
    st.plotly_chart(plot_overlap_heatmap(overlap_matrix(holdings, present), slug_to_label), width="stretch")


def _composition(scorecard: pl.DataFrame, weights: dict[str, float], labels: dict[str, str]) -> None:
    st.subheader("Funds in this portfolio")
    rows = scorecard.filter(pl.col("scheme_name").is_in(list(weights)))
    by_name = {r["scheme_name"]: r for r in rows.iter_rows(named=True)}

    def pct(row: dict, key: str) -> float | None:
        value = row.get(key)
        return None if value is None else round(value * 100, 1)

    records = []
    for name, weight in sorted(weights.items(), key=lambda kv: kv[1], reverse=True):
        row = by_name.get(name, {})
        records.append(
            {
                "Fund": labels[name],
                "Weight %": round(weight * 100, 1),
                "TER %": row.get("expense_ratio"),
                "Peer group": row.get("peer_group"),
                "Score": row.get("score"),
                "3Y excess %": pct(row, "excess_3y"),
                "Selection alpha t": row.get("style_alpha_t_3y"),
            }
        )
    st.dataframe(pd.DataFrame(records).round(2), hide_index=True, width="stretch")


def render(scorecard: pl.DataFrame) -> None:
    st.caption(
        "Pick funds and weights to build a hypothetical portfolio and see how the mix behaves. "
        "This is a sandbox for planning, not investment advice."
    )
    with_metrics = (
        scorecard.filter(pl.col("cagr_1y").is_not_null()) if "cagr_1y" in scorecard.columns else scorecard.clear()
    )
    options = sorted(with_metrics["scheme_name"].to_list())
    if not options:
        st.info("No funds with NAV metrics are loaded yet.")
        method_expander(_METHOD)
        return

    labels = get_short_names(tuple(options))
    if SELECTION_KEY in st.session_state:
        st.session_state[SELECTION_KEY] = [n for n in st.session_state[SELECTION_KEY] if n in set(options)]
    picks = st.multiselect(
        f"Funds in the portfolio (up to {MAX_FUNDS})",
        options,
        key=SELECTION_KEY,
        max_selections=MAX_FUNDS,
        format_func=lambda n: labels.get(n, n),
    )
    if len(picks) < 2:
        st.info("Pick at least two funds to build a portfolio.")
        method_expander(_METHOD)
        return

    pick_labels = get_short_names(tuple(picks))
    weights = _weight_inputs(picks, pick_labels)
    if sum(weights.values()) <= 0:
        st.warning("Give at least one fund a weight above zero.")
        method_expander(_METHOD)
        return

    c1, c2 = st.columns([1, 2])
    years = c1.radio("Window", WINDOWS, index=1, horizontal=True, format_func=lambda y: f"{y}Y", key=WINDOW_KEY)
    benchmark = c2.selectbox("Benchmark", BENCHMARKS, index=BENCHMARKS.index(DEFAULT_BENCHMARK), key=BENCHMARK_KEY)

    built = load_blended_portfolio_cached(tuple(sorted(weights.items())), years, benchmark)
    if built is None:
        st.warning(
            "These funds don't share enough history to build a portfolio over this window. Try a shorter window."
        )
        method_expander(_METHOD)
        return

    if built.dropped:
        st.caption("Left out for too little history: " + ", ".join(pick_labels.get(n, n) for n in built.dropped))

    render_kpi_row(_kpis(built))

    st.subheader(f"Growth of 100 vs {benchmark} TRI")
    st.caption("Both rebased to 100 at the start of the shared window; the dashed line is the benchmark.")
    bench_series = {f"{benchmark} TRI": built.benchmark_growth} if not built.benchmark_growth.empty else {}
    st.plotly_chart(growth_lines({"Portfolio": built.growth}, bench_series), width="stretch")

    left, right = st.columns(2)
    with left:
        st.subheader("Drawdown")
        st.caption("Fall from the running peak; shallower and shorter is better.")
        st.plotly_chart(line_panel({"Portfolio": built.drawdown}, y_title="Drawdown", zero_line=False), width="stretch")
    with right:
        st.subheader("Factor style of the blend")
        st.caption("Weighted mix of each fund's factor exposure; what you could roughly buy with index funds.")
        if built.factor_weights:
            st.plotly_chart(style_bars({"Portfolio": built.factor_weights}, FACTOR_ORDER), width="stretch")
        else:
            st.info("No factor-style fit stored for these funds.")

    _crash_table(built)
    _overlap(picks, pick_labels)
    _composition(scorecard, built.weights, pick_labels)
    method_expander(_METHOD)
